"""`/api/redesign` (#129) — hermetic over TestClient, with a scripted LLM Port.

The acceptance criteria live here: the main Ruleset never changes, a saved kit leaks
no custom content through the overlay, and hand edits survive a text change.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.model.compose import compose_ruleset
from chrooked_pokedex.web import design_realize, redesign
from chrooked_pokedex.web import lore as loremod
from chrooked_pokedex.web.app import create_app
from test_web_design import _SAMPLE, _SNAPSHOT, _move

pytestmark = pytest.mark.unit

STATS = {"hp": 90, "atk": 100, "def": 70, "spa": 110, "spd": 150, "spe": 60}
SWAP = {**STATS, "atk": 110, "spa": 100}


ABILITIES = {"primary": "Sap Sipper", "secondary": "Gooey", "hidden": "Hydration"}


def _snapshot() -> dict[str, Any]:
    snap = copy.deepcopy(_SNAPSHOT)
    snap["moves"]["tackle"]["flags"] = ["contact"]
    for cid, name in (("dragonclaw", "Dragon Claw"), ("aquatail", "Aqua Tail"), ("bodyslam", "Body Slam")):
        snap["moves"][cid] = _move(cid, name, "Dragon", 80)
    for cid, name in (("hydration", "Hydration"), ("damp", "Damp")):
        snap["abilities"][cid] = {"chrooked_id": cid, "name": name, "description": "x", "aka": {}}
    return snap


def _direction(**over: Any) -> dict[str, Any]:
    return {"headline": "Heavy dragon", "abilities": ABILITIES, "stats": STATS, "keeps": "Its bulk",
            "gives_up": "Its custom ability", "moves": ["Dragon Claw", "Aqua Tail"], **over}


class _Llm:
    def __init__(self) -> None:
        self.replies: list[Any] = []
        self.prompts: list[dict[str, Any]] = []

    def propose(self, **kwargs: Any) -> dict[str, Any]:
        self.prompts.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, _Llm, Path]:
    folder = tmp_path / "ruleset"
    shutil.copytree(_SAMPLE, folder)
    (folder / "abilities" / "mudform.yaml").write_text(
        yaml.safe_dump({"name": "Mud Form", "chrooked_id": "mudform", "description": "Contact moves are boosted."}))
    (folder / "moves" / "mudbomb2.yaml").write_text(yaml.safe_dump({
        "name": "Mudfall", "chrooked_id": "mudfall", "type": "Water", "category": "special", "power": 90}))
    (folder / "species" / "goodra.yaml").write_text(yaml.safe_dump({
        "name": "Goodra", "chrooked_id": "goodra", "stats": STATS,
        "abilities": {"primary": "Mud Form", "secondary": "Gooey", "hidden": "Mud Form"},
        "learnset": [{"level": 1, "move": "Tackle"}, {"level": 30, "move": "Mudfall"}]}))
    for cid in ("goomy", "sliggoo"):  # the main design copies the final's kit down the line
        (folder / "species" / f"{cid}.yaml").write_text(yaml.safe_dump({
            "name": cid.title(), "chrooked_id": cid,
            "abilities": {"primary": "Mud Form", "secondary": "Gooey", "hidden": "Mud Form"}}))
    snap = tmp_path / "snap.json"
    snap.write_text(json.dumps(_snapshot()), encoding="utf-8")
    # The kit builder has its own tests; here it returns the anchors as a ladder.
    monkeypatch.setattr(design_realize, "realize", lambda record, *_: {"learnset": {"rows": [
        {"level": 0, "move": "Body Slam"}, {"level": 1, "move": "Tackle"},
        *({"level": 20 + 10 * i, "move": m} for i, m in enumerate(record.decisions["anchors"]))]}})
    llm = _Llm()
    app = create_app(ruleset_dir=folder, snapshot_path=snap, llm_provider=llm,
                     lore_provider=loremod.NullLoreProvider(), design_dir=tmp_path / "design")
    return TestClient(app, raise_server_exceptions=False), llm, folder


def _rec(client: TestClient) -> dict[str, Any]:
    return client.get("/api/redesign").json()[0]


def _ready(client: TestClient, llm: _Llm) -> dict[str, Any]:
    llm.replies = [{"directions": [_direction(), _direction(headline="Fast dragon", stats=SWAP)]}]
    assert client.post("/api/redesign/goomy").status_code == 200  # any stage names the line
    resp = client.post("/api/redesign/goodra/pick", json={"direction": 0})
    assert resp.status_code == 200 and resp.json()["state"] == "building"
    return _rec(client)


def _main_files(folder: Path) -> dict[str, bytes]:
    return {str(p): p.read_bytes() for p in folder.rglob("*")
            if p.is_file() and "targets" not in p.parts and p.name != "ledger.ndjson"}


def test_draft_sees_todays_kit_and_only_canon_pools(env):
    client, llm, _ = env
    rec = _ready(client, llm)
    prompt = llm.prompts[0]
    assert "Goodra" in prompt["user"] and "Mud Form [CUSTOM, LOST]" in prompt["user"]
    assert "Mud Form" not in prompt["cached_context"] and "Mudfall" not in prompt["cached_context"]
    assert rec["lost"] == ["Mud Form"]
    assert rec["broken_moves"] == ["Tackle", "Mudfall"] and rec["attack_count"] == 2
    assert [d["headline"] for d in rec["directions"]] == ["Heavy dragon", "Fast dragon"]
    assert rec["state"] == "ready" and rec["kit"] == rec["built"]


@pytest.mark.parametrize(("ability", "move", "needs"), [
    ({"chrooked_id": "medium", "description": "Contact moves use the user's Sp. Atk."}, {"flags": ["contact"]}, True),
    ({"chrooked_id": "medium", "description": "Contact moves use the user's Sp. Atk."}, {"flags": ["sound"]}, False),
    ({"chrooked_id": "bonebreaker", "description": ""}, {"flags": ["bone"], "category": "physical", "power": 60}, True),
    ({"chrooked_id": "x", "description": "Heals each turn."}, {"flags": ["contact"]}, False),
])
def test_what_an_ability_needs_is_computed(ability, move, needs):
    assert redesign._needs(ability, move) is needs


def test_only_status_and_evolution_moves_keep_todays_level(env):
    client, llm, _ = env
    _ready(client, llm)
    record = client.app.state.redesign_store.get("goodra")
    rows = [("Growl", 1, "status"), ("Body Slam", 0, "physical"), ("Tackle", 8, "physical")]
    record.today["learnset"] = [{"move": m, "level": lv, "category": c} for m, lv, c in rows]
    design = redesign._as_design(record, ABILITIES, STATS, ["Growl", "Body Slam", "Tackle", "Aqua Tail"])
    assert design.decisions["pins"] == {"Growl": 1, "Body Slam": 0}  # the ladder seats Tackle
    assert design.decisions["anchors"] == ["Tackle", "Aqua Tail"]  # the pins already seat the others
    assert design.decisions["abilities"] == ["Sap Sipper", "Gooey", "Hydration"]


def test_a_working_ability_keeps_its_slot(env):
    client, llm, _ = env  # today: Mud Form / Gooey / Mud Form, and Gooey is canon
    llm.replies = [{"directions": [_direction(abilities={**ABILITIES, "secondary": "Sap Sipper", "primary": "Hydration", "hidden": "Sap Sipper"})] * 2}]
    client.post("/api/redesign/goodra")
    assert [d["abilities"]["secondary"] for d in _rec(client)["directions"]] == ["Gooey", "Gooey"]


def test_ability_options_skip_what_is_used_and_leave_the_kit_alone(env):
    client, llm, _ = env
    before = _ready(client, llm)  # the scripted model had no options reply: the kit still stands
    assert before["state"] == "ready" and before["ability_options"] == []
    option = {"slot": "hidden", "why": "It is a slug.", "but": "Slow."}
    used = {**before["kit"], "abilities": {"primary": "Gooey", "secondary": None, "hidden": None}}
    client.put("/api/redesign/goodra/kit", json=used)
    llm.replies = [{"abilities": [{"name": n, **option} for n in ("Gooey", "Mud Form", "Hydration")]}] * 2
    assert client.post("/api/redesign/goodra/abilities").status_code == 502  # all taken or custom
    first = next(a["name"] for a in client.get("/api/redesign/roster").json()["abilities"] if a["name"] not in ABILITIES.values())
    llm.replies = [{"abilities": [{"name": n, **option} for n in ("Gooey", first.upper(), first)]}]
    rec = client.post("/api/redesign/goodra/abilities").json()
    assert rec["ability_options"] == [{"name": first, **option}]
    assert rec["kit"]["abilities"]["primary"] == "Gooey" and rec["hand"]["abilities"]


def test_a_pre_evo_with_its_own_kit_is_left_alone(env):  # Eevee, Magikarp
    client, llm, folder = env
    (folder / "species" / "goomy.yaml").unlink()
    kit = _ready(client, llm)["kit"]
    assert client.post("/api/redesign/goodra/confirm", json={"kit": kit}).status_code == 200
    assert set(Ruleset.load_namespace(folder, "closed").species) == {"sliggoo", "goodra", "goodramega"}


def test_a_mega_keeps_its_canon_ability_and_loses_only_the_custom_one(env):  # Mega Absol
    client, llm, folder = env
    (folder / "species" / "goodramega.yaml").write_text(yaml.safe_dump({
        "name": "Mega Goodra", "chrooked_id": "goodramega",
        "abilities": {"primary": "Mud Form", "secondary": "Damp", "hidden": "Damp"}}))
    kit = _ready(client, llm)["kit"]
    assert client.post("/api/redesign/goodra/confirm", json={"kit": kit}).status_code == 200
    mega = Ruleset.load_namespace(folder, "closed").species["goodramega"].abilities
    assert (mega.primary, mega.secondary, mega.hidden) == ("Damp",) * 3


def test_the_roster_says_what_each_move_is(env):
    moves = {m["name"]: m for m in env[0].get("/api/redesign/roster").json()["moves"]}
    assert moves["Dragon Claw"] == {"name": "Dragon Claw", "type": "Dragon", "category": "physical", "power": 80}
    assert "Mudfall" not in moves


def test_an_empty_slot_is_saved_as_the_primary(env):
    client, llm, folder = env
    kit = {**_ready(client, llm)["kit"], "abilities": {"primary": "Sap Sipper", "secondary": None, "hidden": None}}
    assert client.post("/api/redesign/goodra/confirm", json={"kit": kit}).status_code == 200
    saved = Ruleset.load_namespace(folder, "closed").species["goodra"].abilities
    assert (saved.primary, saved.secondary, saved.hidden) == ("Sap Sipper",) * 3


def test_custom_names_and_wrong_totals_are_refused_then_retried(env):
    client, llm, _ = env
    bad = {"directions": [_direction(abilities={**ABILITIES, "primary": "Mud Form"}), _direction(stats={**STATS, "hp": 200})]}
    llm.replies = [bad, {"directions": [_direction(), _direction()]}]
    client.post("/api/redesign/goodra")
    assert _rec(client)["state"] == "pick"
    assert "'Mud Form' (primary) is not in closed games" in llm.prompts[1]["user"]


def test_failed_jobs_return_to_a_state_with_a_retry(env):
    client, llm, _ = env
    llm.replies = [RuntimeError("no credit")]
    client.post("/api/redesign/goodra")
    assert (_rec(client)["state"], _rec(client)["error"]) == ("queued", "no credit")
    _ready(client, llm)
    llm.replies = [RuntimeError("no credit")]
    client.post("/api/redesign/goodra/change", json={"words": "faster", "kit": _rec(client)["kit"]})
    assert (_rec(client)["state"], _rec(client)["error"]) == ("ready", "no credit")


def test_a_job_lost_to_a_restart_is_recovered_on_read(env):
    client, llm, _ = env
    _ready(client, llm)
    store = client.app.state.redesign_store
    store.update("goodra", ("ready",), state="building")
    rec = _rec(client)
    assert rec["state"] == "ready" and "restarted" in rec["error"]


def test_hand_edits_survive_a_text_change_and_reset(env):
    client, llm, _ = env
    rec = _ready(client, llm)
    mine = {"abilities": {**ABILITIES, "hidden": None}, "stats": {**STATS, "hp": 95}, "learnset": [
        {"level": 0, "move": "Body Slam"}, {"level": 1, "move": "tackle"}, {"level": 44, "move": "Dragon Claw"}]}
    hand = client.put("/api/redesign/goodra/kit", json=mine).json()["hand"]
    assert hand == {"abilities": ["hidden"], "stats": ["hp"], "moves": ["Dragon Claw"], "removed": ["Aqua Tail"]}
    llm.replies = [{"abilities": {"primary": "Hydration", "secondary": "Gooey", "hidden": "Sap Sipper"}, "stats": {**STATS, "hp": 1, "spe": 70},
                    "remove": ["Dragon Claw", "Tackle"],
                    "put": [{"move": "Aqua Tail", "level": 9}, {"move": "Dragon Claw", "level": 9},
                            {"move": "Dragon Pulse", "level": 50}]}]
    client.post("/api/redesign/goodra/change", json={"words": "faster", "kit": mine})
    rec = _rec(client)
    assert rec["error"] is None, rec["error"]
    assert rec["kit"]["abilities"] == {"primary": "Hydration", "secondary": "Gooey", "hidden": None}
    assert rec["kit"]["stats"]["hp"] == 95 and rec["kit"]["stats"]["spe"] == 70
    assert rec["kit"]["learnset"] == [{"level": 0, "move": "Body Slam"}, {"level": 44, "move": "Dragon Claw"},
                                      {"level": 50, "move": "Dragon Pulse"}]
    # An edit after the change can be undone without losing the earlier ones.
    client.put("/api/redesign/goodra/kit", json={**rec["kit"], "abilities": ABILITIES})
    back = client.post("/api/redesign/goodra/reset").json()
    assert back["kit"] == rec["kit"] and back["hand"] == hand


@pytest.mark.parametrize("patch", [
    {"abilities": {**ABILITIES, "hidden": "Mud Form"}}, {"abilities": {**ABILITIES, "hidden": "Gooey"}},
    {"abilities": {**ABILITIES, "primary": None}}, {"learnset": [{"level": 5, "move": "Mudfall"}]}, {"learnset": []},
    {"learnset": [{"level": 101, "move": "Tackle"}]}, {"stats": {**STATS, "hp": 256}}, {"stats": {"hp": 1}},
])
def test_a_kit_the_game_cannot_hold_is_refused_and_not_saved(env, patch):
    client, llm, folder = env
    kit = {**_ready(client, llm)["kit"], **patch}
    assert client.put("/api/redesign/goodra/kit", json=kit).status_code == 422
    assert client.post("/api/redesign/goodra/confirm", json={"kit": kit}).status_code == 422
    assert not (folder / "targets" / "closed").exists()


def test_confirm_saves_the_family_apart_and_leaks_nothing_custom(env):
    client, llm, folder = env
    kit = _ready(client, llm)["kit"]
    before = _main_files(folder)
    done = client.post("/api/redesign/goodra/confirm", json={"kit": kit})
    assert done.status_code == 200, done.text
    assert done.json()["state"] == "done"
    assert _main_files(folder) == before
    overlay = Ruleset.load_namespace(folder, "closed")
    assert set(overlay.species) == {"goomy", "sliggoo", "goodra", "goodramega"}
    merged = compose_ruleset(Ruleset.load(folder), overlay)
    final = merged.species["goodra"]
    assert (final.abilities.primary, final.abilities.secondary, final.abilities.hidden) == ("Sap Sipper", "Gooey", "Hydration")
    assert [m.move for m in final.learnset] == ["Body Slam", "Tackle", "Dragon Claw", "Aqua Tail"]
    assert merged.species["goodramega"].learnset == final.learnset
    assert overlay.species["goodramega"].abilities is None  # its own ability is canon
    assert [m.move for m in merged.species["goomy"].learnset] == ["Tackle", "Dragon Claw", "Aqua Tail"]
    # Done is read-only until reopened.
    assert client.put("/api/redesign/goodra/kit", json=kit).status_code == 409
    assert client.post("/api/redesign/goodra/reopen").json()["state"] == "ready"


def test_leave_skip_and_illegal_moves(env):
    client, llm, folder = env
    llm.replies = [{"directions": [_direction(), _direction()]}] * 2
    client.post("/api/redesign/goodra")
    client.post("/api/redesign/vaporeon")
    assert client.post("/api/redesign/eevee").status_code == 422  # branches
    assert client.post("/api/redesign/goodra/pick", json={"direction": 9}).status_code == 422
    assert client.post("/api/redesign/goodra/pick", json={}).status_code == 422
    client.post("/api/redesign/goodra/skip")
    assert [r["id"] for r in client.get("/api/redesign").json()] == ["vaporeon", "goodra"]
    assert client.post("/api/redesign/goodra/leave").json()["left_as_is"] is True
    assert client.post("/api/redesign/goodra/confirm", json={}).status_code == 422
    assert client.post("/api/redesign/goodra/reopen").json()["state"] == "pick"
    assert not (folder / "targets" / "closed").exists()


def test_words_become_a_direction_of_their_own(env):
    client, llm, _ = env
    llm.replies = [{"directions": [_direction(), _direction()]}]
    client.post("/api/redesign/goodra")
    llm.replies = [_direction(headline="Wall", abilities={**ABILITIES, "primary": "Hydration", "hidden": "Sap Sipper"})]
    client.post("/api/redesign/goodra/pick", json={"words": "make it a wall"})
    rec = _rec(client)
    assert rec["choice"]["headline"] == "Wall" and rec["kit"]["abilities"]["primary"] == "Hydration"
    assert any("make it a wall" in p["user"] for p in llm.prompts)


def test_no_route_holds_the_event_loop(env):
    import inspect

    routes = redesign.build_router(type("Ctx", (), {"store": None})()).routes
    assert routes and not [r.path for r in routes if inspect.iscoroutinefunction(r.endpoint)]
