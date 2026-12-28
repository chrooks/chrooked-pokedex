# chrooked dex lab (Solar Eclipse): the AI crit-estimate probe. LAB-ONLY - never deploy.
# `scripts/solar_eclipse_selftest.sh aicrit` runs v19's AI damage estimate
# (PokeBattle_AI#pbRoughDamage, which calls the CriticalCalc tables outside
# pbIsCritical?) for a Night Stalker holder at best skill. Before the shim recorded
# the AI's move, the v21 crit handler got a nil move and raised NoMethodError on the
# first trainer turn. A probe without a spec: its AICRIT line, result=PASS/FAIL, is
# its score.
module ChrookedSelfTest
  def self.aicrit_probe
    b = battle(mon(:ABSOL, [:NIGHTSLASH]), mon(:RATTATA, [:TACKLE]))
    b.pbCreateBattler(0, b.pbParty(0)[0], 0)
    b.pbCreateBattler(1, b.pbParty(1)[0], 0)
    user = b.battlers[0]
    target = b.battlers[1]
    user.ability = :NIGHTSTALKER
    move = PokeBattle_Move.from_pokemon_move(b, Pokemon::Move.new(:NIGHTSLASH))
    ai = b.instance_variable_get(:@battleAI)
    error = nil
    damage = begin
      ai.pbRoughDamage(move, user, target, 100, move.baseDamage)
    rescue StandardError => e
      error = "#{e.class}: #{e.message} @ #{(e.backtrace || [])[0, 2].join(' | ')}"
      nil
    end
    cleared = ChrookedV19.crit_move.nil?
    ok = error.nil? && damage.is_a?(Numeric) && damage > 0 && cleared
    log("AICRIT ability=NIGHTSTALKER move=NIGHTSLASH damage=#{damage.inspect} " \
        "crit_move_cleared=#{cleared} error=#{error || '-'} result=#{ok ? 'PASS' : 'FAIL'}")
  end

  class << self
    alias chrooked_aicrit_probe_run run
    def run(mechanic)
      return guard("aicrit probe") { aicrit_probe } if mechanic == "aicrit"
      chrooked_aicrit_probe_run(mechanic)
    end
  end
end
