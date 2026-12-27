"""Essentials v19 extractor: write a game's progression map (Contract v1).

Joins up to three sources into one `progression.json` (shape and gate:
`chrooked_pokedex.progression.contract`) and copies the region image beside it:
  * the game's PBS text (wild encounters, regular trainers, species, evolutions,
    town-map coordinates),
  * the game's map events (gifts, trades, static encounters), pre-extracted by
    extract_events.rb into a JSON file,
  * optionally, a community docs workbook (progression order of locations, boss
    teams). Without it, order falls back to the engine's MapInfos order over the
    places on the town map, and there are no bosses.

Usage (run.sh wraps this):
  uv run --with openpyxl python -I build.py GAME_DIR EVENTS_JSON OUT_DIR [--docs DOCS_XLSX]

Types are NOT baked: each species carries its Canon dex `chrooked_id` (resolved
against the base snapshot + Ruleset species ids) and its game types only as the
fallback for species with no Canon match. The dex joins live types at render.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
# The Contract module is pure stdlib; import it from the source tree so the
# extractor and the server gate on the same validate().
sys.path.insert(0, str(REPO / "src"))
from chrooked_pokedex.progression.contract import CONTRACT_VERSION, validate  # noqa: E402

GAME_TITLE = "Pokémon Solar Eclipse v1.12.1"
DOCS_SOURCE = "data from the game files and the community docs (v1.12.0)"
GAME_SOURCE = "data from the game files"
REGION_IMAGE = "Graphics/Pictures/mapRegion0.png"
TILE = 16

# Docs "Items" sheet sub-headers that are shops or NPCs, not places.
NON_PLACE_HINTS = (":", "cashier", "Vendor", "Shop", "Farmhouse", "Bazaar", "Pharmacy", "Broker")
BOSS_SHEETS = {
    "Rivals": "Rival",
    "Rivals 2": "Rival",
    "Gym Leaders": "Gym",
    "Team Sol": "Team Sol",
    "Misc. Bosses": "Boss",
}
BOSS_BLOCK_ROWS = 19
# Regular trainers start at this section header in trainers.txt; above it are
# rivals/leaders/admins (taken from the docs) and their Hard copies.
FIRST_REGULAR_SECTION = "ROUTE 1"
SKIP_TRAINER_SECTIONS = {"SCT Exclusive", "???", "BATTLE FRONTIER"}
SKIP_FORM_WORDS = ("Mega", "Gigantamax", "Primal", "Eternamax")
EXTRA_LOCATIONS = ["Friend Safari", "Battle Frontier", "Beyond the Stars"]
# A boss whose ace sits this far above the area's typical level is a rematch or
# a later revisit, not the fight you meet on first arrival.
LATE_BOSS_GAP = 15
# Placeholder trainers (level-1 dummies) do not describe an area.
MIN_REAL_LEVEL = 3
# The docs list post-game places after the final story location.
FINAL_STORY_LOCATION = "Sol Tower"


def read_pbs_sections(path: Path) -> list[tuple[str, dict[str, list[str]]]]:
    sections: list[tuple[str, dict[str, list[str]]]] = []
    cur: dict[str, list[str]] | None = None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("["):
            cur = defaultdict(list)
            sections.append((line.split("]")[0][1:], cur))
        elif cur is not None and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            cur[k.strip()].append(v.strip())
    return sections


def parse_evos(raw: str) -> list[list[str]]:
    parts = [p.strip() for p in raw.split(",")] if raw else []
    return [parts[i:i + 3] for i in range(0, len(parts) - 2, 3) if parts[i]]


def load_species(pbs: Path) -> dict[str, dict]:
    species: dict[str, dict] = {}
    for _, f in read_pbs_sections(pbs / "pokemon.txt"):
        key = f["InternalName"][0]
        types = [t for t in (f.get("Type1", [""])[0], f.get("Type2", [""])[0]) if t]
        species[key] = {
            "name": f["Name"][0],
            "types": list(dict.fromkeys(types)),
            "evos": parse_evos(f.get("Evolutions", [""])[0]),
        }
    for head, f in read_pbs_sections(pbs / "pokemonforms.txt"):
        base, _, form = head.partition(",")
        if base not in species or not form or form == "0":
            continue
        form_name = f.get("FormName", [""])[0]
        if any(w in form_name for w in SKIP_FORM_WORDS):
            continue
        b = species[base]
        types = [t for t in (f.get("Type1", [""])[0], f.get("Type2", [""])[0]) if t]
        species[f"{base}_{form}"] = {
            "name": f"{b['name']} ({form_name})" if form_name else f"{b['name']} ({form})",
            "types": list(dict.fromkeys(types)) or b["types"],
            "evos": parse_evos(f["Evolutions"][0]) if "Evolutions" in f else None,
            "base": base,
            "form": form,
        }
    # Resolve form evolutions: inherit the base's list, keep the form on the
    # target when the target defines that form.
    for key, s in species.items():
        if s.get("evos") is not None:
            continue
        base, form = s["base"], s["form"]
        s["evos"] = [
            [f"{t}_{form}" if f"{t}_{form}" in species else t, m, p]
            for t, m, p in species[base]["evos"]
        ]
    return species


def species_key(token: str, species: dict) -> str | None:
    token = token.strip()
    if token in species:
        return token
    m = re.fullmatch(r"([A-Z0-9_]+?)_(\d+)", token)
    if m and m.group(1) in species:
        return m.group(1)
    return None


def load_maps(events: dict) -> dict[int, dict]:
    return {int(k): v for k, v in events["maps"].items()}


def map_chain(mid: int, maps: dict[int, dict]) -> list[str]:
    out, seen = [], set()
    while mid in maps and mid not in seen:
        seen.add(mid)
        out.append(maps[mid]["name"])
        mid = maps[mid]["parent"]
    return out


def location_of(mid: int, maps: dict, loc_names: set[str]) -> str | None:
    for name in map_chain(mid, maps):
        if name in loc_names:
            return name
    return None


def progression_order(wb, maps: dict) -> list[str]:
    map_names = {m["name"] for m in maps.values()}
    order: list[str] = []
    for sheet in ("Items", "Encounters"):
        for r in wb[sheet].iter_rows(values_only=True):
            v = [c for c in r if c not in (None, "")]
            if len(v) != 1 or not isinstance(v[0], str):
                continue
            name = v[0].strip()
            if any(h in name for h in NON_PLACE_HINTS) or name not in map_names:
                continue
            if name not in order:
                order.append(name)
    for name in EXTRA_LOCATIONS:
        if name in map_names and name not in order:
            order.append(name)
    return order


def town_points(pbs: Path) -> dict[str, list[list[int]]]:
    pts: dict[str, list[list[int]]] = defaultdict(list)
    for line in (pbs / "townmap.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("Point"):
            continue
        f = [x.strip() for x in line.split("=", 1)[1].split(",")]
        x, y, name, poi = int(f[0]), int(f[1]), f[2], f[3] if len(f) > 3 else ""
        if name:
            pts[name].append([x, y])
        if poi:
            pts[poi].append([x, y])
    return pts


def wild_encounters(pbs: Path, maps: dict, loc_names: set, species: dict) -> dict:
    out: dict[str, list[dict]] = defaultdict(list)
    loc = area = method = None
    for line in (pbs / "encounters.txt").read_text(encoding="utf-8-sig").splitlines():
        if line.startswith("#") or not line.strip():
            continue
        m = re.match(r"\[(\d+)\]", line)
        if m:
            mid = int(m.group(1))
            loc = location_of(mid, maps, loc_names)
            area = maps.get(mid, {}).get("name", str(mid))
            continue
        if not line.startswith(" "):
            method = line.split(",")[0].strip()
            continue
        parts = [p.strip() for p in line.split(",")]
        key = species_key(parts[1], species)
        if loc is None or key is None:
            continue
        if parts[1] in species:
            key = parts[1]
        lo = int(parts[2])
        hi = int(parts[3]) if len(parts) > 3 and parts[3] else lo
        out[loc].append({"sp": key, "method": method, "min": lo, "max": hi,
                         "weight": int(parts[0]), "area": area})
    return out


def regular_trainers(pbs: Path, loc_names: set[str]) -> dict[str, list[dict]]:
    upper = {n.upper(): n for n in loc_names}
    out: dict[str, list[dict]] = defaultdict(list)
    section, started, cur = None, False, None
    lines = (pbs / "trainers.txt").read_text(encoding="utf-8-sig").splitlines()
    for line in lines:
        hm = re.match(r"# (.+)$", line)
        if hm and not line.startswith("#-") and "documentation" not in line:
            section = hm.group(1).strip()
            started = started or section == FIRST_REGULAR_SECTION
            continue
        if line.startswith("["):
            cur = None
            if not started or section in SKIP_TRAINER_SECTIONS:
                continue
            parts = line.strip("[]").split(",")
            if len(parts) > 2 and parts[2].strip() not in ("", "0"):
                continue  # rematch version
            loc = resolve_section(section, upper)
            if loc is None:
                continue
            cur = {"cls": parts[0], "name": parts[1], "levels": [], "party": []}
            out[loc].append(cur)
        elif cur is not None and line.startswith("Pokemon ="):
            sp, lvl = [p.strip() for p in line.split("=", 1)[1].split(",")[:2]]
            cur["party"].append(sp)
            cur["levels"].append(int(lvl))
    return out


def resolve_section(section: str, upper: dict[str, str]) -> str | None:
    s = re.sub(r"\s*\(.*?\)", "", section).split("/")[0].strip().upper()
    if s in upper:
        return upper[s]
    first = s.split()[0]
    for u, name in upper.items():
        if u.split()[0] == first and (u.endswith("CITY") or u.endswith("TOWN")):
            return name
    return None


def boss_trainers(wb, loc_names: set[str]) -> dict[str, list[dict]]:
    upper = {n.upper(): n for n in loc_names}
    out: dict[str, list[dict]] = defaultdict(list)
    for sheet, kind in BOSS_SHEETS.items():
        rows = [list(r) for r in wb[sheet].iter_rows(values_only=True)]
        for h, r in enumerate(rows):
            v = [c for c in r if c not in (None, "")]
            if len(v) != 1 or not isinstance(v[0], str):
                continue
            label = v[0]
            if not (label.startswith("Normal") or label.startswith("Post-Game")):
                continue
            if h + 5 >= len(rows):
                continue
            show, name_row, loc_row = rows[h + 3], rows[h + 4], rows[h + 5]
            party, levels = [], []
            for i, c in enumerate(show):
                if isinstance(c, str) and c.startswith("Lv. "):
                    levels.append(int(c[4:]))
                    party.append(show[i - 1])
            raw_loc = str(loc_row[0] or "").strip()
            loc = resolve_section(raw_loc, upper)
            if not levels or loc is None:
                continue
            out[loc].append({
                "cls": str(show[0] or ""), "name": str(name_row[0] or ""), "kind": kind,
                "where": raw_loc, "levels": levels, "party": party,
                "postgame": label.startswith("Post-Game"),
            })
    return out


GIFT_PATTERNS = [
    (r"pbAddPokemon(?:Silent)?\(\s*:(\w+)\s*,\s*(\d+)", "gift"),
    (r"pbAddForeignPokemon\(\s*:(\w+)\s*,\s*(\d+)", "gift"),
    (r"Pokemon\.new\(\s*:(\w+)\s*,\s*pbGetPokemon", "trade"),
    (r"Pokemon\.new\(\s*:(\w+)\s*,\s*(\d+)", "gift"),
    (r"pbWildBattle\(\s*:(\w+)\s*,\s*(\d+)", "static"),
    (r"WildBattle\.start\(\s*:(\w+)\s*,\s*(\d+)", "static"),
    (r"pkmn\s*=\s*:(\w+)\s*;\s*lvl\s*=\s*(\d+)", "static"),
]


def event_pokemon(events: dict, maps: dict, loc_names: set, species: dict) -> dict:
    out: dict[str, list[dict]] = defaultdict(list)
    seen = set()
    for s in events["scripts"]:
        text = s["s"].replace("\n", " ")
        for pat, kind in GIFT_PATTERNS:
            for m in re.finditer(pat, text):
                key = species_key(m.group(1), species)
                loc = location_of(s["map"], maps, loc_names)
                if key is None or loc is None:
                    continue
                dedupe = (loc, kind, key)
                if dedupe in seen:
                    continue
                seen.add(dedupe)
                level = int(m.group(2)) if m.lastindex and m.lastindex >= 2 else None
                out[loc].append({"sp": key, "kind": kind, "level": level,
                                 "area": maps[s["map"]]["name"]})
    # A gift script names the species in its own string; drop trades/gifts that
    # were also matched by a more specific pattern at the same spot.
    return out


def location_level(loc: dict) -> int | None:
    """Typical level met here: median of wild slot maxima and regular-trainer aces.

    Bosses are left out on purpose: they gate an area rather than describe it,
    and several are post-game rematches parked in early towns.
    """
    sample = [w["max"] for w in loc["wild"]]
    sample += [max(t["levels"]) for t in loc["trainers"] if t["levels"] and max(t["levels"]) >= MIN_REAL_LEVEL]
    if not sample:
        return None
    sample.sort()
    return sample[len(sample) // 2]


def display_names(pbs: Path, species: dict) -> dict[str, str]:
    """Internal symbol -> display name for items, moves, trainer classes, species."""
    names: dict[str, str] = {}
    for fname in ("items.txt", "moves.txt", "trainertypes.txt"):
        for line in (pbs / fname).read_text(encoding="utf-8-sig").splitlines():
            parts = line.split(",")
            if len(parts) > 2 and parts[0].strip().isdigit():
                names[parts[1].strip()] = parts[2].strip()
    names.update({k: v["name"] for k, v in species.items()})
    return names


FORM_SUFFIX = {"Alolan": "alola", "Galarian": "galar", "Hisuian": "hisui", "Paldean": "paldea"}


def chrooked_id(key: str, sp: dict) -> list[str]:
    """Candidate Canon dex ids for a game species key, best first."""
    base = re.sub(r"[^a-z0-9]", "", sp.get("base", key).lower())
    if "base" not in sp:
        return [base]
    form = re.search(r"\((.+)\)$", sp["name"])
    word = form.group(1).split()[0] if form else ""
    cands = [base + FORM_SUFFIX[word]] if word in FORM_SUFFIX else []
    if form:
        cands.append(base + re.sub(r"[^a-z0-9]", "", form.group(1).lower()))
    return cands + [base]


# The Canon dex splits some species into named forms only; these are the form a
# game's base entry (form 0) means when the forms differ in type.
DEFAULT_FORM = {"cherrim": "cherrimovercast", "meloetta": "meloettaaria", "oricorio": "oricoriobaile"}


def form_variant(key: str, sp: dict, canon: dict[str, list[str]]) -> str | None:
    """Fall back to a Canon dex form entry when the species has no plain id."""
    base = chrooked_id(key, sp)[-1]
    if base in DEFAULT_FORM:
        return DEFAULT_FORM[base]
    variants = sorted(c for c in canon if c.startswith(base) and canon[c])
    if variants and all(canon[v] == canon[variants[0]] for v in variants):
        return variants[0]
    return None


def resolve_chrooked_ids(species: dict, canon: dict[str, list[str]]) -> list[str]:
    """Stamp each species with its Canon dex id (or None); return unmatched keys."""
    unmatched = []
    for key, sp in species.items():
        hit = next((c for c in chrooked_id(key, sp) if c in canon), None) or form_variant(key, sp, canon)
        sp["chrooked_id"] = hit
        if hit is None:
            unmatched.append(key)
    return unmatched


def load_canon_ids(repo: Path) -> dict[str, list[str]]:
    """Canon dex ids -> base types (types only steer form-variant matching)."""
    snap = json.loads((repo / "ruleset/.base/1.11.2.json").read_text())
    canon = {cid: list(row.get("types") or []) for cid, row in snap["species"].items()}
    for path in (repo / "ruleset/species").glob("*.yaml"):
        canon.setdefault(path.stem, [])
    return canon


def referenced_species(locations: list[dict], species: dict) -> dict:
    keep: set[str] = set()
    stack = []
    for loc in locations:
        for w in loc["wild"]:
            stack.append(w["sp"])
        for g in loc["gifts"]:
            stack.append(g["sp"])
    while stack:
        k = stack.pop()
        if k in keep or k not in species:
            continue
        keep.add(k)
        stack.extend(t for t, _, _ in species[k]["evos"])
    out = {}
    for k in sorted(keep):
        sp = species[k]
        out[k] = {"name": sp["name"], "chrooked_id": sp["chrooked_id"],
                  "game_types": sp["types"],
                  "evos": [e for e in sp["evos"] if e[0] in species]}
    return out


def map_order(maps: dict, pts: dict) -> list[str]:
    """Docs-less fallback: town-map places in the engine's MapInfos order."""
    order: list[str] = []
    for _, m in sorted(maps.items(), key=lambda kv: (kv[1].get("order") or 0, kv[0])):
        if m["name"] in pts and m["name"] not in order:
            order.append(m["name"])
    return order


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{path}: not a PNG")
    return struct.unpack(">II", head[16:24])


def build(game_dir: Path, events_json: Path, docs: Path | None, title: str = GAME_TITLE) -> dict:
    pbs = game_dir / "PBS"
    events = json.loads(events_json.read_text())
    maps = load_maps(events)
    species = load_species(pbs)
    resolve_chrooked_ids(species, load_canon_ids(REPO))
    pts = town_points(pbs)
    wb = None
    if docs is not None:
        import openpyxl  # build-time only, and only with the docs workbook

        wb = openpyxl.load_workbook(docs, read_only=True, data_only=True)
    order = progression_order(wb, maps) if wb is not None else map_order(maps, pts)
    loc_names = set(order)
    wild = wild_encounters(pbs, maps, loc_names, species)
    trainers = regular_trainers(pbs, loc_names)
    bosses = boss_trainers(wb, loc_names) if wb is not None else {}
    gifts = event_pokemon(events, maps, loc_names, species)

    final = order.index(FINAL_STORY_LOCATION) if FINAL_STORY_LOCATION in order else len(order)
    locations = []
    for i, name in enumerate(order):
        loc = {
            "n": i + 1, "name": name, "pts": pts.get(name, []),
            "wild": wild.get(name, []), "trainers": trainers.get(name, []),
            "bosses": bosses.get(name, []), "gifts": gifts.get(name, []),
            "postgame": i > final,
        }
        loc["lvl"] = location_level(loc)
        for b in loc["bosses"]:
            b["late"] = b["postgame"] or (loc["lvl"] is not None and max(b["levels"]) - loc["lvl"] > LATE_BOSS_GAP)
        if loc["lvl"] is None:
            story = [max(b["levels"]) for b in loc["bosses"] if not b["late"]]
            loc["lvl"] = min(story) if story else None
        locations.append(loc)
    w, h = png_size(game_dir / REGION_IMAGE)
    return {
        "version": CONTRACT_VERSION,
        "game": title,
        "source": DOCS_SOURCE if wb is not None else GAME_SOURCE,
        "has_docs_order": wb is not None,
        "locations": locations,
        "species": referenced_species(locations, species),
        "names": display_names(pbs, species),
        "map": {"w": w, "h": h, "tile": TILE},
    }


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("game_dir", type=Path)
    ap.add_argument("events_json", type=Path)
    ap.add_argument("out_dir", type=Path)
    ap.add_argument("--docs", type=Path, default=None, help="community docs workbook (optional)")
    ap.add_argument("--game", default=GAME_TITLE, help="display title for the map header")
    args = ap.parse_args(argv)
    data = build(args.game_dir, args.events_json, args.docs, args.game)
    problems = validate(data)
    if problems:
        raise SystemExit("progression.json fails the Contract:\n  " + "\n  ".join(problems[:20]))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir / "progression.json"
    # Sorted keys + fixed separators: an unchanged game rebuilds byte-identical.
    out.write_text(json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n")
    shutil.copyfile(args.game_dir / REGION_IMAGE, args.out_dir / "region.png")
    locations = data["locations"]
    print(f"{len(locations)} locations, {len(data['species'])} species -> {out}")
    print("off the town map:", ", ".join(l["name"] for l in locations if not l["pts"]))
    shown = [k for k, sp in data["species"].items() if sp["chrooked_id"] is None]
    print(f"species without a chrooked_id: {len(shown)}", ", ".join(shown))


if __name__ == "__main__":
    main(sys.argv[1:])
