"""Apply Target-only trainer level shifts to a flat-PBS `trainers.txt` (16.x / v19).

`TargetEdits.trainer_levels` raises regular trainers' Pokémon by a per-Split amount.
The file groups trainers under comment headers (`# ROUTE 4`); everything above the
`regular_from` header is bosses, partners and their copies, and is never touched.
Below it, a trainer block is shifted when its section resolves to one of a Split's
locations, it is unnumbered (`[CLASS,Name]`: a `,N` block is a rematch, or one of the
Team Sol grunts Solar Eclipse numbers `[TEAMSOL_M,Grunt,10]` — Team Sol stays as the game
has it), and its name is not in `protect` (bosses that also sit in regular sections).

Each `Pokemon = SPECIES,level` line becomes `level + add`, clamped to the Split's cap
and never lowered. A Pokémon whose new level crosses its own level evolution evolves
(Flaaffy 28 → Ampharos 36), read from the Target's `pokemon.txt` / `pokemonforms.txt`
— which by this tier already carry the Ruleset's evolutions. A Pokémon with a `Form`
evolves only when the target species has that form. Indented property lines (a preset
`Moves =`, `Item =`, `Form =`) are kept as written.

The shift is not idempotent by nature (applying twice would shift twice), so the writer
appends a marker comment and refuses a file that already carries it. The Solar Eclipse
lab is reset from the download before every apply, so it always starts clean.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Mapping, Optional

from ...model.target_edits import TargetEdits, TrainerLevels, TrainerLevelShift
from ...progression.pacing import is_level_method, shifted_level
from ...report import ApplyReport, ReportEntry
from . import pbs_io, section_read

MARKER = "# chrooked-pokedex: trainer_levels applied"
_POKEMON = re.compile(r"^(Pokemon\s*=\s*)([A-Z0-9_]+)(\s*,\s*)(\d+)(.*)$")
_TRAINER = re.compile(r"^\[([^\]]+)\]\s*$")
_FORM_HEADER = re.compile(r"^\[\s*([A-Z0-9_]+)\s*,\s*(\d+)\s*\]\s*$")
_GENDERED = {"LevelMale": "male", "LevelFemale": "female"}

Evos = Mapping[str, list[tuple[str, str, str]]]


def _parse_evos(raw: str) -> list[tuple[str, str, str]]:
    parts = [p.strip() for p in raw.split(",")] if raw else []
    return [(parts[i], parts[i + 1], parts[i + 2] if i + 2 < len(parts) else "")
            for i in range(0, len(parts) - 1, 3) if parts[i]]


def load_evolutions(pbs: Path) -> tuple[dict[str, list[tuple[str, str, str]]], set[tuple[str, int]], dict]:
    """(species → evolutions, the (species, form) pairs that exist, form → evolutions)."""
    evos: dict[str, list[tuple[str, str, str]]] = {}
    text, _ = pbs_io.read(pbs / "pokemon.txt")
    for _, fields in section_read.parse_sections(text):
        values = dict(fields)
        if "InternalName" in values:
            evos[values["InternalName"]] = _parse_evos(values.get("Evolutions", ""))
    forms: set[tuple[str, int]] = set()
    form_evos: dict[tuple[str, int], list[tuple[str, str, str]]] = {}
    forms_path = pbs / "pokemonforms.txt"
    if forms_path.exists():
        current: Optional[tuple[str, int]] = None
        for line in pbs_io.read(forms_path)[0].split("\n"):
            line = line.rstrip("\r")
            header = _FORM_HEADER.match(line)
            if header:
                current = (header.group(1), int(header.group(2)))
                forms.add(current)
            elif current and line.split("=")[0].strip() == "Evolutions":
                form_evos[current] = _parse_evos(line.split("=", 1)[1].strip())
    return evos, forms, form_evos


def _evolve(species: str, old: int, new: int, form: int, gender: Optional[str],
            evos: Evos, forms: set, form_evos: Mapping) -> str:
    """Follow level evolutions crossed between `old` (exclusive) and `new` (inclusive)."""
    seen = {species}
    while True:
        options = form_evos.get((species, form)) if form else None
        options = options if options is not None else evos.get(species, [])
        step = next((
            target for target, method, param in options
            if is_level_method(method) and param.isdigit() and old < int(param) <= new
            and _GENDERED.get(method, gender) == gender
            and (not form or (target, form) in forms)
            and target not in seen
        ), None)
        if step is None:
            return species
        species = step
        seen.add(species)


def _resolve(section: str, upper: Mapping[str, str]) -> Optional[str]:
    """A trainer-file section header → a location name (same rule as the map builder)."""
    s = re.sub(r"\s*\(.*?\)", "", section).split("/")[0].strip().upper()
    if s in upper:
        return upper[s]
    first = s.split()[0] if s.split() else ""
    for u, name in upper.items():
        if u.split()[0] == first and (u.endswith("CITY") or u.endswith("TOWN")):
            return name
    return None


def shift_trainers(text: str, levels: TrainerLevels, evos: Evos, forms: set,
                   form_evos: Mapping) -> tuple[str, list[ReportEntry]]:
    """Return the shifted text and one report entry per Split."""
    lines = text.splitlines(keepends=True)
    by_location: dict[str, TrainerLevelShift] = {
        loc: shift for shift in levels.splits for loc in shift.locations
    }
    upper = {name.upper(): name for name in by_location}
    protect = set(levels.protect)
    stats = {s.split: {"trainers": 0, "raised": 0, "evolved": [], "protected": 0, "numbered": 0,
                       "seen": set()}
             for s in levels.splits}
    out: list[str] = []
    section, started, shift = "", False, None
    i = 0
    while i < len(lines):
        line = lines[i]
        bare = line.rstrip("\r\n")
        header = re.match(r"# (.+)$", bare)
        if header and not bare.startswith("#-") and "documentation" not in bare:
            section = header.group(1).strip()
            started = started or section == levels.regular_from
            shift = None
        elif bare.startswith("["):
            shift = _block_shift(bare, section, started, upper, by_location, protect, stats)
        elif shift is not None and (m := _POKEMON.match(bare)):
            props = []
            j = i + 1
            while j < len(lines) and lines[j][:1].isspace() and lines[j].strip():
                props.append(lines[j].strip())
                j += 1
            line = _shift_line(line, m, shift, props, evos, forms, form_evos, stats[shift.split])
        out.append(line)
        i += 1

    entries = []
    for s in levels.splits:
        st = stats[s.split]
        missing = [loc for loc in s.locations if loc not in st["seen"]]
        evolved = ", ".join(st["evolved"][:12]) + (" …" if len(st["evolved"]) > 12 else "")
        reason = (f"Gym {s.split} Split +{s.add} (cap {s.cap}): {st['trainers']} trainer(s), "
                  f"{st['raised']} Pokémon raised, {len(st['evolved'])} evolved"
                  + (f" ({evolved})" if evolved else "")
                  + (f"; {st['protected']} boss block(s) left alone" if st["protected"] else "")
                  + (f"; {st['numbered']} numbered block(s) (rematches, Team Sol grunts) left alone"
                     if st["numbered"] else "")
                  + (f"; no trainer sections for: {', '.join(missing)}" if missing else ""))
        entries.append(ReportEntry(
            status="applied", category="trainers", chrooked_id=f"split-{s.split}", reason=reason,
        ))
    return "".join(out), entries


def _block_shift(bare: str, section: str, started: bool, upper: Mapping[str, str],
                 by_location: Mapping[str, TrainerLevelShift], protect: set,
                 stats: dict) -> Optional[TrainerLevelShift]:
    head = _TRAINER.match(bare)
    if not head or not started:
        return None
    parts = [p.strip() for p in head.group(1).split(",")]
    location = _resolve(section, upper)
    if location is None or len(parts) < 2:
        return None
    shift = by_location[location]
    stats[shift.split]["seen"].add(location)
    if len(parts) > 2 and parts[2] not in ("", "0"):
        # A numbered block: a rematch, or (Solar Eclipse) one of the Team Sol grunts the
        # game tells apart by number. Both stay as the game has them.
        stats[shift.split]["numbered"] += 1
        return None
    if parts[1] in protect:
        stats[shift.split]["protected"] += 1
        return None
    stats[shift.split]["trainers"] += 1
    return shift


def _shift_line(line: str, m: re.Match, shift: TrainerLevelShift, props: list[str],
                evos: Evos, forms: set, form_evos: Mapping, st: dict) -> str:
    species, old = m.group(2), int(m.group(4))
    new = shifted_level(old, shift.add, shift.cap)
    if new == old:
        return line
    prop = {p.split("=")[0].strip(): p.split("=", 1)[1].strip() for p in props if "=" in p}
    form = int(prop["Form"]) if prop.get("Form", "").isdigit() else 0
    gender = prop.get("Gender", "").lower() or None
    evolved = _evolve(species, old, new, form, gender, evos, forms, form_evos)
    st["raised"] += 1
    if evolved != species:
        st["evolved"].append(f"{species} {old}→{evolved} {new}")
    ending = line[len(line.rstrip("\r\n")):]
    return f"{m.group(1)}{evolved}{m.group(3)}{new}{m.group(5)}{ending}"


def apply_trainer_levels(
    target: Path, ruleset, resmap, report: ApplyReport,
    target_edits: TargetEdits | None = None,
) -> set[Path]:
    """Apply `trainer_levels` to `PBS/trainers.txt`; return the changed files."""
    target_edits = target_edits or TargetEdits()
    levels = target_edits.trainer_levels
    if levels is None or not levels.splits:
        return set()
    pbs = target / "PBS"
    path = pbs / "trainers.txt"
    if not path.exists() or not (pbs / "pokemon.txt").exists():
        report.add(ReportEntry(status="blocked", category="trainers", chrooked_id="(all)",
                               reason="PBS/trainers.txt or PBS/pokemon.txt not found"))
        return set()
    text, had_bom = pbs_io.read(path)
    if MARKER in text:
        report.add(ReportEntry(
            status="blocked", category="trainers", chrooked_id="(all)",
            reason="trainer levels already applied to this trainers.txt; reset it from the "
                   "game's own copy before applying again (a second shift would stack)",
        ))
        return set()
    evos, forms, form_evos = load_evolutions(pbs)
    shifted, entries = shift_trainers(text, levels, evos, forms, form_evos)
    for entry in entries:
        report.add(entry)
    if shifted == text:
        return set()
    newline = "\r\n" if "\r\n" in shifted else "\n"
    if not shifted.endswith(("\n", "\r")):
        shifted += newline
    pbs_io.write(path, shifted + MARKER + newline, had_bom)
    return {path}
