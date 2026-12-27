"""Solar Eclipse's behavior install (scripts/essentials19_behaviors.py): its static mods are
Redux Mode, rendered for v19 (#138), the hand-written B-to-Run (#139), Type Lure (#141) and
Level Up All (#140); the v21 UI mods stay out."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from chrooked_pokedex.appliers import static_mods
from chrooked_pokedex.appliers.essentials import behavior_install
from chrooked_pokedex.behavior import redux, type_lure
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


_RUN_SOURCE = static_mods.ESSENTIALS19_DIR / "chrooked_zz_run.rb"
# The Rejuv B-to-Run Rejuvenation runs, pinned byte for byte: the v19 one (#139) is its own file.
_REJUV_RUN = static_mods.ESSENTIALS19_DIR.parent / "rejuv-harness" / "chrooked_zz_run.rb"
_REJUV_RUN_SHA256 = "1b273d66465671b66909cbbe526610eeb276718f93e686863aeec2d651cebb77"
_LEVELALL_SOURCE = static_mods.ESSENTIALS19_DIR / "chrooked_zz_pclevelall.rb"
# The Level Up All ports the v19 one (#140) comes from, pinned byte for byte.
_V21_LEVELALL = static_mods.ESSENTIALS21_DIR / "chrooked_zz_pclevelall.rb"
_V21_LEVELALL_SHA256 = "f52429f9850e1167e785f1e777c73d66803c3da57a3a91914dcc06423e7fe1a0"
_REJUV_LEVELALL = static_mods.ESSENTIALS19_DIR.parent / "rejuv-harness" / "chrooked_zz_pclevelall.rb"
_REJUV_LEVELALL_SHA256 = "18cc32e75ab766426b8d0ac3684eb7e2a0d77fcf5efd4ee03ba861b8f750f349"


def test_the_v19_catalog_is_level_up_all_redux_b_to_run_and_type_lure():
    assert [(m.id, m.group) for m in static_mods.essentials19_catalog()] == [
        ("pclevelall", "convenience"), ("redux", "battle"), ("run", "convenience"),
        ("type_lure", "convenience")]


def test_the_v19_level_up_all_leaves_v21_and_rejuv_alone():
    assert hashlib.sha256(_V21_LEVELALL.read_bytes()).hexdigest() == _V21_LEVELALL_SHA256
    assert hashlib.sha256(_REJUV_LEVELALL.read_bytes()).hexdigest() == _REJUV_LEVELALL_SHA256
    assert _LEVELALL_SOURCE.read_bytes() != _V21_LEVELALL.read_bytes()


def test_the_v19_b_to_run_leaves_rejuv_and_v21_alone():
    assert hashlib.sha256(_REJUV_RUN.read_bytes()).hexdigest() == _REJUV_RUN_SHA256
    assert [m.id for m in static_mods.essentials21_catalog()] == [
        "abilityresync", "companion", "pclevelall", "redux"]


def test_the_installer_writes_v19_redux_for_a_v19_game(tmp_path):
    report = ApplyReport()
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), report, source_dir=tmp_path / "none", static_version="essentials19")
    assert sorted(p.name for p in _mods(tmp_path).iterdir()) == [
        "chrooked_zz_pclevelall.rb", "chrooked_zz_redux.rb", "chrooked_zz_run.rb",
        "chrooked_zz_type_lure.rb"]
    assert (_mods(tmp_path) / "chrooked_zz_pclevelall.rb").read_bytes() == _LEVELALL_SOURCE.read_bytes()
    assert (_mods(tmp_path) / "chrooked_zz_type_lure.rb").read_text(
        encoding="utf-8") == type_lure.render_essentials19()
    assert (_mods(tmp_path) / "chrooked_zz_run.rb").read_bytes() == _RUN_SOURCE.read_bytes()
    assert (_mods(tmp_path) / "chrooked_zz_redux.rb").read_text(encoding="utf-8") == redux.render_essentials19()
    assert [(e.status, e.chrooked_id) for e in report.entries] == [
        ("applied", "zz_pclevelall"), ("applied", "zz_redux"), ("applied", "zz_run"),
        ("applied", "zz_type_lure")]


def test_a_v19_target_can_still_turn_redux_off(tmp_path):
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), ApplyReport(), source_dir=tmp_path / "none", static_version="essentials19")
    report = ApplyReport()
    behavior_install.install_behaviors(
        tmp_path, Ruleset(), report, source_dir=tmp_path / "none",
        mods_off=frozenset({"redux"}), static_version="essentials19")
    assert not (_mods(tmp_path) / "chrooked_zz_redux.rb").exists()
    assert (_mods(tmp_path) / "chrooked_zz_run.rb").exists()
    assert [(e.status, e.chrooked_id) for e in report.entries] == [("held", "redux")]


def test_the_solar_eclipse_script_installs_its_static_mods_and_no_v21_ui_mod(tmp_path):
    report = tmp_path / "behaviors.json"
    assert _script().main([str(tmp_path), "--as", "solar-eclipse", "--report", str(report)]) == 0
    body = json.loads(report.read_text(encoding="utf-8"))
    assert [i for i in body["installed"] if i.startswith("zz_")] == [
        "zz_pclevelall", "zz_redux", "zz_run", "zz_type_lure"]
    redux_entries = [e for e in body["entries"] if e["chrooked_id"] in ("zz_redux", "redux")]
    assert [e["status"] for e in redux_entries] == ["applied"]
    assert (_mods(tmp_path) / "chrooked_zz_redux.rb").read_text(encoding="utf-8") == redux.render_essentials19()
