"""Unit tests for the Split strength report (progression/pacing.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.model.compose import compose_ruleset
from chrooked_pokedex.progression import pacing

REPO = Path(__file__).resolve().parents[1]
SE_PROGRESSION = REPO / "ruleset" / "targets" / "solar-eclipse" / "progression" / "progression.json"
SE_CAPS = [16, 24, 39, 50, 53, 64, 75, 80, 82, 82]


def _loc(n, name, *, wild=(), trainers=(), bosses=(), gifts=(), postgame=False):
    return {
        "n": n, "name": name, "postgame": postgame, "pts": [], "lvl": None,
        "wild": [{"sp": sp, "method": "Land", "min": 1, "max": 2, "weight": 10, "area": name} for sp in wild],
        "trainers": [{"cls": "YOUNGSTER", "name": f"T{n}{i}", "levels": list(lv), "party": list(p)}
                     for i, (p, lv) in enumerate(trainers)],
        "bosses": list(bosses),
        "gifts": [{"sp": sp, "kind": "gift", "level": 5, "area": name} for sp in gifts],
    }


def _gym(name, party, levels, *, late=False):
    return {"cls": "LEADER", "name": name, "kind": "Gym", "where": "Gym", "levels": levels,
            "party": party, "postgame": False, "late": late}


def _species(name, evos=()):
    return {"name": name, "chrooked_id": name.lower(), "evos": [list(e) for e in evos], "game_types": []}


@pytest.fixture
def tiny():
    """Two Splits: Gym 1 at Step 2, Gym 2 at Step 4. A late gym rematch is ignored."""
    return {
        "locations": [
            _loc(1, "Route 1", wild=["PUP"], trainers=[(["PUP"], [5]), (["PUP", "PUP"], [6, 7])]),
            _loc(2, "Town A", trainers=[(["PUP"], [9])], bosses=[_gym("Ada", ["Dog"], [12])]),
            _loc(3, "Route 2", wild=["ROCK"], gifts=["EGG"],
                 trainers=[(["PUP"], [14]), (["PUP"], [1])], bosses=[_gym("Zed", ["Dog"], [60], late=True)]),
            _loc(4, "Town B", trainers=[(["DOG"], [18])], bosses=[_gym("Bea", ["Dog"], [20])]),
            _loc(5, "Late", wild=["ROCK"], postgame=True),
        ],
        "species": {
            "PUP": _species("Pup", [("DOG", "Level", "10")]),
            "DOG": _species("Dog"),
            "ROCK": _species("Rock", [("BOULDER", "Item", "FIRESTONE")]),
            "BOULDER": _species("Boulder"),
            "EGG": _species("Egg", [("CHICK", "Happiness", "")]),
            "CHICK": _species("Chick"),
        },
    }


BST = {"PUP": 200, "DOG": 400, "ROCK": 300, "BOULDER": 500, "EGG": 100, "CHICK": 300}


def _bst(key):
    return BST.get(key)


@pytest.mark.unit
def test_splits_end_at_first_arrival_gyms(tiny) -> None:
    s1, s2 = pacing.splits(tiny, [12, 20], _bst)
    assert (s1.number, s1.first_step, s1.last_step, s1.cap, s1.gym) == (1, 1, 2, 12, "Ada")
    assert (s2.first_step, s2.last_step, s2.gym) == (3, 4, "Bea")
    assert s1.locations == ("Route 1", "Town A")


@pytest.mark.unit
def test_split_median_uses_each_trainers_ace_and_drops_placeholders(tiny) -> None:
    s1, s2 = pacing.splits(tiny, [12, 20], _bst)
    assert [a.level for a in s1.aces] == [5, 7, 9]
    assert s1.trainer_median == 7.0
    assert [a.level for a in s2.aces] == [14, 18]  # the level-1 dummy is not opposition


@pytest.mark.unit
def test_a_boss_in_a_regular_section_is_not_regular_opposition(tiny) -> None:
    tiny["locations"][0]["trainers"].append({"cls": "GHOST", "name": "Zed", "levels": [40], "party": ["DOG"]})
    s1, _ = pacing.splits(tiny, [12, 20], _bst)
    assert [a.level for a in s1.aces] == [5, 7, 9]
    assert s1.gym_ace.species == "DOG" and s1.gym_ace.score == 12 * 400


@pytest.mark.unit
def test_shift_lands_the_median_within_three_of_the_cap(tiny) -> None:
    s1, _ = pacing.splits(tiny, [12, 20], _bst)
    assert s1.shift == 2  # 7 + 2 = 9 = cap - 3
    assert pacing.SplitStats(9, 1, 1, 50, "X", s1.gym_ace, (), ()).shift == 0  # no trainers
    assert pacing.shifted_level(11, 2, 12) == 12  # clamped to the cap
    assert pacing.shifted_level(30, 2, 12) == 30  # already above the cap: untouched


@pytest.mark.unit
def test_reachable_forms_follow_level_and_stones_not_happiness() -> None:
    evos = {"PUP": [("DOG", "Level", "10")], "ROCK": [("BOULDER", "Item", "FIRESTONE")],
            "EGG": [("CHICK", "Happiness", "")]}
    assert [r.form for r in pacing.reachable_forms("PUP", evos, 9, True)] == ["PUP"]
    assert pacing.reachable_forms("PUP", evos, 10, False)[0].via == ("PUP", "Level", "10")
    assert [r.form for r in pacing.reachable_forms("ROCK", evos, 50, False)] == ["ROCK"]
    assert [r.form for r in pacing.reachable_forms("ROCK", evos, 50, True)] == ["BOULDER"]
    assert [r.form for r in pacing.reachable_forms("EGG", evos, 99, True)] == ["EGG"]


@pytest.mark.unit
def test_form_rows_score_cap_times_bst_against_the_shifted_median(tiny) -> None:
    split_stats = pacing.splits(tiny, [12, 20], _bst)
    evos = {k: [tuple(e) for e in v["evos"]] for k, v in tiny["species"].items()}
    rows = {(r.form, r.split): r for r in pacing.form_rows(tiny, split_stats, evos, _bst, 3)}
    dog = rows[("DOG", 1)]
    assert dog.score == 12 * 400
    # aces 5,7,9 (all PUP, BST 200) shifted +2 → median 9 × 200
    assert dog.ratio == round(4800 / 1800, 3)
    assert ("BOULDER", 2) in rows and ("ROCK", 1) not in rows  # Rock is caught in Split 2


@pytest.mark.unit
def test_calibrate_flags_every_anchor_and_flags_carry_a_lever(tiny) -> None:
    split_stats = pacing.splits(tiny, [12, 20], _bst)
    evos = {k: [tuple(e) for e in v["evos"]] for k, v in tiny["species"].items()}
    rows = pacing.form_rows(tiny, split_stats, evos, _bst, 3)
    threshold = pacing.calibrate(rows, [("DOG", 1)])
    found = pacing.flags(rows, threshold, split_stats, tiny)
    assert [f.form for f in found][0] == "DOG"
    assert found[0].lever.startswith("evolution level: Pup → Dog at L13")
    with pytest.raises(ValueError, match="not reachable"):
        pacing.calibrate(rows, [("CHICK", 1)])


@pytest.mark.unit
def test_stats_lever_when_no_evolution_or_encounter_fix(tiny) -> None:
    split_stats = pacing.splits(tiny, [12, 20], _bst)
    rows = [pacing.FormRow(2, "EGG", "Egg", 100, 2000, 9.0, 9.0, 1.0, None, ("EGG",))]
    lever = pacing.propose_lever(rows[0], 1.0, {s.number: s for s in split_stats}, rows, tiny)
    assert lever.startswith("stats: base stat total 100 →")


# --- the real Solar Eclipse map ----------------------------------------------


@pytest.fixture(scope="module")
def se_report():
    ruleset_dir = REPO / "ruleset"
    ruleset = compose_ruleset(Ruleset.load(ruleset_dir), Ruleset.load_namespace(ruleset_dir, "solar-eclipse"))
    progression = json.loads(SE_PROGRESSION.read_text(encoding="utf-8"))
    return pacing.report(progression, ruleset, SE_CAPS, stones_from_step=17,
                         anchors=[("ABSOL", 3), ("LUXRAY", 3)])


@pytest.mark.unit
def test_solar_eclipse_split_table_matches_the_map(se_report) -> None:
    table = [(s.number, s.cap, s.trainer_median, s.gym_ace.level) for s in se_report.splits]
    assert table == [
        (1, 16, 9.0, 16), (2, 24, 14.5, 24), (3, 39, 28.0, 38), (4, 50, 42.0, 48),
        (5, 53, 48.0, 52), (6, 64, 54.0, 61), (7, 75, 65.0, 73),
    ]
    # Gym 6: 54, not the 56 a naive count gives — Alice Mansion's Force and Girl are bosses.
    assert [s.shift for s in se_report.splits] == [4, 7, 8, 5, 2, 7, 7]


@pytest.mark.unit
def test_solar_eclipse_flags_absol_and_luxray_in_the_gym_3_split(se_report) -> None:
    by_form = {f.form: f for f in se_report.flags}
    assert by_form["ABSOL"].split == 3
    assert by_form["LUXRAY"].split == 3
    assert by_form["ABSOL"].lever == "encounter move: Absol Route 4 (Step 11) → Route 13 (Step 30)"
    assert by_form["LUXRAY"].lever.startswith("evolution level: Luxio → Luxray at L40")
    assert all(f.ratio >= se_report.threshold for f in se_report.flags)


@pytest.mark.unit
def test_solar_eclipse_trainer_edit_protects_every_boss(se_report) -> None:
    edit = se_report.trainer_levels_edit("ROUTE 1")
    assert edit["regular_from"] == "ROUTE 1"
    assert {"Calix", "Helio", "Shoko", "Force", "Girl"} <= set(edit["protect"])
    split3 = next(s for s in edit["splits"] if s["split"] == 3)
    assert split3["add"] == 8 and split3["cap"] == 39 and "Route 4" in split3["locations"]
