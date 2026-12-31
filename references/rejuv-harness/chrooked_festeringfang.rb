# chrooked:festeringfang
# Festering Fang — "Physical moves may badly poison (30%). Special moves deal
# 1.3x damage to poisoned foes." The physical side sets up the poison, the
# special side cashes it in.
#   status-apply: a damaging physical move that deals damage => 30% bad poison
#   damage-calc:  a damaging special move into a poisoned target => x1.3
#
# The poison rides CHROOKED_ON_DEAL (core pbEffectsOnDealingDamage wrapper), which
# Rejuv reaches AFTER the move's own added effect, so a move's own status roll
# goes first and this one rolls independently only if the target can still be
# poisoned. Gated exactly as Rejuv's Poison Touch: pbCanPoison? (Poison and Steel
# types unless the user has Corrosion, Immunity, Pastel Veil, an existing status,
# Safeguard via pbCanStatus?), then Shield Dust (unless mold-broken) and Covert
# Cloak. pbPoison(user, true) is the engine's bad poison (statusCount 1, Toxic
# counter 0). No hit on a substitute (the core skips those).
#
# "Poisoned" for the payoff is status :POISON, which in Rejuv covers both plain
# and bad poison (bad poison is :POISON with statusCount 1).
# The 1.3x rides CHROOKED_DAMAGE_MODS, so the AI's pbRoughDamage models it too.
#
# Test cases (hellfirebreath_festeringfang_check.rb; drive in-game for proof):
#   - Crunch into a poisonable foe, many times => ~30% bad poison
#   - Crunch into a Steel or Poison type => never poisons
#   - Dark Pulse into a poisoned or badly poisoned foe => x1.3; healthy => x1.0
#   - Crunch into a poisoned foe => x1.0
CHROOKED_DAMAGE_MODS[:FESTERINGFANG] = lambda { |move, attacker, opponent|
  next 1.0 unless opponent && opponent.status == :POISON
  next 1.0 if move.basedamage.to_i <= 0
  move.pbIsSpecial?(attacker, move.pbType(attacker)) ? 1.3 : 1.0
}
CHROOKED_ON_DEAL[:FESTERINGFANG] = lambda { |move, user, target, battle|
  next unless move.pbIsPhysical?(user, move.pbType(user))
  next unless target.pbCanPoison?(user, move)
  next if target.ability == :SHIELDDUST && !target.moldbroken
  next if target.hasWorkingItem(:COVERTCLOAK)
  next if battle.pbRandom(100) >= 30
  battle.pbShowAbilityBox(user)
  target.pbPoison(user, true)
  battle.pbHideAbilityBox(user)
}
