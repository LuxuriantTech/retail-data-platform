#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# -ne 2 ]]; then
  echo "usage: bash scripts/capture_dashboard.sh INDEX_HTML OUTDIR" >&2
  exit 64
fi
if ! command -v google-chrome >/dev/null 2>&1; then
  echo "google-chrome est requis pour cette validation optionnelle" >&2
  exit 69
fi

HTML_PATH=$(realpath -- "$1")
OUTPUT_DIR=$2
mkdir -p -- "$OUTPUT_DIR"
OUTPUT_DIR=$(cd -- "$OUTPUT_DIR" && pwd)
CHROME_PROFILE=$(mktemp -d /tmp/retail-data-platform-chrome.XXXXXX)

cleanup() {
  local exit_code=$?
  trap - EXIT INT TERM
  case "$CHROME_PROFILE" in
    /tmp/retail-data-platform-chrome.*)
      rm -rf -- "$CHROME_PROFILE"
      ;;
    *)
      echo "nettoyage refusé pour un profil inattendu" >&2
      ;;
  esac
  exit "$exit_code"
}
trap cleanup EXIT INT TERM

google-chrome \
  --headless \
  --disable-gpu \
  --hide-scrollbars \
  --user-data-dir="$CHROME_PROFILE" \
  --window-size=1440,1000 \
  --screenshot="$OUTPUT_DIR/dashboard-desktop.png" \
  "file://$HTML_PATH" >/dev/null 2>&1
google-chrome \
  --headless \
  --disable-gpu \
  --hide-scrollbars \
  --user-data-dir="$CHROME_PROFILE" \
  --window-size=390,844 \
  --screenshot="$OUTPUT_DIR/dashboard-mobile.png" \
  "file://$HTML_PATH" >/dev/null 2>&1

echo "desktop=$OUTPUT_DIR/dashboard-desktop.png"
echo "mobile=$OUTPUT_DIR/dashboard-mobile.png"
