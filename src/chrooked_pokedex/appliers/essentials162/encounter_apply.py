"""Apply Target-only encounter moves to a flat-PBS `encounters.txt` (16.x / v19).

An encounter move (`TargetEdits.encounter_moves`) takes a species out of one
location's wild tables so the player meets it later. The file looks like:

    [132] # Route 4
    Land,21
        17,MACHOP,17,19
        3,ABSOL,17,19

A section is matched by its header comment (`# Route 4`), every section with that
name. Every row of the species is removed there; a method table left empty loses its
method line too. Essentials draws by total weight, so the rest of the table keeps
its odds relative to each other. If no `to` section already has the species, each
removed slot is added to the first `to` section's table of the same method, at that
table's level band and the removed weight; a method the destination lacks is
reported partial. Byte-faithful: CRLF and the BOM are kept, untouched lines are not
rewritten, and a re-apply onto already-moved text changes nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ...model.target_edits import EncounterMove, TargetEdits
from ...report import ApplyReport, ReportEntry
from . import pbs_io

_HEADER = re.compile(r"^\[\s*(\d+)\s*\]\s*(?:#\s*(.*?))?\s*$")
_ROW = re.compile(r"^\s+(\d+)\s*,\s*([A-Z0-9_]+)\s*,\s*(\d+)\s*(?:,\s*(\d+))?\s*$")


@dataclass(frozen=True)
class _Section:
    map_id: str
    name: str
    start: int  # index of the header line
    end: int  # one past the last line


def _sections(lines: list[str]) -> list[_Section]:
    heads = [
        (i, m) for i, line in enumerate(lines)
        if (m := _HEADER.match(line.rstrip("\r\n")))
    ]
    out = []
    for k, (i, m) in enumerate(heads):
        end = heads[k + 1][0] if k + 1 < len(heads) else len(lines)
        out.append(_Section(m.group(1), (m.group(2) or "").strip(), i, end))
    return out


def _method_of(lines: list[str], index: int, section: _Section) -> tuple[int, str] | None:
    """The method line (index, name) that owns row `index`."""
    for j in range(index - 1, section.start, -1):
        stripped = lines[j].strip()
        if stripped and not stripped.startswith("#") and not lines[j][:1].isspace():
            return j, stripped.split(",")[0]
    return None


def _newline(lines: list[str]) -> str:
    return "\r\n" if lines and lines[0].endswith("\r\n") else "\n"


def move_encounters(text: str, symbol: str, move: EncounterMove) -> tuple[str, ReportEntry]:
    """Return (new text, report entry) for one encounter move of `symbol`."""
    lines = text.splitlines(keepends=True)
    sections = _sections(lines)
    origin = [s for s in sections if s.name == move.from_location]
    dest = [s for s in sections if s.name == move.to_location]
    label = f"{move.from_location} → {move.to_location}"
    if not origin or not dest:
        missing = move.from_location if not origin else move.to_location
        return text, ReportEntry(
            status="blocked", category="encounters", chrooked_id=move.species, symbol=symbol,
            reason=f"encounter move {label}: no encounters.txt section named {missing!r}",
        )

    removed: list[tuple[str, int]] = []  # (method, weight)
    drop: set[int] = set()
    for section in origin:
        for i in range(section.start + 1, section.end):
            row = _ROW.match(lines[i].rstrip("\r\n"))
            if row and row.group(2) == symbol:
                owner = _method_of(lines, i, section)
                removed.append((owner[1] if owner else "?", int(row.group(1))))
                drop.add(i)
        drop |= _emptied_method_lines(lines, section, drop)

    has_dest = any(
        (row := _ROW.match(lines[i].rstrip("\r\n"))) and row.group(2) == symbol
        for s in dest for i in range(s.start + 1, s.end)
    )
    inserts: dict[int, list[str]] = {}
    unplaced: list[str] = []
    if removed and not has_dest:
        nl = _newline(lines)
        for method, weight in removed:
            spot = _table_end(lines, dest[0], method)
            if spot is None:
                unplaced.append(method)
                continue
            at, low, high = spot
            inserts.setdefault(at, []).append(f"    {weight},{symbol},{low},{high}{nl}")

    if not removed:
        return text, ReportEntry(
            status="applied" if has_dest else "blocked", category="encounters",
            chrooked_id=move.species, symbol=symbol,
            reason=(f"encounter move {label}: already moved" if has_dest
                    else f"encounter move {label}: {symbol} is in neither location"),
        )

    out: list[str] = []
    for i, line in enumerate(lines):
        out.extend(inserts.get(i, []))
        if i not in drop:
            out.append(line)
    out.extend(inserts.get(len(lines), []))
    where = ", ".join(f"[{s.map_id}]" for s in origin)
    kept = (f"{move.to_location} keeps it" if has_dest
            else f"added to {move.to_location} [{dest[0].map_id}]")
    reason = f"encounter move: removed {len(removed)} slot(s) from {move.from_location} {where}; {kept}"
    return "".join(out), ReportEntry(
        status="partial" if unplaced else "applied", category="encounters",
        chrooked_id=move.species, symbol=symbol, reason=reason,
        partial_fields=tuple(f"method:{m}(not at {move.to_location})" for m in unplaced),
    )


def _emptied_method_lines(lines: list[str], section: _Section, drop: set[int]) -> set[int]:
    """Method lines whose every row is being dropped."""
    empty: set[int] = set()
    method_at: int | None = None
    kept_rows = 0
    for i in range(section.start + 1, section.end + 1):
        line = lines[i] if i < section.end else ""
        is_method = i < section.end and line.strip() and not line[:1].isspace() \
            and not line.strip().startswith("#")
        if i == section.end or is_method:
            if method_at is not None and kept_rows == 0:
                empty.add(method_at)
            method_at, kept_rows = (i, 0) if is_method else (None, 0)
        elif _ROW.match(line.rstrip("\r\n")) and i not in drop:
            kept_rows += 1
    return empty


def _table_end(lines: list[str], section: _Section, method: str) -> tuple[int, str, str] | None:
    """Where to append a row to `method`'s table in `section`, and the table's band."""
    for i in range(section.start + 1, section.end):
        stripped = lines[i].strip()
        if lines[i][:1].isspace() or stripped.split(",")[0] != method:
            continue
        j, band = i + 1, None
        while j < section.end and (row := _ROW.match(lines[j].rstrip("\r\n"))):
            band = band or (row.group(3), row.group(4) or row.group(3))
            j += 1
        if band is None:
            return None
        return j, band[0], band[1]
    return None


def apply_encounter_moves(
    target: Path, ruleset, resmap, report: ApplyReport,
    target_edits: TargetEdits | None = None,
) -> set[Path]:
    """Apply every `encounter_moves` edit to `PBS/encounters.txt`; return changed files."""
    target_edits = target_edits or TargetEdits()
    if not target_edits.encounter_moves:
        return set()
    path = target / "PBS" / "encounters.txt"
    if not path.exists():
        report.add(ReportEntry(
            status="blocked", category="encounters", chrooked_id="(all)",
            reason="PBS/encounters.txt not found",
        ))
        return set()
    text, had_bom = pbs_io.read(path)
    original = text
    for move in target_edits.encounter_moves:
        override = ruleset.species.get(move.species) if ruleset is not None else None
        symbol = resmap.species(move.species, dict(override.aka) if override else {})
        if symbol is None:
            report.add(ReportEntry(
                status="blocked", category="encounters", chrooked_id=move.species,
                reason="species does not resolve in the target",
            ))
            continue
        text, entry = move_encounters(text, symbol, move)
        report.add(entry)
    if text != original:
        pbs_io.write(path, text, had_bom)
        return {path}
    return set()
