# chrooked:burnout
# Burnout — "Moves deal 1.3x damage, but the user loses 1/10 of its max HP after
# each damaging move." A Life Orb as an ability (Mega Houndoom).
#   damage-calc: a damaging move => x PBMults::RootOrb (5324/4096, Rejuv's Life Orb 1.3x)
#   after-move:  once per move that hit => lose floor(max HP / 10), min 1
#
# Modelled on Rejuv's own Life Orb (Battler.rb pbUseMove ~7094):
#   recoil when any target's hitflag is :Success (a hit on a substitute counts),
#   never for a Magic Guard user (@battle.magicGuardAbilities: Magic Guard, and
#   Wonder Guard on Colosseum), never when the user has Sheer Force and the move
#   has an added effect (user.ability == :SHEERFORCE && move.effect > 0 — only a
#   Redux multi-ability holder can have both), then pbFaint if the recoil KOs.
#   Rejuv's Life Orb has no min-1 clamp; Burnout clamps to 1 per the spec.
# Life Orb and Burnout STACK: the damage mod multiplies on top of the vanilla
# RootOrb finalmult (~1.69x), and both recoils land (2/10 max HP), Life Orb's first.
#
# Seams (prepend + super, no alias_method):
#   - CHROOKED_DAMAGE_MODS[:BURNOUT] for the boost (the AI's pbRoughDamage reads it).
#   - pbEffectsOnDealingDamage, which pbUseMove calls once per target per hit with
#     hitflag :Success on a damaging move: ARMS the user (stamped with its Pokemon
#     and the turn, so a stale arm can never fire on a later move or a replacement).
#   - CHROOKED_AFTER_MOVE settles it once per move, after vanilla Life Orb.
#   - carryOutUserSwitch / carryOutForcedSwitch settle it first, so a U-turn, Volt
#     Switch, Eject Button or Red Card still takes the recoil before the user leaves
#     (vanilla Life Orb also fires before those switches).
# SUBSET: no Burnout recoil on a Future Sight / Doom Desire hit that lands later
# (Rejuv's Life Orb has its own path for those in Battle.rb ~5712, outside
# pbUseMove); that hit's damage is still boosted.
#
# Test cases (burnout_check.rb; drive in-game for proof):
#   - Tackle => 1.3x; Swords Dance => no recoil
#   - Tackle hits => loses floor(max HP / 10) once
#   - Double Hit (two hits) => loses 1/10 once, not twice
#   - a move that dealt no damage (missed, immune) => no recoil
#   - holder with Magic Guard (Redux) => no recoil
#   - holding a Life Orb too => both boosts, both recoils
module ChrookedBurnout
  ABILITY = :BURNOUT

  def self.boost
    defined?(PBMults) && PBMults.const_defined?(:RootOrb) ? PBMults::RootOrb : 1.3
  end

  def self.recoil_amount(battler)
    [(battler.totalhp / 10.0).floor, 1].max
  end

  # A damaging move from the holder hit (hitflag :Success) — arm the recoil.
  def self.arm(move, user, battle)
    return unless user.ability == ABILITY
    return if user.ability == :SHEERFORCE && move.effect.to_i > 0
    user.instance_variable_set(:@chrooked_burnout, [user.pokemon, battle.turncount])
  end

  # Once per move: consume the arm and take the recoil, as Life Orb does.
  def self.settle(battler, battle)
    armed = battler.instance_variable_get(:@chrooked_burnout)
    return if armed.nil?
    battler.instance_variable_set(:@chrooked_burnout, nil)
    return unless armed == [battler.pokemon, battle.turncount]
    return if battler.isFainted?
    return if battle.magicGuardAbilities.include?(battler.ability)
    battle.pbShowAbilityBox(battler)
    battler.pbReduceHP(recoil_amount(battler), true,
                       message: _INTL("{1} lost some of its HP!", battler.pbThis))
    battle.pbHideAbilityBox(battler)
    battler.pbFaint if battler.isFainted?
  end
end

CHROOKED_DAMAGE_MODS[:BURNOUT] = lambda { |move, attacker, opponent|
  move.basedamage.to_i > 0 ? ChrookedBurnout.boost : 1.0
}

CHROOKED_AFTER_MOVE[:BURNOUT] = lambda { |battler, move_symbol, battle|
  ChrookedBurnout.settle(battler, battle)
}

module ChrookedBurnoutHooks
  def pbEffectsOnDealingDamage(move, user, target, damage, *args)
    attacker_not_present = args[0]   # Rejuv's 5th param, true on the off-field paths
    ChrookedBurnout.arm(move, user, @battle) if user && !attacker_not_present && !move.pbIsStatus?
    super
  end

  def carryOutUserSwitch(*args)
    ChrookedBurnout.settle(self, @battle)
    super
  end

  def carryOutForcedSwitch(*args)
    ChrookedBurnout.settle(self, @battle)
    super
  end
end
PokeBattle_Battler.prepend(ChrookedBurnoutHooks) if defined?(PokeBattle_Battler)
