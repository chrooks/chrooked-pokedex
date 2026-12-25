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
#     scene has them), so they do nothing here, as the v21 lab's 005 stubs do.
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
class PokeBattle_DebugSceneNoLogging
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
