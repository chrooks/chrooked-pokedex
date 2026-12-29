"""Print a Target's pacing report and write its pacing.json.

Usage:
  uv run python scripts/progression/pacing_report.py SLUG
      [--progression PATH] [--out PATH] [--recalibrate] [--edits]

Reads `ruleset/targets/SLUG/progression/progression.json` (or `--progression`, e.g. a
map rebuilt from a lab copy) and `pacing.yaml` beside it, composes the Ruleset with the
SLUG Target Override, and prints per-Split opposition, the proposed trainer shift, and
every flagged form with one proposed lever. Writes `pacing.json` (default beside the
map in the ruleset; `--out` to write elsewhere). `--recalibrate` ignores the frozen
threshold and calibrates on the `calibrate_on` anchors. `--edits` also prints the
`trainer_levels` block for `edits.yaml`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.model.compose import compose_ruleset
from chrooked_pokedex.progression import pacing

REPO = Path(__file__).resolve().parents[2]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("slug")
    parser.add_argument("--progression", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--recalibrate", action="store_true")
    parser.add_argument("--edits", action="store_true")
    args = parser.parse_args(argv)

    ruleset_dir = REPO / "ruleset"
    folder = ruleset_dir / "targets" / args.slug / "progression"
    config = yaml.safe_load((folder / "pacing.yaml").read_text(encoding="utf-8"))
    progression = json.loads((args.progression or folder / "progression.json").read_text(encoding="utf-8"))
    ruleset = compose_ruleset(Ruleset.load(ruleset_dir), Ruleset.load_namespace(ruleset_dir, args.slug))
    anchors = [(a["form"], int(a["split"])) for a in config.get("calibrate_on") or []]

    report = pacing.report(
        progression, ruleset, config["level_caps"],
        stones_from_step=int(config["stones_from_step"]),
        threshold=None if args.recalibrate else config.get("threshold"),
        anchors=anchors,
    )
    print(render(report, anchors))
    if args.edits:
        print("\n## edits.yaml trainer_levels\n")
        print(yaml.safe_dump({"trainer_levels": report.trainer_levels_edit(config["trainer_regular_from"])},
                             sort_keys=False, allow_unicode=True, width=100))
    out = args.out or folder / "pacing.json"
    out.write_text(json.dumps(report.to_json(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nwrote {out}")
    return 0


def render(report: pacing.PacingReport, anchors: list[tuple[str, int]]) -> str:
    lines = [
        f"# Pacing — threshold {report.threshold} (score ÷ median trainer-ace score after shift)",
        "",
        "| Split | Steps | Cap | Trainer ace median | Shift | Median after | Gym ace |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in report.splits:
        after = sorted(pacing.shifted_level(a.level, s.shift, s.cap) for a in s.aces)
        median_after = (after[len(after) // 2] + after[(len(after) - 1) // 2]) / 2 if after else 0
        lines.append(
            f"| Gym {s.number} | {s.first_step}–{s.last_step} | {s.cap} | {s.trainer_median:g} | "
            f"+{s.shift} | {median_after:g} | {s.gym_ace.level} {s.gym_ace.species} ({s.gym}) |"
        )
    flagged = {(f.form, s) for f in report.flags for s in f.splits}
    missing = [f"{form} Gym {split}" for form, split in anchors if (form, split) not in flagged]
    anchor_line = ("Calibration anchors flagged: all" if not missing else
                   "Calibration anchors NOT flagged on this map: " + ", ".join(missing))
    lines += ["", anchor_line,
              "", f"## Flagged ({len(report.flags)})", "",
              "| Split | Form | Score | Ratio | Also flagged in | Proposed lever |", "|---|---|---|---|---|---|"]
    for f in report.flags:
        also = ", ".join(str(n) for n in f.splits if n != f.split) or "—"
        lines.append(f"| Gym {f.split} | {f.name} | {f.score} | {f.ratio} | {also} | {f.lever} |")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
