"""Unit tests for the Target-only PBS writers: encounters.txt and trainers.txt (16.x/v19 flat PBS)."""

from __future__ import annotations

from pathlib import Path

import pytest

from chrooked_pokedex.appliers.essentials162 import encounter_apply
from chrooked_pokedex.model.target_edits import EncounterMove, TargetEdits
from chrooked_pokedex.report import ApplyReport

BOM = "\ufeff"

ENCOUNTERS = (
    "# See the documentation on the wiki to learn how to edit this file.\r\n"
    "#-------------------------------\r\n"
    "[046] # Route 13\r\n"
    "Land,21\r\n"
    "    21,LITLEO,34,35\r\n"
    "    17,ABSOL,34,35\r\n"
    "#-------------------------------\r\n"
    "[132] # Route 4\r\n"
    "Land,21\r\n"
    "    17,MACHOP,17,19\r\n"
    "    3,ABSOL,17,19\r\n"
    "    3,LARVITAR,17,19\r\n"
    "Water,2\r\n"
    "    10,ABSOL,15,16\r\n"
    "#-------------------------------\r\n"
    "[200] # Route 9\r\n"
    "Land,21\r\n"
    "    50,ZUBAT,38,40\r\n"
)


class _Resmap:
    def species(self, chrooked_id, aka):
        return chrooked_id.upper()


def _target(tmp_path: Path, text: str = ENCOUNTERS) -> Path:
    (tmp_path / "PBS").mkdir()
    (tmp_path / "PBS" / "encounters.txt").write_bytes((BOM + text).encode("utf-8"))
    return tmp_path


def _apply(target: Path, *moves: EncounterMove) -> ApplyReport:
    report = ApplyReport()
    edits = TargetEdits(encounter_moves=moves)
    encounter_apply.apply_encounter_moves(target, None, _Resmap(), report, target_edits=edits)
    return report


@pytest.mark.unit
def test_move_removes_every_slot_from_the_from_location_and_keeps_the_rest(tmp_path: Path) -> None:
    target = _target(tmp_path)
    report = _apply(target, EncounterMove("absol", "Route 4", "Route 13"))
    raw = (target / "PBS" / "encounters.txt").read_bytes()
    assert raw.startswith(BOM.encode("utf-8"))
    text = raw.decode("utf-8")[1:]
    route4 = text.split("[132] # Route 4")[1].split("[200]")[0]
    assert "ABSOL" not in route4
    assert "    3,LARVITAR,17,19\r\n" in route4
    assert "Water,2" not in route4  # the table emptied, so its method line goes too
    assert text.split("[132]")[0] == ENCOUNTERS.split("[132]")[0]  # Route 13 untouched
    assert [e.status for e in report.entries] == ["applied"]
    assert "2 slot(s)" in report.entries[0].reason


@pytest.mark.unit
def test_move_adds_to_the_destination_when_it_lacks_the_species(tmp_path: Path) -> None:
    target = _target(tmp_path)
    _apply(target, EncounterMove("absol", "Route 4", "Route 9"))
    text = (target / "PBS" / "encounters.txt").read_bytes().decode("utf-8")
    route9 = text.split("[200] # Route 9")[1]
    # Land weight 3 moves over at Route 9's Land band; Route 9 has no Water table.
    assert "    3,ABSOL,38,40\r\n" in route9


@pytest.mark.unit
def test_move_is_idempotent(tmp_path: Path) -> None:
    target = _target(tmp_path)
    _apply(target, EncounterMove("absol", "Route 4", "Route 13"))
    once = (target / "PBS" / "encounters.txt").read_bytes()
    report = _apply(target, EncounterMove("absol", "Route 4", "Route 13"))
    assert (target / "PBS" / "encounters.txt").read_bytes() == once
    assert report.entries[0].status == "applied"


@pytest.mark.unit
def test_unknown_location_is_blocked_and_writes_nothing(tmp_path: Path) -> None:
    target = _target(tmp_path)
    before = (target / "PBS" / "encounters.txt").read_bytes()
    report = _apply(target, EncounterMove("absol", "Route 99", "Route 13"))
    assert (target / "PBS" / "encounters.txt").read_bytes() == before
    assert report.entries[0].status == "blocked"
