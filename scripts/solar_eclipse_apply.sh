#!/usr/bin/env bash
# solar_eclipse_apply.sh — project the Ruleset into Pokémon Solar Eclipse's LAB copy on the Mac.
#
# Solar Eclipse is Essentials v19.1 with the old flat-CSV PBS, so the data goes through
# the essentials16 (16.2) Applier, as for Infinite Fusion 2. The 16.2 behaviors tier is
# skipped, because its ports are 16.2 code the v19 battle engine cannot run.
#
# The lab's PBS/ is reset from the download first, so every run applies to vanilla text
# (a re-apply onto already-applied text edits rows instead of creating them).
# Each data tier runs as its own apply (the CLI takes one tier or all), in the 16.2
# tier order; each tier's report is kept under apply-reports/ and the totals are summed.
# Then the lab debug switch and the packed-script loader go in, and a lab boot compiles
# PBS into Data/*.dat (a game window opens for about 20 s). It never touches the
# download, thor or the PC.
#
# Usage: scripts/solar_eclipse_apply.sh
# Config: SOLAR_ECLIPSE_LAB (default ~/Games/Pokemon Fan Games/Solar Eclipse-dexlab); the
#         engine is "${SOLAR_ECLIPSE_LAB}.app", a copy of a Mac mkxp-z app whose
#         Contents/Game links to the lab. SOLAR_ECLIPSE_DOWNLOAD is the untouched
#         download (default: the lab path without "-dexlab").
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LAB="${SOLAR_ECLIPSE_LAB:-${HOME}/Games/Pokemon Fan Games/Solar Eclipse-dexlab}"
DOWNLOAD="${SOLAR_ECLIPSE_DOWNLOAD:-${LAB%-dexlab}}"
ENGINE="${LAB}.app/Contents/MacOS/Z-universal"
# v19 writes errorlog.txt through RTP.getSaveFileName: the Game.ini Title folder, not the lab.
ERRORLOG="${HOME}/Library/Application Support/Pokemon Solar Eclipse/errorlog.txt"
REQUIRED_DATA=(abilities moves species items trainers types encounters)
HARNESS="${REPO_ROOT}/references/essentials19-harness"
TIERS=(abilities moves species learnset evolution encounters trainers type-chart)
COMPILE_LIMIT_SECONDS=120
SETTLED_SECONDS=10

[ -d "${LAB}/PBS" ] || { echo "lab copy not found at ${LAB}" >&2; exit 1; }
[ -x "${ENGINE}" ] || { echo "lab engine not found at ${ENGINE}" >&2; exit 1; }
[ -d "${DOWNLOAD}/PBS" ] || { echo "download not found at ${DOWNLOAD}" >&2; exit 1; }
[ "${DOWNLOAD}" != "${LAB}" ] || { echo "the download and the lab are the same folder" >&2; exit 1; }
cd "${REPO_ROOT}"

echo "== reset lab PBS from the download"
rsync -a --delete "${DOWNLOAD}/PBS/" "${LAB}/PBS/"

echo "== apply (data tiers, essentials16)"
reports="${LAB}/apply-reports"
rm -rf "${reports}"; mkdir -p "${reports}"
for tier in "${TIERS[@]}"; do
  uv run chrooked-pokedex apply --target "${LAB}" --engine essentials --dialect essentials16 \
    --as solar-eclipse --category "${tier}" --no-create-species --no-sync --force \
    | grep -E "Composed|Apply Report|file\(s\) changed" | sed "s/^/  [${tier}] /"
  mv "${LAB}/apply-report.md" "${reports}/${tier}.md"
  mv "${LAB}/apply-report.json" "${reports}/${tier}.json"
done
python3 - "${reports}" "${TIERS[@]}" <<'PY'
import json, sys
from collections import Counter
from pathlib import Path

folder, tiers = Path(sys.argv[1]), sys.argv[2:]
totals, data_only = Counter(), []
for tier in tiers:
    entries = json.loads((folder / f"{tier}.json").read_text(encoding="utf-8"))
    entries = entries.get("entries", entries) if isinstance(entries, dict) else entries
    for entry in entries:
        totals[entry["status"]] += 1
        reason = entry.get("reason") or ""
        # "mechanic installed via Scripts/chrooked_<id>.rb" only means a 16.2 port
        # exists; the behaviors tier that would copy it is skipped here, and v19
        # could not run it, so those abilities are DATA ONLY on this Target too.
        if "DATA ONLY" in reason or "mechanic installed" in reason:
            data_only.append(f"{entry['category']} {entry['chrooked_id']}")
print("Apply Report (all tiers): " + " ".join(f"{k}={totals[k]}" for k in ("applied", "partial", "blocked", "held")))
print(f"  {len(data_only)} DATA ONLY (no v19 behavior port yet, TODO SE-6): " + ", ".join(sorted(data_only)))
PY

echo "== lab debug switch and loader"
mkdir -p "${LAB}/Data/Scripts/998_ChrookedDexLab"
cp "${HARNESS}"/lab/*.rb "${LAB}/Data/Scripts/998_ChrookedDexLab/"
ruby scripts/essentials21_packed_loader.rb "${LAB}"

echo "== behaviors (v21 ports through the v19 shim, SE-6)"
# The shim folder is dex-owned: mirror it, so a removed compat file leaves the lab too.
rsync -a --delete "${HARNESS}/compat/" "${LAB}/Data/Scripts/998_ChrookedCompat/"
uv run python scripts/essentials19_behaviors.py "${LAB}" --as solar-eclipse \
  --report "${reports}/behaviors.json"
python3 - "${reports}" "${TIERS[@]}" <<'PY'
import json, sys
from pathlib import Path

# The honest count: a DATA ONLY ability is code-backed here only when its port (or its
# composition) installed. Whether it WORKS is the self-test's call
# (scripts/solar_eclipse_selftest.sh); a port whose load logs ERROR fails the compile step.
folder, tiers = Path(sys.argv[1]), sys.argv[2:]
installed = set(json.loads((folder / "behaviors.json").read_text(encoding="utf-8"))["installed"])
data_only = set()
for tier in tiers:
    entries = json.loads((folder / f"{tier}.json").read_text(encoding="utf-8"))
    entries = entries.get("entries", entries) if isinstance(entries, dict) else entries
    for e in entries:
        reason = e.get("reason") or ""
        if e["category"] == "ability" and ("DATA ONLY" in reason or "mechanic installed" in reason):
            data_only.add(e["chrooked_id"])
left = sorted(data_only - installed)
print(f"  code-backed abilities: {len(data_only & installed)} with a port installed, "
      f"{len(left)} still DATA ONLY: " + ", ".join(left))
PY

echo "== compile"
cd "${LAB}"
rm -f errorlog.txt chrooked_load.log "${ERRORLOG}"
touch PBS/moves.txt; started="$(date +%s)"
"${ENGINE}" debug >/dev/null 2>&1 & pid=$!
trap 'kill -9 "${pid}" 2>/dev/null || true' EXIT
settled=no
while [ $(( $(date +%s) - started )) -lt "${COMPILE_LIMIT_SECONDS}" ]; do
  sleep 1
  [ ! -f errorlog.txt ] && [ ! -f "${ERRORLOG}" ] || break
  kill -0 "${pid}" 2>/dev/null || break
  written="$(stat -f %m Data/*.dat | sort -n | tail -1)"
  if [ "${written}" -ge "${started}" ] && [ $(( $(date +%s) - written )) -ge "${SETTLED_SECONDS}" ]; then
    settled=yes; break
  fi
done
if grep -q "\] ERROR" chrooked_load.log; then
  echo "a port failed part-way through its install (it may have left a wrapper behind):" >&2
  grep "\] ERROR" chrooked_load.log >&2; exit 1
fi
for log in errorlog.txt "${ERRORLOG}"; do
  [ ! -f "${log}" ] || { echo "COMPILE ERROR (${log}):" >&2; sed -n 4,14p "${log}" >&2; exit 1; }
done
[ "${settled}" = yes ] || { echo "the compile did not settle" >&2; exit 1; }
for name in "${REQUIRED_DATA[@]}"; do
  [ "$(stat -f %m "Data/${name}.dat" 2>/dev/null || echo 0)" -ge "${started}" ] \
    || { echo "Data/${name}.dat was not rewritten: the compile stopped early" >&2; exit 1; }
done
cat chrooked_load.log
if grep -q "FAILED" chrooked_load.log; then exit 1; fi
echo "done in $(( $(date +%s) - started ))s"
