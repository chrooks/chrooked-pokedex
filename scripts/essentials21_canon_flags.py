#!/usr/bin/env python3
"""Add the canon Wind and Slicing flags an Essentials 21 game's moves.txt lacks.

Pokémon Revival marks only 9 moves of each kind; Hurricane, Air Slash and others have
no flag, so Sharpness, Updraft or Wingspan ignore them. Canon is the committed base
snapshot. Only these two flags are added; no other field of a move is touched, which a
Target Override could not promise (a move Override restates the whole move).

Usage: essentials21_canon_flags.py GAME_DIR   (idempotent; run before apply)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = REPO_ROOT / "ruleset" / ".base" / "1.11.2.json"
FLAGS = {"wind": "Wind", "slicing": "Slicing"}


def canon_flags() -> dict[str, list[str]]:
    moves = json.loads(SNAPSHOT.read_text(encoding="utf-8"))["moves"]
    rows = moves if isinstance(moves, list) else moves.values()
    return {
        re.sub(r"[^A-Z0-9]", "", row["name"].upper()): wanted
        for row in rows
        if (wanted := [FLAGS[f] for f in row.get("flags") or [] if f in FLAGS])
    }


def add_flags(text: str, wanted: dict[str, list[str]]) -> tuple[str, list[str]]:
    """`text` with each listed section's missing flags appended, and what changed."""
    lines, changed, symbol = [], [], None
    for line in text.split("\n"):
        header = re.match(r"^\[(\w+)\]", line)
        if header:
            symbol = header.group(1)
        if line.startswith("Flags") and symbol in wanted:
            body = line.rstrip("\r")
            have = [f.strip() for f in body.partition("=")[2].split(",") if f.strip()]
            missing = [f for f in wanted[symbol] if f not in have]
            if missing:
                changed.append(symbol)
                line = f"Flags = {','.join(have + missing)}" + line[len(body):]
        lines.append(line)
    return "\n".join(lines), changed


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(sys.argv[1]) / "PBS" / "moves.txt"
    text, changed = add_flags(path.read_bytes().decode("utf-8"), canon_flags())
    if changed:
        path.write_bytes(text.encode("utf-8"))
    print(f"  flags added to {len(changed)} moves" + (f": {', '.join(changed)}" if changed else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
