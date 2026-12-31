# chrooked:hellfirebreath
# Hellfire Breath — "Special Fire moves may burn (30%). Physical moves deal 1.3x
# damage to burned foes." The special side sets up the burn, the physical side
# cashes it in.
#   status-apply: a damaging special Fire move that deals damage => 30% burn
#   damage-calc:  a damaging physical move into a burned target => x1.3
#
# The burn rides CHROOKED_ON_DEAL (core pbEffectsOnDealingDamage wrapper), which
# Rejuv reaches AFTER the move's own added effect (Battler.rb pbProcessMoveAgainstTarget:
# pbAdditionalEffect, then pbEffectsOnDealingDamage). So the two chances roll
# independently: Flamethrower's own 10% first, then this 30% only if the target
# is still burnable (pbCanBurn? is false once burned) — ~37% combined, never a
# double burn. Gated exactly as Rejuv's Poison Touch: pbCanBurn? (Fire types,
# Water Veil, Water Bubble, Thermal Exchange, an existing status, Safeguard via
# pbCanStatus?), then Shield Dust (unless mold-broken) and Covert Cloak. No hit
# on a substitute (the core skips those) and no roll if the user fainted.
#
# The 1.3x rides CHROOKED_DAMAGE_MODS, so the AI's pbRoughDamage models it too.
# Category comes from pbIsPhysical?(attacker, type) — the move as used, so a
# Shell Side Arm-style category flip is honoured.
#
# Test cases (hellfirebreath_festeringfang_check.rb; drive in-game for proof):
#   - Flamethrower into a burnable foe, many times => ~30% ability burn
#   - Flamethrower into a Fire type => never burns
#   - Fire Fang (physical Fire) => no ability burn
#   - Crunch into a burned foe => x1.3; into a healthy foe => x1.0
#   - Dark Pulse into a burned foe => x1.0
CHROOKED_DAMAGE_MODS[:HELLFIREBREATH] = lambda { |move, attacker, opponent|
  next 1.0 unless opponent && opponent.status == :BURN
  next 1.0 if move.basedamage.to_i <= 0
  move.pbIsPhysical?(attacker, move.pbType(attacker)) ? 1.3 : 1.0
}
CHROOKED_ON_DEAL[:HELLFIREBREATH] = lambda { |move, user, target, battle|
  type = move.pbType(user)
  next unless type == :FIRE && move.pbIsSpecial?(user, type)
  next unless target.pbCanBurn?(user, move)
  next if target.ability == :SHIELDDUST && !target.moldbroken
  next if target.hasWorkingItem(:COVERTCLOAK)
  next if battle.pbRandom(100) >= 30
  battle.pbShowAbilityBox(user)
  target.pbBurn(user)
  battle.pbHideAbilityBox(user)
}
