"""Score the v19 lab's self-test log against each mechanic's spec (Solar Eclipse, SE-6).

The harness (`chrooked_pokedex.behavior.harness verify`) scores an Essentials 21 target
from the log the v21 ports write, with checks generated against the target's names.
A v19 target runs those same v21 ports and the same v21 self-test (through the shim in
references/essentials19-harness/compat/), so it is scored the same way; only two of the
harness's lookups are v21-specific and are pointed at v19 here: the dialect test (v19's
flat-CSV PBS reads as 16.2) and the Resolution map (built from that CSV,
scripts/essentials19_behaviors.py).

One measurement reads differently on v19: three hand ports (Corrosion, Gastric Snare,
Soul-Sight) log a type effectiveness `factor` as pbCalcTypeMod over
Effectiveness::NORMAL_EFFECTIVE_MULTIPLIER. v19's pbCalcTypeMod is a product on a scale
where neutral is 8 (Effectiveness::NORMAL_EFFECTIVE), and its per-type constant (what
the shim's NORMAL_EFFECTIVE_MULTIPLIER is, for the ports' per-type tests) is 2, so the
logged factor is 4 times the multiplier. Those lines are put back on v21's scale before
scoring; nothing else in the log is touched.

Usage: python scripts/essentials19_score.py GAME_DIR MECHANIC...
Exit status: 0 when every mechanic passes.
"""

from __future__ import annotations

import contextlib
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import essentials19_behaviors  # noqa: E402
from chrooked_pokedex.behavior import harness  # noqa: E402


# Mechanics whose ports log a type-effectiveness factor (see the module docstring).
TYPE_MOD_FACTOR = frozenset({"corrosion", "gastricsnare", "soulsight"})
# v19's product scale over its per-type constant: NORMAL_EFFECTIVE (8) / NORMAL_EFFECTIVE_ONE (2).
V19_FACTOR_SCALE = 4


def v21_scale(text: str, mechanic: str) -> str:
    """The log with `factor=` on a type-mod mechanic's check lines on v21's scale."""
    if mechanic not in TYPE_MOD_FACTOR:
        return text

    def line(m: re.Match) -> str:
        return re.sub(r"factor=(\d+(?:\.\d+)?)",
                      lambda f: f"factor={float(f.group(1)) / V19_FACTOR_SCALE:.2f}", m.group(0))

    return re.sub(rf"^\[chrooked:{mechanic}\] OBS case=check .*$", line, text, flags=re.M)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    game, mechanics = argv[0], argv[1:]
    harness._is_v21 = lambda _target: True
    harness.build_resolution_map = essentials19_behaviors.resolution_map
    parse = harness.parse_observations
    harness.parse_observations = lambda text, mechanic, *a, **k: parse(v21_scale(text, mechanic), mechanic, *a, **k)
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
