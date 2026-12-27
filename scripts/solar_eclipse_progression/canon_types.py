"""Dump Canon dex types (base snapshot + Ruleset Overrides) as {chrooked_id: [types]}.

Usage (from the repo root, in the project env):
  uv run python scripts/solar_eclipse_progression/canon_types.py OUT_JSON
"""

import json
import sys
from pathlib import Path

from chrooked_pokedex.model.ruleset import Ruleset

REPO = Path(__file__).resolve().parents[2]


def canon_types(ruleset_dir: Path) -> dict[str, list[str]]:
    rs = Ruleset.load(ruleset_dir)
    out = {cid: list(row.get("types") or []) for cid, row in rs.base_species.items()}
    for cid, sp in rs.species.items():
        if sp.types:
            out[cid] = list(sp.types)
    return out


if __name__ == "__main__":
    data = canon_types(REPO / "ruleset")
    Path(sys.argv[1]).write_text(json.dumps(data, sort_keys=True))
    print(f"{len(data)} canon species")
