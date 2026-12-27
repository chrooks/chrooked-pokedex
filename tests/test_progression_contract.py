"""The progression map Contract (#144 M1): validate() gates the committed data."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest

from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.progression import validate

_REPO = Path(__file__).resolve().parent.parent
_FIXTURE = Path(__file__).parent / "fixtures" / "progression" / "minimal.json"
_COMMITTED = _REPO / "ruleset" / "targets" / "solar-eclipse" / "progression"


def _minimal() -> dict:
    return json.loads(_FIXTURE.read_text())


@pytest.mark.unit
def test_minimal_fixture_is_valid() -> None:
    assert validate(_minimal()) == []


@pytest.mark.unit
def test_missing_top_level_field_is_reported() -> None:
    raw = _minimal()
    del raw["species"]
    assert any("missing 'species'" in p for p in validate(raw))


@pytest.mark.unit
def test_missing_location_field_is_reported() -> None:
    raw = copy.deepcopy(_minimal())
    del raw["locations"][0]["wild"][0]["max"]
    assert validate(raw) == ["locations[0].wild[0]: missing 'max'"]


@pytest.mark.unit
def test_dangling_species_reference_is_reported() -> None:
    raw = _minimal()
    raw["locations"][0]["gifts"][0]["sp"] = "MISSINGNO"
    assert any("'MISSINGNO' is not in species" in p for p in validate(raw))


@pytest.mark.unit
def test_dangling_evolution_target_is_reported() -> None:
    raw = _minimal()
    raw["species"]["LINOONE_1"]["evos"] = [["OBSTAGOON", "Level", "35"]]
    assert any("target 'OBSTAGOON'" in p for p in validate(raw))


@pytest.mark.unit
def test_wrong_version_and_bool_level_are_reported() -> None:
    raw = _minimal()
    raw["version"] = 2
    raw["locations"][0]["lvl"] = True
    problems = validate(raw)
    assert any("expected 1, got 2" in p for p in problems)
    assert any("locations[0].lvl" in p for p in problems)


@pytest.mark.unit
def test_duplicate_location_and_empty_boss_levels_are_reported() -> None:
    raw = _minimal()
    raw["locations"][1]["name"] = "Route 1"
    raw["locations"][1]["bosses"][0]["levels"] = []
    raw["locations"][0]["trainers"][0]["party"] = [7]
    problems = validate(raw)
    assert any("duplicate 'Route 1'" in p for p in problems)
    assert any("a boss needs at least one level" in p for p in problems)
    assert any("trainers[0].party: expected strings" in p for p in problems)


@pytest.mark.unit
def test_non_object_is_reported() -> None:
    assert validate([]) == ["progression: expected an object"]


@pytest.mark.integration
def test_committed_solar_eclipse_map_is_valid() -> None:
    raw = json.loads((_COMMITTED / "progression.json").read_text())
    assert validate(raw) == []
    assert any(loc["pts"] for loc in raw["locations"])
    assert (_COMMITTED / "region.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


@pytest.mark.integration
def test_ruleset_loaders_ignore_the_progression_folder(tmp_path: Path) -> None:
    """The namespace loads identically with and without its progression/ folder."""
    ns = _REPO / "ruleset" / "targets" / "solar-eclipse"
    bare = tmp_path / "targets" / "solar-eclipse"
    shutil.copytree(ns, bare, ignore=shutil.ignore_patterns("progression"))
    assert Ruleset.load_namespace(_REPO / "ruleset", "solar-eclipse") == Ruleset.load_namespace(
        tmp_path, "solar-eclipse"
    )
    Ruleset.load(_REPO / "ruleset")  # the base Ruleset still loads fail-fast
