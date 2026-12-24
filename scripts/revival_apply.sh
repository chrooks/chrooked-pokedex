#!/usr/bin/env bash
# revival_apply.sh — project the Ruleset into Pokémon Revival's LAB copy on the Mac.
#
# Revival is a stock Essentials 21.1 game with its PBS text included. Steps: canon move
# flags, apply, the 21.1 compat layer and lab scripts, the packed-script loader, then a
# compile by booting the lab in debug mode (a game window opens for about 15 s).
# It never touches the download or thor: nothing modded ships until vanilla is proven
# there (mjolnir runbook 38).
#
# Usage: scripts/revival_apply.sh
# Config: REVIVAL_LAB (default ~/Games/Pokemon Fan Games/Revival-dexlab); the engine is
#         "${REVIVAL_LAB}.app", a copy of a Mac mkxp-z app whose Contents/Game links to it.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAB="${REVIVAL_LAB:-${HOME}/Games/Pokemon Fan Games/Revival-dexlab}"
ENGINE="${LAB}.app/Contents/MacOS/Z-universal"
HARNESS="${REPO_ROOT}/references/essentials21-harness"
COMPILE_LIMIT_SECONDS=90
SETTLED_SECONDS=10

[ -d "${LAB}/PBS" ] || { echo "lab copy not found at ${LAB}" >&2; exit 1; }
[ -x "${ENGINE}" ] || { echo "lab engine not found at ${ENGINE}" >&2; exit 1; }
cd "${REPO_ROOT}"

echo "== canon move flags"; python3 scripts/essentials21_canon_flags.py "${LAB}"
echo "== apply"
uv run chrooked-pokedex apply --target "${LAB}" --engine essentials --as revival \
  --no-create-species --no-sync --force | grep -E "Composed|Apply Report"
echo "== compat, lab scripts and loader"
mkdir -p "${LAB}/Data/Scripts/998_ChrookedCompat" "${LAB}/Data/Scripts/998_ChrookedDexLab"
cp "${HARNESS}"/compat/*.rb "${LAB}/Data/Scripts/998_ChrookedCompat/"
# 001_register_black_weather.rb is for Nova's data only.
cp "${HARNESS}"/lab/{002,005,010}_*.rb "${LAB}/Data/Scripts/998_ChrookedDexLab/"
ruby scripts/essentials21_packed_loader.rb "${LAB}"

echo "== compile"
cd "${LAB}"
rm -f errorlog.txt chrooked_load.log chrooked-selftest.on
touch PBS/moves.txt; started="$(date +%s)"
"${ENGINE}" debug >/dev/null 2>&1 & pid=$!
trap 'kill -9 "${pid}" 2>/dev/null || true' EXIT
settled=no
while [ $(( $(date +%s) - started )) -lt "${COMPILE_LIMIT_SECONDS}" ]; do
  sleep 1
  [ ! -f errorlog.txt ] || break
  kill -0 "${pid}" 2>/dev/null || break
  written="$(stat -f %m Data/*.dat | sort -n | tail -1)"
  if [ "${written}" -ge "${started}" ] && [ $(( $(date +%s) - written )) -ge "${SETTLED_SECONDS}" ]; then
    settled=yes; break
  fi
done
[ ! -f errorlog.txt ] || { echo "COMPILE ERROR:" >&2; head -12 errorlog.txt >&2; exit 1; }
[ "${settled}" = yes ] || { echo "the compile did not settle" >&2; exit 1; }
grep -E "loader" chrooked_load.log
if grep -q "FAILED" chrooked_load.log; then exit 1; fi
echo "done in $(( $(date +%s) - started ))s"
