"""Type Lure on Essentials v19 (#141): the generated file, run against stubs of Solar Eclipse's classes."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from chrooked_pokedex.behavior import type_lure

pytestmark = pytest.mark.unit


def test_the_v19_file_is_a_static_mod():
    text = type_lure.render_essentials19()
    assert text.startswith("# chrooked:zz_type_lure\n# mod-group: convenience\n# mod-summary: ")
    assert "EnumOption2.new" in text
    assert "alias_method :chrooked_type_lure_choose, :choose_wild_pokemon" in text
    assert text.endswith("end\n")


# v19's shapes: PokemonEncounters' stored tables (sorted in place by the pick),
# PokemonOption_Scene#pbAddOnOptions, and GameData::Type with a pseudo type.
_STUBS = """
def _INTL(s); s; end
class PokemonSystem; end
module GameData
  Type = Struct.new(:id, :name, :pseudo_type)
  class Type
    ALL = [new(:NORMAL, "Normal", false), new(:QMARKS, "???", true), new(:DARK, "Dark", false),
           new(:BUG, "Bug", false)]
    def self.each(&block); ALL.each(&block); end
    def self.get(id); ALL.find { |t| t.id == id }; end
  end
  Species = Struct.new(:type1, :type2)
  class Species
    ALL = { :RATTATA => new(:NORMAL, :NORMAL), :SPIRITOMB => new(:GHOST, :DARK),
            :CATERPIE => new(:BUG, :BUG) }
    def self.get(id); ALL[id]; end
  end
end
EnumOption2 = Struct.new(:name, :values, :get_proc, :set_proc)
class PokemonOption_Scene
  def pbAddOnOptions(options); options; end
  def getDescriptionString; "vanilla"; end
end
class PokemonEncounters
  attr_reader :tables
  def initialize(tables); @encounter_tables = tables; @tables = tables; end
  def choose_wild_pokemon(enc_type, chance_rolls = 1)
    list = @encounter_tables[enc_type]
    list.sort! { |a, b| b[0] <=> a[0] }
    pick = list[rand(list.length)]
    [pick[1], chance_rolls]
  end
end
"""

_CHECKS = """
def check(label, ok); puts "#{label} #{ok}"; end
$PokemonSystem = PokemonSystem.new
check "unset", $PokemonSystem.chrooked_type_lure == 0
check "types", ChrookedTypeLure.types == [:BUG, :DARK, :NORMAL]
table = [[10, :RATTATA, 1, 1], [20, :SPIRITOMB, 1, 1]]
enc = PokemonEncounters.new(:Land => table)
pick = lambda { |rolls| Array.new(200) { enc.choose_wild_pokemon(:Land, rolls) }.uniq.sort_by(&:to_s) }
$PokemonSystem.chrooked_type_lure = 2
before = table.map(&:dup)
check "dark", pick.call(3) == [[:SPIRITOMB, 3]]
check "untouched", enc.tables[:Land].equal?(table) && table == before
$PokemonSystem.chrooked_type_lure = 1
check "fallback", pick.call(1).length == 2
$PokemonSystem.chrooked_type_lure = 0
check "off", pick.call(1).length == 2
$PokemonSystem.chrooked_type_lure = 2
def (GameData::Species).get(_id); raise "boom" if $boom; GameData::Species::ALL[_id]; end
class PokemonEncounters
  alias_method :stub_choose, :chrooked_type_lure_choose
  def chrooked_type_lure_choose(*); raise "boom"; end
end
(enc.choose_wild_pokemon(:Land) rescue nil)
check "restored_after_raise", enc.tables[:Land].equal?(table)
row = PokemonOption_Scene.new.pbAddOnOptions([]).last
check "row", row.name == "Type Lure" && row.values == ["Off", "Bug", "Dark", "Normal"]
check "shown", row.get_proc.call == 2
scene = PokemonOption_Scene.new
scene.instance_variable_set(:@PokemonOptions, [row])
scene.instance_variable_set(:@optionIndex, 0)
check "desc", scene.getDescriptionString ==
  "Wild Pokémon are only the chosen type, where this area has any. Off by default."
"""


def _run(tmp_path, stubs: str, checks: str) -> str:
    probe = tmp_path / "probe.rb"
    probe.write_text(
        "# encoding: utf-8\n" + stubs + type_lure.render_essentials19() + checks, encoding="utf-8")
    result = subprocess.run(
        ["ruby", str(probe)], capture_output=True, text=True, cwd=tmp_path, check=True)
    return result.stdout


@pytest.mark.skipif(shutil.which("ruby") is None, reason="needs ruby")
def test_the_lure_filters_only_when_on_and_leaves_the_table_alone(tmp_path):
    lines = _run(tmp_path, _STUBS, _CHECKS).splitlines()
    assert lines == [f"{name} true" for name in (
        "unset", "types", "dark", "untouched", "fallback", "off",
        "restored_after_raise", "row", "shown", "desc")]


@pytest.mark.skipif(shutil.which("ruby") is None, reason="needs ruby")
def test_a_game_without_choose_wild_pokemon_is_logged_as_an_error(tmp_path):
    stubs = _STUBS.split("class PokemonEncounters")[0]
    _run(tmp_path, stubs, "")
    log = (tmp_path / "chrooked_load.log").read_text(encoding="utf-8")
    assert "[chrooked:zz_type_lure] ERROR" in log and "no choose_wild_pokemon" in log
