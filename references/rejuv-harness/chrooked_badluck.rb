# chrooked:badluck
# Bad Luck — "Foes can't crit, deal minimum damage, have 5% less accuracy, and
#             their moves' added effects never trigger." (Elite Redux port)
#   Aura: every clause applies when the move's USER is an opponent of a
#   battler that has Bad Luck, is not fainted, and whose ability works
#   (Gastro Acid / Neutralizing Gas switch it off). Allies are unaffected.
#   Mold Breaker, Teravolt and Turboblaze on the move's user bypass it (Chris,
#   2026-12-30): a mold-breaking foe ignores the whole aura.
#   crit:      pbCritRate? => -1 (criticals impossible; the AI's preview sees it)
#   min roll:  pbCalcDamage arms a flag on the battle; PokeBattle_Battle#pbRandom
#              answers 0 to the one pbRandom(16) the damage roll makes
#              (Battle_Move.rb `random = 85 + @battle.pbRandom(16)`), so the roll
#              is 85. Nothing else in pbCalcDamage draws pbRandom(16).
#   accuracy:  pbCalcAccuracy result x0.95 (rounded); -1 (can't miss) and 0
#              (auto-miss) untouched, so sure-hit moves stay sure.
#   effects:   additionalEffectChance => false, which covers pbAdditionalEffect,
#              pbSecondAdditionalEffect and pbAdditionalEffectSelf (Battler.rb
#              ~6001) — 100% chances and self-boosts (Flame Charge) included.
# SUBSET / limits (Rejuv):
#   - With the player's No_Damage_Rolls switch on, Rejuv uses a fixed 93 roll
#     and never calls pbRandom(16); Bad Luck leaves that fixed roll alone.
#   - Field rolls drawn through @battle.field.getRoll (a few field effects) are
#     not pinned.
#   - The AI's pbRoughDamage models no roll, so it does not see the min roll.
#   - King's Rock / Razor Fang flinch (Battler.rb ~3555) is an item roll, not
#     the move's added effect; left alone by design.
# Test cases:
#   - foe at +2 crit stage uses Slash into the holder => never a crit
#   - foe Tackle into the holder => always the 85 roll
#   - foe Tackle (100 acc) into the holder => accuracy 95
#   - foe Ember into the holder => no burn roll
#   - holder fainted => foe Ember rolls its 10% normally
#   - holder's own Ember => rolls its 10% normally
#   - Mold Breaker foe Ember into the holder => rolls its 10% normally
# Prepend + super only (never alias_method); every class guarded with defined?()
# so the stub harness loads this file without a NameError.

module ChrookedBadLuck
  ABILITIES = [:BADLUCK].freeze
  MIN_ROLL_SIDES = 16 # the damage roll draws pbRandom(16)
  MOLD_BREAKERS = [:MOLDBREAKER, :TERAVOLT, :TURBOBLAZE].freeze

  # True when `user` faces a live, working Bad Luck holder.
  def self.active_against?(battle, user)
    return false if battle.nil? || user.nil? || !battle.respond_to?(:battlers)
    return false if Chrooked.ability_in?(MOLD_BREAKERS, user.ability)
    battle.battlers.any? do |b|
      next false if b.nil? || b.isFainted?
      next false unless user.pbIsOpposing?(b.index)
      next false unless Chrooked.ability_in?(ABILITIES, b.ability)
      !b.respond_to?(:abilityWorks?) || b.abilityWorks?
    end
  end

  def self.log(what, move, user)
    Chrooked.log("BADLUCK #{what} #{move}: user=#{user.respond_to?(:index) ? user.index : '-'}")
  end
end

if defined?(PokeBattle_Move)
  module ChrookedBadLuckMove
    def pbCritRate?(attacker, opponent, *rest)
      rate = super
      return rate if rate < 0
      return rate unless ChrookedBadLuck.active_against?(@battle, attacker)
      -1
    end

    def pbCalcAccuracy(attacker, opponent, *rest)
      acc = super
      return acc if !acc.is_a?(Numeric) || acc <= 0
      return acc unless ChrookedBadLuck.active_against?(@battle, attacker)
      (acc * 0.95).round
    end

    def additionalEffectChance(user, addeffect, hitcount, *rest)
      if ChrookedBadLuck.active_against?(@battle, user)
        ChrookedBadLuck.log("veto added effect", @move, user) if addeffect.to_i > 0
        return false
      end
      super
    end

    def pbCalcDamage(attacker, opponent, *args, **kwargs)
      battle = @battle
      return super unless battle && ChrookedBadLuck.active_against?(battle, attacker)
      prior = battle.instance_variable_get(:@chrooked_badluck_min_roll)
      battle.instance_variable_set(:@chrooked_badluck_min_roll, true)
      begin
        super
      ensure
        battle.instance_variable_set(:@chrooked_badluck_min_roll, prior)
      end
    end
  end
  PokeBattle_Move.prepend(ChrookedBadLuckMove)
end

if defined?(PokeBattle_Battle)
  module ChrookedBadLuckBattle
    def pbRandom(x = 1.0)
      return 0 if @chrooked_badluck_min_roll && x == ChrookedBadLuck::MIN_ROLL_SIDES
      super
    end
  end
  PokeBattle_Battle.prepend(ChrookedBadLuckBattle)
end
