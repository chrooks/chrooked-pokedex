"""Bake which species can learn which status moves in the official games (Gen 1-9).

The learnset builder offers a status move only when it fits the species (see
``learnset_skeleton.fitting_pool``); this is the canon half of that check. Source:
the per-game move lists shipped with the pinned pokeemerald-expansion base —
level-up, pre-evolution, TM, egg and tutor moves.

Run only when the base pin moves:

    python scripts/build_status_learners.py ~/projects/pokeemerald-expansion-1.11.2
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "chrooked_pokedex" / "web" / "status_learners.json"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def main(base: Path) -> None:
    snapshot = json.loads((ROOT / "ruleset" / ".base" / "1.11.2.json").read_text("utf-8"))
    status = {
        slug(move["aka"]["pokeemerald"].removeprefix("MOVE_")): cid
        for cid, move in snapshot["moves"].items() if move["category"] == "status"
    }
    learners: dict[str, set[str]] = {}
    files = sorted((base / "tools" / "learnset_helpers" / "porymoves_files").glob("*.json"))
    if not files:
        raise SystemExit(f"No move lists under {base}")
    for path in files:
        for species, sources in json.loads(path.read_text("utf-8")).items():
            known = learners.setdefault(slug(species), set())
            for rows in sources.values():
                for row in rows or ():
                    name = slug((row["Move"] if isinstance(row, dict) else row).removeprefix("MOVE_"))
                    if name in status:
                        known.add(status[name])
    lines = ",\n".join(
        f"{json.dumps(cid)}: {json.dumps(' '.join(sorted(moves)))}" for cid, moves in sorted(learners.items())
    )
    OUT.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    print(f"{len(learners)} species, {len(set().union(*learners.values()))} status moves → {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser())
