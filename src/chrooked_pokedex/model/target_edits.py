"""Per-Target additive edits: layer a Target-only change on top of its own data.

A *Target Edit* is the additive sibling of a hold. A hold keeps the Target's data;
a Target Edit changes it in one narrow, Target-only way:

* `learnset_add` — "teach this entity these moves, on this Target only", without
  replacing the rest of the Target's learnset;
* `encounter_moves` — take a species out of one location's wild encounter tables (it
  stays, or is added, at a later location), for pacing;
* `trainer_levels` — raise regular trainers' Pokémon by a per-Split amount, clamped to
  the Split's level cap, never touching the named bosses, for pacing.

Target Edits live at `ruleset/targets/<slug>/edits.yaml`, committed canon:

    learnset_add:
      - id: gothita
        moves:
          - { level: 1, move: Water Whip }
    encounter_moves:
      - { species: absol, from: "Route 4", to: "Route 13" }
    trainer_levels:
      regular_from: "ROUTE 1"     # trainers.txt section header where regular trainers start
      protect: [Calix, Helio]     # boss names: never shifted, in any section
      splits:
        - { split: 3, add: 8, cap: 39, locations: [Route 4, Route 5] }

The motivating case: Africanvs's Gothita learns Water Whip that canonical Gothita
does not. An apply with no slug loads no edits, so behavior is unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional

import yaml


@dataclass(frozen=True)
class LearnsetAddition:
    """One move to append to a Target's learnset for an entity."""

    level: int
    move: str


@dataclass(frozen=True)
class EncounterMove:
    """Move a species' wild encounters from one location to a later one.

    `species` is a `chrooked_id`; `from_location`/`to_location` are location names as
    the Target's encounter file labels them (Essentials: the `# Route 4` header comment).
    """

    species: str
    from_location: str
    to_location: str


@dataclass(frozen=True)
class TrainerLevelShift:
    """Raise regular trainers at `locations` by `add` levels, never past `cap`."""

    split: int
    add: int
    cap: int
    locations: tuple[str, ...]


@dataclass(frozen=True)
class TrainerLevels:
    """Per-Split regular-trainer level shifts, plus who they must never touch.

    `regular_from` is the trainer-file section header where regular trainers begin
    (everything above it is bosses, partners and their copies); `protect` names bosses
    that also appear among the regular sections.
    """

    regular_from: str
    protect: tuple[str, ...]
    splits: tuple[TrainerLevelShift, ...]


@dataclass(frozen=True)
class TargetEdits:
    """Additive, Target-scoped edits layered on top of the Target's own data."""

    learnset_add: Mapping[str, tuple[LearnsetAddition, ...]] = field(default_factory=dict)
    encounter_moves: tuple[EncounterMove, ...] = ()
    trainer_levels: Optional[TrainerLevels] = None

    def has_edits(self) -> bool:
        """True when any edit kind is set (an engine that ignores them must say so)."""
        return bool(self.learnset_add or self.encounter_moves or self.trainer_levels)

    def learnset_additions(self, chrooked_id: str) -> tuple[LearnsetAddition, ...]:
        """The moves to append to `chrooked_id`'s learnset on this Target."""
        return self.learnset_add.get(chrooked_id, ())


def load_target_edits(ruleset_dir: Path, slug: Optional[str]) -> TargetEdits:
    """Load `ruleset/targets/<slug>/edits.yaml`, or an empty TargetEdits.

    Returns empty when `slug` is None or the file is absent — both mean "no edits".
    Raises ValueError on a malformed addition (missing id/level/move).
    """
    if not slug:
        return TargetEdits()
    path = Path(ruleset_dir) / "targets" / slug / "edits.yaml"
    if not path.exists():
        return TargetEdits()

    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a YAML mapping at the top level")

    learnset_add: dict[str, tuple[LearnsetAddition, ...]] = {}
    for entry in data.get("learnset_add") or []:
        chrooked_id = entry.get("id")
        if not chrooked_id:
            raise ValueError(f"{path.name}: a learnset_add entry is missing 'id'")
        additions: list[LearnsetAddition] = []
        for move_entry in entry.get("moves") or []:
            if "level" not in move_entry or "move" not in move_entry:
                raise ValueError(
                    f"{path.name}: a learnset_add move for {chrooked_id!r} "
                    f"needs both 'level' and 'move'"
                )
            additions.append(
                LearnsetAddition(level=int(move_entry["level"]), move=move_entry["move"])
            )
        learnset_add[chrooked_id] = tuple(additions)
    return TargetEdits(
        learnset_add=learnset_add,
        encounter_moves=_encounter_moves(data.get("encounter_moves") or [], path.name),
        trainer_levels=_trainer_levels(data.get("trainer_levels"), path.name),
    )


def _trainer_levels(block: object, file_name: str) -> Optional[TrainerLevels]:
    if not block:
        return None
    if not isinstance(block, dict) or not block.get("regular_from"):
        raise ValueError(f"{file_name}: trainer_levels needs 'regular_from'")
    shifts: list[TrainerLevelShift] = []
    for entry in block.get("splits") or []:
        missing = [k for k in ("split", "add", "cap", "locations") if k not in (entry or {})]
        if missing:
            raise ValueError(f"{file_name}: a trainer_levels split needs {', '.join(missing)}")
        if int(entry["add"]) < 0:
            raise ValueError(f"{file_name}: trainer_levels split {entry['split']} has a negative add")
        shifts.append(TrainerLevelShift(
            split=int(entry["split"]), add=int(entry["add"]), cap=int(entry["cap"]),
            locations=tuple(str(loc) for loc in entry["locations"]),
        ))
    return TrainerLevels(
        regular_from=str(block["regular_from"]),
        protect=tuple(str(name) for name in block.get("protect") or []),
        splits=tuple(shifts),
    )


def _encounter_moves(entries: list, file_name: str) -> tuple[EncounterMove, ...]:
    moves: list[EncounterMove] = []
    for entry in entries:
        missing = [k for k in ("species", "from", "to") if not (entry or {}).get(k)]
        if missing:
            raise ValueError(
                f"{file_name}: an encounter_moves entry needs {', '.join(missing)}"
            )
        if entry["from"] == entry["to"]:
            raise ValueError(f"{file_name}: encounter move for {entry['species']!r} has from == to")
        moves.append(EncounterMove(
            species=str(entry["species"]), from_location=str(entry["from"]),
            to_location=str(entry["to"]),
        ))
    return tuple(moves)
