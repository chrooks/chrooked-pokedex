"""Deterministic learnset slot skeleton — code owns placement, the model owns picks.

The learnset suggestor used to hand the model a pool and prose rules, then warn
when the draft drifted (an 85BP move in a ≤60BP band shipped as a warning). This
module inverts that: it builds the slot list — levels, roles, band windows, and
the exact candidate moves per slot — from the species' types, stats, abilities
(via the ability-fuel table), and flavor types. The model only picks one move
per slot and writes the reasoning; ``validate_against_skeleton`` makes a
band/fuel violation impossible rather than warned-about.

Slot roles:
- ``kit``    — the L1 starting rows.
- ``reward`` — the L0 on-evolution reward (evolved forms only).
- ``fuel``   — moves a HARD ability-fuel entry demands (ability_fuel.json).
- ``stab``   — one rung of a STAB ladder (own types, plus ability-granted types:
  stab_grant boosters ARE STAB per Chris's ruling; an -ate grant draws its rungs
  from Normal moves via the entry's filter).
- ``flavor`` — coverage from the species' ``flavor_types`` (what the creature IS
  — a slug gets Water/Poison — never weakness-patching).
- ``status`` — utility rows at fixed levels.
- ``named``  — an exact move a fuel entry names (Moonlight, Toxic, Dream Eater).

Data sources: ``ability_fuel.json`` (the fuel table) and the ``coverage_bands``
table in ``learnset_rubric.json`` (band edges + level windows — shared with
scripts/move_coverage.py and scripts/stab_pacing.py so the three cannot drift).
Both are read fresh per call so edits apply without a restart.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Sequence

from ..model import power_mods

_HERE = Path(__file__).resolve().parent
_FUEL_PATH = _HERE / "ability_fuel.json"
_BAND_PATH = _HERE / "learnset_rubric.json"
_GRADE_PATH = _HERE / "utility_grades.json"
_LEARNERS_PATH = _HERE / "status_learners.json"  # scripts/build_status_learners.py

# The closed set of filter fields a fuel entry may use — validated by
# validate_fuel_table so a typo'd field fails loudly, not silently matches nothing.
FILTER_KEYS = frozenset({
    "move_type", "flags_any", "category", "attacking", "on_stat",
    "has_secondary", "effect_any", "power_max", "accuracy_max", "moves",
})
_SHAPES = frozenset({
    "ate", "flag_boost", "stab_grant", "secondary", "recoil", "multi_hit",
    "status_reward", "healing", "drain", "sleep_payoff", "low_bp",
    "inaccurate_ok", "weather_setter", "weather_rider", "terrain",
})

# Rung counts per ladder kind. Fuel outranks flavor: a dead ability is a bug,
# thin flavor is a missed touch — so trimming drops flavor first (see _PRIORITY).
# Both own-type ladders run ALL five bands (Chris's grid: L5 = primary's first
# rung, L9 = secondary's — a Steel line owes its Metal Claw-class starter too),
# PLUS a second ≤50BP rung in the teens (2026-08-26 ruling): the early levels
# are where the player spends the most game, so a type's STAB must not go
# silent from L9 to the 50-75BP rung in the twenties.
# The L1 kit starter is a weak NORMAL attack (Scratch/Tackle class), so it no
# longer collides with the primary ladder's ≤50BP rung.
_PRIMARY_RUNGS = 5
_SECONDARY_RUNGS = 5

# The L1 kit starter shortlist (2026-08-26 ruling): the physical side is the
# canon Tackle class; the special side is our special Tackle clone. The slot
# falls back to the old broad weak-attack search only when none of these are
# in the pool (the special clone predates nothing — until it is accepted and
# written, special attackers keep the fallback).
_KIT_STARTERS: dict[str, tuple[str, ...]] = {
    "physical": ("Tackle", "Pound", "Scratch"),
    "special": ("Flicker",),
}

# Signature / species-locked moves kept OUT of generated candidate lists — a
# specific mon's identity move, not generic fuel. The type-changing signatures
# (Judgment, Techno Blast, …) default to Normal, so they'd flood every -ate
# fuel slot. An explicit `moves` filter or the broad L0/kit lists still carry
# them. (Moved here from suggest.py so the slot builder and the ability
# shortlist share one set.)
SIGNATURE_MOVES: frozenset[str] = frozenset({
    # Added 2026-12-24 — Astral Barrage (Shadow Rider Calyrex) offered to Gengar;
    # Glacial Lance is its Ice Rider twin.
    "astral barrage", "glacial lance",
    # Added 2026-10-27 — offered as filler during the Hatterene, Naganadel and
    # Ferrothorn passes (Magearna, Latias, Galarian Slowbro, Necrozma, partner
    # Eevee, Tinkaton, Keldeo).
    "fleur cannon", "mist ball", "shell side arm", "photon geyser", "prismatic laser", "sparkly swirl", "gigaton hammer", "secret sword", "core enforcer", "eerie spell",
    # Added 2026-09-26 — Steam Eruption (Volcanion) offered to Milotic.
    "steam eruption",
    # Added 2026-09-25 — dropped as borrowed signatures during the Slaking,
    # Kommo-o, Dondozo, Rotom, Mr. Rime, Ceruledge/Armarouge, Lanturn and
    # Farfetch'd passes. Fishious Rend stays on Dondozo as a deliberate anchor.
    "last respects", "buzzy buzz", "meteor assault", "crush grip", "head charge", "hyper drill", "glaciate", "freezy frost", "lumina crash", "octazooka", "electro drift", "electro shot", "overdrive", "shadow bone", "kowtow cleave", "wicked blow", "psystrike", "psycho boost", "fiery dance", "triple arrows", "flying press", "headlong rush", "order up", "bitter blade", "fishious rend",
    # Added 2026-09-22 — dropped as borrowed signatures during the Serperior,
    # Cradily, Volcarona and Gourgeist passes. House rule: every signature move
    # replaced in a design goes on this list the same turn it is replaced.
    "apple acid", "grav apple", "malignant chain", "salt cure", "torch song",
    "magma storm", "spirit shackle", "bitter malice", "shadow force",
    "clanging scales", "dragon energy", "rage fist", "sparkling aria", "drum beating", "sappy seed", "searing shot", "thunderous kick", "aeroblast", "chatter", "spirit break", "magical torque", "barb barrage", "hydro steam", "origin pulse", "armor cannon",
    "judgment", "techno blast", "multi-attack", "tera blast", "tera starstorm",
    "blood moon", "revelation dance", "relic song", "moongeist beam",
    # Added 2026-09-20 — each of these was offered to a mon that does not own it
    # during one batch pass: Matcha Gotcha and Ivy Cudgel (Ogerpon) to
    # Scovillain, Seed Flare (Shaymin) to Hisuian Electrode, Wildbolt Storm
    # (Thundurus) to Electrode, Luster Purge (Latios) to Claydol, Sandsear Storm
    # (Landorus) to Camerupt. An explicit anchor still carries them, which is
    # how Camerupt keeps Sandsear Storm as a deliberate exception.
    "matcha gotcha", "ivy cudgel", "seed flare", "wildbolt storm",
    "luster purge", "sandsear storm", "chloroblast", "surging strikes",
    "sacred fire",  # Ho-Oh — offered to Incineroar in the same pass.
    # Starter ultimates: Hydro Cannon was offered to Masquerain and Blast Burn
    # to Camerupt, so the whole trio is guarded together.
    "hydro cannon", "blast burn", "frenzy plant",
    # The Forces of Nature quartet, completed: Wildbolt and Sandsear were already
    # here; Bleakwind (Tornadus) and Springtide (Enamorus) were offered to Mothim.
    "bleakwind storm", "springtide storm",
})


def is_battle_gimmick(row: dict[str, Any]) -> bool:
    """True for a Z-move or a Dynamax/G-Max move — never a level-up learnset row.

    Dynamax moves all carry effect ``max_move``; Max Guard hides behind
    ``protect``, so the name prefix catches it. Z-moves share no effect or flag —
    their only tell in the pool row is 1 PP. Struggle, Sketch, and Revival
    Blessing also carry 1 PP and ride along; none belongs in a generated
    learnset either (add Revival Blessing by hand if a species ever wants it).

    Applied once where the pool enters ``suggest_learnset``, so the prompt text,
    the slot skeleton, and the draft validator all see the same trimmed pool.
    """
    if (row.get("effect") or "") == "max_move":
        return True
    if (row.get("move") or "").startswith(("Max ", "G-Max ")):
        return True
    pp = row.get("pp")
    return isinstance(pp, int) and pp <= 1


_GRANTED_RUNGS = 3
_FLAVOR_RUNGS = 2
_DIRECTION_RUNGS = 3  # a type the user's direction names gets a real ladder
_STATUS_SLOTS = 4
# Chris's cadence ruling (2026-08-26, superseding 2026-08-07): L1 is the kit,
# the first rung lands at L5, and rows step 3-4 levels apart. The tail relaxes —
# no forced L70 payoff back-to-back with L69; the last position sits at L72.
# The grid IS the level plan; band windows steer WHICH position a rung takes.
_GRID: tuple[int, ...] = (
    5, 9, 12, 16, 19, 23, 26, 30, 33, 37,
    40, 44, 47, 51, 54, 58, 61, 65, 68, 72,
)
# Late-game BP floors, same ruling: an attacking row at L50+ carries ≥90BP,
# at L60+ ≥100BP. Enforced by candidate trim, like the pacing caps.
_LATE_BP_FLOORS: tuple[tuple[int, int], ...] = ((60, 100), (50, 90))
# Density target: the July 2026 audit put curated learnsets at median 21 rows.
# A skeleton landing under this widens with extra status slots and duplicate
# mid/late STAB rungs before giving up.
_TARGET_SLOTS = 20
_STATUS_EXTRA = 2  # widening may add at most this many status slots
# Weave pattern: every third grid position holds a status/utility row, the
# rest hold attacking rungs in ascending-band order.
_STATUS_EVERY = 3
_MAX_PROMPT_CANDIDATES = 14  # names shown per slot line; validation uses the full set

# Trim priority when the skeleton overflows LEARNSET_SIZE_MAX — higher drops first.
_PRIORITY = {
    "kit": 0, "reward": 0, "fuel": 0, "named": 0,
    "stab": 1, "status": 2, "flavor": 3,
}
# 3rd+ rung of non-primary OWN/granted ladders. Kept BELOW direction/flavor
# coverage (2026-08-26 Granbull ruling): trimming a STAB ladder's payoff rungs
# to keep a coverage ladder's 100BP rung stalled Ground at 60BP from L26 up.
_STAB_EXTRA_PRIORITY = 2
_WIDENER_PRIORITY = 4  # density-pad duplicate rungs — first attackers to trim
_FLAVOR_PRIORITY = 5


def _fuel_table() -> dict[str, Any]:
    """The ability-fuel table, read fresh so edits apply without a restart."""
    return json.loads(_FUEL_PATH.read_text("utf-8"))["abilities"]


def _rung_exclusions() -> frozenset[str]:
    """Chris's curated non-rung moves (Foul Play class), as slugs.

    Shared with scripts/move_coverage.py via the band Contract: these pass the
    mechanical filters but are too flavor- or effect-specific to serve as a
    generic STAB/flavor rung. Band rung candidates skip them; the L0 reward,
    kit, and fuel lists still may carry them.
    """
    data = json.loads(_BAND_PATH.read_text("utf-8"))["coverage_bands"]
    return frozenset(data.get("rung_exclusions") or ())


def _slug(name: str) -> str:
    """A move display name as its comparison slug (``Foul Play`` → ``foulplay``)."""
    return "".join(ch for ch in name.casefold() if ch.isalnum())


# Fixed two/three-hitters hide behind a plain effect; the description is the
# only tell (Double Kick "twice", Triple Dive "three times").
_TWO_HIT_RE = re.compile(r"\btwice\b|\btwo times\b", re.IGNORECASE)
_THREE_HIT_RE = re.compile(r"\bthree times\b", re.IGNORECASE)
_MULTI_HIT_AVG = 3.5  # 2-to-5 hit movers: avg of the hit range, per Chris
_TRIPLE_KICK_MULT = 6  # 1x+2x+3x ramp across three hits


def strike_multiplier(row: Mapping[str, Any]) -> float:
    """How many hits a move lands, for banding. 1 when it is a single hit.

    Read in order: the declared ``strike_count``, then the effect where the
    engine names it, then the description. The description is a LAST resort —
    it only works because canon dex text happens to say "twice", which is no
    use for a net-new move. A fixed multi-hitter we create should declare
    ``strike_count`` in its Ruleset YAML instead (Chris, 2026-09-02).
    """
    declared = row.get("strike_count")
    if isinstance(declared, int) and not isinstance(declared, bool) and declared > 1:
        return float(declared)
    effect = row.get("effect") or ""
    desc = row.get("description") or ""
    if effect == "multi_hit":
        return _MULTI_HIT_AVG
    if effect == "triple_kick":
        return float(_TRIPLE_KICK_MULT)
    if _THREE_HIT_RE.search(desc):
        return 3.0
    if _TWO_HIT_RE.search(desc):
        return 2.0
    return 1.0


def effective_power(row: dict[str, Any]) -> int | None:
    """A move's banding power: base power × hits × any ability boost.

    Multi-hit movers (Bullet Seed 25) list per-hit BP, so raw power banded
    them as starter-tier and they never surfaced as real rungs. Filters like
    ``power_max`` (Technician fuel) still read RAW power — the boost there is
    per hit by design; only band placement and pacing caps use this.

    Two fields may be precomputed on the row, because this function alone
    cannot see them:

    * ``strikes`` — the hit count. The move pool is deliberately compact and
      carries no description, so the regex fallback below never fires on a pool
      row; ``build_move_pool`` stamps the count from the merged entry, which
      does have one. Without it Twin Beam banded at 40 instead of 80 and landed
      as an early rung (2026-09-02).
    * ``power_mult`` — an ability boost from ``stamp_ability_power``, e.g.
      Sharpness making a 90 BP cut band as 117.
    """
    power = row.get("power")
    if not isinstance(power, int) or power <= 1:
        return power
    strikes = row.get("strikes")
    if not isinstance(strikes, (int, float)) or strikes <= 0:
        strikes = strike_multiplier(row)
    return round(power * strikes * (row.get("power_mult") or 1.0))


def stamp_ability_power(
    rows: Sequence[dict[str, Any]], abilities: Mapping[str, str] | None
) -> list[dict[str, Any]]:
    """Copies of `rows` carrying the species' ability boost as ``power_mult``.

    Stamped once per species so every ``effective_power`` call downstream bands
    against the boosted number without threading abilities through each one.
    Returns new dicts — rows are shared across species and must not be mutated.
    """
    owned = power_mods.slots(abilities)
    if not owned:
        return list(rows)
    out = []
    for row in rows:
        mult = power_mods.power_multiplier(owned, row.get("flags") or ())
        out.append({**row, "power_mult": mult} if mult != 1.0 else dict(row))
    return out


def _bands() -> list[dict[str, Any]]:
    """Coverage bands as [{label, lo_power, hi_power, window}], upper-inclusive."""
    edges = json.loads(_BAND_PATH.read_text("utf-8"))["coverage_bands"]["edges"]
    out = []
    for i, edge in enumerate(edges):
        hi = edges[i + 1]["min_power"] - 1 if i + 1 < len(edges) else 10_000
        out.append({
            "label": edge["label"],
            "lo_power": edge["min_power"],
            "hi_power": hi,
            "window": tuple(edge["window"]),
        })
    return out


def offensive_bias(stats: dict[str, Any]) -> str | None:
    """"physical" / "special" for a species leaning one way, else None (mixed)."""
    atk, spa = stats.get("atk"), stats.get("spa")
    if not isinstance(atk, int) or not isinstance(spa, int) or atk == spa:
        return None
    return "physical" if atk > spa else "special"



# --- utility classification and grading -------------------------------------
# A move is UTILITY when its damage is not the point. Two cases: a status move,
# and a damaging move whose damage is incidental to a guaranteed status effect
# (Nuzzle: 20 BP, 100% paralysis — Thunder Wave that happens to scratch).
# A utility move may never satisfy an attacking slot, however well its type and
# category match. Seating Nuzzle as a species' early Electric rung is what left
# Zebstrika with no attacking move between L5 and L23.
_UTILITY_BP_FLOOR = 40  # the Tackle/Pound starter-attack class


def is_utility_move(row: dict[str, Any]) -> bool:
    """True when this move is utility rather than an attacking rung."""
    if (row.get("category") or "").casefold() == "status":
        return True
    power = row.get("power")
    if not isinstance(power, int) or power >= _UTILITY_BP_FLOOR:
        return False
    return any(
        (e or {}).get("chance") == 100 for e in (row.get("additional_effects") or ())
    )


def _grade_table() -> dict[str, Any]:
    return json.loads(_GRADE_PATH.read_text("utf-8"))


def _spread_target(row: dict[str, Any]) -> bool:
    return (row.get("target") or "") in {
        "both", "foes_and_ally", "all_opposing", "all_battlers"
    }


def grade_utility(row: dict[str, Any], table: dict[str, Any] | None = None) -> tuple[float, str]:
    """(score, letter) for one utility move.

    score = payoff x reliability x (1 - immunity) x spread, where reliability is
    (accuracy/100) raised to ``accuracy_exponent`` — superlinear, because a
    missed status move wastes the whole turn. Every weight is a taste call and
    lives in utility_grades.json; nothing here is derived from first principles.
    """
    t = table or _grade_table()
    effect = (row.get("effect") or "").casefold()
    payoff = t["payoff"].get(effect, t["default_payoff"])

    acc = row.get("accuracy")
    # 0 / None means "never misses" (self-targeting boosts, hazards).
    reliability = 1.0 if not isinstance(acc, int) or acc <= 0 else (acc / 100.0) ** t["accuracy_exponent"]

    mid = (row.get("chrooked_id") or row.get("move") or "").casefold().replace(" ", "").replace("-", "")
    immunity = t["immunity"][t["immunity_by_move"].get(mid, "none")]

    spread = t["spread_bonus"] if _spread_target(row) else 1.0
    score = payoff * reliability * (1.0 - immunity) * spread
    for letter, floor in t["bands"]:
        if score >= floor:
            return score, letter
    return score, t["bands"][-1][0]


# Entry hazards must be earned: today's learnset or a request by name, nothing else.
# They outrank every other status move on paper, so an open list seated Stealth Rock
# on Espeon, Flareon, Glaceon, Umbreon and Gyarados (2026-12-25).
_HAZARDS = frozenset({"stealthrock", "spikes", "toxicspikes", "stickyweb"})
# The starting-kit filler every species may open with.
_ANYONE_STATUS = frozenset({"leer", "growl", "tailwhip"})
_SHARED_MIN_LEARNERS = 10  # species in status_learners.json, forms and pre-evos included


@lru_cache(maxsize=1)
def _status_learners() -> dict[str, frozenset[str]]:
    raw = json.loads(_LEARNERS_PATH.read_text("utf-8"))
    return {species: frozenset(moves.split()) for species, moves in raw.items()}


@lru_cache(maxsize=1)
def _shared_status() -> frozenset[str]:
    """Status moves enough species learn that they are nobody's signature."""
    counts = Counter(m for moves in _status_learners().values() for m in moves)
    return frozenset(m for m, n in counts.items() if n >= _SHARED_MIN_LEARNERS)


def _canon_status(entry: dict[str, Any]) -> frozenset[str] | None:
    """Status moves this species learns in the official games; None when unknown.

    A form the games lack reads as its closest named relative (darmanitangalarzen →
    darmanitangalar, mismagiusaevian → mismagius), and the pre-evolution counts too.
    """
    table = _status_learners()
    known: set[str] = set()
    for cid in (entry.get("chrooked_id"), (entry.get("evolution") or {}).get("from")):
        if not cid:
            continue
        key = cid if cid in table else max((k for k in table if cid.startswith(k)), key=len, default=None)
        known |= table.get(key, frozenset())
    return frozenset(known) or None


def fitting_pool(
    entry: dict[str, Any],
    move_pool: list[dict[str, Any]],
    all_abilities: list[dict[str, Any]],
    direction: str | None = None,
    anchors: list[str] | None = None,
) -> list[dict[str, Any]]:
    """The pool minus status moves that do not fit this species. Attacks all stay.

    A status move fits when it was asked for by name (anchor or direction), is in the
    current learnset, is learnable in the official games, shares a non-Normal type with
    the species (common moves only: Heal Order stays with Vespiquen), is named by one of its abilities' fuel entries, or is a custom move
    (canon says nothing about those). Hazards need one of the first two.
    """
    # ponytail: any mention counts, so "no Spikes" also allows Spikes; the model reads the words.
    asked = " ".join(re.sub(r"[^a-z0-9]+", " ", " | ".join([direction or "", *(anchors or ())]).casefold()).split())
    current = {str(r.get("move", "")).casefold() for r in entry.get("learnset") or ()}
    types = {t.casefold() for t in entry.get("types") or () if t} - {"normal"}
    canon = _canon_status(entry)
    fuel = [
        spec["filter"] for _name, spec in species_fuel(entry.get("abilities") or {}, all_abilities)
        if {"moves", "effect_any"} & set(spec.get("filter") or ())
    ]

    def fits(row: dict[str, Any]) -> bool:
        if (row.get("category") or "").casefold() != "status":
            return True
        name = str(row.get("move", "")).casefold()
        mid = re.sub(r"[^a-z0-9]", "", name)
        words = " ".join(re.sub(r"[^a-z0-9]+", " ", name).split())
        not_toxic = "(?<!toxic )" if mid == "spikes" else ""
        if name in current or re.search(rf"{not_toxic}\b{re.escape(words)}\b", asked):
            return True
        if mid in _HAZARDS:
            return False
        return (
            canon is None or mid in canon or row.get("chrooked_id") in canon
            or bool(row.get("custom")) or mid in _ANYONE_STATUS
            or ((row.get("type") or "").casefold() in types and mid in _shared_status())
            or any(_matches(row, f, None) for f in fuel)
        )

    return [row for row in move_pool if fits(row)]


def _matches(row: dict[str, Any], filt: dict[str, Any], bias: str | None) -> bool:
    """Does one pool row pass one fuel/slot filter?"""
    cat = (row.get("category") or "").casefold()
    if "moves" in filt:
        allowed = {m.casefold() for m in filt["moves"]}
        if (row.get("move") or "").casefold() not in allowed:
            return False
    if "move_type" in filt and (row.get("type") or "").casefold() != filt["move_type"].casefold():
        return False
    if "flags_any" in filt and not set(filt["flags_any"]) & set(row.get("flags") or ()):
        return False
    if "category" in filt and cat != filt["category"].casefold():
        return False
    if filt.get("attacking"):
        power = row.get("power")
        if cat == "status" or not isinstance(power, int) or power <= 1:
            return False
        # A 100%-status move is utility, never a ramp rung — see is_utility_move.
        if is_utility_move(row):
            return False
    if filt.get("on_stat") and bias and cat != bias:
        return False
    if filt.get("has_secondary") and not row.get("secondary"):
        return False
    if "effect_any" in filt and (row.get("effect") or "") not in set(filt["effect_any"]):
        return False
    if "power_max" in filt:
        power = row.get("power")
        if not isinstance(power, int) or power > filt["power_max"]:
            return False
    if "accuracy_max" in filt:
        acc = row.get("accuracy")
        if isinstance(acc, int) and acc > filt["accuracy_max"]:
            return False
    return True


def _select(
    pool: list[dict[str, Any]], filt: dict[str, Any], bias: str | None
) -> list[dict[str, Any]]:
    """Pool rows passing the filter; relaxes ``on_stat`` when it empties the set.

    Signature moves stay out unless the filter names them in ``moves`` — an
    explicit named list is a deliberate inclusion.
    """
    if "moves" not in filt:
        pool = [
            r for r in pool
            if (r.get("move") or "").casefold() not in SIGNATURE_MOVES
        ]
    rows = [r for r in pool if _matches(r, filt, bias)]
    if not rows and filt.get("on_stat"):
        relaxed = {k: v for k, v in filt.items() if k != "on_stat"}
        rows = [r for r in pool if _matches(r, relaxed, bias)]
    return rows


def _band_of(power: int, bands: list[dict[str, Any]]) -> dict[str, Any]:
    """The band a base power falls in (upper-inclusive edges)."""
    hit = bands[0]
    for band in bands:
        if power >= band["lo_power"]:
            hit = band
    return hit


def species_fuel(
    ability_slots: dict[str, Any], all_abilities: list[dict[str, Any]]
) -> list[tuple[str, dict[str, Any]]]:
    """The fuel-table entries for a species' current abilities, as (name, entry).

    Ability slots carry display names; the table keys chrooked_ids — the merged
    abilities pool provides the name→id bridge.
    """
    table = _fuel_table()
    by_name = {
        (a.get("name") or "").strip().casefold(): a
        for a in all_abilities
    }
    parts_by_id = {
        a.get("chrooked_id", ""): list(a.get("behaviors") or [])
        for a in all_abilities
    }
    out = []
    seen: set[str] = set()
    for slot in ("primary", "secondary", "hidden"):
        name = ability_slots.get(slot)
        if not name:
            continue
        entry = by_name.get(name.strip().casefold())
        aid = (entry or {}).get("chrooked_id", "")
        # A COMPOSED ability inherits its parts' fuel. Apex Predator is
        # [carnivore, strongjaw], so it demands exactly what Strong Jaw
        # demands — biting moves. Copying strongjaw's entry under a second key
        # would be one more thing to keep in step by hand, which is the drift
        # composition exists to remove.
        for source in ([aid] if aid in table else parts_by_id.get(aid) or [aid]):
            if source in table and source not in seen:
                seen.add(source)
                out.append((name, table[source]))
    return out


# The Leer/Growl class: what a freshly hatched or caught mon opens with.
_BASIC_KIT_STATUS = (
    "Leer", "Growl", "Tail Whip", "Harden", "Defense Curl", "Withdraw", "Sand Attack",
    "String Shot", "Baby-Doll Eyes", "Charm", "Tearful Look", "Play Nice", "Howl",
    "Focus Energy", "Smokescreen", "Sweet Scent", "Confuse Ray", "Supersonic",
    "Poison Gas", "Thunder Wave", "Mud Sport", "Water Sport", "Foresight", "Odor Sleuth",
    "Bide", "Splash", "Sing", "Yawn", "Astonish", "Rage",
)

def _seat_moves(wanted: list[list[str]]) -> dict[int, str]:
    """A different move for each slot: ``{slot index: move}``, earlier slots first.

    ``wanted`` lists each slot's moves, best first. Bipartite matching: a slot is left out
    only when no reshuffle of the seated ones frees a move for it."""
    holder: dict[str, int] = {}
    seated: dict[int, str] = {}

    def seat(index: int, seen: set[str]) -> bool:
        options = [m for m in wanted[index] if m.casefold() not in seen]
        for move in sorted(options, key=lambda m: m.casefold() in holder):  # a free move first
            key = move.casefold()
            if key in seen:
                continue
            seen.add(key)
            if key not in holder or seat(holder[key], seen):
                holder[key], seated[index] = index, move
                return True
        return False

    for index in range(len(wanted)):
        seat(index, set())
    return seated


def _reserve_lone_moves(slots: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Take a slot's only move off every other slot's list, until nothing changes.

    Offered in both, the model spends it in the wide slot and strands the narrow one."""
    while True:
        lone = {s["candidates"][0].casefold() for s in slots if len(s["candidates"]) == 1}
        trimmed = [
            s if len(s["candidates"]) == 1
            else {**s, "candidates": [c for c in s["candidates"] if c.casefold() not in lone]}
            for s in slots
        ]
        if trimmed == slots:
            return slots
        slots = trimmed


def build_skeleton(
    entry: dict[str, Any],
    all_abilities: list[dict[str, Any]],
    move_pool: list[dict[str, Any]],
    direction: str | None = None,
    anchors: list[str] | None = None,
) -> dict[str, Any]:
    """Build the slot skeleton for one species.

    Returns ``{"slots": [...], "leans": [...], "dropped": [...]}``. Each slot is
    ``{level, role, label, candidates, required}`` — candidates are exact pool
    move names; the model must pick one per slot. Leans are the soft-fuel
    directive lines; dropped records slots that did not survive, each tagged
    ``crowded: `` (another slot took the space — worth telling the author) or
    ``unfillable: `` (the pool had nothing — noise, and not the author's doing).

    ``direction`` is the user's free-text steer; any pool type it names grows a
    real coverage ladder — a redirect asking for "flying and grass coverage"
    must change the structure, not just the prose the model reads.

    ``anchors`` are moves the user demands by name. Each becomes its own
    single-candidate ``named`` slot, which the trim never drops and the
    collision guard reserves — the structural half of the mandate the rubric
    could only ask for in prose.
    """
    from .suggest import LEARNSET_SIZE_MAX  # constants only; no call cycle
    from .learnset_repair import house_rules  # data only; repair imports us too

    # House rules apply at the source: a banned move must never be a candidate
    # (Dark Void reached a rescue dog through the status slot, 2026-09-16), and a
    # protected move is offered only when the user anchored it by name.
    rules = house_rules()
    anchor_keys = {a.casefold() for a in (anchors or ())}
    banned = {m.casefold() for m in rules.get("banned_moves", ())}
    protected = {m.casefold() for m in rules.get("protected_moves", ())}
    move_pool = [
        r for r in move_pool
        if (k := str(r.get("move", "")).casefold()) in anchor_keys
        or (k not in banned and k not in protected)
    ]
    move_pool = fitting_pool(entry, move_pool, all_abilities, direction, anchors)

    bands = _bands()
    stats = entry.get("stats") or {}
    bias = offensive_bias(stats)
    types = [t for t in entry.get("types") or [] if t]
    fuel = species_fuel(entry.get("abilities") or {}, all_abilities)
    # Band against BOOSTED power for THIS species. Sharpness makes a 90 BP cut
    # land as 117, so its rung belongs in a later bracket than the printed
    # number implies. Stamped once here so every effective_power call below
    # sees it without threading abilities through each one (2026-09-02).
    move_pool = stamp_ability_power(move_pool, entry.get("abilities") or {})
    is_evolved = bool((entry.get("evolution") or {}).get("from"))
    # Moves any fuel entry's filter matches — starred in the prompt and sorted
    # first in rung candidate lists, so an ability-boosted 80BP pick is not
    # shadowed by a stronger unmarked one (2026-08-26 Granbull ruling: Play
    # Rough outshone Lovely Bite, the Strong Jaw STAB fang built for the slot).
    fuel_moves = {
        r["move"]
        for _name, spec in fuel
        if spec.get("filter")
        for r in _select(move_pool, spec["filter"], bias)
    }

    leans: list[str] = []
    dropped: list[str] = []
    # (priority, band|None, role, label, filter, required)
    specs: list[dict[str, Any]] = []

    def stab_filter(move_type: str) -> dict[str, Any]:
        return {"move_type": move_type, "attacking": True, "on_stat": True}

    # --- ladders: own types, then ability-granted (fuel first is about SLOT
    # trimming — _PRIORITY keeps fuel/named at 0 so flavor is squeezed out first.
    ladders: list[tuple[str, dict[str, Any], int, int]] = []  # (type, rung filter, rungs, prio)
    for i, t in enumerate(types):
        rungs = _PRIMARY_RUNGS if i == 0 else _SECONDARY_RUNGS
        ladders.append((t, stab_filter(t), rungs, _PRIORITY["stab"]))
    granted_types = {t.casefold() for t in types}
    laddered: set[str] = set()  # fuel entries that became a ladder
    for name, spec in fuel:
        for t in spec.get("stab_types") or []:
            if t.casefold() in granted_types:
                # Pixilate on a pure Fairy-type: the granted type IS an own
                # type, so no new ladder — but the entry's fuel demand (its
                # Normal moves) still applies via the fuel-slot branch below.
                continue
            granted_types.add(t.casefold())
            laddered.add(name)
            rung_filter = dict(spec["filter"]) if spec.get("filter") else stab_filter(t)
            ladders.append((t, rung_filter, _GRANTED_RUNGS, _PRIORITY["stab"]))
    # Direction-named coverage first (survives trimming longer than generic
    # flavor): any pool type the user's steer mentions grows a real ladder.
    pool_types = {r.get("type") for r in move_pool if r.get("type")}
    direction_words = (direction or "").casefold()
    # A direction naming a MOVE ("give it Fire Fang") is a mandate for that
    # move, not for Fire coverage — strip pool move names before type matching
    # so they cannot spawn phantom coverage ladders (2026-08-26 Granbull
    # ruling: "Fire Fang" in the steer grew a Fire ladder demanding a 100BP
    # payoff). A move named exactly after a type (Psychic) stays: that word
    # doubles as a type steer.
    type_names = {t.casefold() for t in pool_types}
    for r in move_pool:
        name = (r.get("move") or "").casefold()
        if name and name not in type_names and name in direction_words:
            direction_words = direction_words.replace(name, " ")
    for t in sorted(pool_types):
        if t.casefold() in granted_types or t.casefold() not in direction_words:
            continue
        granted_types.add(t.casefold())
        ladders.append((t, stab_filter(t), _DIRECTION_RUNGS, _PRIORITY["flavor"]))
    for t in entry.get("flavor_types") or []:
        if t.casefold() in granted_types:
            continue
        ladders.append((t, stab_filter(t), _FLAVOR_RUNGS, _FLAVOR_PRIORITY))

    for lad_i, (t, rung_filter, rungs, prio) in enumerate(ladders):
        is_flavor = prio in (_FLAVOR_PRIORITY, _PRIORITY["flavor"])
        role = "flavor" if is_flavor else "stab"
        # Flavor ladders climb the mid/late bands; STAB ladders climb from the
        # bottom. Rungs = one per band, taken from the top down for short ladders
        # so every ladder still reaches its payoff band.
        band_rows = (
            bands[1:1 + rungs] if is_flavor else bands[len(bands) - rungs:]
        )
        for rung_i, band in enumerate(band_rows):
            filt = dict(rung_filter)
            filt["_band"] = band
            extra = rung_i >= 2 and lad_i > 0 and not is_flavor
            specs.append({
                "priority": _STAB_EXTRA_PRIORITY if extra else prio,
                "band": band, "role": role,
                "label": f"{role.upper()} {t} rung ({band['label']}BP)",
                "filter": filt, "required": True,
            })
        if not is_flavor and rungs >= len(bands):
            # Own-type ladders get a SECOND ≤50BP rung in the teens — the
            # early game is where playtime concentrates, so a type's STAB
            # must not go silent between L9 and the 50-75BP rung in the 20s.
            filt = dict(rung_filter)
            filt["_band"] = bands[0]
            specs.append({
                "priority": prio, "band": bands[0], "role": role,
                "label": f"{role.upper()} {t} rung (≤{bands[0]['hi_power']}BP, "
                         "second early rung)",
                "filter": filt, "required": True, "early_extra": True,
            })

    # --- hard fuel without a granted ladder (flag boosters, sheer force, and
    # an -ate whose granted type collapsed into an own-type ladder above)
    for name, spec in fuel:
        if not spec.get("hard") or name in laddered:
            # stab-granting fuel already became a ladder; its named_moves still land.
            pass
        elif spec["shape"] == "status_reward":
            # Satisfied by the status slots below — mark them required instead.
            leans.append(f"{name}: rewards status moves — the STATUS slots are load-bearing.")
        else:
            cands = _select(move_pool, spec.get("filter") or {}, bias)
            cands.sort(key=lambda r: (effective_power(r) or 0, r["move"]))
            want = min(spec.get("min_moves", 1), len(cands)) if cands else 0
            if want < spec.get("min_moves", 1):
                dropped.append(
                    f"unfillable: {name}: pool has only {len(cands)} matching "
                    f"move(s) for its fuel requirement"
                )
            for i in range(want):
                chunk = cands[i * len(cands) // want:(i + 1) * len(cands) // want] or cands
                top_power = max((effective_power(r) or 0) for r in chunk)
                band = _band_of(max(top_power, 2), bands)
                note = f" — {spec['note']}" if spec.get("note") else ""
                specs.append({
                    "priority": _PRIORITY["fuel"], "band": band, "role": "fuel",
                    "label": f"FUEL for {name}{note}",
                    "filter": None, "candidates": [r["move"] for r in chunk],
                    "powers": {r["move"]: effective_power(r) for r in chunk},
                    "required": True,
                })
        for mv in spec.get("named_moves") or []:
            if any((r.get("move") or "").casefold() == mv.casefold() for r in move_pool):
                specs.append({
                    "priority": _PRIORITY["named"], "band": None, "role": "named",
                    "label": f"NAMED for {name}", "filter": None,
                    "candidates": [mv], "required": True,
                })
        if not spec.get("hard"):
            lean = spec.get("lean") or spec.get("note")
            if lean:
                leans.append(f"{name}: {lean}")

    # --- anchors: moves the user named outright. One single-candidate slot each,
    # emitted after fuel so they count toward _TARGET_SLOTS (suppressing density
    # padding) and sit ahead of status in the utility level walk. _PRIORITY
    # "named" is 0, so the trim pass never drops one. Band stays None on purpose:
    # the utility branch of _assign_levels skips _cap_and_floor_legal, so a
    # banded anchor whose lone candidate fails the pacing cap at every free
    # position would be dropped outright — a guaranteed anchor turned into a lost
    # one. Pacing-exempt and seated beats paced and missing.
    anchor_seen = {
        c.casefold()
        for s in specs
        if s["role"] == "named"
        for c in s["candidates"]
    }
    for raw in anchors or []:
        row = next(
            (r for r in move_pool if (r.get("move") or "").casefold() == str(raw).casefold()),
            None,
        )
        if row is None:
            continue  # boundary already rejects these; stay total if bypassed
        canon = row["move"]
        if canon.casefold() in anchor_seen:
            continue
        anchor_seen.add(canon.casefold())
        specs.append({
            "priority": _PRIORITY["named"], "band": None, "role": "named",
            "label": f"ANCHOR — the user named {canon}", "filter": None,
            "candidates": [canon], "required": True, "anchor": True,
            # Effective power rides along so _assign_levels can seat the anchor
            # where its punch belongs (a 40BP anchor at L47 was the miss).
            "powers": {canon: effective_power(row)},
        })

    # --- status slots
    # Status candidates are ranked by their utility grade, best first, and
    # anything under the floor is dropped — an F-grade status move should never
    # win a slot by accident. Ties keep alphabetical order so runs stay stable.
    _grades = _grade_table()
    _scored = [
        (grade_utility(r, _grades)[0], r["move"])
        for r in move_pool
        if (r.get("category") or "").casefold() == "status"
    ]
    status_moves = [
        m for _, m in sorted(
            (p for p in _scored if p[0] >= _grades["floor_score"]),
            key=lambda p: (-p[0], p[1]),
        )
    ]
    if not status_moves:  # a pool of only weak status moves still needs rows
        status_moves = sorted(m for _, m in _scored)
    for _ in range(min(_STATUS_SLOTS, len(status_moves))):
        specs.append({
            "priority": _PRIORITY["status"], "band": None, "role": "status",
            "label": "STATUS / utility", "filter": None,
            "candidates": status_moves, "required": True,
        })

    # --- kit + reward. The L1 kit is a weak NORMAL starter (Scratch/Tackle
    # class) plus a basic status row (Leer/Growl class) — the type ladders own
    # everything from L5 up, so the kit never collides with a rung.
    low_band = bands[0]
    # The starter slot is a fixed shortlist (Tackle class + the special clone),
    # sided by the offensive bias; the broad weak-attack search is only the
    # fallback for a pool missing all of them.
    starter_names = {
        n.casefold()
        for side, names in _KIT_STARTERS.items()
        if bias in (None, side)
        for n in names
    }
    kit_stab = [
        r for r in move_pool
        if (r.get("move") or "").casefold() in starter_names
    ] or [
        r for r in _select(
            move_pool,
            {"move_type": "Normal", "attacking": True, "on_stat": True},
            bias,
        )
        if isinstance(r.get("power"), int) and r["power"] <= low_band["hi_power"]
    ] or [
        r for r in _select(move_pool, {"attacking": True}, bias)
        if isinstance(r.get("power"), int) and r["power"] <= low_band["hi_power"]
    ]
    specs.append({
        "priority": _PRIORITY["kit"], "band": None, "role": "kit", "level": 1,
        "label": f"KIT — weak starter attack (≤{low_band['hi_power']}BP, Scratch/Tackle class)",
        "filter": None,
        "candidates": [r["move"] for r in kit_stab] or [r["move"] for r in move_pool],
        "required": True,
    })
    status_or_weak = sorted(
        r["move"] for r in move_pool
        if (r.get("category") or "").casefold() == "status"
        or (isinstance(r.get("power"), int) and 1 < r["power"] <= low_band["hi_power"])
    )
    # The starting-kit status slot is the Leer/Growl class only. An open list
    # seated Stealth Rock, Trick Room and Dark Void at L1 on the first batch.
    basic_keys = {m.casefold() for m in _BASIC_KIT_STATUS}
    basic_kit = [m for m in (status_moves or status_or_weak) if m.casefold() in basic_keys]
    specs.append({
        "priority": _PRIORITY["kit"], "band": None, "role": "kit", "level": 1,
        "label": "KIT — basic status (Leer/Growl class)", "filter": None,
        "candidates": basic_kit or status_moves or status_or_weak, "required": True,
    })
    if is_evolved:
        specs.append({
            "priority": _PRIORITY["reward"], "band": None, "role": "reward", "level": 0,
            "label": "L0 EVOLUTION REWARD — the line's signature payoff "
                     "([CUSTOM] moves are prime picks)",
            "filter": None, "candidates": [r["move"] for r in move_pool],
            "required": True,
        })

    # --- widening pass: a sparse skeleton (mono-type, thin ladders) reads as
    # "very little moves, very spaced out". Pad toward the density target with
    # extra status slots, then duplicate mid/late rungs of the own-type ladders.
    wideners: list[dict[str, Any]] = []
    if status_moves:
        for _ in range(_STATUS_EXTRA):
            wideners.append({
                "priority": _PRIORITY["status"], "band": None, "role": "status",
                "label": "STATUS / utility", "filter": None,
                "candidates": status_moves, "required": True,
            })
    for t in types:
        for band in reversed(bands[1:4]):  # 51-75 · 76-90 · 91-110, payoff first
            wideners.append({
                "priority": _WIDENER_PRIORITY, "band": band, "role": "stab",
                "label": f"STAB {t} rung ({band['label']}BP)",
                "filter": {**stab_filter(t), "_band": band}, "required": True,
            })
    while len(specs) < _TARGET_SLOTS and wideners:
        specs.append(wideners.pop(0))

    # --- resolve candidates for band rungs, drop unfillable slots
    resolved: list[dict[str, Any]] = []
    for spec in specs:
        if spec.get("candidates") is None:
            filt = dict(spec["filter"])
            band = filt.pop("_band")

            exclusions = _rung_exclusions()

            def in_band(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
                # Banding reads EFFECTIVE power (multi-hit = BP × avg hits),
                # so Bullet Seed-class movers surface as real mid rungs.
                return [
                    r for r in rows
                    if isinstance(effective_power(r), int)
                    and band["lo_power"] <= effective_power(r) <= band["hi_power"]
                    and _slug(r.get("move") or "") not in exclusions
                ]

            rows = in_band(_select(move_pool, filt, bias))
            if not rows and filt.get("on_stat"):
                # Relax AFTER the band cut, not before: a physical Bug species
                # whose only 91-110BP Bug move is special still deserves the
                # rung — the off-stat pick beats a hole in the ladder. The
                # July sweep found 273 rungs dropped to this ordering bug.
                relaxed = {k: v for k, v in filt.items() if k != "on_stat"}
                rows = in_band(_select(move_pool, relaxed, bias))
            if not rows:
                dropped.append(
                    f"unfillable: {spec['label']}: no pool move fits — slot dropped"
                )
                continue
            rows.sort(
                key=lambda r: (
                    r["move"] not in fuel_moves,
                    -(effective_power(r) or 0),
                    r["move"],
                )
            )
            spec = {
                **spec,
                "candidates": [r["move"] for r in rows],
                "powers": {r["move"]: effective_power(r) for r in rows},
            }
        resolved.append(spec)

    # Singleton-collision guard: a move a singleton slot claims outright is
    # struck from every other slot's list — two slots demanding the same lone
    # move would be unfillable under the repeat-move rule (one Twister cannot
    # fill both the kit and a rung). A slot emptied by the strike is dropped.
    # Anchors claim FIRST. The pass is otherwise first-come, and in a narrow pool
    # a generated rung whose candidate list collapsed to the same lone move would
    # take it and strike the anchor slot out of existence — the user's explicit
    # demand losing to a slot the code invented. Order the claim, not the output.
    claimed: set[str] = set()
    struck: set[int] = set()
    claim_order = sorted(
        range(len(resolved)), key=lambda i: 0 if resolved[i].get("anchor") else 1
    )
    for i in claim_order:
        spec = resolved[i]
        cands = spec["candidates"]
        if len(cands) == 1 and spec.get("level") != 0:
            key = cands[0].casefold()
            if key in claimed:  # two singletons want the same lone move
                dropped.append(
                    f"crowded: {spec['label']} lost its only candidate to "
                    "another slot that claimed the same move"
                )
                struck.add(i)
                continue
            claimed.add(key)
    survivors: list[dict[str, Any]] = [
        spec for i, spec in enumerate(resolved) if i not in struck
    ]
    resolved = []
    for spec in survivors:
        # The L0 reward is exempt from the claim-strike: the repeat rule allows
        # a move at L0 AND one non-zero level, so a singleton's claim must not
        # strike the reward list (Luster Cannon can be the L49 rung and the L0
        # reward at once).
        if spec.get("level") != 0 and len(spec["candidates"]) > 1:
            trimmed = [
                c for c in spec["candidates"] if c.casefold() not in claimed
            ]
            if not trimmed:
                # Keeping the claimed moves would let a fill here starve the
                # singleton slot — drop this slot instead (tiny-pool case only).
                dropped.append(
                    f"crowded: {spec['label']} lost every candidate to slots "
                    "that claimed those moves outright"
                )
                continue
            spec = {**spec, "candidates": trimmed}
        resolved.append(spec)

    # --- trim to size: the grid holds len(_GRID) non-pinned rows, and the
    # overall cap still applies (drop highest priority number, last-added first)
    pinned = sum(1 for s in resolved if s.get("level") is not None)
    cap = min(LEARNSET_SIZE_MAX, pinned + len(_GRID))
    while len(resolved) > cap:
        victim = max(
            reversed(resolved),
            key=lambda s: (s["priority"], resolved.index(s)),
        )
        if victim["priority"] == 0:
            break  # never trim kit/reward/fuel/named below the cap
        dropped.append(
            f"crowded: {victim['label']} was trimmed — the learnset ran out of "
            "room before this slot"
        )
        resolved.remove(victim)

    empty = _assign_levels(resolved)
    for spec in empty:
        dropped.append(
            f"unfillable: {spec['label']}: no candidate satisfies the pacing "
            "cap and late-game BP floor at its grid level — slot dropped"
        )
        resolved.remove(spec)
    # AFTER level assignment and pacing narrowed the lists, check that every slot can
    # hold a different move; the first pass ran on wider sets and only sees lone
    # candidates. Two rungs collapsed onto Confusion (Alakazam), and Kricketune's
    # last Punk Rock slot wanted a move that slots with two options also needed: no
    # draft could ever pass. Anchors claim first, spare fuel last.
    levelled = sorted(
        (s for s in resolved if s.get("level") != 0),
        key=lambda s: (0 if s.get("anchor") else 1, s["role"] == "fuel"),
    )
    seated = _seat_moves([s["candidates"] for s in levelled])
    dropped += [
        f"crowded: {spec['label']} lost its only candidate to another slot that claimed the same move"
        for index, spec in enumerate(levelled) if index not in seated
    ]
    resolved = [s for s in resolved if s.get("level") == 0] + _reserve_lone_moves(
        [s for index, s in enumerate(levelled) if index in seated])

    resolved.sort(key=lambda s: (s["level"], s["role"] != "kit", s["label"]))
    slots = [
        {
            **{k: s[k] for k in ("level", "role", "label", "candidates", "required")},
            "fuel": [c for c in s["candidates"] if c in fuel_moves],
        }
        for s in resolved
    ]
    return {"slots": slots, "leans": leans, "dropped": dropped}


def _pacing_bands() -> list[dict[str, Any]]:
    """The level→BP pacing table (the UI badge source), read fresh."""
    return json.loads(_BAND_PATH.read_text("utf-8"))["bands"]


def _pacing_allows(level: int, power: int, pacing: list[dict[str, Any]]) -> bool:
    """True when a move of ``power`` at ``level`` draws no pacing badge.

    Mirrors the advisory check in suggest.py: the FIRST pacing band containing
    the level decides, and a band with no ``bp_max`` allows anything.
    """
    band = next(
        (b for b in pacing if b["level_min"] <= level <= b["level_max"]), None
    )
    cap = band.get("bp_max") if band else None
    return cap is None or power <= cap


def _cap_and_floor_legal(
    spec: dict[str, Any],
    powers: dict[str, Any],
    level: int,
    pacing: list[dict[str, Any]],
) -> list[str]:
    """Candidates whose BP fits the pacing cap AND late-game floor at ``level``."""
    floor = next((bp for lvl, bp in _LATE_BP_FLOORS if level >= lvl), 0)
    return [
        c for c in spec["candidates"]
        if not isinstance(powers.get(c), int) or powers[c] <= 1
        or (_pacing_allows(level, powers[c], pacing) and powers[c] >= floor)
    ]


def _assign_levels(specs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Weave every non-pinned slot onto the fixed 3-4-level grid, in place.

    Chris's cadence: L1 is the kit, the first rung lands at L5, and rows step
    3-4 levels apart (see _GRID). Attacking slots take grid positions in
    ascending-band order (primary's first rung at L5, the secondary's next),
    each PREFERRING a position inside its band's level window (the coverage
    Contract) so rungs land where the band plan says they belong instead of
    front-loading. At each assigned level the candidate list trims to what
    the level→BP pacing cap AND the late-game floors (≥90BP at L50+, ≥100BP
    at L60+) allow, so the workbench badge cannot fire whatever the model
    picks. Returns slots left with NO legal candidate (caller drops them).
    """
    pacing = _pacing_bands()
    attacking: list[dict[str, Any]] = []
    utility: list[dict[str, Any]] = []
    for spec in specs:
        if spec.get("level") is not None:
            continue
        if spec.get("band"):
            attacking.append(spec)
        else:
            utility.append(spec)
    # Ascending bands; within a band the least-trimmable slot (primary STAB,
    # fuel) goes first so it gets the earlier grid step. Stable on insert
    # order, which already runs primary → secondary → granted → flavor.
    # The second early ≤50 rungs sort AFTER both first rungs so the opening
    # keeps its primary-at-L5 / secondary-next shape.
    attacking.sort(
        key=lambda s: (s["band"]["lo_power"], bool(s.get("early_extra")))
    )

    # Each attacking slot prefers the earliest free grid position INSIDE its
    # band's window that keeps the WHOLE candidate list; failing that, the
    # best (in-window, full-list, most-survivors) position anywhere. Plain
    # earliest-any starved lists — a 91-110 rung grabbed L49 (cap 99) and
    # lost Earthquake to keep only its 95BP sibling. Utility rows then fill
    # the holes the attack ladder leaves, sprinkling them through the list.
    free = list(_GRID)
    empty: list[dict[str, Any]] = []
    for spec in attacking:
        powers = spec["powers"]
        window_lo, window_hi = spec["band"].get("window") or (1, 100)
        best_pos: int | None = None
        best_legal: list[str] = []
        best_key = (-1, -1, -1)
        for position in free:
            legal = _cap_and_floor_legal(spec, powers, position, pacing)
            if not legal:
                continue
            in_window = window_lo <= position <= window_hi
            full = len(legal) == len(spec["candidates"])
            if in_window and full:
                best_pos, best_legal = position, legal
                break
            key = (int(in_window), int(full), len(legal))
            if key > best_key:
                best_key, best_pos, best_legal = key, position, legal
        if best_pos is None:
            empty.append(spec)
        else:
            spec["level"] = best_pos
            spec["candidates"] = best_legal
            free.remove(best_pos)
    # Band-less slots seat power-aware, not first-come: a powered slot (an
    # anchor's lone move) prefers the free grid position whose pacing cap,
    # late-game floor, and band window fit its effective power — a 40BP anchor
    # at L47 or a status move as the L72 capstone was exactly the miss. The
    # never-drop guarantee holds: with no fitting position it takes the best
    # free one anyway. Pure status slots then fill the leftovers in order.
    bands = _bands()
    powered = [
        s for s in utility
        if any(isinstance(p, int) and p > 1 for p in (s.get("powers") or {}).values())
    ]
    plain = [s for s in utility if not any(s is p for p in powered)]
    for spec in powered:
        powers = spec["powers"]
        power = max(p for p in powers.values() if isinstance(p, int))
        window_lo, window_hi = _band_of(power, bands).get("window") or (1, 100)
        best_pos: int | None = None
        best_fit = (-1, -1, -_GRID[-1] - 1)
        for position in free:
            legal = bool(_cap_and_floor_legal(spec, powers, position, pacing))
            in_window = window_lo <= position <= window_hi
            fit = (int(legal), int(in_window), -position)
            if fit > best_fit:
                best_fit, best_pos = fit, position
        if best_pos is None:
            empty.append(spec)
            continue
        spec["level"] = best_pos
        free.remove(best_pos)
    for spec in plain:
        if free:
            spec["level"] = free.pop(0)
        else:
            empty.append(spec)

    # dedupe (kit L1 pair and the L0 reward stay put; unplaced slots are the
    # caller's to drop)
    taken: set[int] = set()
    placed = [s for s in specs if s.get("level") is not None]
    for spec in sorted(placed, key=lambda s: s["level"]):
        if spec["level"] <= 1:
            continue
        level = spec["level"]
        while level in taken:
            level += 1
        spec["level"] = min(level, 75)
        while spec["level"] in taken:  # clamped collision walks back down
            spec["level"] -= 1
        taken.add(spec["level"])
    return empty


def format_skeleton(skeleton: dict[str, Any]) -> str:
    """The skeleton as the prompt block the model fills in."""
    lines = [
        "SLOT SKELETON — the learnset's structure is FIXED. Produce EXACTLY one "
        "row per slot below, at the stated level, choosing a move from that "
        "slot's allowed list. No other rows, no other levels. Every pick must "
        "be a DIFFERENT move — a repeated move is dropped and its slot fails; "
        "in particular each STATUS slot needs its own distinct status move. "
        "Sole exception: the L0 reward move may also appear once at a later "
        "level. A candidate marked * is ability fuel — an ability of this "
        "species boosts or demands it, so its real output beats its listed BP; "
        "prefer a *-marked candidate over a stronger unmarked one unless the "
        "reasoning states why not.",
    ]
    for slot in skeleton["slots"]:
        cands = slot["candidates"]
        marks = set(slot.get("fuel") or ())
        shown = ", ".join(
            f"{c}*" if c in marks else c for c in cands[:_MAX_PROMPT_CANDIDATES]
        )
        overflow = len(cands) - _MAX_PROMPT_CANDIDATES
        more = f" (+{overflow} more in the pool)" if overflow > 0 else ""
        if slot["role"] == "status" and len(cands) > _MAX_PROMPT_CANDIDATES:
            shown, more = "any move on the STATUS MOVES THAT FIT list below", ""
        if slot["role"] == "reward":
            shown, more = "any pool attack worthy of the slot, or a status move that fits", ""
        lines.append(f"- L{slot['level']} · {slot['label']} → pick one of: {shown}{more}")
    fitting = next((s["candidates"] for s in skeleton["slots"] if s["role"] == "status"), [])
    if fitting:
        lines.append(
            "STATUS MOVES THAT FIT this species (the only status moves allowed; pick for "
            "its role, the list is not ranked for it): " + ", ".join(sorted(fitting))
        )
    for lean in skeleton["leans"]:
        lines.append(f"- LEAN: {lean}")
    return "\n".join(lines)


def validate_against_skeleton(
    rows: list[dict[str, Any]], skeleton: dict[str, Any]
) -> list[str]:
    """Hard per-slot check of a draft against the skeleton. Returns error strings."""
    errors: list[str] = []
    slots_by_level: dict[int, list[dict[str, Any]]] = {}
    for slot in skeleton["slots"]:
        slots_by_level.setdefault(slot["level"], []).append(slot)
    rows_by_level: dict[int, list[str]] = {}
    for row in rows:
        rows_by_level.setdefault(int(row.get("level", -1)), []).append(row.get("move", ""))

    for level, slots in sorted(slots_by_level.items()):
        moves = list(rows_by_level.get(level, []))
        if len(moves) != len(slots):
            errors.append(
                f"level {level}: expected {len(slots)} row(s) "
                f"({'; '.join(s['label'] for s in slots)}), got {len(moves)}"
            )
            continue
        # Greedy match: narrowest slot first so the broad slot takes the leftover.
        for slot in sorted(slots, key=lambda s: len(s["candidates"])):
            allowed = {c.casefold() for c in slot["candidates"]}
            hit = next((m for m in moves if m.casefold() in allowed), None)
            if hit is None:
                errors.append(
                    f"level {level}: no row satisfies '{slot['label']}' "
                    f"(allowed: {', '.join(slot['candidates'][:8])}…)"
                )
            else:
                moves.remove(hit)
    for level, moves in sorted(rows_by_level.items()):
        if level not in slots_by_level:
            errors.append(
                f"level {level}: row(s) {', '.join(moves)} at a level with no slot"
            )
    return errors


def autofill(
    rows: list[dict[str, Any]], skeleton: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[str]]:
    """Deterministically finish a draft that almost fills the skeleton.

    The backstop behind the retry loop: when the model keeps misplacing a row
    or two (an attack in a status slot, a rung at the wrong level), the server
    can complete the draft itself — drop the off-slot row, seat each unfilled
    slot with its first unused candidate — instead of surfacing a salvage
    banner. Returns ``(rows, notes)``; the caller re-validates and only uses
    the result when it comes back clean.
    """
    slots_by_level: dict[int, list[dict[str, Any]]] = {}
    for slot in skeleton["slots"]:
        slots_by_level.setdefault(slot["level"], []).append(slot)

    kept: list[dict[str, Any]] = []
    notes: list[str] = []
    filled: list[tuple[dict[str, Any], dict[str, Any]]] = []
    unfilled: list[dict[str, Any]] = []

    for level, slots in sorted(slots_by_level.items()):
        at_level = [r for r in rows if int(r.get("level", -1)) == level]
        for slot in sorted(slots, key=lambda s: len(s["candidates"])):
            allowed = {c.casefold() for c in slot["candidates"]}
            hit = next(
                (r for r in at_level if (r.get("move") or "").casefold() in allowed),
                None,
            )
            if hit is None:
                unfilled.append(slot)
                continue
            at_level.remove(hit)
            kept.append(hit)
            filled.append((hit, slot))
        for stray in at_level:
            notes.append(
                f"auto-repair: dropped {stray.get('move')} @L{level} — it fits "
                "no slot at that level"
            )
    # Rows at levels with no slot are dropped too (the validator rejects them).
    for row in rows:
        if int(row.get("level", -1)) not in slots_by_level:
            notes.append(
                f"auto-repair: dropped {row.get('move')} @L{row.get('level')} — "
                "no slot at that level"
            )

    for level_zero in (True, False):  # a move may sit at L0 and at one later level
        slots = [s for s in unfilled if (s["level"] == 0) == level_zero]
        group = [r for r in kept if (r["level"] == 0) == level_zero]
        slot_of = {id(r): s for r, s in filled if (r["level"] == 0) == level_zero}
        # Rows the draft got right come first and keep their move unless a stranded slot needs it.
        order = [slot_of[id(r)] for r in group] + slots
        wanted = [
            [r["move"], *(c for c in slot_of[id(r)]["candidates"] if c != r["move"])] for r in group
        ] + [list(s["candidates"]) for s in slots]
        for index, move in _seat_moves(wanted).items():
            slot = order[index]
            if index < len(group):
                row = group[index]
                if row["move"] != move:
                    notes.append(f"auto-repair: {slot['label']} takes {move}, so {row['move']} can fill another slot")
                    kept[next(k for k, r in enumerate(kept) if r is row)] = {**row, "move": move}
                continue
            kept.append({
                "level": slot["level"],
                "move": move,
                "reasoning": "auto-filled by the server — the draft left this "
                             f"slot ({slot['label']}) empty",
            })
            notes.append(f"auto-repair: filled {slot['label']} with {move}")

    kept.sort(key=lambda r: (r["level"], r["move"]))
    return kept, notes


def validate_fuel_table() -> list[str]:
    """Structural check of ability_fuel.json — the load-time drift guard.

    Verifies every filter field is in the closed set, every flag is a real
    MOVE_FLAG, and every shape is known. Returns problem strings (tests assert
    empty); does not check ability ids against the dex — that needs the snapshot
    and lives in the tripwire test.
    """
    from ..model.schema import MOVE_FLAGS

    problems: list[str] = []
    for aid, spec in _fuel_table().items():
        where = f"ability_fuel.json:{aid}"
        if spec.get("shape") not in _SHAPES:
            problems.append(f"{where}: unknown shape {spec.get('shape')!r}")
        filt = spec.get("filter") or {}
        unknown = set(filt) - FILTER_KEYS
        if unknown:
            problems.append(f"{where}: unknown filter field(s) {sorted(unknown)}")
        bad_flags = set(filt.get("flags_any") or ()) - MOVE_FLAGS
        if bad_flags:
            problems.append(f"{where}: unknown move flag(s) {sorted(bad_flags)}")
        if spec.get("hard") and not (filt or spec.get("stab_types") or spec.get("named_moves")):
            problems.append(f"{where}: hard entry with nothing to gate on")
    return problems
