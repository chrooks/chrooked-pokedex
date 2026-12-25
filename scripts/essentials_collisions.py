#!/usr/bin/env python3
"""Report what an Essentials 21 (or v19 flat-CSV) fan game changed from canon: species and move data.

Canon is the committed base snapshot (ruleset/.base/1.11.2.json). For every species
(and matched form) the game ships, this lists changed typing, base stats, abilities
and level-up learnset; for every move, changed type, category, power, accuracy, PP
and priority. Each change is flagged when the Ruleset also sets that field, because
an apply overwrites the game's version there. Matching is by internal name, never
display name (fan games translate those). The game folder is only read.

The report says what differs; deciding what to keep is a design call, not this
script's.

Usage: essentials_collisions.py GAME_DIR [--limit N]   (N rows per section, 0 = all)
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from chrooked_pokedex.appliers.essentials.pbs_read import parse_sections
from chrooked_pokedex.appliers.essentials162.csv_io import split_columns

REPO_ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = REPO_ROOT / "ruleset" / ".base" / "1.11.2.json"
RULESET = REPO_ROOT / "ruleset"
DEFAULT_LIMIT = 10

# Essentials writes BaseStats as HP,Atk,Def,Spe,SpA,SpD: speed is fourth.
ESSENTIALS_STAT_ORDER = ("hp", "atk", "def", "spe", "spa", "spd")
STAT_LABELS = {"hp": "HP", "atk": "Atk", "def": "Def", "spa": "SpA", "spd": "SpD", "spe": "Spe"}
ABILITY_SLOTS = ("primary", "secondary", "hidden")
MOVE_FIELDS = ("type", "category", "power", "accuracy", "pp", "priority")
# Defaults GameData::Move applies when moves.txt leaves a key out (Essentials 21).
MOVE_DEFAULTS = {"Power": "0", "Accuracy": "100", "TotalPP": "5", "Priority": "0"}
# Essentials' Power for a move whose power is computed (1) or that calls another (0).
VARIABLE_POWER = frozenset({0, 1})
# Canon names a species' default form ("Darmanitan Standard"); the game names it bare.
DEFAULT_FORM_WORDS = frozenset({
    "STANDARD", "NORMAL", "ORDINARY", "INCARNATE", "ALTERED", "ARIA", "LAND", "PLANT",
    "REDSTRIPED", "MALE", "MIDDAY", "SOLO", "BAILE", "DISGUISED", "AMPED", "ICE",
    "ICEFACE", "FULLBELLY", "HERO", "ZERO", "SHIELD", "OVERCAST", "WEST", "RED",
    "MEADOW", "CONFINED", "TEALMASK", "FAMILYOFTHREE", "GREENPLUMAGE", "CHESTFORM",
    "CURLY", "TWOSEGMENT", "SINGLESTRIKE", "VANILLACREAM", "ACTIVE",
    # Essentials' form 0 for Pumpkaboo and Gourgeist is the Small size.
    "SMALL",
})


def norm(name: str) -> str:
    """The Essentials-style internal name for a display name, case-folded.

    Accents fold away (Flabébé -> FLABEBE) and the gender signs become Essentials'
    signs become the letters canon spells them with (Nidoran♀ -> NIDORANF).
    """
    name = name.replace("♀", "F").replace("♂", "M")
    folded = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", folded.upper())


# Essentials spells a few internal names its own way.
GAME_KEY_ALIASES = {"NIDORANFE": "NIDORANF", "NIDORANMA": "NIDORANM"}


def _tokens(name: str) -> set[str]:
    return {norm(t) for t in re.split(r"[\s\-_]+", name) if norm(t)}


@dataclass(frozen=True)
class Mon:
    key: str
    name: str
    types: tuple[str, ...]
    stats: dict[str, int]
    abilities: dict[str, str | None]
    learnset: frozenset[str]


@dataclass(frozen=True)
class SpeciesDiff:
    chrooked_id: str
    name: str
    game_key: str
    changes: dict[str, tuple[Any, Any]]
    bst: tuple[int, int]
    learnset: tuple[tuple[str, ...], tuple[str, ...]]  # (added, removed)
    ruleset_fields: frozenset[str]
    overlap: frozenset[str]


@dataclass(frozen=True)
class MoveDiff:
    chrooked_id: str
    name: str
    game_key: str
    changes: dict[str, tuple[Any, Any]]
    overlap: frozenset[str]


@dataclass(frozen=True)
class Report:
    species: list[SpeciesDiff]
    moves: list[MoveDiff]
    new_species: list[str]
    new_moves: list[str]
    unmatched_forms: list[str]
    unmatched_species: list[str]
    species_compared: int
    moves_compared: int


# --- reading the game -------------------------------------------------------------


def _read_pbs(game: Path, *names: str) -> list[tuple[str, dict[str, str]]]:
    """Sections of the first PBS file in `names` that exists (v21 name, then v19)."""
    path = next((game / "PBS" / n for n in names if (game / "PBS" / n).is_file()), None)
    if path is None:
        return []
    text = path.read_bytes().decode("utf-8-sig")
    return [(header, dict(reversed(fields))) for header, fields in parse_sections(text)]


def _v19_species(fields: dict[str, str]) -> dict[str, str]:
    """Rename v19 species keys (Type1/Type2, HiddenAbility) to their v21 spellings."""
    out = dict(fields)
    types = [fields[k] for k in ("Type1", "Type2") if fields.get(k)]
    if types and "Types" not in out:
        out["Types"] = ",".join(dict.fromkeys(types))
    if "HiddenAbility" in fields and "HiddenAbilities" not in out:
        out["HiddenAbilities"] = fields["HiddenAbility"]
    return out


def _species_sections(game: Path) -> list[tuple[str, dict[str, str]]]:
    """pokemon.txt keyed by internal name; v19's numeric `[N]` headers use InternalName."""
    rows = []
    for header, fields in _read_pbs(game, "pokemon.txt"):
        if header.strip().isdigit():
            rows.append((fields.get("InternalName", header).strip(), _v19_species(fields)))
        else:
            rows.append((header, fields))
    return rows


def _v19_moves(game: Path) -> list[tuple[str, dict[str, str]]]:
    """v19 / 16.2 flat-CSV moves.txt as v21-style fields.

    Columns: id, INTERNAL, name, function, power, TYPE, category, accuracy, pp, ...,
    priority (col 11).
    """
    path = game / "PBS" / "moves.txt"
    rows = []
    for line in path.read_bytes().decode("utf-8-sig").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        c = [x.strip() for x in split_columns(line)]
        if len(c) < 12 or not c[0].isdigit():
            continue
        rows.append((c[1], {"Type": c[5], "Category": c[6], "Power": c[4],
                            "Accuracy": c[7], "TotalPP": c[8], "Priority": c[11]}))
    return rows


def _split(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def _mon(key: str, fields: dict[str, str], base: Mon | None = None) -> Mon:
    types = tuple(_split(fields.get("Types"))) or (base.types if base else ())
    if "BaseStats" in fields:
        stats = dict(zip(ESSENTIALS_STAT_ORDER, (int(v) for v in _split(fields["BaseStats"]))))
    else:
        stats = dict(base.stats) if base else {}
    abilities = dict(base.abilities) if base else dict.fromkeys(ABILITY_SLOTS)
    if "Abilities" in fields:
        regular = _split(fields["Abilities"])
        abilities["primary"] = regular[0] if regular else None
        abilities["secondary"] = regular[1] if len(regular) > 1 else None
    if "HiddenAbilities" in fields:
        hidden = _split(fields["HiddenAbilities"])
        abilities["hidden"] = hidden[0] if hidden else None
    if "Moves" in fields:
        learnset = frozenset(_split(fields["Moves"])[1::2])
    else:
        learnset = base.learnset if base else frozenset()
    name = fields.get("FormName") or fields.get("Name") or ""
    return Mon(key, name, types, stats, abilities, learnset)


def read_species(game: Path) -> tuple[dict[str, Mon], dict[str, Mon]]:
    """Base species by internal name, and forms by `SPECIES,n`, forms inheriting."""
    bases = {h: _mon(h, f) for h, f in _species_sections(game)}
    forms: dict[str, Mon] = {}
    for header, fields in _read_pbs(game, "pokemon_forms.txt", "pokemonforms.txt"):
        species = header.split(",")[0].strip()
        if species in bases:
            key = header.replace(" ", "")
            forms[key] = _mon(key, _v19_species(fields), bases[species])
    return bases, forms


def read_moves(game: Path) -> dict[str, dict[str, Any]]:
    moves = {}
    sections = _read_pbs(game, "moves.txt") or _v19_moves(game)
    for header, fields in sections:
        f = {**MOVE_DEFAULTS, **fields}
        moves[header] = {
            "type": f.get("Type", "").upper(),
            "category": f.get("Category", "").lower(),
            "power": int(f["Power"]),
            "accuracy": int(f["Accuracy"]),
            "pp": int(f["TotalPP"]),
            "priority": int(f["Priority"]),
        }
    return moves


# --- reading the Ruleset ----------------------------------------------------------


def _ruleset_entries(ruleset: Path, kind: str) -> dict[str, dict[str, Any]]:
    folder = ruleset / kind
    entries = {}
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if isinstance(data, dict) and data.get("chrooked_id"):
            entries[data["chrooked_id"]] = data
    return entries


def _species_fields(entry: dict[str, Any]) -> frozenset[str]:
    fields = set()
    if "types" in entry:
        fields.add("types")
    fields |= {f"stats.{k}" for k in entry.get("stats") or {}}
    fields |= {f"abilities.{k}" for k in entry.get("abilities") or {}}
    if "learnset" in entry:
        fields.add("learnset")
    return frozenset(fields)


def _aliases(ruleset: Path) -> dict[str, str]:
    """norm(display name) -> the internal name a Ruleset entry pins with `aka.essentials`."""
    out = {}
    for kind in ("species", "moves", "abilities"):
        for entry in _ruleset_entries(ruleset, kind).values():
            pinned = (entry.get("aka") or {}).get("essentials")
            if pinned and entry.get("name"):
                out[norm(entry["name"])] = pinned
    return out


# --- matching and diffing ---------------------------------------------------------


def _match_species(
    canon: dict[str, dict], bases: dict[str, Mon], forms: dict[str, Mon], alias: dict[str, str]
) -> tuple[dict[str, str], list[str], list[str], list[str]]:
    """canon id -> game key, plus new-in-game species, unmatched forms, unmatched bases."""
    by_key: dict[str, str] = {}
    for cid, rec in canon.items():
        key = alias.get(norm(rec["name"]), norm(rec["name"]))
        by_key.setdefault(key, cid)

    matched: dict[str, str] = {}
    new, unmatched_bases = [], []
    for gkey in bases:
        key = GAME_KEY_ALIASES.get(gkey.upper(), gkey.upper())
        cid = by_key.get(key)
        if cid is None:
            fallback = [
                c for c, rec in canon.items()
                if norm(rec["name"]).startswith(key) and norm(rec["name"])[len(key):] in DEFAULT_FORM_WORDS
            ]
            cid = fallback[0] if len(fallback) == 1 else None
        if cid is None:
            (unmatched_bases if any(norm(r["name"]).startswith(key) for r in canon.values()) else new).append(gkey)
        else:
            matched[cid] = gkey

    unmatched_forms = []
    base_cid = {key: cid for cid, key in matched.items()}
    for fkey, mon in forms.items():
        species = fkey.split(",")[0]
        cb = base_cid.get(species)
        if cb is None:
            continue
        dex = canon[cb]["dex"]
        base_tokens = _tokens(canon[cb]["name"]) | {species.upper()}
        wanted = _tokens(mon.name)
        scored = []
        for cid, rec in canon.items():
            if rec["dex"] != dex or cid in matched:
                continue
            extra = _tokens(rec["name"]) - base_tokens
            score = len(wanted & extra)
            if score:
                # Tie-break: "Galar" beats "Galar Zen" when the rest is a default-form word.
                leftover_is_default = all(t in DEFAULT_FORM_WORDS for t in extra - wanted)
                scored.append((score, leftover_is_default, cid))
        scored.sort(reverse=True)
        if scored and (len(scored) == 1 or scored[0][:2] > scored[1][:2]):
            matched[scored[0][2]] = fkey
        else:
            unmatched_forms.append(f"{fkey} ({mon.name or 'no form name'})")
    return matched, new, unmatched_forms, unmatched_bases


def _title(internal: str) -> str:
    return internal.capitalize()


def _diff_mon(rec: dict, mon: Mon, alias: dict[str, str]) -> tuple[dict, tuple[int, int], tuple]:
    def key(name: str) -> str:
        return alias.get(norm(name), norm(name))

    changes: dict[str, tuple[Any, Any]] = {}
    canon_types = [t.upper() for t in rec["types"]]
    # The snapshot leaves some Fairy typings blank; a blank canon field is a gap, not a change.
    if canon_types and all(canon_types) and canon_types != [t.upper() for t in mon.types]:
        changes["types"] = ("/".join(rec["types"]), "/".join(_title(t) for t in mon.types))
    for stat in ESSENTIALS_STAT_ORDER:
        if mon.stats.get(stat) is not None and rec["stats"][stat] != mon.stats[stat]:
            changes[f"stats.{stat}"] = (rec["stats"][stat], mon.stats[stat])
    canon_abilities = dict(rec["abilities"])
    # Canon repeats a lone ability into the secondary slot (megas); Essentials leaves it empty.
    if canon_abilities.get("secondary") == canon_abilities.get("primary"):
        canon_abilities["secondary"] = None
    for slot in ABILITY_SLOTS:
        want = canon_abilities.get(slot)
        have = mon.abilities.get(slot)
        if (key(want) if want else None) == (have.upper() if have else None):
            continue
        if slot == "secondary" and want is None:
            # The snapshot drops many canon secondaries (Breloom's Poison Heal), so a
            # game "adding" one is reported apart, as a suspected snapshot gap.
            changes["gap.secondary"] = (None, have)
            continue
        changes[f"abilities.{slot}"] = (want, have)
    canon_moves = {key(row["move"]) for row in rec.get("learnset") or []}
    game_moves = {m.upper() for m in mon.learnset}
    added = tuple(sorted(game_moves - canon_moves))
    removed = tuple(sorted(canon_moves - game_moves))
    bst = (sum(rec["stats"].values()), sum(mon.stats.values()))
    return changes, bst, (added, removed)


def build_report(game: Path, canon: dict[str, Any], ruleset: Path) -> Report:
    alias = _aliases(ruleset)
    rs_species = _ruleset_entries(ruleset, "species")
    rs_moves = _ruleset_entries(ruleset, "moves")
    bases, forms = read_species(game)
    game_mons = {**bases, **forms}
    matched, new, unmatched_forms, unmatched_bases = _match_species(canon["species"], bases, forms, alias)

    species = []
    for cid, gkey in sorted(matched.items()):
        rec = canon["species"][cid]
        changes, bst, learnset = _diff_mon(rec, game_mons[gkey], alias)
        if not changes and not any(learnset):
            continue
        rs_fields = _species_fields(rs_species.get(cid, {}))
        touched = set(changes) | ({"learnset"} if any(learnset) else set())
        species.append(SpeciesDiff(cid, rec["name"], gkey, changes, bst, learnset,
                                   rs_fields, frozenset(touched & rs_fields)))

    game_moves = read_moves(game)
    canon_by_key = {alias.get(norm(m["name"]), norm(m["name"])): cid for cid, m in canon["moves"].items()}
    moves = []
    for gkey, have in sorted(game_moves.items()):
        cid = canon_by_key.get(gkey)
        if cid is None:
            continue
        rec = canon["moves"][cid]
        want = {"type": (rec.get("type") or "").upper(), "category": rec.get("category"),
                "power": rec.get("power") or 0, "accuracy": rec.get("accuracy") or 0,
                "pp": rec.get("pp"), "priority": rec.get("priority") or 0}
        if not want["type"]:
            del want["type"]  # snapshot gap (blank Fairy types), not a change
        if have["accuracy"] == 0 and rec.get("category") == "status" and rec.get("target") != "selected":
            del want["accuracy"]  # Essentials writes 0 for moves that never roll to hit
        if have["power"] in VARIABLE_POWER or want["power"] in VARIABLE_POWER:
            del want["power"]  # Essentials marks variable power with 1 (Crush Grip, Wring Out)
        changes = {f: (rec.get(f), _title(have[f]) if f == "type" else have[f])
                   for f in want if want[f] != have[f]}
        if changes:
            rs_fields = set(rs_moves.get(cid, {})) & set(MOVE_FIELDS)
            moves.append(MoveDiff(cid, rec["name"], gkey, changes, frozenset(set(changes) & rs_fields)))

    return Report(
        species=species,
        moves=moves,
        new_species=sorted(new),
        new_moves=sorted(k for k in game_moves if k not in canon_by_key),
        unmatched_forms=sorted(unmatched_forms),
        unmatched_species=sorted(unmatched_bases),
        species_compared=len(matched),
        moves_compared=sum(1 for k in game_moves if k in canon_by_key),
    )


# --- rendering --------------------------------------------------------------------


def _field_label(field: str) -> str:
    kind, _, sub = field.partition(".")
    if kind == "stats":
        return STAT_LABELS[sub]
    if kind == "abilities":
        return f"{sub} ability"
    return "typing" if kind == "types" else field


def _flag(overlap: frozenset[str], fields: list[str]) -> str:
    hit = [f for f in fields if f in overlap]
    return f" — ⚠ Ruleset also sets {', '.join(_field_label(f) for f in hit)}" if hit else ""


def _section(title: str, rows: list[str], limit: int) -> list[str]:
    out = [f"### {title} ({len(rows)})", ""]
    shown = rows if limit == 0 else rows[:limit]
    out += shown or ["- none"]
    if len(rows) > len(shown):
        out.append(f"- … {len(rows) - len(shown)} more not shown (`--limit 0` for all)")
    return out + [""]


def render(report: Report, limit: int = DEFAULT_LIMIT) -> str:
    def has(d: SpeciesDiff, prefix: str) -> list[str]:
        return [f for f in d.changes if f.startswith(prefix)]

    typing, stats, abilities, learnsets, gaps = [], [], [], [], []
    for d in report.species:
        head = f"- **{d.name}** (`{d.game_key}`): "
        if "types" in d.changes:
            a, b = d.changes["types"]
            typing.append(f"{head}{a} → {b}{_flag(d.overlap, ['types'])}")
        if fs := has(d, "stats."):
            parts = ", ".join(f"{_field_label(f)} {d.changes[f][0]} → {d.changes[f][1]}" for f in fs)
            stats.append(f"{head}{parts} (BST {d.bst[0]} → {d.bst[1]}){_flag(d.overlap, fs)}")
        if fs := has(d, "abilities."):
            parts = ", ".join(f"{f.split('.')[1]} {d.changes[f][0]} → {d.changes[f][1]}" for f in fs)
            abilities.append(f"{head}{parts}{_flag(d.overlap, fs)}")
        if "gap.secondary" in d.changes:
            gaps.append(f"- **{d.name}** (`{d.game_key}`): secondary {d.changes['gap.secondary'][1]}")
        added, removed = d.learnset
        if added or removed:
            def few(xs: tuple[str, ...]) -> str:
                return ", ".join(xs[:4]) + (" …" if len(xs) > 4 else "")
            learnsets.append(f"{head}+{len(added)} −{len(removed)}"
                             f"{' (+ ' + few(added) + ')' if added else ''}"
                             f"{' (− ' + few(removed) + ')' if removed else ''}"
                             f"{_flag(d.overlap, ['learnset'])}")
    move_rows = [
        f"- **{m.name}** (`{m.game_key}`): "
        + ", ".join(f"{f} {a} → {b}" for f, (a, b) in m.changes.items())
        + _flag(m.overlap, list(m.changes))
        for m in report.moves
    ]

    lines = [
        "## Canon diff: what the game changed",
        "",
        (f"Compared {report.species_compared} species and forms, {report.moves_compared} moves, "
         "against canon (base snapshot 1.11.2), by internal name."),
        "",
        ("Caveat: the snapshot takes the older branch of the base's generation switches "
         "(`P_UPDATED_TYPES`, `P_UPDATED_ABILITIES`, …), so a row where the game matches "
         "modern canon (Azumarill Water/Fairy) is a snapshot artifact, not a game edit."),
        "",
        "| Change | Count |",
        "|---|---|",
        f"| Typing | {len(typing)} |",
        f"| Base stats | {len(stats)} |",
        f"| Abilities | {len(abilities)} |",
        f"| Learnset | {len(learnsets)} |",
        f"| Move data | {len(move_rows)} |",
        f"| New species (not in canon) | {len(report.new_species)} |",
        f"| New moves (not in canon) | {len(report.new_moves)} |",
        f"| Forms not matched | {len(report.unmatched_forms) + len(report.unmatched_species)} |",
        f"| Secondary ability canon may lack (snapshot gap) | {len(gaps)} |",
        "",
        "⚠ marks a field the Ruleset also sets: apply overwrites the game's version there.",
        "",
    ]
    lines += _section("Typing", typing, limit)
    lines += _section("Base stats", stats, limit)
    lines += _section("Abilities", abilities, limit)
    lines += _section("Learnset", learnsets, limit)
    lines += _section("Move data", move_rows, limit)
    lines += _section("New species (absent from the snapshot)", [f"- `{k}`" for k in report.new_species], limit)
    lines += _section("New moves", [f"- `{k}`" for k in report.new_moves], limit)
    lines += _section("Forms not matched (compare by hand)",
                      [f"- `{k}`" for k in report.unmatched_forms + report.unmatched_species], limit)
    lines += _section("Secondary ability the snapshot may lack (check canon before treating as an edit)",
                      gaps, limit)
    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game", type=Path, help="the game folder (holds PBS/)")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="rows per section, 0 = all")
    args = parser.parse_args(argv)
    if not (args.game / "PBS" / "pokemon.txt").is_file():
        print(f"no PBS/pokemon.txt under {args.game}", file=sys.stderr)
        return 2
    canon = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    print(render(build_report(args.game, canon, RULESET), args.limit), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
