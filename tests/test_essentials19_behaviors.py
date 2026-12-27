"""Solar Eclipse's behavior install (scripts/essentials19_behaviors.py): Redux Mode, rendered
for v19, is the one static mod it installs (#138); the v21 UI mods stay out."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from chrooked_pokedex.appliers import static_mods
from chrooked_pokedex.appliers.essentials import behavior_install
from chrooked_pokedex.behavior import redux
from chrooked_pokedex.model import Ruleset
from chrooked_pokedex.report import ApplyReport

pytestmark = pytest.mark.unit

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "essentials19_behaviors.py"


def _script():
    spec = importlib.util.spec_from_file_location("essentials19_behaviors", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _mods(game: Path) -> Path:
    return game / behavior_install.MODS_DIR


def test_the_v19_catalog_is_redux_alone():
    assert [m.id for m in static_mods.essentials19_catalog()] == ["redux"]
    assert {m.id for m in static_mods.essentials21_catalog()} > {"redux"}


def test_the_installer_writes_v19_redux_for_a_v19_game(tmp_path):
    report = ApplyReport()
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), report, source_dir=tmp_path / "none", static_version="essentials19")
    assert sorted(p.name for p in _mods(tmp_path).iterdir()) == ["chrooked_zz_redux.rb"]
    assert (_mods(tmp_path) / "chrooked_zz_redux.rb").read_text(encoding="utf-8") == redux.render_essentials19()
    assert [(e.status, e.chrooked_id) for e in report.entries] == [("applied", "zz_redux")]


def test_a_v19_target_can_still_turn_redux_off(tmp_path):
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), ApplyReport(), source_dir=tmp_path / "none", static_version="essentials19")
    report = ApplyReport()
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), report, source_dir=tmp_path / "none",
        mods_off=frozenset({"redux"}), static_version="essentials19")
    assert not (_mods(tmp_path) / "chrooked_zz_redux.rb").exists()
    assert [(e.status, e.chrooked_id) for e in report.entries] == [("held", "redux")]


def test_the_solar_eclipse_script_installs_redux_and_no_v21_ui_mod(tmp_path):
    report = tmp_path / "behaviors.json"
    assert _script().main([str(tmp_path), "--as", "solar-eclipse", "--report", str(report)]) == 0
    body = json.loads(report.read_text(encoding="utf-8"))
    assert "zz_redux" in body["installed"]
    assert not [i for i in body["installed"] if i.startswith("zz_") and i != "zz_redux"]
    redux_entries = [e for e in body["entries"] if e["chrooked_id"] in ("zz_redux", "redux")]
    assert [e["status"] for e in redux_entries] == ["applied"]
    assert (_mods(tmp_path) / "chrooked_zz_redux.rb").read_text(encoding="utf-8") == redux.render_essentials19()
