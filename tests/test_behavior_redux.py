"""Redux Mode on Essentials 21 (#121): the generated file, run against stubs of Nova's classes."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from chrooked_pokedex.behavior import redux

pytestmark = pytest.mark.unit


def test_the_file_is_a_static_mod_with_the_shared_compose_runtime():
    text = redux.render_essentials21()
    assert text.startswith("# chrooked:zz_redux\n# mod-group: battle\n# mod-summary: ")
    assert "unless defined?(ChrookedCompose)" in text and "unless defined?(ChrookedLog)" in text
    assert "MenuHandlers.add(:options_menu, :chrooked_redux, {" in text
    assert text.endswith("end\n")


# Stubs with Nova's semantics (005_Event_Handlers.rb, 001_GameData.rb, 001_Battle_Battler.rb),
# then a Krookodile: Intimidate, Moxie, hidden Anger Point.
_PROBE = """
def _INTL(s); s; end
module MenuHandlers; def self.add(*); end; end
module PBEffects; Transform = 0; end
class HandlerHashSymbol
  def initialize; @hash = {}; end
  def [](sym)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    @hash[sym]
  end
  def add(sym, handler = nil, &block); @hash[sym] = handler || block; end
  def trigger(sym, *args)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    handler = self[sym]
    handler&.call(sym, *args)
  end
end
class AbilityHandlerHash < HandlerHashSymbol; end
module GameData
  class Ability
    attr_reader :id
    def initialize(id); @id = id; end
    def ==(other); other.is_a?(Symbol) ? @id == other : @id == other.id; end
    ALL = {}
    def self.exists?(id); ALL.key?(id); end
    def self.try_get(id); ALL[id]; end
    def self.get(id); ALL[id]; end
    def name; @id.to_s.capitalize; end
  end
end
%i[INTIMIDATE MOXIE ANGERPOINT].each { |id| GameData::Ability::ALL[id] = GameData::Ability.new(id).freeze }
class Battle
  def initialize(*); end
  module AbilityEffects
    OnSwitchIn = AbilityHandlerHash.new
    OnEndOfUsingMove = AbilityHandlerHash.new
    SpeedCalc = AbilityHandlerHash.new
    def self.trigger(hash, *args, ret: false)
      r = hash.trigger(*args)
      r.nil? ? ret : r
    end
  end
  class Battler
    attr_accessor :ability_id, :effects
    def initialize(pokemon); @pokemon = pokemon; @ability_id = pokemon.ability_id; @effects = []; end
    def ability; GameData::Ability.try_get(@ability_id); end
    def abilityName; ability ? ability.name : ""; end
    def abilityActive?(*); true; end
    def hasActiveAbility?(check, _ignore = false)
      return check.include?(@ability_id) if check.is_a?(Array)
      ability == check
    end
  end
end
Species = Struct.new(:abilities, :hidden_abilities)
Pokemon = Struct.new(:ability_id, :species_data)
class PokemonSystem; end
$PokemonSystem = PokemonSystem.new
__REDUX__
fired = []
Battle::AbilityEffects::OnSwitchIn.add(:INTIMIDATE, proc { |a, b| fired << a })
splash = nil
Battle::AbilityEffects::OnEndOfUsingMove.add(:MOXIE, proc { |a, b| fired << a; splash = b.abilityName })
Battle::AbilityEffects::SpeedCalc.add(:INTIMIDATE, proc { |a, b, m| m * 2 })
Battle::AbilityEffects::SpeedCalc.add(:MOXIE, proc { |a, b, m| m + 1 })
krook = Battle::Battler.new(Pokemon.new(:INTIMIDATE, Species.new([:INTIMIDATE, :MOXIE], [:ANGERPOINT])))
fx = Battle::AbilityEffects
show = lambda do
  fired.clear
  splash = nil
  fx.trigger(fx::OnSwitchIn, krook.ability, krook)
  fx.trigger(fx::OnEndOfUsingMove, krook.ability, krook)
  speed = fx.trigger(fx::SpeedCalc, krook.ability, krook, 1, ret: 1)
  puts [fired.join("+"), speed, krook.hasActiveAbility?(:MOXIE), krook.hasActiveAbility?([:ANGERPOINT]),
        krook.ability == :INTIMIDATE, splash || "-", krook.abilityName].join(" ")
end
show.call
$PokemonSystem.chrooked_redux = 1
show.call
krook.ability_id = :MOXIE   # Skill Swap gave it Moxie alone
show.call
"""


@pytest.mark.skipif(shutil.which("ruby") is None, reason="ruby not installed")
def test_a_redux_battler_fires_every_species_ability(tmp_path):
    probe = tmp_path / "probe.rb"
    probe.write_text(_PROBE.replace("__REDUX__", redux.render_essentials21()), encoding="utf-8")
    result = subprocess.run(["ruby", str(probe)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "INTIMIDATE 2 false false true - Intimidate",            # Off: its own ability only
        "INTIMIDATE+MOXIE 3 true true true Moxie Intimidate",   # On: Moxie fires too, and the box names
                                                                # Moxie while it runs; speed threads (1*2)+1
        "MOXIE 2 true false false Moxie Moxie",                 # changed ability: that one alone
    ]


# The v21 file Nova and Revival run, pinned byte for byte: the v19 port (#138) shares
# its pieces, and must not move it.
_V21_SHA256 = "3fe2bd1e35f59b1fd65d3581012e40f1e98aba8fbbd3e23eab1dfd02fe6fe150"


def test_the_v21_file_is_unchanged_by_the_v19_port():
    import hashlib

    assert hashlib.sha256(redux.render_essentials21().encode("utf-8")).hexdigest() == _V21_SHA256


def test_the_v19_file_is_the_same_static_mod_with_v19_hooks():
    text = redux.render_essentials19()
    assert text.startswith("# chrooked:zz_redux\n# mod-group: battle\n# mod-summary: ")
    assert "MenuHandlers" not in text
    assert "alias_method :chrooked_redux_add_on_options, :pbAddOnOptions" in text
    assert "class ChrookedV19::BridgedTable" in text and "class AbilityHandlerHash" in text
    assert "unless defined?(ChrookedCompose)" in text and "unless defined?(ChrookedLog)" in text
    assert text.endswith("end\n")


# Stubs with v19's semantics (Solar Eclipse's Event_Handlers HandlerHash2, PokeBattle_Battler,
# UI_Options, Elite Battle DX's splash) and the compat shim's BridgedTable with its
# switch_in adapter (references/essentials19-harness/compat/001), then the Krookodile.
_PROBE_V19 = """
def _INTL(s); s; end
module PBEffects; Transform = 0; end
class HandlerHash2
  def initialize; @hash = {}; end
  def [](sym)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    @hash[sym]
  end
  def add(sym, handler = nil, &block); @hash[sym] = handler || block; end
  def trigger(sym, *args)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    handler = self[sym]
    handler ? handler.call(sym, *args) : nil
  end
end
class AbilityHandlerHash < HandlerHash2; end
class HandlerHashSymbol < HandlerHash2; end
module BattleHandlers
  AbilityOnSwitchIn = AbilityHandlerHash.new      # v19: (ability, battler, battle)
  UserAbilityEndOfMove = AbilityHandlerHash.new
  SpeedCalcAbility = AbilityHandlerHash.new
end
module ChrookedV19
  ADAPTERS = {
    same: { to_v19: ->(h) { h }, to_v21: ->(h) { h } },
    switch_in: {
      to_v19: ->(h) { proc { |a, b, battle| h.call(a, b, battle, false) } },
      to_v21: ->(h) { proc { |a, b, battle, _switch_in| h.call(a, b, battle) } },
    },
  }
  class BridgedTable < HandlerHashSymbol
    attr_reader :v21_name
    def initialize(name, v19, adapter); super(); @v21_name = name; @v19 = v19; @adapter = ADAPTERS.fetch(adapter); @v21_procs = {}.compare_by_identity; end
    def [](sym)
      sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
      handler = @v19[sym]
      return nil if !handler
      @v21_procs[handler] || @adapter[:to_v21].call(handler)
    end
    def add(sym, handler = nil, &block)
      handler ||= block
      wrapped = @adapter[:to_v19].call(handler)
      @v21_procs[wrapped] = handler
      @v19.add(sym, wrapped)
    end
  end
end
module GameData
  class Ability
    attr_reader :id
    def initialize(id); @id = id; end
    def ==(other); other.is_a?(Symbol) ? @id == other : @id == other.id; end
    ALL = {}
    def self.exists?(id); ALL.key?(id.is_a?(Ability) ? id.id : id); end
    def self.try_get(id); id.is_a?(Ability) ? id : ALL[id]; end
    def self.get(id); id.is_a?(Ability) ? id : ALL[id]; end
    def name; @id.to_s.capitalize; end
  end
end
%i[INTIMIDATE MOXIE ANGERPOINT].each { |id| GameData::Ability::ALL[id] = GameData::Ability.new(id).freeze }
class PokeBattle_Battle; def initialize(*); end; end
Battle = PokeBattle_Battle
class PokeBattle_Battler
  attr_accessor :ability_id, :effects, :index
  def initialize(pokemon); @pokemon = pokemon; @ability_id = pokemon.ability_id; @effects = []; @index = 0; end
  def ability; GameData::Ability.try_get(@ability_id); end
  def abilityName; ability ? ability.name : ""; end
  def abilityActive?(*); true; end
  def hasActiveAbility?(check, _ignore = false)
    return check.include?(@ability_id) if check.is_a?(Array)
    ability == check
  end
end
Battle::Battler = PokeBattle_Battler
module Battle::AbilityEffects
  OnSwitchIn = ChrookedV19::BridgedTable.new(:OnSwitchIn, BattleHandlers::AbilityOnSwitchIn, :switch_in)
  OnEndOfUsingMove = ChrookedV19::BridgedTable.new(:OnEndOfUsingMove, BattleHandlers::UserAbilityEndOfMove, :same)
  SpeedCalc = ChrookedV19::BridgedTable.new(:SpeedCalc, BattleHandlers::SpeedCalcAbility, :same)
end
class EnumOption
  attr_reader :name, :values
  def initialize(name, values, get, set); @name = name; @values = values; @get = get; @set = set; end
  def get; @get.call; end
  def set(v); @set.call(v); end
end
class PokemonOption_Scene
  attr_accessor :optionIndex
  def options; @PokemonOptions = pbAddOnOptions([EnumOption.new("Text Speed", %w[Slow Fast], proc { 0 }, proc {})]); end
  def pbAddOnOptions(options); options; end
  def getDescriptionString; "the game's own"; end
end
class PokeBattle_Scene   # Elite Battle DX's splash: the name to show, else the primary's
  attr_reader :shown
  def pbShowAbilitySplash(battler = nil, ability = nil)
    @shown = ability.is_a?(String) ? ability : GameData::Ability.get(battler.ability).name
  end
end
Species = Struct.new(:abilities, :hidden_abilities)
Pokemon = Struct.new(:ability_id, :species_data)
class PokemonSystem; end
$PokemonSystem = PokemonSystem.new
__REDUX__
fired = []
scene = PokeBattle_Scene.new
splash = nil
# The game's own handlers, in v19's arguments (Intimidate's takes no switch_in).
BattleHandlers::AbilityOnSwitchIn.add(:INTIMIDATE, proc { |a, b, battle| fired << a })
BattleHandlers::UserAbilityEndOfMove.add(:MOXIE, proc { |a, b| fired << a; scene.pbShowAbilitySplash(b); splash = scene.shown })
BattleHandlers::SpeedCalcAbility.add(:INTIMIDATE, proc { |a, b, m| m * 2 })
# A port's handler, added through the bridge in v21's arguments.
Battle::AbilityEffects::SpeedCalc.add(:MOXIE, proc { |a, b, m| m + 1 })
krook = Battle::Battler.new(Pokemon.new(:INTIMIDATE, Species.new([:INTIMIDATE, :MOXIE], [:ANGERPOINT])))
opts = PokemonOption_Scene.new
row = opts.options.last
puts [opts.options.length, row.name, row.values.join("/"), row.get].join(" ")
opts.optionIndex = 1
puts opts.getDescriptionString
show = lambda do
  fired.clear
  splash = nil
  # The engine's path (v19 tables), then the ports' and the self-test's (bridged tables).
  BattleHandlers::AbilityOnSwitchIn.trigger(krook.ability, krook, nil)
  BattleHandlers::UserAbilityEndOfMove.trigger(krook.ability, krook, [], nil, nil)
  engine = BattleHandlers::SpeedCalcAbility.trigger(krook.ability, krook, 1) || 1
  Battle::AbilityEffects::OnSwitchIn.trigger(krook.ability, krook, nil, true)
  bridged = Battle::AbilityEffects::SpeedCalc.trigger(krook.ability, krook, 1) || 1
  puts [fired.join("+"), engine, bridged, krook.hasActiveAbility?(:MOXIE), krook.hasActiveAbility?([:ANGERPOINT]),
        krook.ability == :INTIMIDATE, splash || "-", krook.abilityName].join(" ")
end
show.call
row.set(1)
show.call
krook.ability_id = :MOXIE   # Skill Swap gave it Moxie alone
show.call
"""


@pytest.mark.skipif(shutil.which("ruby") is None, reason="ruby not installed")
def test_a_v19_redux_battler_fires_every_species_ability_on_both_table_paths(tmp_path):
    probe = tmp_path / "probe.rb"
    probe.write_text(_PROBE_V19.replace("__REDUX__", redux.render_essentials19()), encoding="utf-8")
    # cwd: ChrookedLog writes chrooked_load.log beside the game, here the tmp folder.
    result = subprocess.run(["ruby", str(probe)], capture_output=True, text=True, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert "ERROR" not in result.stdout, result.stdout
    assert result.stdout.splitlines() == [
        "2 Redux Mode Off/On 0",   # the row is added after the game's, Off on a save that never set it
        "Choose whether every Pokémon in battle has all of its species' abilities at once.",
        "INTIMIDATE+INTIMIDATE 2 2 false false true - Intimidate",                 # Off: its own only
        "INTIMIDATE+MOXIE+INTIMIDATE 3 3 true true true Moxie Intimidate",         # On: Moxie fires on the
                                                    # engine path, the splash names Moxie, speed threads (1*2)+1
        "MOXIE 2 2 true false false Moxie Moxie",                                  # changed ability: alone
    ]
