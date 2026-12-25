"""Tests for scripts/essentials_collisions.py: what an Essentials game changed from canon."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "essentials_collisions.py"
_spec = importlib.util.spec_from_file_location("essentials_collisions", _SCRIPT)
assert _spec and _spec.loader
ec = importlib.util.module_from_spec(_spec)
sys.modules["essentials_collisions"] = ec  # dataclasses look the module up
_spec.loader.exec_module(ec)

pytestmark = pytest.mark.unit


def _mon(name, dex, types, stats, abilities, learnset):
    hp, atk, de, spa, spd, spe = stats
    primary, secondary, hidden = abilities
    return {
        "name": name,
        "chrooked_id": name.lower().replace(" ", ""),
        "dex": dex,
        "types": types,
        "stats": {"hp": hp, "atk": atk, "def": de, "spa": spa, "spd": spd, "spe": spe},
        "abilities": {"primary": primary, "secondary": secondary, "hidden": hidden},
        "learnset": [{"level": lv, "move": mv} for lv, mv in learnset],
    }


def _move(name, type_, category, power, accuracy, pp, priority=0):
    return {
        "name": name,
        "chrooked_id": name.lower().replace(" ", ""),
        "type": type_,
        "category": category,
        "power": power,
        "accuracy": accuracy,
        "pp": pp,
        "priority": priority,
    }


CANON = {
    "species": {
        "bulbasaur": _mon("Bulbasaur", 1, ["Grass", "Poison"], (45, 49, 49, 65, 65, 45),
                          ("Overgrow", None, "Chlorophyll"), [(1, "Tackle"), (3, "Vine Whip")]),
        "vulpix": _mon("Vulpix", 37, ["Fire"], (38, 41, 40, 50, 65, 65),
                       ("Flash Fire", None, "Drought"), [(1, "Ember")]),
        "vulpixalola": _mon("Vulpix Alola", 37, ["Ice"], (38, 41, 40, 60, 65, 65),
                            ("Snow Cloak", None, "Snow Warning"), [(1, "Powder Snow")]),
        "clefable": _mon("Clefable", 36, [], (95, 70, 73, 95, 90, 60),
                         ("Cute Charm", None, "Unaware"), [(1, "Tackle")]),
        "venusaurmega": _mon("Venusaur Mega", 3, ["Grass", "Poison"], (80, 100, 123, 122, 120, 80),
                             ("Thick Fat", "Thick Fat", "Thick Fat"), [(1, "Tackle")]),
        "venusaur": _mon("Venusaur", 3, ["Grass", "Poison"], (80, 82, 83, 100, 100, 80),
                         ("Overgrow", None, "Chlorophyll"), [(1, "Tackle")]),
        "nidoranf": _mon("Nidoran F", 29, ["Poison"], (55, 47, 52, 40, 40, 41),
                         ("Poison Point", None, "Hustle"), [(1, "Tackle")]),
        "darmanitangalarstandard": _mon("Darmanitan Galar Standard", 555, ["Ice"], (105, 140, 55, 30, 55, 95),
                                        ("Gorilla Tactics", None, "Zen Mode"), [(1, "Tackle")]),
        "darmanitangalarzen": _mon("Darmanitan Galar Zen", 555, ["Ice", "Fire"], (105, 160, 55, 30, 55, 135),
                                   ("Zen Mode", None, "Zen Mode"), [(1, "Tackle")]),
        "darmanitanstandard": _mon("Darmanitan Standard", 555, ["Fire"], (105, 140, 55, 30, 55, 95),
                                   ("Sheer Force", None, "Zen Mode"), [(1, "Tackle")]),
    },
    "moves": {
        "tackle": _move("Tackle", "Normal", "physical", 40, 100, 35),
        "vinewhip": _move("Vine Whip", "Grass", "physical", 45, 100, 25),
        "ember": _move("Ember", "Fire", "special", 40, 100, 25),
        "powdersnow": _move("Powder Snow", "Ice", "special", 40, 100, 25),
        "crushgrip": _move("Crush Grip", "Normal", "physical", 120, 100, 5),
        "charm": _move("Charm", "", "status", 0, 100, 20),
        "swordsdance": {**_move("Swords Dance", "Normal", "status", 0, 100, 20), "target": "user"},
        "quickattack": _move("Quick Attack", "Normal", "physical", 40, 100, 30, priority=1),
    },
}

POKEMON_TXT = """\
#-------------------------------
[BULBASAUR]
Name = Bulbasaur
Types = GRASS,DRAGON
BaseStats = 45,49,49,45,80,65
Abilities = OVERGROW
HiddenAbilities = THICKFAT
Moves = 1,TACKLE,3,VINEWHIP,5,EMBER
#-------------------------------
[VULPIX]
Name = Vulpix
Types = FIRE
BaseStats = 38,41,40,65,50,65
Abilities = FLASHFIRE
HiddenAbilities = DROUGHT
Moves = 1,EMBER
#-------------------------------
[DARMANITAN]
Name = Darmanitan
Types = FIRE
BaseStats = 105,140,55,55,30,55
Abilities = SHEERFORCE
HiddenAbilities = ZENMODE
Moves = 1,TACKLE
#-------------------------------
[CLEFABLE]
Name = Clefable
Types = FAIRY
BaseStats = 95,70,73,60,95,90
Abilities = CUTECHARM,MAGICGUARD
HiddenAbilities = UNAWARE
Moves = 1,TACKLE
#-------------------------------
[VENUSAUR]
Name = Venusaur
Types = GRASS,POISON
BaseStats = 80,82,83,80,100,100
Abilities = OVERGROW
HiddenAbilities = CHLOROPHYLL
Moves = 1,TACKLE
#-------------------------------
[NIDORANfE]
Name = Nidoran♀
Types = POISON
BaseStats = 55,47,52,41,40,40
Abilities = POISONPOINT
HiddenAbilities = RIVALRY
Moves = 1,TACKLE
#-------------------------------
[FAKEMON]
Name = Fakemon
Types = NORMAL
BaseStats = 1,1,1,1,1,1
Abilities = OVERGROW
Moves = 1,TACKLE
"""

FORMS_TXT = """\
#-------------------------------
[VULPIX,1]
FormName = Forma Alola
Types = ICE,FAIRY
Abilities = SNOWCLOAK
HiddenAbilities = SNOWWARNING
Moves = 1,POWDERSNOW
#-------------------------------
[VENUSAUR,1]
FormName = Mega Venusaur
BaseStats = 80,100,123,80,122,120
Abilities = THICKFAT
HiddenAbilities = THICKFAT
#-------------------------------
[DARMANITAN,2]
FormName = Forma Galar
Types = ICE
Abilities = GORILLATACTICS
#-------------------------------
[VULPIX,2]
FormName = Forma Rara
"""

MOVES_TXT = """\
#-------------------------------
[TACKLE]
Name = Placaje
Type = NORMAL
Category = Physical
Power = 50
Accuracy = 100
TotalPP = 35
#-------------------------------
[VINEWHIP]
Name = Látigo Cepa
Type = GRASS
Category = Physical
Power = 45
Accuracy = 100
TotalPP = 25
#-------------------------------
[EMBER]
Name = Ascuas
Type = FIRE
Category = Special
Power = 40
Accuracy = 100
TotalPP = 25
#-------------------------------
[POWDERSNOW]
Name = Nieve Polvo
Type = ICE
Category = Special
Power = 40
Accuracy = 100
TotalPP = 25
#-------------------------------
[QUICKATTACK]
Name = Ataque Rápido
Type = NORMAL
Category = Physical
Power = 40
Accuracy = 100
TotalPP = 30
#-------------------------------
[CRUSHGRIP]
Name = Agarrón
Type = NORMAL
Category = Physical
Power = 1
Accuracy = 100
TotalPP = 5
#-------------------------------
[CHARM]
Name = Encanto
Type = FAIRY
Category = Status
Accuracy = 100
TotalPP = 20
#-------------------------------
[SWORDSDANCE]
Name = Danza Espada
Type = NORMAL
Category = Status
Accuracy = 0
TotalPP = 20
#-------------------------------
[NEWMOVE]
Name = Nuevo
Type = NORMAL
Category = Status
Accuracy = 0
TotalPP = 10
"""


@pytest.fixture
def game(tmp_path: Path) -> Path:
    pbs = tmp_path / "game" / "PBS"
    pbs.mkdir(parents=True)
    (pbs / "pokemon.txt").write_text(POKEMON_TXT, encoding="utf-8")
    (pbs / "pokemon_forms.txt").write_text(FORMS_TXT, encoding="utf-8")
    (pbs / "moves.txt").write_text(MOVES_TXT, encoding="utf-8")
    return tmp_path / "game"


@pytest.fixture
def ruleset(tmp_path: Path) -> Path:
    root = tmp_path / "ruleset"
    (root / "species").mkdir(parents=True)
    (root / "moves").mkdir()
    (root / "species" / "bulbasaur.yaml").write_text(
        "name: Bulbasaur\nchrooked_id: bulbasaur\ntypes: [Grass, Fairy]\nstats: { spe: 60 }\n",
        encoding="utf-8",
    )
    (root / "moves" / "tackle.yaml").write_text(
        "name: Tackle\nchrooked_id: tackle\npower: 45\n", encoding="utf-8"
    )
    return root


@pytest.fixture
def report(game: Path, ruleset: Path):
    return ec.build_report(game, CANON, ruleset)


def _species(report, cid):
    return next(d for d in report.species if d.chrooked_id == cid)


def test_typing_change_is_found(report):
    assert _species(report, "bulbasaur").changes["types"] == ("Grass/Poison", "Grass/Dragon")


def test_stats_read_in_essentials_order(report):
    # BaseStats is HP,Atk,Def,Spe,SpA,SpD; only SpA moved (65 -> 80).
    changes = _species(report, "bulbasaur").changes
    assert changes["stats.spa"] == (65, 80)
    assert "stats.spe" not in changes


def test_bst_change_is_reported(report):
    assert _species(report, "bulbasaur").bst == (318, 333)


def test_ability_slot_change(report):
    changes = _species(report, "bulbasaur").changes
    assert changes["abilities.hidden"] == ("Chlorophyll", "THICKFAT")
    assert "abilities.primary" not in changes


def test_learnset_added_and_removed(report):
    assert _species(report, "bulbasaur").learnset == (("EMBER",), ())


def test_unchanged_species_is_absent(report):
    assert "vulpix" not in {d.chrooked_id for d in report.species}


def test_form_matched_by_form_name_token(report):
    alola = _species(report, "vulpixalola")
    assert alola.game_key == "VULPIX,1"
    assert alola.changes["types"] == ("Ice", "Ice/Fairy")


def test_form_inherits_base_fields(report):
    # VULPIX,1 gives no BaseStats, so it inherits Vulpix's game stats (SpA 50).
    alola = _species(report, "vulpixalola")
    assert alola.changes["stats.spa"] == (60, 50)


def test_base_species_falls_back_to_default_form(report):
    darm = _species(report, "darmanitanstandard")
    assert darm.game_key == "DARMANITAN"
    assert darm.changes["stats.spe"] == (95, 55)


def test_unmatched_form_is_listed_not_guessed(report):
    assert "VULPIX,2 (Forma Rara)" in report.unmatched_forms


def test_new_species_in_game(report):
    assert report.new_species == ["FAKEMON"]


def test_ruleset_overlap_is_flagged(report):
    bulba = _species(report, "bulbasaur")
    assert bulba.ruleset_fields == {"types", "stats.spe"}
    assert bulba.overlap == {"types"}


def test_move_data_change(report):
    tackle = next(m for m in report.moves if m.chrooked_id == "tackle")
    assert tackle.changes == {"power": (40, 50)}
    assert tackle.overlap == {"power"}


def test_move_priority_defaults_to_zero(report):
    # QUICKATTACK has no Priority line in the game, so it lost canon's +1.
    qa = next(m for m in report.moves if m.chrooked_id == "quickattack")
    assert qa.changes == {"priority": (1, 0)}


def test_new_move_in_game(report):
    assert report.new_moves == ["NEWMOVE"]


def test_render_has_counts_and_rows(report):
    text = ec.render(report, limit=5)
    assert "| Typing | 2 |" in text
    assert "Grass/Poison → Grass/Dragon" in text
    assert "Ruleset also sets" in text
    assert "Tackle" in text and "power 40 → 50" in text


def test_render_limit_caps_rows(report):
    text = ec.render(report, limit=1)
    assert "more not shown" in text


def test_game_dir_is_never_written(game: Path, ruleset: Path):
    before = {p: p.stat().st_mtime_ns for p in game.rglob("*")}
    ec.build_report(game, CANON, ruleset)
    assert {p: p.stat().st_mtime_ns for p in game.rglob("*")} == before


def test_blank_canon_typing_is_a_gap_not_a_change(report):
    # The snapshot leaves pure-Fairy typings blank; Clefable's FAIRY is not an edit.
    clef = _species(report, "clefable")
    assert "types" not in clef.changes


def test_secondary_canon_lacks_is_reported_as_gap(report):
    clef = _species(report, "clefable")
    assert clef.changes["gap.secondary"] == (None, "MAGICGUARD")
    assert "abilities.secondary" not in clef.changes


def test_mega_repeated_secondary_is_not_a_change(report):
    assert "venusaurmega" not in {d.chrooked_id for d in report.species}


def test_nidoran_gender_spelling_matches(report):
    nido = _species(report, "nidoranf")
    assert nido.game_key == "NIDORANfE"
    assert nido.changes["abilities.hidden"] == ("Hustle", "RIVALRY")


def test_form_tie_broken_by_default_form_word(report):
    galar = _species(report, "darmanitangalarstandard")
    assert galar.game_key == "DARMANITAN,2"


def test_blank_canon_move_type_is_a_gap(report):
    assert "charm" not in {m.chrooked_id for m in report.moves}


def test_never_miss_status_accuracy_is_convention(report):
    assert "swordsdance" not in {m.chrooked_id for m in report.moves}


def test_render_lists_gap_section(report):
    text = ec.render(report, limit=0)
    assert "Secondary ability the snapshot may lack" in text
    assert "**Clefable** (`CLEFABLE`): secondary MAGICGUARD" in text


def test_variable_power_marker_is_convention(report):
    assert "crushgrip" not in {m.chrooked_id for m in report.moves}
