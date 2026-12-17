#!/usr/bin/env bash
set -Eeuo pipefail

ROWS=${1:-1000000}
if [[ ! $ROWS =~ ^[0-9]+$ ]]; then
  echo "usage: bash scripts/check_generator_scale.sh [ROWS]" >&2
  exit 64
fi

PROJECT_ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
SCALE_ROOT=$(mktemp -d /tmp/retail-data-platform-scale.XXXXXX)
SCALE_UV_CACHE=${UV_CACHE_DIR:-$HOME/.cache/uv}

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  case "$SCALE_ROOT" in
    /tmp/retail-data-platform-scale.*)
      rm -rf -- "$SCALE_ROOT"
      ;;
    *)
      echo "nettoyage refusé pour un chemin inattendu" >&2
      ;;
  esac
  exit "$exit_code"
}
trap cleanup EXIT INT TERM

STARTED_NS=$(date +%s%N)
cd -- "$PROJECT_ROOT"
env UV_CACHE_DIR="$SCALE_UV_CACHE" uv run --frozen --no-sync \
  retail-data generate --out "$SCALE_ROOT/data" --rows "$ROWS" \
  >"$SCALE_ROOT/result.json"
FINISHED_NS=$(date +%s%N)

ELAPSED_MS=$(( (FINISHED_NS - STARTED_NS) / 1000000 ))
SALES_LINES=$(wc -l <"$SCALE_ROOT/data/sales.csv")
STOCK_LINES=$(wc -l <"$SCALE_ROOT/data/stock.json")
BYTES=$(du -sb "$SCALE_ROOT/data" | cut -f1)
GENERATED_ROWS=$(jq -r '.generated_rows' "$SCALE_ROOT/data/manifest.json")

echo "generated_rows=$GENERATED_ROWS"
echo "sales_file_lines=$SALES_LINES"
echo "stock_file_lines=$STOCK_LINES"
echo "bytes=$BYTES"
echo "elapsed_ms=$ELAPSED_MS"
