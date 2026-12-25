"""Score the v19 lab's self-test log against each mechanic's spec (Solar Eclipse, SE-6).

The harness (`chrooked_pokedex.behavior.harness verify`) scores an Essentials 21 target
from the log the v21 ports write, with checks generated against the target's names.
A v19 target runs those same v21 ports and the same v21 self-test (through the shim in
references/essentials19-harness/compat/), so it is scored the same way; only two of the
harness's lookups are v21-specific and are pointed at v19 here: the dialect test (v19's
flat-CSV PBS reads as 16.2) and the Resolution map (built from that CSV,
scripts/essentials19_behaviors.py).

Usage: python scripts/essentials19_score.py GAME_DIR MECHANIC...
Exit status: 0 when every mechanic passes.
"""

from __future__ import annotations

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import essentials19_behaviors  # noqa: E402
from chrooked_pokedex.behavior import harness  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    game, mechanics = argv[0], argv[1:]
    harness._is_v21 = lambda _target: True
    harness.build_resolution_map = essentials19_behaviors.resolution_map
    failed = 0
    for mechanic in mechanics:
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                rc = harness.main(["verify", mechanic, "--target", game])
        except SystemExit as exc:
            rc = 1
            out.write(f"{exc}\n")
        failed += rc != 0
        print(f"=== {mechanic}: {'PASS' if rc == 0 else 'FAIL'}")
        if rc != 0:
            print(out.getvalue().rstrip())
    print(f"{len(mechanics) - failed}/{len(mechanics)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
