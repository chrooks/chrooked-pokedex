"""Install the Ruleset's ported mechanics into an Essentials v19 game (Solar Eclipse, SE-6).

v19 runs the Essentials 21 ports, not ports of its own: the shim in
`references/essentials19-harness/compat/` gives v19's battle engine the v21 names the
ports use (`Battle::AbilityEffects::DamageCalcFromUser` -> `BattleHandlers::
DamageCalcUserAbility`, `Battle::Battler` -> `PokeBattle_Battler`, ...). So this script
drives the v21 installer (`appliers.essentials.behavior_install`) unchanged, with two
v19 adjustments:

  * names: v19 keeps the old flat-CSV PBS (INTERNAL in column 1, display Name in
    column 2), which the v21 Resolution map cannot read, so the map is built here;
  * overrides: a mechanic whose v21 port cannot run on v19 even through the shim gets a
    v19 port of its own, `references/essentials19-harness/chrooked_<id>.rb`, which wins
    over the v21 one. A mechanic listed in `references/essentials19-harness/excluded.txt`
    is left out (with its reason), so it stays DATA ONLY instead of shipping broken.

It also writes the move-flag table `Data/Scripts/998_ChrookedCompat/002_move_flags.rb`:
each Ruleset move's flags that the game's own moves.txt row lacks, by move, which the
shim adds to that move's v21 flag list. One v19 has a letter for (Pulse, Slicing, Wind,
Contact, ...) also gets its letter at runtime, so the game's own tests (pulseMove?) and
the ports agree; the rest (Kicking, Hammer, Piercing, Wing, Bone) have no letter and
only the ports read them. Additive only, as the 16.2 move applier's merge is: a letter
the row has is never removed. The 16.2 applier writes only the letters a 16.2 game has
(a, i, j, k, n), so on v19 this table carries the rest.

Static mods: Redux Mode (#138) installs, rendered for v19 (`behavior.redux.
render_essentials19`: the Options row through PokemonOption_Scene#pbAddOnOptions, the
handler patches on both the shim's bridged tables and v19's own) and so does Type Lure
(#141, `behavior.type_lure`: the wild table filtered to one type), and so do the
hand-written `references/essentials19-harness/chrooked_zz_*.rb` (B-to-Run #139, Level
Up All #140), unless the Target's mods.yaml turns them off. The other v21 static mods
(the companion, ability resync) are v21 UI code and have no v19 version, so they are
not installed.

Usage: python scripts/essentials19_behaviors.py GAME_DIR [--as SLUG] [--report PATH]
Prints one line per installed / blocked / excluded mechanic and writes the report JSON.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

from chrooked_pokedex.appliers.essentials import behavior_install
from chrooked_pokedex.appliers.essentials.resolution import ResolutionMap
from chrooked_pokedex.appliers.essentials import vocab
from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.model.compose import compose_ruleset
from chrooked_pokedex.model.mods import load_mods_off
from chrooked_pokedex.report import ApplyReport, ReportEntry

REPO_ROOT = Path(__file__).resolve().parents[1]
V21_PORTS = REPO_ROOT / "references" / "essentials21-harness"
V19_HARNESS = REPO_ROOT / "references" / "essentials19-harness"
EXCLUDED = V19_HARNESS / "excluded.txt"
FLAGS_FILE = Path("Data") / "Scripts" / "998_ChrookedCompat" / "002_move_flags.rb"
# v19's flag letters (PokeBattle_Move#contactMove? and friends), by v21 flag name; the
# shim's ChrookedV19::FLAG_LETTERS is the same table.
V19_FLAG_LETTERS = {
    "Contact": "a", "CanProtect": "b", "CanMagicCoat": "c", "CanSnatch": "d",
    "CanMirrorMove": "e", "CanKingsRock": "f", "ThawsUser": "g", "HighCriticalHitRate": "h",
    "Biting": "i", "Punching": "j", "Sound": "k", "Powder": "l", "Pulse": "m", "Bomb": "n",
    "Dance": "o", "Slicing": "p", "Wind": "q",
}


def _csv_names(path: Path) -> dict[str, str]:
    """display name (lowercased) -> INTERNAL, from a v19 flat-CSV PBS file; the INTERNAL
    name is also a key, as the v21 map resolves either."""
    names: dict[str, str] = {}
    if not path.exists():
        return names
    rows = (line for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#"))
    for row in csv.reader(rows):
        if len(row) < 3:
            continue
        internal, display = row[1].strip(), row[2].strip()
        names.setdefault(display.lower(), internal)
        names.setdefault(internal.lower(), internal)
    return names


def _type_names(path: Path) -> dict[str, str]:
    """display name -> INTERNAL, from v19's sectioned types.txt (Name= / InternalName=)."""
    names: dict[str, str] = {}
    if not path.exists():
        return names
    display = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        key, _, value = (part.strip() for part in line.partition("="))
        if line.startswith("["):
            display = None
        elif key == "Name":
            display = value
        elif key == "InternalName" and display:
            names[display.lower()] = value
            names[value.lower()] = value
    return names


def resolution_map(game: Path, ruleset: Ruleset) -> ResolutionMap:
    pbs = game / "PBS"
    species_by_id = {
        chrooked_id: (override.aka or {}).get("essentials") or vocab.type_internal(override.name)
        for chrooked_id, override in ruleset.species.items()
    }
    return ResolutionMap(
        species_by_id=species_by_id,
        type_by_name=_type_names(pbs / "types.txt"),
        ability_by_name=_csv_names(pbs / "abilities.txt"),
        move_by_name=_csv_names(pbs / "moves.txt"),
        item_by_name=_csv_names(pbs / "items.txt"),
    )


def _row_flags(path: Path) -> dict[str, str]:
    """INTERNAL move name -> its flag letters (column 13), from v19's flat-CSV moves.txt."""
    letters: dict[str, str] = {}
    if not path.exists():
        return letters
    rows = (line for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip() and not line.lstrip().startswith("#"))
    for row in csv.reader(rows):
        if len(row) > 12:
            letters[row[1].strip()] = row[12].strip()
    return letters


def move_flag_table(game: Path, ruleset: Ruleset, names: ResolutionMap) -> dict[str, list[str]]:
    """INTERNAL move name -> the v21 names of its Ruleset flags that its row lacks."""
    rows = _row_flags(game / "PBS" / "moves.txt")
    table: dict[str, list[str]] = {}
    for move in ruleset.moves.values():
        internal = names.move(move.name)
        if not internal:
            continue
        have = rows.get(internal, "")
        wanted = {name for name in (vocab.flag(f) for f in (move.flags or ())) if name}
        lacking = sorted(n for n in wanted if n not in V19_FLAG_LETTERS or V19_FLAG_LETTERS[n] not in have)
        if lacking:
            table[internal] = lacking
    return dict(sorted(table.items()))


def write_flag_table(game: Path, table: dict[str, list[str]]) -> None:
    rows = "\n".join(f"  :{k} => {v!r}," .replace("'", '"') for k, v in table.items())
    text = (
        "# chrooked compat (generated by scripts/essentials19_behaviors.py; do not edit):\n"
        "# each Ruleset move's flags its moves.txt row lacks, read by\n"
        "# 001_essentials19_v21_names.rb into the move's v21 flag list (and letters).\n"
        "module ChrookedV19\n"
        "  EXTRA_FLAGS.update({\n"
        f"{rows}\n"
        "  })\n"
        "end\n"
    )
    path = game / FLAGS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")


def excluded() -> dict[str, str]:
    """chrooked_id -> reason, from excluded.txt (`<id>  <reason>` per line, # comments)."""
    if not EXCLUDED.exists():
        return {}
    out = {}
    for line in EXCLUDED.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            chrooked_id, _, reason = line.partition(" ")
            out[chrooked_id] = reason.strip() or "excluded on v19"
    return out


def port_source(skip: dict[str, str]) -> Path:
    """A temporary port folder: every v21 port, then the v19 overrides on top, minus
    the excluded ones. Tagged files only; lab/ and compat/ are not ports."""
    folder = Path(tempfile.mkdtemp(prefix="chrooked-v19-ports-"))
    for source in (V21_PORTS, V19_HARNESS):
        for port in sorted(source.glob("chrooked_*.rb")):
            shutil.copy2(port, folder / port.name)
    for chrooked_id in skip:
        (folder / f"chrooked_{chrooked_id}.rb").unlink(missing_ok=True)
    return folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game", type=Path)
    parser.add_argument("--as", dest="slug", default=None)
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)

    ruleset_dir = REPO_ROOT / "ruleset"
    ruleset = Ruleset.load(ruleset_dir)
    if args.slug:
        overlay = Ruleset.load_namespace(ruleset_dir, args.slug)
        if overlay is not None:
            ruleset = compose_ruleset(ruleset, overlay)

    skip = excluded()
    # An excluded mechanic must not come back as a template render either.
    behaviors = {k: v for k, v in ruleset.behaviors.items() if k not in skip}
    ruleset = _with_behaviors(ruleset, behaviors)
    names = resolution_map(args.game, ruleset)
    flags = move_flag_table(args.game, ruleset, names)
    write_flag_table(args.game, flags)
    mods_off = load_mods_off(ruleset_dir, args.slug)
    report = ApplyReport()
    source = port_source(skip)
    try:
        behavior_install.install_behaviors(
            args.game, ruleset, report, resmap=names, source_dir=source, mods_off=mods_off,
            static_version="essentials19")
    finally:
        shutil.rmtree(source, ignore_errors=True)
    for chrooked_id, reason in sorted(skip.items()):
        report.add(ReportEntry(status="held", category="behavior", chrooked_id=chrooked_id,
                               reason=f"excluded on v19: {reason}"))

    installed = sorted(p.stem.removeprefix("chrooked_")
                       for p in (args.game / behavior_install.MODS_DIR).glob("chrooked_*.rb"))
    entries = [{"status": e.status, "category": e.category, "chrooked_id": e.chrooked_id,
                "reason": e.reason} for e in report.entries]
    if args.report:
        args.report.write_text(json.dumps({"installed": installed, "entries": entries}, indent=1),
                               encoding="utf-8")
    for e in entries:
        if e["status"] != "applied" or "uninstalled" in (e["reason"] or ""):
            print(f"  {e['status']:8} {e['chrooked_id']}: {e['reason']}")
    print(f"  {len(installed)} mechanics in {behavior_install.MODS_DIR.as_posix()}; "
          f"{len(flags)} moves in the flag table ({FLAGS_FILE.as_posix()})")
    return 0


def _with_behaviors(ruleset: Ruleset, behaviors: dict) -> Ruleset:
    from dataclasses import replace
    return replace(ruleset, behaviors=behaviors)


if __name__ == "__main__":
    sys.exit(main())
