#!/usr/bin/env bash
# Rebuild a game's progression map (Essentials v19 extractor).
# Usage: scripts/progression/essentials19/run.sh GAME_DIR [DOCS_XLSX|-] OUT_DIR
#   DOCS_XLSX is optional enrichment (progression order + bosses); pass "-" to skip.
# Writes OUT_DIR/progression.json and OUT_DIR/region.png. Reads the game folder
# only; never writes into it.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
GAME="${1:-$HOME/Games/Pokemon Fan Games/Solar Eclipse}"
DOCS="${2:-$HOME/Downloads/Solar Eclipse Docs (v1.12.0).xlsx}"
OUT="${3:-$HERE/../../../ruleset/targets/solar-eclipse/progression}"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
/usr/bin/ruby "$HERE/extract_events.rb" "$GAME/Data" "$WORK/events.json" >/dev/null
ARGS=("$GAME" "$WORK/events.json" "$OUT")
if [[ "$DOCS" != "-" ]]; then
  # Copy the workbook out of Downloads so the isolated interpreter reads a plain path.
  cp "$DOCS" "$WORK/docs.xlsx"
  ARGS+=(--docs "$WORK/docs.xlsx")
fi
uv run --quiet --with openpyxl python -I "$HERE/build.py" "${ARGS[@]}"
