#!/usr/bin/env bash
# Rebuild the Solar Eclipse progression map.
# Usage: scripts/solar_eclipse_progression/run.sh [GAME_DIR] [DOCS_XLSX] [OUT_HTML]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GAME="${1:-$HOME/Games/Pokemon Fan Games/Solar Eclipse}"
DOCS="${2:-$HOME/Downloads/Solar Eclipse Docs (v1.12.0).xlsx}"
OUT="${3:-$HOME/Games/Pokemon Fan Games/solar-eclipse-progression.html}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
ruby "$HERE/extract_events.rb" "$GAME/Data" "$WORK/events.json" >/dev/null
cp "$DOCS" "$WORK/docs.xlsx"
(cd "$HERE/../.." && uv run --quiet python scripts/solar_eclipse_progression/canon_types.py "$WORK/canon.json" >/dev/null)
uv run --quiet --with openpyxl python -I "$HERE/build.py" "$GAME" "$WORK/docs.xlsx" "$WORK/events.json" "$OUT" "$WORK/canon.json"
