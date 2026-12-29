"""Pacing: how strong the player's Pokémon are against what each Split throws at them.

A **Split** (CONTEXT.md) is the stretch of Steps that ends at a gym. For each Split this
module reads, from a progression map (`progression.json`):

* the level cap (the game's own per-badge cap, passed in),
* the regular-trainer aces (each regular trainer's highest-level Pokémon) and their
  median level, and the gym leader's ace,
* every form the player can have at the cap: anything obtainable (wild, gift, trade,
  static) by the end of the Split, evolved as far as the cap allows by level, or by an
  evolution stone once the stones are on sale.

The power score is `level × base stat total`, with the base stat total taken from the
**composed** species (base snapshot → Ruleset → Target Override), so it measures what
the player actually fights with. Abilities are ignored: many custom abilities are data
only on some Targets. A form is *flagged* when its score at the cap is at least
`threshold` times the Split's median regular-trainer ace score, measured against the
opposition **after** the proposed trainer shift (so a player-side fix is sized against
the opposition that will exist, not today's softer one).

Pure functions over plain data: no file I/O here. `scripts/progression/pacing_report.py`
owns reading the files and writing `pacing.json`.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import asdict, dataclass, field
from typing import Callable, Iterable, Mapping, Optional, Sequence

# Trainers below this ace level are placeholders (level-1 dummies), not opposition.
MIN_REAL_LEVEL = 3
# The opposition target: a Split's median regular-trainer ace within this many levels
# of its cap.
TRAINER_WINDOW = 3
# Essentials evolution methods that fire on level-up at a numeric level.
_LEVEL_METHODS = frozenset({
    "Ninjask", "Shedinja", "Silcoon", "Cascoon",
    "AttackGreater", "DefenseGreater", "AtkDefEqual",
})
# Evolution methods that use an item on the Pokémon.
_ITEM_METHODS = frozenset({"Item", "ItemMale", "ItemFemale"})

Evo = tuple[str, str, str]  # (target key, method, param) — the progression map's shape
BstLookup = Callable[[str], Optional[int]]


def is_level_method(method: str) -> bool:
    """True for a level-up evolution (`Level`, `LevelNight`, `Ninjask`, ...)."""
    return method.startswith("Level") or method in _LEVEL_METHODS


def is_stone(item: str) -> bool:
    """True for an evolution stone (`FIRESTONE`, `SHINYSTONE`, ...)."""
    return item.upper().endswith("STONE")


@dataclass(frozen=True)
class Ace:
    """One trainer's strongest Pokémon: highest level, then highest base stat total."""

    trainer: str
    location: str
    step: int
    level: int
    species: str
    bst: Optional[int]

    @property
    def score(self) -> Optional[int]:
        return None if self.bst is None else self.level * self.bst


@dataclass(frozen=True)
class SplitStats:
    """The opposition and the cap for one Split."""

    number: int  # Gym N Split
    first_step: int
    last_step: int
    cap: int
    gym: str
    gym_ace: Ace
    locations: tuple[str, ...]
    aces: tuple[Ace, ...]

    @property
    def trainer_median(self) -> float:
        levels = [a.level for a in self.aces]
        return float(statistics.median(levels)) if levels else 0.0

    @property
    def shift(self) -> int:
        """Levels to add so the median regular-trainer ace sits within the window.
        A Split with no regular trainers has nothing to shift."""
        if not self.aces:
            return 0
        return max(0, math.ceil(self.cap - TRAINER_WINDOW - self.trainer_median))

    def trainer_median_score(self, shift: int = 0) -> float:
        """Median ace score, with each ace raised by `shift` (never past the cap,
        never lowered) to project the opposition after the trainer edit."""
        scores = [
            shifted_level(a.level, shift, self.cap) * a.bst
            for a in self.aces if a.bst is not None
        ]
        return float(statistics.median(scores)) if scores else 0.0


def shifted_level(level: int, add: int, cap: int) -> int:
    """`level + add`, clamped to `cap`; a level already above the cap is left alone."""
    return max(level, min(level + add, cap))


def _ace(trainer: str, location: str, step: int, levels: Sequence[int],
         party: Sequence[str], bst: BstLookup) -> Ace:
    top = max(levels)
    candidates = [sp for sp, lv in zip(party, levels) if lv == top]
    species = max(candidates, key=lambda sp: bst(sp) or 0)
    return Ace(trainer, location, step, top, species, bst(species))


def splits(progression: Mapping, caps: Sequence[int], bst: BstLookup) -> tuple[SplitStats, ...]:
    """One SplitStats per first-arrival gym, in Step order.

    Gyms are bosses of kind "Gym" that are not `late` (rematches or later revisits)
    and not post-game. The Gym N Split covers the Steps after Gym N-1 through Gym N;
    its cap is `caps[N-1]` (the cap while holding N-1 badges).
    """
    locations = [loc for loc in progression["locations"] if not loc["postgame"]]
    gyms = [
        (loc["n"], boss)
        for loc in locations
        for boss in loc["bosses"]
        if boss["kind"] == "Gym" and not boss["late"] and not boss["postgame"]
    ]
    if len(gyms) > len(caps):
        raise ValueError(f"{len(gyms)} gyms but only {len(caps)} level caps")
    # A boss can also sit in a regular trainer section (Alice Mansion's Force and Girl);
    # it is not regular opposition, and the trainer edit protects it, so it is left out.
    boss_names = boss_trainer_names(progression)
    out: list[SplitStats] = []
    previous = 0
    for index, (step, boss) in enumerate(gyms):
        inside = [loc for loc in locations if previous < loc["n"] <= step]
        aces = tuple(
            _ace(t["name"], loc["name"], loc["n"], t["levels"], t["party"], bst)
            for loc in inside
            for t in loc["trainers"]
            if t["levels"] and max(t["levels"]) >= MIN_REAL_LEVEL and t["name"] not in boss_names
        )
        gym_ace = _ace(boss["name"], boss["where"], step, boss["levels"],
                       [_display_key(p, progression) for p in boss["party"]], bst)
        out.append(SplitStats(
            number=index + 1, first_step=previous + 1, last_step=step, cap=caps[index],
            gym=boss["name"], gym_ace=gym_ace,
            locations=tuple(dict.fromkeys(loc["name"] for loc in inside)), aces=aces,
        ))
        previous = step
    return tuple(out)


def boss_trainer_names(progression: Mapping) -> frozenset[str]:
    """Every boss name on the map (gyms, rivals, Team Sol, story bosses)."""
    return frozenset(boss["name"] for loc in progression["locations"] for boss in loc["bosses"])


def _display_key(display: str, progression: Mapping) -> str:
    """A boss party lists display names (`Milotic`); map one to its species key."""
    wanted = _norm(display)
    for key, sp in progression["species"].items():
        if _norm(sp["name"]) == wanted:
            return key
    return display.upper()


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


# --- the player side ---------------------------------------------------------


def first_obtainable(progression: Mapping) -> dict[str, tuple[int, str]]:
    """Species key → (Step, location) where it can first be caught or received."""
    first: dict[str, tuple[int, str]] = {}
    for loc in progression["locations"]:
        if loc["postgame"]:
            continue
        for key in [w["sp"] for w in loc["wild"]] + [g["sp"] for g in loc["gifts"]]:
            if key not in first or loc["n"] < first[key][0]:
                first[key] = (loc["n"], loc["name"])
    return first


def wild_steps(progression: Mapping, key: str) -> list[tuple[int, str]]:
    """Every (Step, location) where `key` appears in the wild, in Step order."""
    return sorted({
        (loc["n"], loc["name"])
        for loc in progression["locations"]
        if not loc["postgame"] and any(w["sp"] == key for w in loc["wild"])
    })


@dataclass(frozen=True)
class Reach:
    """A form the player can hold at a Split, and the last evolution that got it there."""

    form: str
    via: Optional[tuple[str, str, str]]  # (pre-evolution, method, param); None = as caught


def reachable_forms(start: str, evos: Mapping[str, Sequence[Evo]], cap: int,
                    stones_on_sale: bool) -> tuple[Reach, ...]:
    """The furthest forms `start` can become at `cap`: every reachable form with no
    further reachable evolution. Branching lines (Eevee) give one Reach per branch."""
    out: list[Reach] = []
    seen: set[str] = set()

    def walk(key: str, via: Optional[tuple[str, str, str]]) -> None:
        if key in seen:
            return
        seen.add(key)
        nexts = [
            (target, method, param) for target, method, param in evos.get(key, ())
            if _can_evolve(method, param, cap, stones_on_sale)
        ]
        if not nexts:
            out.append(Reach(key, via))
            return
        for target, method, param in nexts:
            walk(target, (key, method, param))

    walk(start, None)
    return tuple(out)


def _can_evolve(method: str, param: str, cap: int, stones_on_sale: bool) -> bool:
    if is_level_method(method):
        return param.isdigit() and int(param) <= cap
    if method in _ITEM_METHODS:
        return stones_on_sale and is_stone(param)
    return False


@dataclass(frozen=True)
class FormRow:
    """One form the player can hold in one Split, scored against that Split."""

    split: int
    form: str
    name: str
    bst: int
    score: int
    ratio_now: float  # vs today's median regular-trainer ace
    ratio: float  # vs the median ace after the trainer shift (the flag test)
    ratio_gym: float  # vs the gym leader's ace
    via: Optional[tuple[str, str, str]]
    sources: tuple[str, ...]  # species keys it is reachable from


def form_rows(progression: Mapping, split_stats: Sequence[SplitStats],
              evos: Mapping[str, Sequence[Evo]], bst: BstLookup,
              stones_from_step: int) -> tuple[FormRow, ...]:
    """Score every form reachable in every Split."""
    first = first_obtainable(progression)
    rows: list[FormRow] = []
    for split in split_stats:
        reach: dict[str, tuple[Optional[tuple[str, str, str]], list[str]]] = {}
        for key, (step, _) in sorted(first.items()):
            if step > split.last_step:
                continue
            for r in reachable_forms(key, evos, split.cap, split.last_step >= stones_from_step):
                via, sources = reach.setdefault(r.form, (r.via, []))
                sources.append(key)
        opposition = split.trainer_median_score(split.shift)
        current = split.trainer_median_score()
        gym = split.gym_ace.score or 0
        for form, (via, sources) in sorted(reach.items()):
            form_bst = bst(form)
            if form_bst is None:
                continue
            score = split.cap * form_bst
            rows.append(FormRow(
                split=split.number, form=form,
                name=progression["species"].get(form, {}).get("name", form),
                bst=form_bst, score=score,
                ratio_now=_ratio(score, current), ratio=_ratio(score, opposition),
                ratio_gym=_ratio(score, gym), via=via, sources=tuple(sources),
            ))
    return tuple(rows)


def _ratio(score: float, against: float) -> float:
    return round(score / against, 3) if against else 0.0


def calibrate(rows: Iterable[FormRow], anchors: Iterable[tuple[str, int]]) -> float:
    """The largest two-decimal threshold that still flags every (form, Split) anchor."""
    by_key = {(r.form, r.split): r for r in rows}
    ratios = []
    for form, split in anchors:
        if (form, split) not in by_key:
            raise ValueError(f"calibration anchor {form} is not reachable in the Gym {split} Split")
        ratios.append(by_key[(form, split)].ratio)
    return math.floor(min(ratios) * 100) / 100


@dataclass(frozen=True)
class Flag:
    """A form far stronger than its Split's opposition, with one proposed fix."""

    form: str
    name: str
    split: int  # the first Split it is flagged in
    splits: tuple[int, ...]  # every Split it is flagged in
    score: int
    ratio: float
    threshold: float
    lever: str


def flags(rows: Sequence[FormRow], threshold: float, split_stats: Sequence[SplitStats],
          progression: Mapping) -> tuple[Flag, ...]:
    """One Flag per form whose ratio meets the threshold, at its first flagged Split."""
    flagged = [r for r in rows if r.ratio >= threshold]
    by_split = {s.number: s for s in split_stats}
    out: list[Flag] = []
    for form in dict.fromkeys(r.form for r in flagged):
        mine = [r for r in flagged if r.form == form]
        row = min(mine, key=lambda r: r.split)
        out.append(Flag(
            form=form, name=row.name, split=row.split,
            splits=tuple(sorted(r.split for r in mine)), score=row.score, ratio=row.ratio,
            threshold=threshold,
            lever=propose_lever(row, threshold, by_split, rows, progression),
        ))
    return tuple(sorted(out, key=lambda f: (f.split, -f.ratio)))


def propose_lever(row: FormRow, threshold: float, by_split: Mapping[int, SplitStats],
                  rows: Sequence[FormRow], progression: Mapping) -> str:
    """The smallest-looking fix for one flagged form, as one line for review.

    In order: delay a level evolution past the cap (or swap a stone evolution for a
    level past the cap); move an early wild encounter to a later location whose Split
    does not flag it; otherwise cut base stats to just under the threshold.
    """
    split = by_split[row.split]
    if row.via is not None:
        pre, method, param = row.via
        pre_name = progression["species"].get(pre, {}).get("name", pre)
        if is_level_method(method):
            return (f"evolution level: {pre_name} → {row.name} at L{split.cap + 1} "
                    f"(now L{param}, Gym {row.split} cap {split.cap})")
        return (f"item-to-level swap: {pre_name} → {row.name} at L{split.cap + 1} "
                f"instead of {param}")
    flagged_in = {r.split for r in rows if r.form == row.form and r.ratio >= threshold}
    wild = wild_steps(progression, row.form)
    early = [(step, loc) for step, loc in wild if step <= split.last_step]
    if early and not _gifted_by(progression, row.form, split.last_step):
        for step, location in wild:
            later = _split_of(step, by_split)
            if later is not None and later.number > row.split and later.number not in flagged_in:
                origin = ", ".join(f"{loc} (Step {n})" for n, loc in early)
                return f"encounter move: {row.name} {origin} → {location} (Step {step})"
    ceiling = math.ceil(threshold * split.trainer_median_score(split.shift) / split.cap) - 1
    return f"stats: base stat total {row.bst} → {ceiling} (−{row.bst - ceiling})"


def _split_of(step: int, by_split: Mapping[int, SplitStats]) -> Optional[SplitStats]:
    return next((s for s in by_split.values() if s.first_step <= step <= s.last_step), None)


def _gifted_by(progression: Mapping, key: str, last_step: int) -> bool:
    """True when `key` is a gift, trade or static encounter by `last_step`: moving its
    wild slots would not take it out of the player's hands."""
    return any(
        g["sp"] == key
        for loc in progression["locations"]
        if not loc["postgame"] and loc["n"] <= last_step
        for g in loc["gifts"]
    )


# --- inputs from the Ruleset --------------------------------------------------


def composed_bst(ruleset, progression: Mapping) -> BstLookup:
    """Species key → base stat total of the composed species (base snapshot stats with
    the composed Ruleset's stat overrides on top), or None when it has no Canon match."""
    cache: dict[str, Optional[int]] = {}

    def lookup(key: str) -> Optional[int]:
        if key in cache:
            return cache[key]
        cid = progression["species"].get(key, {}).get("chrooked_id")
        stats: dict[str, int] = {}
        if cid:
            base = ruleset.base_species.get(cid) or {}
            stats.update(base.get("stats") or {})
            override = ruleset.species.get(cid)
            if override is not None and override.stats:
                stats.update(override.stats)
        cache[key] = sum(stats.values()) if len(stats) == 6 else None
        return cache[key]

    return lookup


def composed_evos(ruleset, progression: Mapping) -> dict[str, list[Evo]]:
    """The game's evolutions with the composed Ruleset's `evolution` overrides on top.

    A Ruleset species with `evolution: {from: X, method: {level: N}}` replaces the
    game's X → species edge (or adds it). Only `level` and `item` methods are read;
    any other override shape keeps the game's edge.
    """
    species = progression["species"]
    evos: dict[str, list[Evo]] = {k: [tuple(e) for e in sp["evos"]] for k, sp in species.items()}
    by_cid = {sp["chrooked_id"]: k for k, sp in species.items() if sp.get("chrooked_id")}
    by_name = {_norm(sp["name"]): k for k, sp in species.items()}
    for cid, override in ruleset.species.items():
        evo = override.evolution
        target = by_cid.get(cid)
        if evo is None or target is None or not evo.from_species:
            continue
        pre = by_cid.get(evo.from_species) or by_name.get(_norm(evo.from_species))
        method = dict(evo.method)
        if pre is None:
            continue
        if "level" in method:
            edge: Evo = (target, "Level", str(method["level"]))
        elif "item" in method:
            edge = (target, "Item", str(method["item"]).upper())
        else:
            continue
        evos[pre] = [e for e in evos.get(pre, []) if e[0] != target] + [edge]
    return evos


# --- the report -----------------------------------------------------------------


@dataclass(frozen=True)
class PacingReport:
    splits: tuple[SplitStats, ...]
    rows: tuple[FormRow, ...]
    threshold: float
    flags: tuple[Flag, ...]
    protected: tuple[str, ...] = field(default_factory=tuple)

    def to_json(self) -> dict:
        return {
            "threshold": self.threshold,
            "trainer_window": TRAINER_WINDOW,
            "splits": [
                {
                    "split": s.number, "steps": [s.first_step, s.last_step], "cap": s.cap,
                    "gym": s.gym, "gym_ace": asdict(s.gym_ace),
                    "trainer_median": s.trainer_median, "shift": s.shift,
                    "trainer_median_score": s.trainer_median_score(),
                    "trainer_median_score_after_shift": s.trainer_median_score(s.shift),
                    "locations": list(s.locations),
                }
                for s in self.splits
            ],
            "flagged": [asdict(f) for f in self.flags],
        }

    def trainer_levels_edit(self, regular_from: str) -> dict:
        """The `trainer_levels` block for `edits.yaml`: one shift per Split that needs
        one, plus the boss names that must never be shifted. `regular_from` is the
        Target's trainer-file header where regular trainers start."""
        return {
            "regular_from": regular_from,
            "protect": list(self.protected),
            "splits": [
                {"split": s.number, "add": s.shift, "cap": s.cap, "locations": list(s.locations)}
                for s in self.splits if s.shift > 0
            ],
        }


def report(progression: Mapping, ruleset, caps: Sequence[int], *, stones_from_step: int,
           threshold: Optional[float] = None,
           anchors: Iterable[tuple[str, int]] = ()) -> PacingReport:
    """Build the whole pacing report. With no `threshold`, calibrate one on `anchors`."""
    bst = composed_bst(ruleset, progression)
    split_stats = splits(progression, caps, bst)
    rows = form_rows(progression, split_stats, composed_evos(ruleset, progression), bst,
                     stones_from_step)
    if threshold is None:
        threshold = calibrate(rows, anchors)
    protected = tuple(sorted(boss_trainer_names(progression)))
    return PacingReport(split_stats, rows, threshold,
                        flags(rows, threshold, split_stats, progression), protected)
