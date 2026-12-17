#!/usr/bin/env bash
set -Eeuo pipefail
export DBT_SEND_ANONYMOUS_USAGE_STATS=false

if [[ $# -ne 1 || -z ${1:-} ]]; then
  echo "usage: bash demo.sh OUTDIR" >&2
  exit 64
fi

PROJECT_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
OUTPUT_DIR=$1
mkdir -p -- "$OUTPUT_DIR"
OUTPUT_DIR=$(cd -- "$OUTPUT_DIR" && pwd)

PG_BIN=/usr/lib/postgresql/16/bin
for binary in initdb pg_ctl createdb; do
  if [[ ! -x "$PG_BIN/$binary" ]]; then
    echo "binaire PostgreSQL 16 absent: $PG_BIN/$binary" >&2
    exit 69
  fi
done
if ! command -v uv >/dev/null 2>&1; then
  echo "uv est requis" >&2
  exit 69
fi

DEMO_ROWS=${RETAIL_DEMO_ROWS:-5000}
if [[ ! $DEMO_ROWS =~ ^[0-9]+$ ]]; then
  echo "RETAIL_DEMO_ROWS doit être un entier positif ou nul" >&2
  exit 64
fi

TEMPORARY_ROOT=$(mktemp -d /tmp/retail-data-platform-demo.XXXXXX)
PG_DATA=$TEMPORARY_ROOT/postgres
PG_SOCKET=$TEMPORARY_ROOT/socket
PG_PORT=55441
SNAPSHOTS=$TEMPORARY_ROOT/snapshots
DBT_PROFILE=$TEMPORARY_ROOT/dbt-profile
DBT_TARGET=$TEMPORARY_ROOT/dbt-target
DBT_LOGS=$TEMPORARY_ROOT/dbt-logs
BEFORE_REPLAY=$TEMPORARY_ROOT/before-replay.json
DEMO_UV_CACHE=${UV_CACHE_DIR:-$HOME/.cache/uv}
POSTGRES_STARTED=0

echo "temporary_root=$TEMPORARY_ROOT"

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  if [[ $POSTGRES_STARTED -eq 1 && -s "$PG_DATA/postmaster.pid" ]]; then
    "$PG_BIN/pg_ctl" --pgdata "$PG_DATA" --mode fast --wait stop >/dev/null 2>&1 || true
  fi
  case "$TEMPORARY_ROOT" in
    /tmp/retail-data-platform-demo.*)
      rm -rf -- "$TEMPORARY_ROOT"
      ;;
    *)
      echo "nettoyage refusé pour un chemin temporaire inattendu" >&2
      ;;
  esac
  exit "$exit_code"
}
trap cleanup EXIT INT TERM

mkdir -m 700 -- "$PG_SOCKET"
"$PG_BIN/initdb" \
  --pgdata "$PG_DATA" \
  --username retail \
  --auth trust \
  --encoding UTF8 \
  --no-locale >"$TEMPORARY_ROOT/initdb.log"
{
  echo "listen_addresses = ''"
  echo "unix_socket_directories = '$PG_SOCKET'"
  echo "unix_socket_permissions = 0700"
  echo "port = $PG_PORT"
} >>"$PG_DATA/postgresql.conf"
POSTGRES_STARTED=1
"$PG_BIN/pg_ctl" \
  --pgdata "$PG_DATA" \
  --log "$TEMPORARY_ROOT/postgres.log" \
  --wait start >/dev/null
"$PG_BIN/createdb" \
  --host "$PG_SOCKET" \
  --port "$PG_PORT" \
  --username retail \
  retail_demo

DSN="host=$PG_SOCKET port=$PG_PORT dbname=retail_demo user=retail"
cd -- "$PROJECT_ROOT"
env UV_CACHE_DIR="$DEMO_UV_CACHE" uv sync --frozen --group dev >/dev/null
RUN=(env UV_CACHE_DIR="$DEMO_UV_CACHE" uv run --frozen --no-sync)

"${RUN[@]}" retail-data generate --out "$SNAPSHOTS" --rows "$DEMO_ROWS" \
  >"$TEMPORARY_ROOT/generate.json"
"${RUN[@]}" retail-data init --dsn "$DSN" >"$TEMPORARY_ROOT/init.json"

set +e
"${RUN[@]}" retail-data ingest \
  --dsn "$DSN" \
  --input "$SNAPSHOTS" \
  --run-id demo-resume \
  --fail-after 2 >"$TEMPORARY_ROOT/intentional-failure.json"
INTENTIONAL_EXIT=$?
set -e
if [[ $INTENTIONAL_EXIT -ne 75 ]]; then
  echo "la panne intentionnelle devait retourner 75, résultat: $INTENTIONAL_EXIT" >&2
  exit 70
fi

"${RUN[@]}" retail-data ingest \
  --dsn "$DSN" \
  --input "$SNAPSHOTS" \
  --run-id demo-resume \
  --resume >"$TEMPORARY_ROOT/resume.json"
"${RUN[@]}" retail-data dbt-profile --dsn "$DSN" --out "$DBT_PROFILE" \
  >"$TEMPORARY_ROOT/profile.json"
"${RUN[@]}" dbt build \
  --project-dir "$PROJECT_ROOT" \
  --profiles-dir "$DBT_PROFILE" \
  --target-path "$DBT_TARGET" \
  --log-path "$DBT_LOGS" \
  --no-partial-parse \
  --no-static-parser \
  --no-use-experimental-parser \
  --no-use-v2-parser \
  --no-use-colors
"${RUN[@]}" retail-data audit --dsn "$DSN" --out "$BEFORE_REPLAY" \
  >"$TEMPORARY_ROOT/before-replay-output.json"

"${RUN[@]}" retail-data ingest \
  --dsn "$DSN" \
  --input "$SNAPSHOTS" \
  --run-id demo-replay \
  --replay >"$TEMPORARY_ROOT/replay.json"
"${RUN[@]}" dbt build \
  --project-dir "$PROJECT_ROOT" \
  --profiles-dir "$DBT_PROFILE" \
  --target-path "$DBT_TARGET" \
  --log-path "$DBT_LOGS" \
  --no-partial-parse \
  --no-static-parser \
  --no-use-experimental-parser \
  --no-use-v2-parser \
  --no-use-colors

"${RUN[@]}" retail-data export \
  --dsn "$DSN" \
  --out "$OUTPUT_DIR" \
  --manifest "$DBT_TARGET/manifest.json" \
  --before "$BEFORE_REPLAY" \
  --intentional-failure-exit-code "$INTENTIONAL_EXIT"

"${RUN[@]}" python -m retail_data_platform.reconcile "$SNAPSHOTS" "$OUTPUT_DIR/offers.json"

for artifact in offers.json index.html lineage.json run-report.json provenance.json; do
  if [[ ! -s "$OUTPUT_DIR/$artifact" ]]; then
    echo "artefact absent ou vide: $OUTPUT_DIR/$artifact" >&2
    exit 74
  fi
done

echo "offers=$OUTPUT_DIR/offers.json"
echo "dashboard=$OUTPUT_DIR/index.html"
