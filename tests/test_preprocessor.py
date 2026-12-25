"""The pokeemerald readers judge `#if` branches against the base's own config.

Upstream gates generation-dependent data behind `#if P_UPDATED_X >= GEN_N`.
Reading every branch and keeping the last assignment took the old-gen `#else`
branch (Azumarill read as pure Water), so the readers now evaluate each
condition against `include/config/*.h`.
"""

from pathlib import Path

import pytest

from chrooked_pokedex.readers.pokeemerald.move_parser import parse_moves
from chrooked_pokedex.readers.pokeemerald.preprocessor import (
    evaluate_condition,
    load_config_defines,
    resolve_conditionals,
    resolve_ternary,
)
from chrooked_pokedex.readers.pokeemerald.species_parser import parse_species_profiles

pytestmark = pytest.mark.unit

_DEFINES = {"GEN_5": 4, "GEN_6": 5, "GEN_8": 7, "GEN_9": 8, "P_UPDATED_TYPES": 8,
            "OLD_FLAG": 4, "P_FAMILY_MARILL": 1, "P_GBA_STYLE": 0}


def _write_config(repo: Path, *, updated_types: str = "GEN_LATEST") -> None:
    config = repo / "include" / "config"
    config.mkdir(parents=True)
    (config / "general.h").write_text(
        "#define GEN_5 4\n#define GEN_6 5\n#define GEN_8 7\n#define GEN_9 8\n"
        "#define GEN_LATEST GEN_9\n",
        encoding="utf-8",
    )
    (config / "pokemon.h").write_text(
        "#ifndef GUARD_CONFIG_POKEMON_H\n#define GUARD_CONFIG_POKEMON_H\n"
        f"#define P_UPDATED_TYPES {updated_types} // Fairy retypes\n"
        "#define P_UPDATED_ABILITIES GEN_LATEST\n"
        "#endif\n",
        encoding="utf-8",
    )
    (config / "species_enabled.h").write_text(
        "#define P_GEN_2_POKEMON TRUE\n#define P_FAMILY_MARILL P_GEN_2_POKEMON\n",
        encoding="utf-8",
    )
    (config / "battle.h").write_text(
        "#define B_UPDATED_MOVE_TYPES GEN_LATEST\n#define B_UPDATED_MOVE_DATA GEN_LATEST\n",
        encoding="utf-8",
    )


_AZUMARILL = """
#ifdef __INTELLISENSE__
const struct SpeciesInfo gSpeciesInfoGen2[] =
{
#endif
#if P_FAMILY_MARILL
    [SPECIES_AZUMARILL] =
    {
        .baseHP = 100,
    #if P_UPDATED_TYPES >= GEN_6
        .types = MON_TYPES(TYPE_WATER, TYPE_FAIRY),
    #else
        .types = MON_TYPES(TYPE_WATER),
    #endif
    #if P_UPDATED_ABILITIES >= GEN_8
        .abilities = { ABILITY_THICK_FAT, ABILITY_HUGE_POWER, ABILITY_SAP_SIPPER },
    #elif P_UPDATED_ABILITIES >= GEN_5
        .abilities = { ABILITY_THICK_FAT, ABILITY_HUGE_POWER, ABILITY_NONE },
    #else
        .abilities = { ABILITY_THICK_FAT, ABILITY_NONE, ABILITY_NONE },
    #endif
    },
#endif
"""


def _write_species(repo: Path, text: str) -> None:
    split = repo / "src" / "data" / "pokemon" / "species_info"
    split.mkdir(parents=True)
    (split / "gen_2_families.h").write_text(text, encoding="utf-8")


def test_condition_compares_config_generations() -> None:
    assert evaluate_condition("P_UPDATED_TYPES >= GEN_6", _DEFINES) is True
    assert evaluate_condition("OLD_FLAG >= GEN_6", _DEFINES) is False
    assert evaluate_condition("(OLD_FLAG == GEN_5) && !P_GBA_STYLE", _DEFINES) is True
    assert evaluate_condition("P_GBA_STYLE || P_FAMILY_MARILL", _DEFINES) is True
    assert evaluate_condition("defined(P_GBA_STYLE)", _DEFINES) is True


def test_condition_naming_an_unknown_macro_is_undecided() -> None:
    assert evaluate_condition("P_SOMETHING_NEW >= GEN_6", _DEFINES) is None


def test_resolve_keeps_only_the_active_branch() -> None:
    text = (
        "#if OLD_FLAG >= GEN_8\nA\n#elif OLD_FLAG >= GEN_5\nB\n#else\nC\n#endif\n"
        "#if P_FAMILY_MARILL\n  #if P_GBA_STYLE\nD\n  #else\nE\n  #endif\n#endif\n"
    )
    kept = [line for line in resolve_conditionals(text, _DEFINES).splitlines() if line.strip()]
    assert kept == ["B", "E"]


def test_resolve_keeps_every_branch_of_an_undecided_block() -> None:
    text = "#if P_SOMETHING_NEW\nA\n#else\nB\n#endif\n"
    kept = [line for line in resolve_conditionals(text, _DEFINES).splitlines() if line.strip()]
    assert kept == ["A", "B"]


def test_resolve_without_config_leaves_text_untouched() -> None:
    text = "#if OLD_FLAG\nA\n#else\nB\n#endif\n"
    assert resolve_conditionals(text, {}) == text


def test_ternary_takes_the_branch_the_config_builds() -> None:
    assert resolve_ternary("B_X >= GEN_6 ? TYPE_FAIRY : TYPE_NORMAL", {"B_X": 8, "GEN_6": 5}) == "TYPE_FAIRY"
    assert resolve_ternary("(B_X >= GEN_6) ? 90 : 95", {"B_X": 4, "GEN_6": 5}) == "95"
    assert resolve_ternary("TYPE_FIRE", {"B_X": 8}) is None


def test_config_resolves_aliases_and_booleans(tmp_path: Path) -> None:
    _write_config(tmp_path)
    defines = load_config_defines(tmp_path)
    assert defines["P_UPDATED_TYPES"] == 8
    assert defines["P_FAMILY_MARILL"] == 1
    assert "GUARD_CONFIG_POKEMON_H" in defines


def test_species_reads_the_modern_branch_under_a_latest_config(tmp_path: Path) -> None:
    _write_config(tmp_path)
    _write_species(tmp_path, _AZUMARILL)

    fields = parse_species_profiles(tmp_path)["SPECIES_AZUMARILL"].fields

    assert fields["types"] == "MON_TYPES(TYPE_WATER, TYPE_FAIRY)"
    assert fields["abilities"] == "{ ABILITY_THICK_FAT, ABILITY_HUGE_POWER, ABILITY_SAP_SIPPER }"


def test_species_follows_a_config_that_turns_a_flag_down(tmp_path: Path) -> None:
    _write_config(tmp_path, updated_types="GEN_5")
    _write_species(tmp_path, _AZUMARILL)

    fields = parse_species_profiles(tmp_path)["SPECIES_AZUMARILL"].fields

    assert fields["types"] == "MON_TYPES(TYPE_WATER)"


def test_species_body_expands_a_field_macro_inside_its_braces(tmp_path: Path) -> None:
    """Flabébé, Floette, Florges and Vivillon write `{ FLABEBE_MISC_INFO(Red, RED, 1), ... }`.

    The macro call sits inside the braced body next to inline fields, so the
    reader dropped every colour form.
    """
    _write_config(tmp_path)
    _write_species(
        tmp_path,
        """
#define FLABEBE_MISC_INFO(Form, FORM, iconPal)      \\
        .baseHP        = 44,                         \\
        .types = MON_TYPES(TYPE_FAIRY),              \\
        .abilities = { ABILITY_FLOWER_VEIL, ABILITY_NONE, ABILITY_SYMBIOSIS }, \\
        .palette = gMonPalette_Flabebe##Form

    [SPECIES_FLABEBE_RED] =
    {
        FLABEBE_MISC_INFO(Red, RED, 1),
        .description = COMPOUND_STRING("A red flower."),
    },
""",
    )

    fields = parse_species_profiles(tmp_path)["SPECIES_FLABEBE_RED"].fields

    assert fields["baseHP"] == "44"
    assert fields["types"] == "MON_TYPES(TYPE_FAIRY)"


def test_move_type_ternary_reads_the_configured_branch(tmp_path: Path) -> None:
    _write_config(tmp_path)
    data = tmp_path / "src" / "data"
    data.mkdir(parents=True)
    (data / "moves_info.h").write_text(
        """
    [MOVE_CHARM] =
    {
        .name = COMPOUND_STRING("Charm"),
        .type = B_UPDATED_MOVE_TYPES >= GEN_6 ? TYPE_FAIRY : TYPE_NORMAL,
    #if B_UPDATED_MOVE_DATA >= GEN_8
        .power = 70,
    #else
        .power = 60,
    #endif
        .category = DAMAGE_CATEGORY_STATUS,
    },
""",
        encoding="utf-8",
    )

    charm = parse_moves(tmp_path)["MOVE_CHARM"]

    assert charm.type == "TYPE_FAIRY"
    assert charm.power == 70


def test_species_field_reads_a_family_macro_defined_under_a_gen_switch(tmp_path: Path) -> None:
    """Clefairy's line writes `.types = CLEFAIRY_FAMILY_TYPES`, defined per gen.

    Left as the bare macro name, the snapshot read no types at all (Clefable `[]`).
    """
    _write_config(tmp_path)
    _write_species(
        tmp_path,
        """
#if P_UPDATED_TYPES >= GEN_6
    #define CLEFAIRY_FAMILY_TYPES { TYPE_FAIRY, TYPE_FAIRY }
#else
    #define CLEFAIRY_FAMILY_TYPES { TYPE_NORMAL, TYPE_NORMAL }
#endif
    [SPECIES_CLEFABLE] =
    {
        .baseHP = 95,
        .types = CLEFAIRY_FAMILY_TYPES,
    },
""",
    )

    fields = parse_species_profiles(tmp_path)["SPECIES_CLEFABLE"].fields

    assert fields["types"] == "{ TYPE_FAIRY, TYPE_FAIRY }"


def test_species_field_expands_a_macro_named_inside_its_value(tmp_path: Path) -> None:
    """Ralts' line writes `MON_TYPES(TYPE_PSYCHIC, RALTS_FAMILY_TYPE2)`."""
    _write_config(tmp_path)
    _write_species(
        tmp_path,
        """
#if P_UPDATED_TYPES >= GEN_6
    #define RALTS_FAMILY_TYPE2 TYPE_FAIRY
#else
    #define RALTS_FAMILY_TYPE2 TYPE_PSYCHIC
#endif
    [SPECIES_GARDEVOIR] =
    {
        .types = MON_TYPES(TYPE_PSYCHIC, RALTS_FAMILY_TYPE2),
    },
""",
    )

    fields = parse_species_profiles(tmp_path)["SPECIES_GARDEVOIR"].fields

    assert fields["types"] == "MON_TYPES(TYPE_PSYCHIC, TYPE_FAIRY)"


def test_species_family_macro_that_is_a_gen_ternary_resolves(tmp_path: Path) -> None:
    """Togepi's line: `#define TOGEPI_FAMILY_TYPE (P_UPDATED_TYPES >= GEN_6 ? TYPE_FAIRY : TYPE_NORMAL)`."""
    _write_config(tmp_path)
    _write_species(
        tmp_path,
        """
#define TOGEPI_FAMILY_TYPE (P_UPDATED_TYPES >= GEN_6 ? TYPE_FAIRY : TYPE_NORMAL)
    [SPECIES_TOGEKISS] =
    {
        .types = MON_TYPES(TOGEPI_FAMILY_TYPE, TYPE_FLYING),
    },
""",
    )

    fields = parse_species_profiles(tmp_path)["SPECIES_TOGEKISS"].fields

    assert fields["types"] == "MON_TYPES(TYPE_FAIRY, TYPE_FLYING)"


def test_species_field_macro_nested_in_another_expands(tmp_path: Path) -> None:
    """Minior and Alcremie: `= MINIOR_METEOR_SPECIES_INFO(Red)`, whose body spreads MINIOR_MISC_INFO."""
    _write_config(tmp_path)
    _write_species(
        tmp_path,
        """
#define MINIOR_MISC_INFO(color) \\
        .types = MON_TYPES(TYPE_ROCK, TYPE_FLYING), \\
        .palette = gMonPalette_Minior##color

#define MINIOR_METEOR_SPECIES_INFO(Form) \\
    { \\
        MINIOR_MISC_INFO(Form), \\
        .baseHP = 60, \\
    }

    [SPECIES_MINIOR_METEOR_RED] = MINIOR_METEOR_SPECIES_INFO(Red),
""",
    )

    fields = parse_species_profiles(tmp_path)["SPECIES_MINIOR_METEOR_RED"].fields

    assert fields["types"] == "MON_TYPES(TYPE_ROCK, TYPE_FLYING)"
    assert fields["baseHP"] == "60"
