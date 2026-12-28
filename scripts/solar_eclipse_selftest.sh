#!/usr/bin/env bash
# solar_eclipse_selftest.sh — prove ported mechanics in Pokémon Solar Eclipse's Mac LAB copy.
#
# Runs the Essentials 21 battle self-test (references/essentials21-harness/lab/
# 010_battle_selftest.rb) on Essentials v19.1 through the v19 shim, then scores each
# mechanic's log lines against its spec (scripts/essentials19_score.py). Run
# scripts/solar_eclipse_apply.sh first: it installs the shim and the ports.
#
# The self-test builds battlers and calls the damage calc and handlers directly. Its
# FIGHT phase (whole AI-vs-AI battles) is not relied on: whole battles segfault the
# borrowed Mac engine. A game window opens while it runs. Lab only: it refuses a folder
# without the dex lab debug switch, and removes its scripts and markers afterwards.
#
# Usage: scripts/solar_eclipse_selftest.sh <mechanic>... | --all
#   --all tests every installed port, in batches of BATCH (default 12) per boot.
#   A static mod (chrooked_zz_<id>.rb, e.g. Redux Mode) is named by its id ("redux", "type_lure"); it has
#   no spec, so its probe's own result=PASS/FAIL lines are its score.
# Config: SOLAR_ECLIPSE_LAB (default ~/Games/Pokemon Fan Games/Solar Eclipse-dexlab).
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAB="${SOLAR_ECLIPSE_LAB:-${HOME}/Games/Pokemon Fan Games/Solar Eclipse-dexlab}"
ENGINE="${LAB}.app/Contents/MacOS/Z-universal"
ERRORLOG="${HOME}/Library/Application Support/Pokemon Solar Eclipse/errorlog.txt"
LABDIR="${LAB}/Data/Scripts/998_ChrookedDexLab"
MODS="${LAB}/Data/Scripts/998_ChrookedMods"
V21_LAB="${REPO_ROOT}/references/essentials21-harness/lab"
V19_SELFTEST="${REPO_ROOT}/references/essentials19-harness/selftest"
BATCH="${BATCH:-12}"
BOOT_LIMIT_SECONDS=240
SELFTEST_FILES=(010_battle_selftest.rb 005_debug_scene_stubs.rb)

[ $# -gt 0 ] || { echo "usage: solar_eclipse_selftest.sh <mechanic>... | --all" >&2; exit 2; }
[ -f "${LABDIR}/001_lab_debug_compile.rb" ] || { echo "${LAB} is not the dex lab (run solar_eclipse_apply.sh)" >&2; exit 1; }
[ -x "${ENGINE}" ] || { echo "lab engine not found at ${ENGINE}" >&2; exit 1; }

if [ "$1" = "--all" ]; then
  MECHS=()
  for port in "${MODS}"/chrooked_*.rb; do
    MECHS+=("$(basename "${port}" .rb | sed -e 's/^chrooked_//' -e 's/^zz_//')")
  done
else
  MECHS=("$@")
fi

cleanup() {
  for f in "${SELFTEST_FILES[@]}" "${V19_SELFTEST}"/*.rb; do rm -f "${LABDIR}/$(basename "${f}")"; done
  rm -f "${LAB}/chrooked-selftest.on" "${LAB}/chrooked-oracle.on"
  rm -rf "${LAB}/chrooked-selftest-saves"
}
trap cleanup EXIT
for f in "${SELFTEST_FILES[@]}"; do cp "${V21_LAB}/${f}" "${LABDIR}/"; done
cp "${V19_SELFTEST}"/*.rb "${LABDIR}/"

logs="${LAB}/selftest-logs"
rm -rf "${logs}"; mkdir -p "${logs}"
status=0
for ((i = 0; i < ${#MECHS[@]}; i += BATCH)); do
  batch=("${MECHS[@]:i:BATCH}")
  echo "== boot: ${batch[*]}"
  (
    cd "${LAB}"
    rm -f chrooked_load.log errorlog.txt "${ERRORLOG}"
    echo "${batch[*]}" > chrooked-selftest.on
    touch chrooked-oracle.on
    "${ENGINE}" debug >/dev/null 2>&1 & pid=$!
    for _ in $(seq 1 "${BOOT_LIMIT_SECONDS}"); do
      sleep 1
      kill -0 "${pid}" 2>/dev/null || { echo "  the engine exited before DONE"; break; }
      grep -q "selftest\] DONE" chrooked_load.log 2>/dev/null && break
    done
    kill -9 "${pid}" 2>/dev/null
    grep -q "selftest\] DONE" chrooked_load.log 2>/dev/null || echo "  no DONE line: the self-test did not finish"
    [ ! -f "${ERRORLOG}" ] || { echo "  errorlog:"; sed -n 1,8p "${ERRORLOG}"; }
  )
  cp "${LAB}/chrooked_load.log" "${logs}/batch-$((i / BATCH)).log"
  # The redux and type_lure probes' screenshots of the Options scene.
  for shot in chrooked-redux-options.png chrooked-type-lure-options.png; do
    [ ! -f "${LAB}/${shot}" ] || mv "${LAB}/${shot}" "${logs}/"
  done
  # A static mod (Redux Mode) has no spec: its lab probe scored itself beside the measurement.
  specs=()
  for mech in "${batch[@]}"; do
    # A lab-only probe with no mod or spec (aicrit) scores itself the same way.
    if [ -f "${MODS}/chrooked_zz_${mech}.rb" ] || compgen -G "${V19_SELFTEST}/*_selftest_${mech}.rb" >/dev/null; then
      found="$(grep -F "] $(echo "${mech}" | tr '[:lower:]' '[:upper:]') " "${LAB}/chrooked_load.log" || true)"
      echo "=== ${mech} (self-scored)"
      echo "${found:-${mech}: the self-test logged no measurement}"
      case "${found}" in ""|*result=FAIL*) status=1 ;; esac
    else
      specs+=("${mech}")
    fi
  done
  if [ ${#specs[@]} -gt 0 ]; then
    (cd "${REPO_ROOT}" && uv run python scripts/essentials19_score.py "${LAB}" "${specs[@]}") || status=1
  fi
done
echo "logs: ${logs}"
exit "${status}"
