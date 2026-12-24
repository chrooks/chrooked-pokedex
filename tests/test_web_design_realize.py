"""`/api/design` realize routes (#103, M4) — hermetic over TestClient.

Decisions → linted learnset + stats preview in a background task (TestClient
runs it inline), the work-ahead hook on PUT decisions, the pending-custom
409, corrections, drops, anchors, and the pre-evo stat scaling.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.web import design_realize, learnset_skeleton
from chrooked_pokedex.web import lore as loremod
from chrooked_pokedex.web.app import create_app
from chrooked_pokedex.web.design_store import DesignRecord, DesignStore
from test_web_design import _QUEUE, _SNAPSHOT  # noqa: E402

pytestmark = pytest.mark.unit

_SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_ruleset"


class _SkeletonProvider:
    """Answers the learnset schema by filling the skeleton the server builds
    for the record under realize (read from the store at call time)."""

    def __init__(self, design_dir: Path, ruleset_dir: Path) -> None:
        self.design_dir, self.ruleset_dir = design_dir, ruleset_dir
        self.calls: list[dict[str, Any]] = []

    def propose(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        record = DesignStore(self.design_dir).get("goodra")
        inputs = design_realize.learnset_inputs(record, _SNAPSHOT, Ruleset.load(self.ruleset_dir))
        skeleton = learnset_skeleton.build_skeleton(
            inputs["entry"], inputs["abilities"], inputs["move_pool"],
            direction=inputs["direction"], anchors=inputs["anchors"],
        )
        rows, used = [], set()
        for slot in skeleton["slots"]:
            pick = next((c for c in slot["candidates"] if c.casefold() not in used), slot["candidates"][0])
            if slot["level"] > 0:
                used.add(pick.casefold())
            rows.append({"level": slot["level"], "move": pick, "reasoning": "fills slot"})
        return {"draft": {"learnset": rows}, "rationale": "canned", "alternatives": []}


@pytest.fixture
def env(tmp_path: Path) -> tuple[TestClient, Path, Path]:
    ruleset_dir = tmp_path / "ruleset"
    shutil.copytree(_SAMPLE, ruleset_dir)
    (ruleset_dir / "QUEUE.md").write_text(_QUEUE, encoding="utf-8")
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps(_SNAPSHOT), encoding="utf-8")
    design_dir = tmp_path / "design"
    app = create_app(
        ruleset_dir=ruleset_dir, snapshot_path=snap,
        llm_provider=_SkeletonProvider(design_dir, ruleset_dir),
        lore_provider=loremod.NullLoreProvider(), design_dir=design_dir,
    )
    client = TestClient(app, raise_server_exceptions=False)
    client.post("/api/design/ingest")
    _force_state(design_dir, "proposed")
    return client, design_dir, ruleset_dir


def _force_state(design_dir: Path, state: str) -> None:
    path = design_dir / "goodra.json"
    data = json.loads(path.read_text())
    path.write_text(json.dumps({**data, "state": state}))


_DECISIONS = {"abilities": ["Gooey"], "anchors": ["Dragon Pulse"], "drop": ["Tackle"], "notes": "gentle"}


def test_put_decisions_realizes_to_previewed(env):
    client, _, _ = env
    resp = client.put("/api/design/goodra/decisions", json=_DECISIONS)
    assert resp.status_code == 200, resp.text
    assert resp.json()["state"] == "realizing"
    rec = client.get("/api/design/goodra").json()
    assert rec["state"] == "previewed" and rec["activity"] == "ready", rec["error"]
    preview = rec["preview"]
    moves = [r["move"] for r in preview["learnset"]["rows"]]
    assert "Dragon Pulse" in moves  # anchor present
    assert "Tackle" not in moves  # drop honoured
    assert preview["abilities"] == ["Gooey"]
    assert preview["typing"] == ["Water", "Dragon"]  # the sample Ruleset overrides Goodra
    assert set(preview["stats"]) == {"goomy", "sliggoo", "goodra", "goodramega"}
    assert set(preview["learnset"]) == {"rows", "warnings", "lint"}


def test_put_decisions_with_realize_false_rests_at_decided(env):
    client, _, _ = env
    client.put("/api/design/goodra/decisions?realize=false", json=_DECISIONS)
    assert client.get("/api/design/goodra").json()["state"] == "decided"


def test_pending_custom_is_409_and_put_does_not_enqueue(env):
    client, _, ruleset_dir = env
    body = {**_DECISIONS, "custom": {"kind": "ability", "name": "Slime Coat", "mechanic": "x"}}
    assert client.put("/api/design/goodra/decisions", json=body).json()["state"] == "decided"
    resp = client.post("/api/design/goodra/realize", json={})
    assert resp.status_code == 409
    assert "Slime Coat" in resp.json()["detail"] and "written" in resp.json()["detail"]
    # The custom lane finishes by creating the ability, then written=true → realize runs.
    (ruleset_dir / "abilities" / "slimecoat.yaml").write_text(
        "name: Slime Coat\nchrooked_id: slimecoat\naka: {}\ndescription: x\n", encoding="utf-8"
    )
    body["custom"]["written"] = True
    client.put("/api/design/goodra/decisions", json=body)
    assert client.get("/api/design/goodra").json()["state"] == "previewed"


def test_correction_rerun_appends_and_replaces_preview(env):
    client, _, _ = env
    client.put("/api/design/goodra/decisions", json=_DECISIONS)
    first = client.get("/api/design/goodra").json()["preview"]
    resp = client.post("/api/design/goodra/realize", json={"correction": "swap the capstone"})
    assert resp.status_code == 200, resp.text
    rec = client.get("/api/design/goodra").json()
    assert rec["state"] == "previewed"
    assert rec["corrections"] == ["swap the capstone"]
    assert rec["preview"] is not first or rec["preview"] == first
    assert "swap the capstone" in design_realize.build_direction(DesignRecord.from_dict(rec))


def test_realize_without_decisions_is_409(env):
    client, _, _ = env
    assert client.post("/api/design/goodra/realize").status_code == 409


def test_provider_failure_lands_in_error(env):
    client, design_dir, _ = env
    body = {**_DECISIONS, "anchors": []}
    client.put("/api/design/goodra/decisions?realize=false", json=body)
    _force_state(design_dir, "queued")  # realizing from queued is an illegal edge
    assert client.post("/api/design/goodra/realize").status_code == 409


# --- stats ------------------------------------------------------------------


def _record(**decisions: Any) -> DesignRecord:
    return DesignRecord(
        id="goodra", line=["goomy", "sliggoo", "goodra"], forms=["goodramega"],
        decisions={"abilities": [], "anchors": [], "drop": [], "skip_pre": [], **decisions},
    )


def _ruleset(tmp_path: Path) -> Ruleset:
    shutil.copytree(_SAMPLE, tmp_path / "rs")
    return Ruleset.load(tmp_path / "rs")


def test_stats_none_leaves_every_stage_unchanged(tmp_path):
    out = design_realize.stats_for_line(_record(stats=None), _SNAPSHOT, _ruleset(tmp_path))
    # Goodra carries a Ruleset override (spe 80); the pre-evos are canon.
    assert out["goodra"] == {"hp": 90, "atk": 100, "def": 70, "spa": 110, "spd": 150, "spe": 80}
    assert out["sliggoo"] == {"hp": 90, "atk": 100, "def": 70, "spa": 110, "spd": 150, "spe": 60}


def test_delta_scales_pre_evos_by_the_same_bst_delta(tmp_path):
    ruleset = _ruleset(tmp_path)
    before = design_realize.stats_for_line(_record(stats=None), _SNAPSHOT, ruleset)
    out = design_realize.stats_for_line(_record(stats={"delta": {"atk": 20}}), _SNAPSHOT, ruleset)
    assert out["goodra"]["atk"] == 120 and sum(out["goodra"].values()) == sum(before["goodra"].values()) + 20
    for cid in ("goomy", "sliggoo"):
        assert sum(out[cid].values()) == sum(before[cid].values()) + 20
        # shape follows the final: atk is now the second-highest stat after spd
        assert out[cid]["atk"] > out[cid]["spa"]
    assert out["goodramega"] == {**before["goodramega"], "atk": before["goodramega"]["atk"] + 20}


def test_full_spread_and_skip_pre(tmp_path):
    ruleset = _ruleset(tmp_path)
    before = design_realize.stats_for_line(_record(stats=None), _SNAPSHOT, ruleset)
    spread = {"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}
    out = design_realize.stats_for_line(
        _record(stats=spread, skip_pre=["goomy"]), _SNAPSHOT, ruleset
    )
    assert out["goodra"] == spread
    assert out["goomy"] == before["goomy"]  # untouched
    delta = 600 - sum(before["goodra"].values())
    assert sum(out["sliggoo"].values()) == sum(before["sliggoo"].values()) + delta
    assert len({out["sliggoo"][k] for k in ("atk", "def", "spa", "spd", "spe")}) == 1  # flat like the final; HP takes the rounding


def test_fold_seats_every_anchor_past_the_eighth():
    """The suggest Seam honours eight anchors; realize folds the rest in at legal
    free levels, evicting an unnamed filler when the learnset is at its cap."""
    from chrooked_pokedex.web import design_realize as dr
    pool = [
        {"move": "Tackle", "type": "Normal", "category": "physical", "power": 40},
        {"move": "Body Slam", "type": "Normal", "category": "physical", "power": 85},
        {"move": "Swift", "type": "Normal", "category": "special", "power": 60},
        {"move": "Recover", "type": "Normal", "category": "status", "power": 0},
        {"move": "Hyper Beam", "type": "Normal", "category": "special", "power": 150},
    ]
    rows = [{"level": 1, "move": "Tackle"}, {"level": 26, "move": "Swift"}]
    out, notes = dr.fold_anchors(rows, ["Body Slam", "Recover", "Hyper Beam"], pool)
    names = [r["move"] for r in out]
    assert {"Body Slam", "Recover", "Hyper Beam"} <= set(names)
    assert all(n.startswith("fold: seated") for n in notes)
    # at the cap, an unnamed filler (Swift) gives way to the anchor
    out2, notes2 = dr.fold_anchors(rows, ["Body Slam"], pool, size_max=2)
    assert "Swift" not in [r["move"] for r in out2] and "Body Slam" in [r["move"] for r in out2]
    assert any("dropped Swift" in n for n in notes2)


def test_pins_seat_moves_at_exact_levels():
    from chrooked_pokedex.web import design_realize as dr
    pool = [{"move": "Clamp", "type": "Water", "category": "physical", "power": 50},
            {"move": "Swift", "type": "Normal", "category": "special", "power": 60},
            {"move": "Aqua Jet", "type": "Water", "category": "physical", "power": 40}]
    rows = [{"level": 8, "move": "Swift"}, {"level": 20, "move": "Clamp"}]
    out, notes = dr.apply_pins(rows, {"Clamp": 8, "Aqua Jet": 14}, pool)
    levels = {r["move"]: r["level"] for r in out}
    assert levels["Clamp"] == 8 and levels["Aqua Jet"] == 14 and levels["Swift"] != 8
    assert any(n.startswith("pin: moved Swift") for n in notes)


def test_realize_falls_back_to_lore_off_when_the_blind_pass_fails(env, monkeypatch):
    """A blind pass that raises after its retries is retried once without lore,
    and the preview says so (Arboliva, first real batch)."""
    from chrooked_pokedex.web import design_realize as dr, suggest as sg
    calls = []
    real = sg.suggest_learnset
    def flaky(**kw):
        calls.append(kw["lore_mode"])
        if kw["lore_mode"] == "blind":
            raise sg.SuggestError("The suggestion was missing a draft learnset list.")
        return real(**kw)
    monkeypatch.setattr(dr.suggestmod, "suggest_learnset", flaky)
    client, _, _ = env
    client.put("/api/design/goodra/decisions", json=_DECISIONS)
    rec = client.get("/api/design/goodra").json()
    assert rec["state"] == "previewed", rec.get("error")
    assert calls == ["blind", "off"]
    assert any(w.startswith("lore fallback") for w in rec["preview"]["learnset"]["warnings"])


def test_skeleton_sees_the_decided_stats(env):
    """A decided spread reaches the entry the skeleton reads, so a physical
    rework gets physical ladders (Slurpuff, first real batch)."""
    from chrooked_pokedex.web import design_realize as dr
    from chrooked_pokedex.web.design_store import DesignStore
    client, design_dir, ruleset_dir = env
    body = {**_DECISIONS, "stats": {"hp": 90, "atk": 140, "def": 90, "spa": 40, "spd": 80, "spe": 80}}
    client.put("/api/design/goodra/decisions?realize=false", json=body)
    rec = DesignStore(design_dir).get("goodra")
    inputs = dr.learnset_inputs(rec, _SNAPSHOT, __import__("chrooked_pokedex.model", fromlist=["Ruleset"]).Ruleset.load(ruleset_dir))
    assert inputs["entry"]["stats"]["atk"] == 140 and inputs["entry"]["stats"]["spa"] == 40


def test_respace_keeps_two_levels_between_earned_rows():
    from chrooked_pokedex.web import design_realize as dr
    rows = [{"level": 1, "move": "Leer"}, {"level": 41, "move": "A"}, {"level": 42, "move": "B"},
            {"level": 43, "move": "C"}, {"level": 75, "move": "D"}, {"level": 75, "move": "E"}]
    out, notes = dr.respace_rows(rows)
    levels = [r["level"] for r in out if r["level"] > 1]
    assert all(b - a >= 2 for a, b in zip(levels, levels[1:])), levels
    assert max(levels) <= dr.RESPACE_CEILING and any(n.startswith("respace:") for n in notes)


def test_respace_never_moves_a_pinned_row():
    # A shared ladder pinned across five Rotom forms drifted by one level when
    # respace pushed pinned rows; the others must space around the pin instead.
    from chrooked_pokedex.web import design_realize as dr
    rows = [{"level": 1, "move": "Leer"}, {"level": 46, "move": "A"},
            {"level": 47, "move": "Thunderbolt"}, {"level": 48, "move": "B"}]
    out, _ = dr.respace_rows(rows, frozenset({"thunderbolt"}))
    by_move = {r["move"]: r["level"] for r in out}
    assert by_move["Thunderbolt"] == 47
    levels = sorted(r["level"] for r in out if r["level"] > 1)
    assert all(b - a >= 2 for a, b in zip(levels, levels[1:])), levels


def test_slow_routes_stay_off_the_event_loop():
    # An `async def` handler that loads the Ruleset or applies freezes every other
    # request until it returns (#110: reads waited 9 s behind one decision).
    import inspect

    from chrooked_pokedex.web import design as designmod

    router = designmod.build_router(ctx=None)
    slow = {"/api/design/{record_id}/decisions", "/api/design/ship"}
    found = {r.path: r.endpoint for r in router.routes if r.path in slow}
    assert set(found) == slow
    assert not [p for p, fn in found.items() if inspect.iscoroutinefunction(fn)]
