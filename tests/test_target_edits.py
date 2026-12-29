"""Unit tests for per-Target additive edits (model/target_edits.py)."""

from __future__ import annotations

from pathlib import Path

import pytest

from chrooked_pokedex.model.target_edits import (
    LearnsetAddition,
    TargetEdits,
    load_target_edits,
)


def _write_edits(tmp_path: Path, slug: str, body: str) -> Path:
    target_dir = tmp_path / "targets" / slug
    target_dir.mkdir(parents=True)
    (target_dir / "edits.yaml").write_text(body, encoding="utf-8")
    return tmp_path


@pytest.mark.unit
def test_no_slug_returns_empty(tmp_path: Path) -> None:
    assert load_target_edits(tmp_path, None).learnset_add == {}


@pytest.mark.unit
def test_absent_file_returns_empty(tmp_path: Path) -> None:
    assert load_target_edits(tmp_path, "africanvs").learnset_add == {}


@pytest.mark.unit
def test_valid_file_builds_additions(tmp_path: Path) -> None:
    ruleset = _write_edits(
        tmp_path,
        "africanvs",
        "learnset_add:\n"
        "  - id: gothita\n"
        "    moves:\n"
        "      - { level: 1, move: Water Whip }\n",
    )
    edits = load_target_edits(ruleset, "africanvs")
    assert edits.learnset_additions("gothita") == (
        LearnsetAddition(level=1, move="Water Whip"),
    )
    assert edits.learnset_additions("gothorita") == ()


@pytest.mark.unit
def test_move_missing_level_raises(tmp_path: Path) -> None:
    ruleset = _write_edits(
        tmp_path,
        "africanvs",
        "learnset_add:\n  - id: gothita\n    moves:\n      - { move: Water Whip }\n",
    )
    with pytest.raises(ValueError, match="needs both 'level' and 'move'"):
        load_target_edits(ruleset, "africanvs")


@pytest.mark.unit
def test_missing_id_raises(tmp_path: Path) -> None:
    ruleset = _write_edits(
        tmp_path,
        "africanvs",
        "learnset_add:\n  - moves:\n      - { level: 1, move: Water Whip }\n",
    )
    with pytest.raises(ValueError, match="missing 'id'"):
        load_target_edits(ruleset, "africanvs")


@pytest.mark.unit
def test_empty_target_edits() -> None:
    assert TargetEdits().learnset_additions("gothita") == ()


@pytest.mark.unit
def test_encounter_moves_load(tmp_path: Path) -> None:
    from chrooked_pokedex.model.target_edits import EncounterMove

    ruleset = _write_edits(
        tmp_path, "solar-eclipse",
        'encounter_moves:\n  - { species: absol, from: "Route 4", to: "Route 13" }\n',
    )
    edits = load_target_edits(ruleset, "solar-eclipse")
    assert edits.encounter_moves == (EncounterMove("absol", "Route 4", "Route 13"),)
    assert edits.has_edits()
    assert not TargetEdits().has_edits()


@pytest.mark.unit
def test_encounter_move_missing_to_raises(tmp_path: Path) -> None:
    ruleset = _write_edits(
        tmp_path, "solar-eclipse", 'encounter_moves:\n  - { species: absol, from: "Route 4" }\n',
    )
    with pytest.raises(ValueError, match="needs to"):
        load_target_edits(ruleset, "solar-eclipse")


@pytest.mark.unit
def test_trainer_levels_load(tmp_path: Path) -> None:
    from chrooked_pokedex.model.target_edits import TrainerLevelShift

    ruleset = _write_edits(
        tmp_path, "solar-eclipse",
        "trainer_levels:\n"
        '  regular_from: "ROUTE 1"\n'
        "  protect: [Calix]\n"
        "  splits:\n"
        "    - { split: 3, add: 8, cap: 39, locations: [Route 4, Route 5] }\n",
    )
    levels = load_target_edits(ruleset, "solar-eclipse").trainer_levels
    assert levels.regular_from == "ROUTE 1" and levels.protect == ("Calix",)
    assert levels.splits == (TrainerLevelShift(3, 8, 39, ("Route 4", "Route 5")),)


@pytest.mark.unit
def test_trainer_levels_need_regular_from(tmp_path: Path) -> None:
    ruleset = _write_edits(tmp_path, "solar-eclipse", "trainer_levels:\n  splits: []\n")
    with pytest.raises(ValueError, match="regular_from"):
        load_target_edits(ruleset, "solar-eclipse")
