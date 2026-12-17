#!/usr/bin/env bash
set -euo pipefail
m=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(cd "$m/../.." && pwd)
(cd "$repo" && uv sync --frozen)
py="$repo/.venv/bin/python"
target=$(mktemp -d /tmp/cpl-final.XXXXXXXX)
trap 'rm -rf -- "$target"' EXIT
"$py" "$m/scale.py" "$target/inputs" > "$target/expectations.json"
cat "$target/expectations.json"
"$py" "$m/load_scale.py" "$target/inputs" "$target/expectations.json"
