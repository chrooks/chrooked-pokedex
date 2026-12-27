# chrooked dex lab (mjolnir SE-6, Solar Eclipse): run the Essentials 21 battle self-test
# (references/essentials21-harness/lab/010_battle_selftest.rb) on Essentials v19.1.
# LAB-ONLY - never deploy. scripts/solar_eclipse_selftest.sh copies it in next to the
# v21 self-test, and this file loads after it (011 > 010) to fill the gaps the shim in
# compat/ does not cover, because only the self-test needs them:
#
#   - v19 keeps the player and bag in $Trainer and $PokemonBag, where v21 has $player
#     and $bag; the battle code reads the v19 names, so the throwaway state is mirrored
#     there and restored afterwards, as the self-test restores its own;
#   - v19 has no GameStats ($stats), which the self-test builds; a stub that answers
#     every counter with 0 stands in. v19's pbStartBattle counts battles in
#     $PokemonGlobal, which a boot that has loaded no save lacks;
#   - v19's picture-less battle scene lacks the ability splash methods (the game's own
#     scene has them), so they do nothing here, as the v21 lab's 005 stubs do;
#   - Redux Mode's Options row (#138) has no v21 probe: the `redux` mechanic also opens
#     the game's own Options scene and logs that row (see redux_options_probe below).
class GameStats
  def method_missing(_name, *_args)
    0
  end

  def respond_to_missing?(*_args)
    true
  end
end if !defined?(GameStats)

module ChrookedSelfTest
  class << self
    alias chrooked_v19_with_test_state with_test_state
    def with_test_state(&block)
      chrooked_v19_with_test_state do
        old = [$Trainer, $PokemonBag, $PokemonGlobal]
        $Trainer = $player
        $PokemonBag = $bag
        $PokemonGlobal ||= PokemonGlobalMetadata.new
        begin
          block.call
        ensure
          $Trainer, $PokemonBag, $PokemonGlobal = old
        end
      end
    end
  end
end

class PokeBattle_DebugSceneNoLogging
  def pbShowAbilitySplash(*_args); end if !method_defined?(:pbShowAbilitySplash)
  def pbHideAbilitySplash(*_args); end if !method_defined?(:pbHideAbilitySplash)
  def pbReplaceAbilitySplash(*_args); end if !method_defined?(:pbReplaceAbilitySplash)
end

# Elite Battle DX's pbDisplay draws through scene methods (briefmessage, ...) that the
# picture-less scene never had. They only draw, so any one it lacks does nothing here.
# Its pbSuccessCheckAgainstTarget wrapper re-shows the user's sprite after a miss, so
# the scene has sprites: one stand-in for every key, never hidden.
class PokeBattle_DebugSceneNoLogging
  CHROOKED_SPRITE = Struct.new(:hidden, :visible).new(false, true)

  def sprites
    @chrooked_sprites ||= Hash.new(CHROOKED_SPRITE)
  end
  def method_missing(_name, *_args)
    nil
  end

  def respond_to_missing?(*_args)
    true
  end
end

# The FIGHT phase plays a whole AI-vs-AI battle, which segfaults the borrowed Mac engine
# and, when a port fails mid-battle, stops the boot through the game's error screen
# before the other mechanics run. The measured phases prove the mechanics; FIGHT is
# skipped here and logged as skipped.
module ChrookedSelfTest
  class << self
    alias chrooked_v19_guard guard
    def guard(name, &block)
      return log("FIGHT skipped on v19 (whole battles are proven on a device)") if name == "fight"
      chrooked_v19_guard(name, &block)
    end
  end
end

# v19 has no Battle::ItemEffects registry; the self-test's end-of-round phase asks it
# for the holder's item healing (Leftovers), which v19 keeps in BattleHandlers.
module Battle::ItemEffects
  def self.triggerEndOfRoundHealing(item, battler, battle)
    BattleHandlers.triggerEORHealingItem(item, battler, battle)
  end
end if !defined?(Battle::ItemEffects)

# Measures that read a v21 answer v19 gives another way. Each swaps one probe of a
# port's case for the same question asked the v19 way; the port itself is unchanged.
#
#   - solar_beam (Chloroplast, and Day Lily through it): v21's Solar Beam answers
#     pbIsChargingTurn? false when it fires at once. v19's answers with the value from
#     before its sun test and marks the single turn in @damagingTurn, which is what its
#     engine reads (PokeBattle_TwoTurnMove#pbDamagingMove?, pbInitialEffect). So
#     "charges" is v19's own: no damage this turn.
#   - razoredge / serratedjaw: the spec's Sharpness example, Air Slash, is not a slicing
#     move in Solar Eclipse's own data (flags "be"); the Ruleset's Solar Eclipse layer
#     makes it one (ruleset/targets/solar-eclipse/moves/airslash.yaml). A Slash calc
#     (flags "abefhp", the game's own) is logged beside it as V19NOTE, not scored.
module ChrookedSelfTest
  V19_SLICING_PROBE = %w[razoredge serratedjaw].freeze
  # Moves whose success check runs the methods v21 gave a show_message argument
  # (pbFailsAgainstTarget?, pbImmunityByAbility) and the airborne Ground step.
  V19_ENGINE_MOVES = %i[TACKLE DREAMEATER EARTHQUAKE NIGHTMARE BONERUSH].freeze

  # v19's own engine call, not the probes' v21 one: the success check of a move used by
  # the holder into the foe and by the foe into the holder, with every port loaded.
  # A port wrapper that cannot take the engine's arguments raises here (logged ERROR).
  def self.v19_engine_path(mechanic, spec)
    guard("v19 engine path") do
      results = V19_ENGINE_MOVES.flat_map do |move_id|
        next [] if !GameData::Move.exists?(move_id)
        [true, false].map do |holder_moves|
          b, a, c = pair(spec, move_id)
          a.ability = spec[:ability]
          user, target = holder_moves ? [a, c] : [c, a]
          target.pbSleep if move_id == :DREAMEATER || move_id == :NIGHTMARE
          move = PokeBattle_Move.from_pokemon_move(b, Pokemon::Move.new(move_id))
          move.calcType = move.pbCalcType(user)
          "#{move_id}#{holder_moves ? '>' : '<'}#{user.pbSuccessCheckAgainstTarget(move, user, target) ? 'hit' : 'no'}"
        end
      end
      log("V19ENGINE #{mechanic} #{results.join(' ')}")
    end
  end

  class << self
    alias chrooked_v19_run_phases run_phases
    def run_phases(mechanic, spec)
      checks = (spec[:checks] || []).map do |label, probe|
        next [label, probe] if label != "solar_beam"
        [label, lambda do |t, s|
          _b, holder, _foe = t.pair(s, :SOLARBEAM)
          holder.ability = s[:ability]
          move = holder.moves[0]
          move.pbIsChargingTurn?(holder)
          "charges=#{!move.instance_variable_get(:@damagingTurn)}"
        end]
      end
      chrooked_v19_run_phases(mechanic, spec.merge(checks: checks))
      v19_engine_path(mechanic, spec)
      return if !V19_SLICING_PROBE.include?(mechanic)
      guard("v19 slicing note") do
        (with, _t, _e), (none, _, _) = damage(spec[:user], [spec[:ability], nil], spec[:foe], :SLASH,
                                             hp_fraction: 1.0, neutral: !!spec[:neutral], setup: {})
        log("V19NOTE #{mechanic} move=SLASH with=#{with} none=#{none} ratio=#{format('%.3f', with.to_f / none)}")
      end
    end
  end
end

# Redux Mode's Options row (#138). v19 has no MenuHandlers, so the row comes from
# PokemonOption_Scene#pbAddOnOptions, the scene Solar Eclipse's pause menu and load
# screen open. After the v21 `redux` probe, this opens that scene with a PokemonSystem
# that never set the option (as a save from before the mod), logs the row, the value
# the scene shows for it and its help text, and saves a screenshot of the scene with
# the row selected (chrooked-redux-options.png in the game folder). It scores itself.
module ChrookedSelfTest
  REDUX_SHOT = File.expand_path("chrooked-redux-options.png")
  REDUX_FRAMES = 20

  def self.redux_options_probe
    guard("redux options") do
      old = $PokemonSystem
      $PokemonSystem = PokemonSystem.new
      scene = PokemonOption_Scene.new
      started = false
      begin
        scene.pbStartScene
        started = true
        options = scene.instance_variable_get(:@PokemonOptions)
        sprites = scene.instance_variable_get(:@sprites)
        row = options.index { |o| o.name == "Redux Mode" }
        values = row ? options[row].values.join("/") : "-"
        shown = row ? sprites["option"][row] : nil
        desc = ""
        if row
          sprites["option"].index = row
          scene.instance_variable_set(:@optionIndex, row)
          desc = scene.send(:getDescription).to_s
          sprites["textbox"].text = desc
          REDUX_FRAMES.times { Graphics.update; scene.pbUpdate }
          shot = Graphics.snap_to_bitmap
          shot.to_file(REDUX_SHOT) if shot.respond_to?(:to_file)
          shot.dispose
        end
        unset = $PokemonSystem.instance_variable_get(:@chrooked_redux).nil?
        ok = !row.nil? && values == "Off/On" && shown == 0 && unset && desc.include?("abilities")
        log("REDUX options rows=#{options.length} row=#{row.inspect} values=#{values} shown=#{shown.inspect} " \
            "unset=#{unset} desc=#{desc.inspect} shot=#{File.exist?(REDUX_SHOT)} result=#{ok ? 'PASS' : 'FAIL'}")
      ensure
        scene.pbEndScene if started
        $PokemonSystem = old
      end
    end
  end

  class << self
    alias chrooked_v19_run run
    def run(mechanic)
      chrooked_v19_run(mechanic)
      redux_options_probe if mechanic == "redux"
    end
  end
end
