"""The progression map Contract: the engine-neutral shape of `progression.json`.

A progression map describes one game's route: the places in play order, what
you meet at each (wild slots, trainers, bosses, gifts), and the species those
reference. An extractor (one per engine, run on the machine that has the game)
writes it to ``ruleset/targets/<slug>/progression/progression.json`` with the
region image beside it as ``region.png``; the web layer serves the pair
read-only and the frontend joins live Canon types at render time.

The dataclasses below document the shape; :func:`validate` is the gate both the
extractor (before writing) and the server (before serving) run. Types are NOT
part of the Contract's truth: ``game_types`` is only the fallback for a species
whose ``chrooked_id`` is null or missing from the Canon dex.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

CONTRACT_VERSION = 1


@dataclass(frozen=True)
class MapGeometry:
    """Region image size in pixels and the town-map tile size."""

    w: int
    h: int
    tile: int


@dataclass(frozen=True)
class WildSlot:
    sp: str  # species key (game symbol) into `species`
    method: str  # engine encounter method, e.g. "Land", "SuperRod"
    min: int
    max: int
    weight: int
    area: str  # sub-map name the slot lives on


@dataclass(frozen=True)
class Trainer:
    cls: str  # trainer class symbol (display name via `names`)
    name: str
    levels: tuple[int, ...]
    party: tuple[str, ...]


@dataclass(frozen=True)
class Boss:
    cls: str
    name: str
    kind: str  # "Gym", "Rival", "Boss", ... (free text; "Gym" is styled)
    where: str
    levels: tuple[int, ...]
    party: tuple[str, ...]  # display names as the source gives them
    postgame: bool
    late: bool  # a rematch or later revisit, not the first-arrival fight


@dataclass(frozen=True)
class Gift:
    sp: str
    kind: str  # "gift" | "trade" | "static"
    level: Optional[int]
    area: str


@dataclass(frozen=True)
class Location:
    n: int  # 1-based position in the source (docs) order
    name: str
    pts: tuple[tuple[int, int], ...]  # town-map tiles; empty = off the map
    lvl: Optional[int]  # typical level met here
    postgame: bool
    wild: tuple[WildSlot, ...]
    trainers: tuple[Trainer, ...]
    bosses: tuple[Boss, ...]
    gifts: tuple[Gift, ...]


@dataclass(frozen=True)
class Species:
    name: str
    chrooked_id: Optional[str]  # Canon dex key; None = no Canon match
    evos: tuple[tuple[str, str, str], ...]  # (target key, method, param)
    game_types: tuple[str, ...]  # upper-case, as the game file has them


@dataclass(frozen=True)
class ProgressionMap:
    version: int
    game: str
    source: str  # one provenance line shown under the title
    map: MapGeometry
    locations: tuple[Location, ...]
    species: dict[str, Species]
    names: dict[str, str]  # symbol -> display name (items, moves, classes)
    has_docs_order: bool  # False = order is the engine's map order only


_LOCATION_LISTS = {
    "wild": {"sp": str, "method": str, "min": int, "max": int, "weight": int, "area": str},
    "trainers": {"cls": str, "name": str, "levels": list, "party": list},
    "bosses": {
        "cls": str, "name": str, "kind": str, "where": str, "levels": list,
        "party": list, "postgame": bool, "late": bool,
    },
    "gifts": {"sp": str, "kind": str, "area": str},
}
_GIFT_KINDS = {"gift", "trade", "static"}


def _is(value: Any, kind: type) -> bool:
    # bool is an int subclass; never let True pass as a level.
    if kind is int:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, kind)


def _check_fields(row: Any, fields: dict[str, type], where: str, out: list[str]) -> bool:
    if not isinstance(row, dict):
        out.append(f"{where}: expected an object")
        return False
    for key, kind in fields.items():
        if key not in row:
            out.append(f"{where}: missing {key!r}")
        elif not _is(row[key], kind):
            out.append(f"{where}.{key}: expected {kind.__name__}")
    return True


def _validate_location(loc: Any, i: int, species: dict, out: list[str]) -> None:
    where = f"locations[{i}]"
    if not _check_fields(loc, {"n": int, "name": str, "pts": list, "postgame": bool}, where, out):
        return
    if "lvl" not in loc:
        out.append(f"{where}: missing 'lvl'")
    elif loc["lvl"] is not None and not _is(loc["lvl"], int):
        out.append(f"{where}.lvl: expected int or null")
    for p, pt in enumerate(loc.get("pts") or []):
        if not (isinstance(pt, list) and len(pt) == 2 and all(_is(c, int) for c in pt)):
            out.append(f"{where}.pts[{p}]: expected [x, y]")
    for key, fields in _LOCATION_LISTS.items():
        rows = loc.get(key)
        if not isinstance(rows, list):
            out.append(f"{where}: missing list {key!r}")
            continue
        for r, row in enumerate(rows):
            at = f"{where}.{key}[{r}]"
            if not _check_fields(row, fields, at, out):
                continue
            if key in ("trainers", "bosses"):
                if not all(_is(v, int) for v in row.get("levels") or []):
                    out.append(f"{at}.levels: expected ints")
                if not all(isinstance(v, str) for v in row.get("party") or []):
                    out.append(f"{at}.party: expected strings")
                if key == "bosses" and not row.get("levels"):
                    out.append(f"{at}.levels: a boss needs at least one level")
            if "sp" in fields and row.get("sp") not in species:
                out.append(f"{at}.sp: {row.get('sp')!r} is not in species")
            if key == "gifts":
                if row.get("kind") not in _GIFT_KINDS:
                    out.append(f"{at}.kind: expected one of {sorted(_GIFT_KINDS)}")
                if "level" not in row or (row["level"] is not None and not _is(row["level"], int)):
                    out.append(f"{at}.level: expected int or null")


def _validate_species(species: dict, out: list[str]) -> None:
    for key, sp in species.items():
        where = f"species[{key!r}]"
        if not _check_fields(sp, {"name": str, "evos": list, "game_types": list}, where, out):
            continue
        if "chrooked_id" not in sp:
            out.append(f"{where}: missing 'chrooked_id'")
        elif sp["chrooked_id"] is not None and not isinstance(sp["chrooked_id"], str):
            out.append(f"{where}.chrooked_id: expected str or null")
        for e, evo in enumerate(sp.get("evos") or []):
            if not (isinstance(evo, list) and len(evo) == 3 and all(isinstance(x, str) for x in evo)):
                out.append(f"{where}.evos[{e}]: expected [target, method, param]")
            elif evo[0] not in species:
                out.append(f"{where}.evos[{e}]: target {evo[0]!r} is not in species")


def validate(raw: Any) -> list[str]:
    """Return every Contract problem in ``raw``; an empty list means valid."""
    out: list[str] = []
    if not _check_fields(
        raw,
        {
            "version": int, "game": str, "source": str, "map": dict, "locations": list,
            "species": dict, "names": dict, "has_docs_order": bool,
        },
        "progression",
        out,
    ):
        return out
    if _is(raw.get("version"), int) and raw["version"] != CONTRACT_VERSION:
        out.append(f"progression.version: expected {CONTRACT_VERSION}, got {raw['version']}")
    if isinstance(raw.get("map"), dict):
        _check_fields(raw["map"], {"w": int, "h": int, "tile": int}, "map", out)
    species = raw["species"] if isinstance(raw.get("species"), dict) else {}
    _validate_species(species, out)
    locations = raw["locations"] if isinstance(raw.get("locations"), list) else []
    seen: set[str] = set()
    for i, loc in enumerate(locations):
        _validate_location(loc, i, species, out)
        name = loc.get("name") if isinstance(loc, dict) else None
        if isinstance(name, str):
            if name in seen:
                out.append(f"locations[{i}].name: duplicate {name!r} (names are keys)")
            seen.add(name)
    if isinstance(raw.get("names"), dict) and not all(
        isinstance(v, str) for v in raw["names"].values()
    ):
        out.append("names: every value must be a string")
    return out
