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
    # Route 9 is the last section and the file has no final newline.
    target = _target(tmp_path, ENCOUNTERS.replace("Water,2\r\n    10,ABSOL,15,16\r\n", "").rstrip("\r\n"))
    report = _apply(target, EncounterMove("absol", "Route 4", "Route 9"))
    text = (target / "PBS" / "encounters.txt").read_bytes().decode("utf-8")
    route9 = text.split("[200] # Route 9")[1]
    assert route9 == "\r\nLand,21\r\n    50,ZUBAT,38,40\r\n    3,ABSOL,38,40\r\n"
    assert report.entries[0].status == "applied"


@pytest.mark.unit
def test_move_is_blocked_when_the_destination_lacks_a_method(tmp_path: Path) -> None:
    target = _target(tmp_path)
    before = (target / "PBS" / "encounters.txt").read_bytes()
    report = _apply(target, EncounterMove("absol", "Route 4", "Route 9"))  # Route 9 has no Water
    assert (target / "PBS" / "encounters.txt").read_bytes() == before
    assert report.entries[0].status == "blocked" and "Water" in report.entries[0].reason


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


# --- trainers.txt -------------------------------------------------------------

from chrooked_pokedex.appliers.essentials162 import trainer_apply  # noqa: E402
from chrooked_pokedex.model.target_edits import TrainerLevels, TrainerLevelShift  # noqa: E402

TRAINERS = (
    "# See the documentation on the wiki to learn how to edit this file.\r\n"
    "#-------------------------------\r\n"
    "# RIVALS\r\n"
    "#-------------------------------\r\n"
    "# Route 4\r\n"
    "#-------------------------------\r\n"
    "[RIVAL,Helio]\r\n"
    "Pokemon = MAREEP,20\r\n"
    "# ROUTE 4\r\n"
    "#-------------------------------\r\n"
    "[HIKER,Bob]\r\n"
    "LoseText = \"Rocks!\"\r\n"
    "Pokemon = FLAAFFY,28\r\n"
    "Pokemon = MACHOP,26\r\n"
    "    Moves = KARATECHOP,LEER\r\n"
    "Pokemon = MEOWTH,25\r\n"
    "    Form = 2\r\n"
    "Pokemon = GEODUDE,38\r\n"
    "#-------------------------------\r\n"
    "[HIKER,Bob,1]\r\n"
    "Pokemon = FLAAFFY,28\r\n"
    "#-------------------------------\r\n"
    "[GHOST,Force]\r\n"
    "Pokemon = MAREEP,20\r\n"
    "# ROUTE 9\r\n"
    "#-------------------------------\r\n"
    "[LASS,Amy]\r\n"
    "Pokemon = MAREEP,20\r\n"
)

POKEMON = (
    "[1]\r\nInternalName = MAREEP\r\nEvolutions = FLAAFFY,Level,15\r\n"
    "[2]\r\nInternalName = FLAAFFY\r\nEvolutions = AMPHAROS,Level,30\r\n"
    "[3]\r\nInternalName = AMPHAROS\r\n"
    "[4]\r\nInternalName = MACHOP\r\nEvolutions = MACHOKE,Level,28\r\n"
    "[5]\r\nInternalName = MACHOKE\r\nEvolutions = MACHAMP,Trade,\r\n"
    "[6]\r\nInternalName = MEOWTH\r\nEvolutions = PERSIAN,Level,28\r\n"
    "[7]\r\nInternalName = GEODUDE\r\nEvolutions = GRAVELER,Level,25\r\n"
)
FORMS = "[MEOWTH,2]\r\nFormName = Galarian\r\nEvolutions = PERRSERKER,Level,28\r\n"

LEVELS = TrainerLevels(
    regular_from="ROUTE 4",
    protect=("Helio", "Force"),
    splits=(TrainerLevelShift(3, 8, 39, ("Route 4",)),),
)


def _trainer_target(tmp_path: Path) -> Path:
    pbs = tmp_path / "PBS"
    pbs.mkdir()
    (pbs / "trainers.txt").write_bytes((BOM + TRAINERS).encode("utf-8"))
    (pbs / "pokemon.txt").write_bytes(POKEMON.encode("utf-8"))
    (pbs / "pokemonforms.txt").write_bytes((BOM + FORMS).encode("utf-8"))
    return tmp_path


def _apply_trainers(target: Path, levels: TrainerLevels = LEVELS) -> tuple[str, ApplyReport]:
    report = ApplyReport()
    trainer_apply.apply_trainer_levels(target, None, None, report,
                                       target_edits=TargetEdits(trainer_levels=levels))
    return (target / "PBS" / "trainers.txt").read_bytes().decode("utf-8")[1:], report


def _block(text: str, header: str) -> str:
    body = text.split(header + "\r\n")[1].split("#---")[0].split("# ROUTE")[0]
    return body.replace(trainer_apply.MARKER + "\r\n", "")


@pytest.mark.unit
def test_trainers_shift_clamp_and_evolve(tmp_path: Path) -> None:
    text, report = _apply_trainers(_trainer_target(tmp_path))
    bob = _block(text, "[HIKER,Bob]")
    assert "Pokemon = AMPHAROS,36\r\n" in bob  # Flaaffy 28 → 36 passes its L30 evolution
    assert "Pokemon = MACHOKE,34\r\n    Moves = KARATECHOP,LEER\r\n" in bob  # preset moves kept
    assert "Pokemon = MEOWTH,33\r\n    Form = 2\r\n" in bob  # Perrserker has no form 2
    assert "Pokemon = GEODUDE,39\r\n" in bob  # clamped at the cap; already past L25, the game kept it unevolved
    assert report.entries[0].status == "applied"
    assert "Gym 3 Split +8" in report.entries[0].reason


@pytest.mark.unit
def test_trainers_never_touch_bosses_rematches_or_other_splits(tmp_path: Path) -> None:
    text, _ = _apply_trainers(_trainer_target(tmp_path))
    original = TRAINERS
    for header in ("[RIVAL,Helio]", "[HIKER,Bob,1]", "[GHOST,Force]", "[LASS,Amy]"):
        assert _block(text, header) == _block(original, header)
    assert text.split("# ROUTE 4")[0] == original.split("# ROUTE 4")[0]


@pytest.mark.unit
def test_trainers_apply_is_idempotent_on_a_reset_copy_only(tmp_path: Path) -> None:
    # The lab is reset from the download before every apply; a second apply on applied
    # text would shift again, so the writer refuses to run twice on the same file.
    target = _trainer_target(tmp_path)
    once, _ = _apply_trainers(target)
    twice, report = _apply_trainers(target)
    assert twice == once
    assert report.entries[0].status == "blocked"
    assert "already" in report.entries[0].reason
