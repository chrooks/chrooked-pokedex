#!/usr/bin/env python3
"""Emit the canon diff as a /table spec: one row per changed field group, side by side.

Same data as essentials_collisions.py, shaped for scanning: Canon | the game | your
Ruleset, with a Clash column (the Ruleset also sets that field, so apply overwrites the
game). Feed the JSON to the /table skill's build-table.py for a sortable, filterable page.

Usage: essentials_collisions_table.py GAME_DIR [--title T] > spec.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import essentials_collisions as ec  # noqa: E402
from chrooked_pokedex.appliers.essentials162.csv_io import split_columns  # noqa: E402

NOT_SET = "· (game's)"
LEARNSET_PREVIEW = 6


def _display_names(game: Path, pbs: str) -> dict[str, str]:
    """INTERNAL -> display name from a flat-CSV or section PBS file."""
    path = game / "PBS" / pbs
    if not path.is_file():
        return {}
    text = path.read_bytes().decode("utf-8-sig")
    names = {h: dict(fs).get("Name", h) for h, fs in ec.parse_sections(text)}
    if names:
        return names
    for line in text.splitlines():
        c = [x.strip() for x in split_columns(line)]
        if len(c) > 2 and c[0].isdigit():
            names[c[1]] = c[2].strip('"')
    return names


def _same(a: str, b: str) -> bool:
    """Game and Ruleset agree: same text, or the same types in another order."""
    def norm(x: str) -> list[str]:
        return sorted(part.strip().lower() for part in x.replace("·", "/").split("/"))
    return a.split("  (BST")[0] == b or norm(a) == norm(b)


def _clash(clash: bool, game_v: str, rs_v: str) -> str:
    """Yes = apply overwrites the game; Same = it overwrites with the same value."""
    if not clash:
        return "No"
    return "Same" if _same(game_v, rs_v) else "Yes"


def _stat(d: dict, k: str) -> str:
    v = (d or {}).get(k)
    return str(v) if v is not None else "·"


def rows(game: Path) -> list[dict]:
    canon = json.loads(ec.SNAPSHOT.read_text(encoding="utf-8"))
    report = ec.build_report(game, canon, ec.RULESET)
    rs_species = ec._ruleset_entries(ec.RULESET, "species")
    rs_moves = ec._ruleset_entries(ec.RULESET, "moves")
    ability = _display_names(game, "abilities.txt")
    move = _display_names(game, "moves.txt")
    out = []

    def add(name, kind, canon_v, game_v, rs_v, clash, delta=None):
        out.append({"name": name, "kind": kind, "canon": canon_v, "game": game_v,
                    "ruleset": rs_v, "clash": _clash(clash, game_v, rs_v), "delta": delta})

    for d in report.species:
        rs = rs_species.get(d.chrooked_id, {})
        if "types" in d.changes:
            a, b = d.changes["types"]
            add(d.name, "Typing", a, b, "/".join(rs["types"]) if rs.get("types") else NOT_SET,
                "types" in d.overlap)
        stat_fields = [f for f in d.changes if f.startswith("stats.")]
        if stat_fields:
            keys = [f.split(".")[1] for f in stat_fields]
            label = [ec.STAT_LABELS[k] for k in keys]
            fmt = lambda vals: " · ".join(f"{l} {v}" for l, v in zip(label, vals))  # noqa: E731
            rs_stats = rs.get("stats") or {}
            add(d.name, "Base stats",
                fmt(d.changes[f][0] for f in stat_fields) + f"  (BST {d.bst[0]})",
                fmt(d.changes[f][1] for f in stat_fields) + f"  (BST {d.bst[1]})",
                fmt(_stat(rs_stats, k) for k in keys) if rs_stats else NOT_SET,
                any(f in d.overlap for f in stat_fields), d.bst[1] - d.bst[0])
        ab_fields = [f for f in d.changes if f.startswith("abilities.")]
        if ab_fields:
            slots = [f.split(".")[1] for f in ab_fields]
            rs_ab = rs.get("abilities") or {}
            add(d.name, "Abilities",
                " · ".join(f"{s}: {d.changes[f][0] or '—'}" for s, f in zip(slots, ab_fields)),
                " · ".join(f"{s}: {ability.get(d.changes[f][1], d.changes[f][1]) or '—'}"
                           for s, f in zip(slots, ab_fields)),
                " · ".join(f"{s}: {rs_ab.get(s, '·')}" for s in slots) if rs_ab else NOT_SET,
                any(f in d.overlap for f in ab_fields))
        added, removed = d.learnset
        if added or removed:
            few = lambda xs: ", ".join(move.get(x, x) for x in xs[:LEARNSET_PREVIEW]) + (  # noqa: E731
                f" +{len(xs) - LEARNSET_PREVIEW} more" if len(xs) > LEARNSET_PREVIEW else "")
            game_v = "; ".join(p for p in (f"adds {few(added)}" if added else "",
                                           f"drops {few(removed)}" if removed else "") if p)
            rs_v = f"own list ({len(rs['learnset'])} moves)" if rs.get("learnset") else NOT_SET
            add(d.name, "Learnset", "canon list", game_v, rs_v, "learnset" in d.overlap,
                len(added) - len(removed))
    for m in report.moves:
        rs = rs_moves.get(m.chrooked_id, {})
        fields = list(m.changes)
        add(m.name, "Move",
            " · ".join(f"{f} {m.changes[f][0]}" for f in fields),
            " · ".join(f"{f} {m.changes[f][1]}" for f in fields),
            " · ".join(f"{f} {rs.get(f, '·')}" for f in fields) if rs else NOT_SET,
            bool(m.overlap))
    return out


COLUMNS = [
    {"key": "name", "label": "Name", "type": "string"},
    {"key": "kind", "label": "Change", "type": "string"},
    {"key": "clash", "label": "Clash", "type": "string"},
    {"key": "canon", "label": "Canon", "type": "string"},
    {"key": "game", "label": "Game", "type": "string"},
    {"key": "ruleset", "label": "Your Ruleset", "type": "string"},
    {"key": "delta", "label": "Δ (BST / moves)", "type": "number"},
]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("game", type=Path)
    p.add_argument("--title", default="Canon diff")
    p.add_argument("--game-label", default="Game")
    args = p.parse_args(argv)
    cols = [dict(c, label=args.game_label) if c["key"] == "game" else c for c in COLUMNS]
    json.dump({"title": args.title, "columns": cols, "data": rows(args.game)}, sys.stdout,
              ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
