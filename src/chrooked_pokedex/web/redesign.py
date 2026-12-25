"""`/api/redesign` — closed-game redesigns (#129): directions → kit → hand edits → save.

A closed game runs no custom code, so a species built on a custom ability needs a
second design from canon abilities and moves. That design is shared by every closed
game and lives in the committed namespace ``ruleset/targets/closed/`` (ADR 0004);
nothing here writes the main Ruleset and nothing here applies to a game.

Records sit beside, never inside, the batch pipeline's (`design_store.py`): both key
on the line's final stage, and gyarados already has one there.
"""

from __future__ import annotations

import dataclasses
import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import APIRouter, BackgroundTasks, Body, HTTPException

from . import crud as crudmod
from . import design_propose, design_queue, design_realize
from . import dex as dexmod
from .design_store import DesignError, DesignRecord, DesignStore
from .learnset_skeleton import _fuel_table, _matches, is_battle_gimmick

logger = logging.getLogger(__name__)

CLOSED_SCOPE = "target:closed"
CLOSED_LABEL = "Closed games (shared redesigns)"
STAT_ORDER = design_realize.STAT_ORDER
SLOTS = design_realize.ABILITY_SLOTS
STAT_MAX = 255
LEVEL_MAX = 100
MAX_TOKENS = 6000
ATTEMPTS = 2  # one retry that names what was wrong
MAX_OPTIONS = 8
MIN_DIRECTIONS, MAX_DIRECTIONS = 2, 3
BUSY = ("drafting", "building")

NO_HAND: dict[str, Any] = {"abilities": [], "stats": [], "moves": [], "removed": []}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class RedesignRecord:
    """One line's redesign.

    States: queued → drafting → pick → building → ready → done. A failed job goes
    back to the state it started from and leaves its message in `error`.
    `built` is the machine's kit, `kit` is what Chris sees; `hand` names every part
    he set himself, so a later text change cannot undo it.
    """

    id: str
    name: str
    line: list[str]
    forms: list[str] = field(default_factory=list)
    state: str = "queued"
    order: int = 0
    lost: list[str] = field(default_factory=list)
    broken_moves: list[str] = field(default_factory=list)
    attack_count: int = 0
    today: dict[str, Any] | None = None
    directions: list[dict[str, Any]] = field(default_factory=list)
    choice: dict[str, Any] | None = None
    ability_options: list[dict[str, Any]] = field(default_factory=list)
    built: dict[str, Any] | None = None
    kit: dict[str, Any] | None = None
    built_hand: dict[str, Any] = field(default_factory=lambda: dict(NO_HAND))
    hand: dict[str, Any] = field(default_factory=lambda: dict(NO_HAND))
    left_as_is: bool = False
    error: str | None = None
    updated: str = field(default_factory=_now)

    def as_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RedesignRecord":
        known = {f.name for f in dataclasses.fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


class RedesignStore(DesignStore):
    """The design store's atomic JSON files, plus a locked read-check-write."""

    record_type = RedesignRecord
    # ponytail: one process-wide lock; writes are tiny and there is one user.
    _lock = threading.Lock()

    def update(self, record_id: str, allowed: tuple[str, ...], **patch: Any) -> RedesignRecord:
        """Patch a record that is in one of `allowed`; 409 otherwise."""
        with self._lock:
            record = self.get(record_id)
            if record.state not in allowed:
                raise DesignError(
                    409, f"{record.name} is {record.state!r}; this needs {' or '.join(allowed)}."
                )
            return self.save(dataclasses.replace(record, updated=_now(), **patch))


# --------------------------------------------------------------------------- #
# What a closed game has
# --------------------------------------------------------------------------- #

def closed_view(ruleset: Any, snapshot: dict[str, Any], line: list[str] = ()) -> Any:
    """The Ruleset as a closed game sees it: canon moves and abilities at canon numbers.

    Species stay (a redesign starts from today's stats and types), but `line` loses
    the learnset rows a closed game has no move for.
    """
    base_names = {m["name"].casefold() for m in snapshot["moves"].values() if m.get("name")}
    species = dict(ruleset.species)
    for cid in line:
        over = species.get(cid)
        if over is not None and over.learnset is not None:
            species[cid] = dataclasses.replace(
                over, learnset=tuple(r for r in over.learnset if r.move.casefold() in base_names)
            )
    return dataclasses.replace(ruleset, species=species, moves={}, abilities={}, behaviors={})


def rosters(snapshot: dict[str, Any], view: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    moves = [m for m in dexmod.build_move_pool(snapshot, view) if not is_battle_gimmick(m)]
    return moves, [a for a in dexmod.build_abilities(snapshot, view) if a.get("name")]


def _by_key(names: list[str]) -> dict[str, str]:
    return {n.casefold(): n for n in names}


def _stats(raw: Any) -> dict[str, int]:
    if not isinstance(raw, dict) or set(raw) != set(STAT_ORDER):
        raise DesignError(422, "A kit needs all six stats.")
    for key, value in raw.items():
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= STAT_MAX:
            raise DesignError(422, f"{key} must be a whole number from 1 to {STAT_MAX}.")
    return {k: raw[k] for k in STAT_ORDER}


def check_abilities(raw: Any, abilities: list[dict[str, Any]]) -> dict[str, str | None]:
    """One canon ability per slot, no repeats. Only the primary slot must be filled."""
    raw, known = raw if isinstance(raw, dict) else {}, _by_key([a["name"] for a in abilities])
    out: dict[str, str | None] = {}
    for slot in SLOTS:
        name = str(raw.get(slot) or "").strip()
        out[slot] = known.get(name.casefold())
        if out[slot] is None and (name or slot == "primary"):
            raise DesignError(422, f"Ability {name!r} ({slot}) is not in closed games.")
    names = [n for n in out.values() if n]
    if len(names) != len(set(names)):
        raise DesignError(422, "Each ability slot needs a different ability.")
    return out


def validate_kit(kit: Any, moves: list[dict[str, Any]], abilities: list[dict[str, Any]]) -> dict[str, Any]:
    """A kit in canonical casing and level order, or a 422 naming the first problem."""
    if not isinstance(kit, dict):
        raise DesignError(422, "A kit must be an object.")
    slots = check_abilities(kit.get("abilities"), abilities)
    known = _by_key([m["move"] for m in moves])
    rows: list[dict[str, Any]] = []
    if not isinstance(kit.get("learnset"), list) or not kit["learnset"]:
        raise DesignError(422, "A kit needs at least one move.")
    for row in kit["learnset"]:
        row = row if isinstance(row, dict) else {}
        move, level = known.get(str(row.get("move") or "").strip().casefold()), row.get("level")
        if move is None:
            raise DesignError(422, f"Move {row.get('move')!r} is not in closed games.")
        if isinstance(level, bool) or not isinstance(level, int) or not 0 <= level <= LEVEL_MAX:
            raise DesignError(422, f"{move} needs a level from 0 to {LEVEL_MAX}.")
        if {"level": level, "move": move} not in rows:
            rows.append({"level": level, "move": move})
    return {"abilities": slots, "stats": _stats(kit.get("stats")),
            "learnset": sorted(rows, key=lambda r: r["level"])}


# --------------------------------------------------------------------------- #
# Hand edits
# --------------------------------------------------------------------------- #

def _levels(kit: dict[str, Any]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for row in kit["learnset"]:
        out.setdefault(row["move"], []).append(row["level"])
    return out


def merge_hand(before: dict[str, Any], built: dict[str, Any], kit: dict[str, Any]) -> dict[str, Any]:
    """Every part of `kit` Chris owns: what he owned before, plus kit minus built."""
    old, new = _levels(built), _levels(kit)
    moves = {m for m in before["moves"] if m in new} | {m for m in new if new[m] != old.get(m)}
    removed = {m for m in [*before["removed"], *old] if m not in new}
    stats = set(before["stats"]) | {k for k in STAT_ORDER if kit["stats"][k] != built["stats"][k]}
    return {
        "abilities": [s for s in SLOTS if s in before["abilities"] or kit["abilities"][s] != built["abilities"][s]],
        "stats": [k for k in STAT_ORDER if k in stats],
        "moves": sorted(moves), "removed": sorted(removed),
    }


def apply_change(
    kit: dict[str, Any], hand: dict[str, Any], change: dict[str, Any],
    moves: list[dict[str, Any]], abilities: list[dict[str, Any]],
) -> dict[str, Any]:
    """The model's edit list applied to `kit`; anything Chris set by hand stays put."""
    mine, gone = _by_key(hand["moves"]), _by_key(hand["removed"])
    drop = {str(m).casefold() for m in change.get("remove") or []} - set(mine)
    rows = [r for r in kit["learnset"] if r["move"].casefold() not in drop]
    for new in change.get("put") or []:
        key = str(new.get("move") or "").strip().casefold()
        if key in mine or key in gone:
            continue
        rows = [r for r in rows if r["move"].casefold() != key] + [
            {"move": new.get("move"), "level": new.get("level")}
        ]
    stats = {**kit["stats"], **{k: v for k, v in (change.get("stats") or {}).items() if k not in hand["stats"]}}
    asked = change.get("abilities") or {}
    slots = {s: kit["abilities"][s] if s in hand["abilities"] else (asked.get(s) or kit["abilities"][s]) for s in SLOTS}
    return validate_kit({"abilities": slots, "stats": stats, "learnset": rows}, moves, abilities)


# --------------------------------------------------------------------------- #
# Model calls
# --------------------------------------------------------------------------- #

RUBRIC = (
    "You adapt a fan-made Pokémon design to a closed game. A closed game cannot run "
    "custom abilities or custom moves, so the design must work with the canon pools "
    "you are given, at canon numbers. Keep the idea of the original; do not redesign "
    "the creature from scratch. Only use names from the pools. Never use Glaive Rush. "
    "Do not use another species' signature move. When a direction attacks with the "
    "other offensive stat, trade the two so its attacks hit hard. Write for the designer in short "
    "plain sentences, and be honest about what is lost."
)


def _obj(props: dict[str, Any]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_TEXT = {"type": "string"}
_NAMES = {"type": "array", "items": _TEXT}
_SPREAD = _obj({k: {"type": "integer"} for k in STAT_ORDER})
_SLOTS = _obj({s: _TEXT for s in SLOTS})
_DIRECTION = _obj({
    "headline": {**_TEXT, "description": "two or three plain words, like 'Special ghost'"},
    "abilities": {**_SLOTS, "description": "three different pool abilities; each one stands in for the "
                                           "lost ability of its own slot, as this direction needs it"},
    "stats": {**_SPREAD, "description": "all six stats; the total must equal today's total"},
    "keeps": {**_TEXT, "description": "at most 10 words: what survives of today's design"},
    "gives_up": {**_TEXT, "description": "at most 10 words: what this direction loses"},
    "moves": {**_NAMES, "description": "8 to 14 level-up moves that define this direction"},
})
_OPTIONS = _obj({"abilities": {"type": "array", "items": _obj({
    "name": _TEXT, "slot": {"type": "string", "enum": list(SLOTS)},
    "why": {**_TEXT, "description": "at most 18 words: the profile fact or kept move it rests on"},
    "but": {**_TEXT, "description": "at most 10 words: the main drawback"},
})}})
_CHANGE = _obj({
    "abilities": _SLOTS, "stats": _SPREAD, "remove": _NAMES,
    "put": {"type": "array", "items": _obj({"move": _TEXT, "level": {"type": "integer"}}),
            "description": "moves to add, or to move to a new level"},
})


def _pools_text(moves: list[dict[str, Any]], abilities: list[dict[str, Any]]) -> str:
    lines = [f"{a['name']} | {(a.get('description') or '').strip()}" for a in abilities]
    lines += ["", "MOVES:"] + [
        f"{m['move']} | {m['type']} | {m['category']} | BP {m['power']} | acc {m['accuracy']}"
        f" | {m['effect']} | {','.join(m['flags'])}" for m in moves
    ]
    return "ABILITIES:\n" + "\n".join(lines)


_FLAG_WORDS = {"contact": "contact", "sound": "sound", "punch": "punching", "slic": "slicing",
               "bit": "biting", "wind": "wind", "pulse": "pulse", "ball": "ballistic"}


def _needs(ability: dict[str, Any], move: dict[str, Any]) -> bool:
    """Does this attack feed that ability? The fuel table decides; an ability it does not
    list falls back to the move flags its description names ("Contact moves use ...").

    Computed, never asked: the model marked 0 of Gengar's 22 attacks, then all 22.
    ponytail: an ability in neither place breaks nothing here, so the count is a floor.
    """
    fuel = _fuel_table().get(ability["chrooked_id"])
    if fuel is not None:
        if fuel.get("filter"):
            return _matches(move, fuel["filter"], None)
        return move.get("type") in (fuel.get("stab_types") or [])
    text = (ability.get("description") or "").casefold()
    wanted = {flag for stem, flag in _FLAG_WORDS.items() if re.search(rf"\b{stem}\w*", text)}
    return bool(wanted & set(move.get("flags") or []))


def _today(entry: dict[str, Any], snapshot: dict[str, Any], ruleset: Any) -> dict[str, Any]:
    """Today's main design, with each row's move facts and whether it is custom."""
    facts = {m["move"].casefold(): m for m in dexmod.build_move_pool(snapshot, ruleset)}
    rows = []
    for row in entry["learnset"]:
        m = facts.get(row["move"].casefold(), {})
        rows.append({"level": row["level"], "move": row["move"], "type": m.get("type"),
                     "category": str(m.get("category") or "").casefold(), "power": m.get("power"),
                     "flags": m.get("flags") or [], "custom": bool(m.get("custom"))})
    info = {a["name"]: a for a in dexmod.build_abilities(snapshot, ruleset)}
    slots = [(s, entry["abilities"][s]) for s in SLOTS if entry["abilities"].get(s)]
    names = list(dict.fromkeys(n for _, n in slots))
    lost = [info[n] for n in names if info.get(n, {}).get("custom")]
    for row in rows:
        fact = facts.get(row["move"].casefold(), {})
        row["broken"] = row["category"] in ("physical", "special") and (
            row["custom"] or any(_needs(ability, fact) for ability in lost))
    return {
        "types": list(entry["types"]), "stats": {k: int(entry["stats"][k]) for k in STAT_ORDER},
        "abilities": [{"slot": s, "name": n, "description": info.get(n, {}).get("description", ""),
                       "custom": bool(info.get(n, {}).get("custom"))} for s, n in slots],
        "learnset": rows,
    }


def _attacks(today: dict[str, Any], broken: bool = False) -> list[str]:
    return list(dict.fromkeys(r["move"] for r in today["learnset"]
                              if r["category"] in ("physical", "special") and (r["broken"] or not broken)))


def _today_text(name: str, today: dict[str, Any]) -> str:
    lines = [f"{name}, {'/'.join(today['types'])}. Stats {today['stats']}, "
             f"total {sum(today['stats'].values())}.", "Abilities today:"]
    lines += [f"- {a['slot']}: {a['name']}{' [CUSTOM, LOST]' if a['custom'] else ' [STILL WORKS, KEEP]'}: {a['description']}"
              for a in today["abilities"]]
    lines.append("Level-up moves today:")
    lines += [f"- L{r['level']} {r['move']} | {r['type']} {r['category']} BP {r['power']} "
              f"{','.join(r['flags'])}{' [CUSTOM, LOST]' if r['custom'] else ' [NEEDS LOST ABILITY]' if r['broken'] else ''}"
              for r in today["learnset"]]
    return "\n".join(lines)


def _ask(provider: Any, pools: str, user: str, schema: dict[str, Any], check: Callable[[dict], Any]) -> Any:
    """One Port call, plus one retry that tells the model what `check` refused."""
    problem = ""
    for _ in range(ATTEMPTS):
        reply = provider.propose(
            system=RUBRIC, cached_context=pools, schema=schema, max_tokens=MAX_TOKENS,
            user=user + (f"\n\nYour last answer was refused: {problem}" if problem else ""),
        )
        try:
            return check(reply if isinstance(reply, dict) else {})
        except DesignError as error:
            problem = error.message
    raise DesignError(502, f"The model's answer was refused twice: {problem}")


def check_direction(
    raw: dict[str, Any], total: int, moves: list[dict[str, Any]], abilities: list[dict[str, Any]]
) -> dict[str, Any]:
    slots = check_abilities(raw.get("abilities"), abilities)
    stats = _stats(raw.get("stats"))
    if sum(stats.values()) != total:
        raise DesignError(422, f"stats total {sum(stats.values())}, must be {total}")
    known = _by_key([m["move"] for m in moves])
    named = [known[k] for m in raw.get("moves") or [] if (k := str(m).strip().casefold()) in known]
    text = {k: str(raw.get(k) or "").strip() for k in ("headline", "keeps", "gives_up")}
    if not named or not all(text.values()):
        raise DesignError(422, "every direction needs a headline, keeps, gives_up and pool moves")
    return {**text, "abilities": slots, "stats": stats, "moves": list(dict.fromkeys(named))}


# --------------------------------------------------------------------------- #
# Jobs
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class _Work:
    """What every job loads once: main design, closed view, and the canon rosters."""

    snapshot: dict[str, Any]
    ruleset: Any
    view: Any
    moves: list[dict[str, Any]]
    abilities: list[dict[str, Any]]


def _load(ctx: Any, line: list[str] = ()) -> _Work:
    snapshot, ruleset = ctx.load_snapshot(), ctx.load_ruleset()
    view = closed_view(ruleset, snapshot, line)
    return _Work(snapshot, ruleset, view, *rosters(snapshot, view))


def _message(error: Exception) -> str:
    return str(getattr(error, "message", None) or getattr(error, "detail", None) or error)


def run_draft(ctx: Any, store: RedesignStore, record_id: str) -> None:
    """drafting → pick, or back to queued with the reason."""
    try:
        record = store.get(record_id)
        work = _load(ctx, [*record.line, *record.forms])
        entry = dexmod.build_dex_entry(work.snapshot, work.ruleset, record.id)
        today = _today(entry, work.snapshot, work.ruleset)
        total = sum(today["stats"].values())
        working = {a["slot"]: a["name"] for a in today["abilities"] if not a["custom"]}

        def check(reply: dict[str, Any]) -> dict[str, Any]:
            good, bad = [], []
            for raw in (reply.get("directions") or [])[:MAX_DIRECTIONS]:
                try:
                    if isinstance(raw.get("abilities"), dict):  # what still works is not up for redesign
                        raw = {**raw, "abilities": {**raw["abilities"], **working}}
                    good.append(check_direction(raw, total, work.moves, work.abilities))
                except DesignError as error:
                    bad.append(error.message)
            if len(good) < MIN_DIRECTIONS:
                raise DesignError(422, "; ".join(bad) or "return two or three directions")
            return {"directions": good}

        result = _ask(
            ctx.llm_provider(), _pools_text(work.moves, work.abilities),
            _today_text(record.name, today)
            + "\n\nMoves marked NEEDS LOST ABILITY lose power or their purpose in a closed game."
              "\nReturn 2 or 3 clearly different directions for a closed game.",
            _obj({"directions": {"type": "array", "items": _DIRECTION,
                                 "minItems": MIN_DIRECTIONS, "maxItems": MAX_DIRECTIONS}}),
            check,
        )
        store.update(
            record_id, ("drafting",), state="pick", error=None, today=today,
            lost=list(dict.fromkeys(a["name"] for a in today["abilities"] if a["custom"])),
            attack_count=len(_attacks(today)), broken_moves=_attacks(today, broken=True), **result,
        )
    except Exception as error:  # noqa: BLE001 — the record carries the failure
        store.update(record_id, ("drafting",), state="queued", error=_message(error))


def _direction_from_words(record: RedesignRecord, words: str, work: _Work, provider: Any) -> dict[str, Any]:
    total = sum(record.today["stats"].values())
    ideas = "\n".join(f"- {d['headline']}: {', '.join(n for n in d['abilities'].values() if n)}. {d['keeps']}" for d in record.directions)
    return _ask(
        provider, _pools_text(work.moves, work.abilities),
        f"{_today_text(record.name, record.today)}\n\nDirections already offered:\n{ideas}\n\n"
        f"The designer wants this instead: {words}\nReturn that one direction.",
        _DIRECTION, lambda reply: check_direction(reply, total, work.moves, work.abilities),
    )


def _ability_options(record: RedesignRecord, chosen: dict[str, Any], taken: list[str], work: _Work,
                     provider: Any, lore: Any) -> list[dict[str, Any]]:
    """Runner-up abilities for one direction, argued like the blind design's section A:
    each rests on a lore fact about the creature or on a move the kit keeps."""
    design = DesignRecord(id=record.id, line=record.line, forms=record.forms)
    try:
        profile = design_propose.build_line_profile(design, work.snapshot, work.view, lore, provider)
    except Exception as error:  # noqa: BLE001 — lore sharpens the list; it is not required
        logger.warning("redesign %s: ability options without lore: %s", record.id, error)
        profile = "(no lore available)"
    used = {n.casefold() for n in taken}

    def check(reply: dict[str, Any]) -> list[dict[str, Any]]:
        known, good = _by_key([a["name"] for a in work.abilities]), {}
        for raw in reply.get("abilities") or []:
            key = str(raw.get("name") or "").strip().casefold()
            if key in known and key not in used and raw.get("slot") in SLOTS:
                good.setdefault(key, {"name": known[key], "slot": raw["slot"],
                                      "why": str(raw.get("why") or "").strip(), "but": str(raw.get("but") or "").strip()})
        if not good:
            raise DesignError(422, "name pool abilities that are not already taken")
        return list(good.values())[:MAX_OPTIONS]

    return _ask(
        provider, _pools_text(work.moves, work.abilities),
        f"What the creature is:\n{profile}\n\n{_today_text(record.name, record.today)}\n\n"
        f"Chosen direction: {chosen['headline']}. Keeps {chosen['keeps']}. Stats {chosen['stats']}. "
        f"Moves: {', '.join(chosen['moves'])}.\nAlready taken, do not repeat: {', '.join(taken)}.\n\n"
        f"Propose {MAX_OPTIONS} more abilities the designer could swap in, clearly different from each other. "
        "Rest about half on what the creature is and half on what the lost abilities did or the moves use. "
        "Each must do something for this direction in battle. Skip abilities that only work for one "
        "species or form, and any legendary's own ability. Say a move is boosted only when its pool line "
        "shows the flag or effect the ability needs. Say which slot each fits.",
        _OPTIONS, check,
    )


def _as_design(record: RedesignRecord, abilities: dict[str, str | None], stats: dict[str, int], moves: list[str] = (),
               axis: str = "", notes: str = "") -> DesignRecord:
    """The batch pipeline's record shape, so its kit builder and stat scaling are reused.

    A status move and the evolution move (L0) stay at today's level (a pin). Attacks do not:
    a pin outranks the ladder rules, and pinned attacks broke them (Toxtricity kept Shock Wave
    at L8 and Venoshock at L15, twelve rule breaks in one kit). A move pinned at L0 or L1 is
    not an anchor as well: the builder would demand a rung for it higher up.
    """
    levels = {r["move"]: r["level"] for r in reversed((record.today or {}).get("learnset") or [])
              if r["level"] == 0 or r["category"] == "status"}
    return DesignRecord(
        id=record.id, line=record.line, forms=record.forms, packet={"axis": axis, "moves": []},
        decisions={"abilities": [n for n in abilities.values() if n], "anchors": [m for m in moves if levels.get(m, 2) > 1], "stats": dict(stats), "notes": notes,
                   "pins": {m: levels[m] for m in moves if m in levels}},
    )


def run_build(ctx: Any, store: RedesignStore, record_id: str, direction: dict[str, Any] | None, words: str) -> None:
    """building → ready with a full kit, or back to pick with the reason."""
    try:
        record = store.get(record_id)
        work = _load(ctx, [*record.line, *record.forms])
        provider = ctx.llm_provider()
        chosen = direction or _direction_from_words(record, words, work, provider)
        lore = ctx.lore_provider(work.snapshot, "blind")
        design = _as_design(record, chosen["abilities"], chosen["stats"], chosen["moves"],
                            chosen["headline"], f"Keep: {chosen['keeps']}. {words}".strip())
        with ThreadPoolExecutor(max_workers=1) as pool:  # beside the kit, so the wait does not grow
            extra = pool.submit(_ability_options, record, chosen, [n for n in chosen["abilities"].values() if n],
                                work, provider, lore)
            preview = design_realize.realize(design, work.snapshot, work.view, provider, lore)
        try:
            options = extra.result()
        except Exception as error:  # noqa: BLE001 — the kit stands; the screen can ask again
            logger.warning("redesign %s: no ability options: %s", record_id, error)
            options = []
        rows, pins = preview["learnset"]["rows"], design.decisions["pins"]
        if 0 in pins.values():  # the kept evolution move is the only one
            rows = [r for r in rows if r["level"] != 0 or pins.get(r["move"]) == 0]
        kit = validate_kit(
            {"abilities": chosen["abilities"], "stats": chosen["stats"], "learnset": rows},
            work.moves, work.abilities,
        )
        store.update(record_id, ("building",), state="ready", error=None, choice=chosen, ability_options=options,
                     built=kit, kit=kit, built_hand=dict(NO_HAND), hand=dict(NO_HAND))
    except Exception as error:  # noqa: BLE001
        store.update(record_id, ("building",), state="pick", error=_message(error))


def run_change(ctx: Any, store: RedesignStore, record_id: str, words: str) -> None:
    """building → ready with `words` applied as edits to the kit; untouched rows stay."""
    try:
        record = store.get(record_id)
        work = _load(ctx)
        kit, hand = record.kit, record.hand
        rows = "\n".join(f"- L{r['level']} {r['move']}" for r in kit["learnset"])
        fixed = [*hand["moves"], *hand["stats"], *(f"{s} ability" for s in hand["abilities"])]
        changed = _ask(
            ctx.llm_provider(), _pools_text(work.moves, work.abilities),
            f"{record.name}, {'/'.join(record.today['types'])}. Closed-game kit so far: abilities "
            f"{kit['abilities']}, stats {kit['stats']}, moves:\n{rows}\n\n"
            f"Set by the designer, do not change: {', '.join(fixed) or 'nothing'}.\n"
            f"Removed by the designer, do not add back: {', '.join(hand['removed']) or 'nothing'}.\n\n"
            f"Requested change: {words}\nReturn only what the request needs. Repeat the current "
            "abilities and stats when they stay the same.",
            _CHANGE, lambda reply: apply_change(kit, hand, reply, work.moves, work.abilities),
        )
        if changed == kit:
            raise DesignError(422, "Nothing changed. Your own edits are kept; edit those by hand.")
        store.update(record_id, ("building",), state="ready", error=None,
                     built=changed, kit=changed, built_hand=hand)
    except Exception as error:  # noqa: BLE001
        store.update(record_id, ("building",), state="ready", error=_message(error))


# --------------------------------------------------------------------------- #
# Save
# --------------------------------------------------------------------------- #

def follows_final(work: _Work, stage: str, final: str) -> bool:
    """Does the main design give this pre-evo the final's kit? Only then may a redesign write it.

    Eevee and Magikarp have their own kits, so they keep the closed game's version. When two
    finals share one kit with the pre-evo (both Toxtricity forms), the first one owns it.
    """
    def kit(cid: str) -> dict[str, Any]:
        return {k: v for k, v in dexmod.build_dex_entry(work.snapshot, work.ruleset, cid)["abilities"].items() if v}

    under = design_queue._walk_to_final(work.snapshot, stage)
    finals = [under] if isinstance(under, str) else under
    return next((f for f in finals if kit(f) == kit(stage)), None) == final


def family_payloads(record: RedesignRecord, kit: dict[str, Any], work: _Work) -> dict[str, dict[str, Any]]:
    """Every stage's whole closed-game entry (CLAUDE.md evolution-line rules).

    The final and its Megas keep the L0 row, pre-evos drop it, and only stats scale.
    Every slot is written: the overlay merges slot by slot, so one left out would let the
    main design's custom ability back in. An empty slot repeats the primary. A Mega keeps its own
    canon ability; it takes the kit's only when it has none.
    """
    stats = design_realize.stats_for_line(
        _as_design(record, kit["abilities"], kit["stats"]), work.snapshot, work.ruleset)
    canon = {a["name"] for a in work.abilities}
    slots = {s: name or kit["abilities"]["primary"] for s, name in kit["abilities"].items()}
    out: dict[str, dict[str, Any]] = {}
    stages = [cid for cid in record.line if cid == record.id or follows_final(work, cid, record.id)]
    for cid in [*stages, *record.forms]:
        entry = dexmod.build_dex_entry(work.snapshot, work.ruleset, cid)
        keeps_l0 = cid == record.id or cid in record.forms
        own = [n for n in entry["abilities"].values() if n]
        kept = [n for n in own if n in canon]
        payload = {
            "name": entry["name"], "chrooked_id": cid, "types": list(entry["types"]),
            "stats": stats[cid],
            "learnset": [r for r in kit["learnset"] if keeps_l0 or r["level"] != 0],
        }
        if cid not in record.forms or not kept:
            payload["abilities"] = slots
        elif len(kept) < len(own):
            payload["abilities"] = {s: n if (n := entry["abilities"].get(s)) in canon else kept[0] for s in SLOTS}
        out[cid] = payload
    return out


def save_family(ctx: Any, record: RedesignRecord, kit: dict[str, Any], work: _Work) -> list[str]:
    payloads = family_payloads(record, kit, work)
    for cid, payload in payloads.items():  # refuse before the first write, never half a family
        for key, value in payload["stats"].items():
            if not 1 <= value <= STAT_MAX:
                raise DesignError(422, f"{payload['name']} would get {key} {value}; the limit is {STAT_MAX}.")
    folder = crudmod.resolve_scope_dir(ctx.ruleset_dir, CLOSED_SCOPE, label=CLOSED_LABEL)
    for cid, payload in payloads.items():
        crudmod.upsert_species(folder, cid, payload, ledger_dir=ctx.ruleset_dir, scope=CLOSED_SCOPE)
    return list(payloads)


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #

def _http(call: Callable[[], Any]) -> Any:
    try:
        return call()
    except DesignError as error:
        raise HTTPException(status_code=error.status, detail=error.message) from error
    except crudmod.ValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


def _words(body: Any) -> str:
    value = (body or {}).get("words", "") if isinstance(body, dict) else ""
    return value.strip()[:2000] if isinstance(value, str) else ""


def build_router(ctx: Any) -> APIRouter:
    """Every handler is a plain `def`: they load the Ruleset, which must not hold the loop (#110)."""
    router = APIRouter(prefix="/api/redesign")
    store: RedesignStore = ctx.store

    active: set[str] = set()  # ids with a job alive in THIS process

    def start(background: BackgroundTasks, job: Callable[..., None], record_id: str, *args: Any) -> None:
        def run() -> None:
            try:
                job(ctx, store, record_id, *args)
            finally:
                active.discard(record_id)
        background.add_task(run)

    def recovered(record: RedesignRecord) -> RedesignRecord:
        """A job dies with its server; put its record back where a retry can reach it."""
        if record.state not in BUSY or record.id in active:
            return record
        back = "queued" if record.state == "drafting" else "ready" if record.kit else "pick"
        try:
            return store.update(record.id, (record.state,), state=back, error="The server restarted. Try again.")
        except DesignError:  # the job finished between the read and this write
            return store.get(record.id)

    def begin(record_id: str, move: Callable[[], RedesignRecord]) -> RedesignRecord:
        """Mark the job alive before its state says busy, so a read never "recovers" it."""
        if record_id in active:
            raise DesignError(409, "This one is already building.")
        active.add(record_id)
        try:
            return move()
        except BaseException:
            active.discard(record_id)
            raise

    @router.get("")
    def queue() -> list[dict[str, Any]]:
        return [recovered(r).as_dict() for r in sorted(store.list(), key=lambda r: (r.order, r.id))]

    @router.get("/roster")
    def roster() -> dict[str, list[Any]]:
        work = _load(ctx)
        return {"moves": [{"name": m["move"], "type": m.get("type"), "power": m.get("power"),
                           "category": str(m.get("category") or "").casefold()} for m in work.moves],
                "abilities": [{"name": a["name"], "description": a.get("description") or ""} for a in work.abilities]}

    @router.post("/{species_id}")
    def add(species_id: str, background: BackgroundTasks) -> dict[str, Any]:
        """Queue a line by any stage's id and start drafting. Also the retry for a failed draft."""
        def go() -> dict[str, Any]:
            snapshot = ctx.load_snapshot()
            if species_id not in snapshot["species"]:
                raise DesignError(404, f"No species {species_id!r}.")
            final = design_queue._walk_to_final(snapshot, species_id)
            if isinstance(final, list):
                raise DesignError(422, f"{species_id} branches; name one of {', '.join(final)}.")
            if not store.exists(final):
                order = max((r.order for r in store.list()), default=0) + 1
                store.save(RedesignRecord(
                    id=final, name=snapshot["species"][final]["name"], order=order,
                    line=design_queue._line_of(snapshot, final),
                    forms=design_queue._forms_of(snapshot, final),
                ))
            record = begin(final, lambda: store.update(final, ("queued",), state="drafting", error=None))
            start(background, run_draft, final)
            return record.as_dict()
        return _http(go)

    @router.post("/{record_id}/pick")
    def pick(record_id: str, background: BackgroundTasks, body: Any = Body(None)) -> dict[str, Any]:
        """`{"direction": 0}` builds that card; `{"words": "..."}` builds what Chris asked for."""
        def go() -> dict[str, Any]:
            record, words = store.get(record_id), _words(body)
            index = body.get("direction") if isinstance(body, dict) else None
            chosen = None
            if index is not None:
                if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(record.directions):
                    raise DesignError(422, f"No direction {index!r}.")
                chosen = record.directions[index]
            elif not words:
                raise DesignError(422, "Pick a direction or say what you want.")
            updated = begin(record_id, lambda: store.update(
                record_id, ("pick",), state="building", error=None, kit=None, built=None))
            start(background, run_build, record_id, chosen, words)
            return updated.as_dict()
        return _http(go)

    def _store_kit(record_id: str, raw: Any, work: _Work, **patch: Any) -> RedesignRecord:
        kit = validate_kit(raw, work.moves, work.abilities)
        record = store.get(record_id)
        if record.built is None:
            raise DesignError(409, f"{record.name} has no kit yet.")
        return store.update(record_id, ("ready",), kit=kit, error=None,
                            hand=merge_hand(record.built_hand, record.built, kit), **patch)

    @router.put("/{record_id}/kit")
    def edit(record_id: str, body: Any = Body(None)) -> dict[str, Any]:
        return _http(lambda: _store_kit(record_id, body, _load(ctx)).as_dict())

    @router.post("/{record_id}/reset")
    def reset(record_id: str) -> dict[str, Any]:
        def go() -> dict[str, Any]:
            record = store.get(record_id)
            return store.update(record_id, ("ready",), kit=record.built, hand=record.built_hand, error=None).as_dict()
        return _http(go)

    @router.post("/{record_id}/abilities")
    def more_abilities(record_id: str) -> dict[str, Any]:
        """Add more ability candidates to the list. The kit itself is not touched."""
        def go() -> dict[str, Any]:
            record = store.get(record_id)
            if record.state != "ready" or record.choice is None:
                raise DesignError(409, f"{record.name} has no kit to suggest abilities for.")
            work = _load(ctx)
            offered = [o["name"] for o in record.ability_options]
            taken = [n for kit in (record.built, record.kit) for n in kit["abilities"].values() if n]
            found = _ability_options(record, record.choice, list(dict.fromkeys([*taken, *offered])), work,
                                     ctx.llm_provider(), ctx.lore_provider(work.snapshot, "blind"))
            names = {n.casefold() for n in offered}
            now = store.get(record_id).ability_options
            return store.update(record_id, ("ready",),
                                ability_options=[*now, *(f for f in found if f["name"].casefold() not in names)]).as_dict()
        return _http(go)

    @router.post("/{record_id}/change")
    def change(record_id: str, background: BackgroundTasks, body: Any = Body(None)) -> dict[str, Any]:
        def go() -> dict[str, Any]:
            words = _words(body)
            if not words:
                raise DesignError(422, "Say what to change.")
            work = _load(ctx)
            updated = begin(record_id, lambda: _store_kit(record_id, body.get("kit"), work, state="building"))
            start(background, run_change, record_id, words)
            return updated.as_dict()
        return _http(go)

    @router.post("/{record_id}/confirm")
    def confirm(record_id: str, body: Any = Body(None)) -> dict[str, Any]:
        """"Looks right": write the family to the shared closed set, then file it under Done."""
        def go() -> dict[str, Any]:
            work = _load(ctx)
            record = _store_kit(record_id, (body or {}).get("kit") if isinstance(body, dict) else None, work)
            save_family(ctx, record, record.kit, work)
            return store.update(record_id, ("ready",), state="done", left_as_is=False).as_dict()
        return _http(go)

    @router.post("/{record_id}/skip")
    def skip(record_id: str) -> dict[str, Any]:
        return _http(lambda: store.update(
            record_id, ("queued", "pick", "ready"), order=max(r.order for r in store.list()) + 1).as_dict())

    @router.post("/{record_id}/leave")
    def leave(record_id: str) -> dict[str, Any]:
        return _http(lambda: store.update(record_id, ("queued", "pick"), state="done", left_as_is=True, error=None).as_dict())

    @router.post("/{record_id}/reopen")
    def reopen(record_id: str) -> dict[str, Any]:
        def go() -> dict[str, Any]:
            record = store.get(record_id)
            back = "queued" if not record.directions else "pick" if record.left_as_is else "ready"
            return store.update(record_id, ("done",), state=back, left_as_is=False).as_dict()
        return _http(go)

    return router
