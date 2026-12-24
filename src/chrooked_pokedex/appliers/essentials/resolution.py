"""The Essentials Resolution map: `chrooked_id` / plain name -> INTERNAL name.

Built from the Ruleset's `aka:` hints and the target project's own PBS sections.
Species fall back to a name-derived INTERNAL (`Goodra` -> `GOODRA`); moves,
abilities, and types resolve by the target's own display `Name` lines so a move
the Ruleset cites as `Flamethrower` finds the `[FLAMETHROWER]` section even if its
internal name were spelled differently, and fall back to the INTERNAL name itself
for a game whose display names are translated. Unresolved names are surfaced as None, not
guessed, so the Apply Report can show what the target genuinely lacks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from ...model import Ruleset
from . import pbs_read, vocab


def _resolve(by_name: dict[str, str], name: str) -> Optional[str]:
    """The section `name` refers to: by display `Name` first, else by INTERNAL name.

    The second step carries a translated game (Pokémon Revival shows `Fuego` over
    `[FIRE]`): only a section the target really has is returned, never a guess.
    """
    found = by_name.get(name.lower())
    if found is not None:
        return found
    internal = vocab.internal_name(name)
    return internal if internal in by_name.values() else None


@dataclass
class ResolutionMap:
    """Lookups from neutral identity to Essentials INTERNAL names, for one target."""

    species_by_id: dict[str, str] = field(default_factory=dict)
    type_by_name: dict[str, str] = field(default_factory=dict)
    ability_by_name: dict[str, str] = field(default_factory=dict)
    move_by_name: dict[str, str] = field(default_factory=dict)
    item_by_name: dict[str, str] = field(default_factory=dict)

    def species(self, chrooked_id: str, aka: dict) -> Optional[str]:
        symbol = aka.get("essentials") if aka else None
        if symbol:
            return symbol
        return self.species_by_id.get(chrooked_id)

    def type(self, name: str) -> Optional[str]:
        # None (not a fabricated INTERNAL) for a type the target lacks, so the
        # species tier marks it unresolved rather than writing a token that fails
        # to load. Standard types are pre-seeded in `type_by_name` as a safety net.
        return _resolve(self.type_by_name, name)

    def ability(self, name: str) -> Optional[str]:
        return _resolve(self.ability_by_name, name)

    def move(self, name: str) -> Optional[str]:
        return _resolve(self.move_by_name, name)

    def item(self, name: str) -> Optional[str]:
        return _resolve(self.item_by_name, name)


def _read(target: Path, rel: str) -> str:
    path = target / "PBS" / rel
    return path.read_text(encoding="utf-8") if path.exists() else ""


def _read_all(target: Path, stem: str) -> str:
    """`<stem>.txt` plus any `<stem>_*.txt`: Essentials 21 loads every PBS file with
    that prefix (Nova keeps its own items in `items_nova.txt`)."""
    pbs = target / "PBS"
    paths = sorted(pbs.glob(f"{stem}_*.txt")) if pbs.is_dir() else []
    return "\n".join([_read(target, f"{stem}.txt")] + [p.read_text(encoding="utf-8") for p in paths])


# The 18 standard types, used only as a fallback when the target's `types.txt`
# could not be read — so standard-typed Overrides still apply, while a genuinely
# unknown (Fakemon) type stays unresolved.
_STANDARD_TYPES = (
    "Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost",
    "Steel", "Fire", "Water", "Grass", "Electric", "Psychic", "Ice", "Dragon",
    "Dark", "Fairy",
)


def build_resolution_map(target: Path, ruleset: Ruleset) -> ResolutionMap:
    type_by_name = pbs_read.name_to_header(_read(target, "types.txt"))
    if not type_by_name:
        type_by_name = {name.lower(): vocab.type_internal(name) for name in _STANDARD_TYPES}
    ability_by_name = pbs_read.name_to_header(_read(target, "abilities.txt"))
    move_by_name = pbs_read.name_to_header(_read(target, "moves.txt"))
    # Items are read only to resolve names a behavior template cites (a held item
    # in a probe); no apply tier writes them.
    item_by_name = pbs_read.name_to_header(_read_all(target, "items"))

    species_by_id: dict[str, str] = {}
    for chrooked_id, override in ruleset.species.items():
        hint = (override.aka or {}).get("essentials")
        species_by_id[chrooked_id] = hint or vocab.type_internal(override.name)

    return ResolutionMap(
        species_by_id=species_by_id,
        type_by_name=type_by_name,
        ability_by_name=ability_by_name,
        move_by_name=move_by_name,
        item_by_name=item_by_name,
    )
