# chrooked:hellfirebreath
# ---------------------------------------------------------------------------
# Ruleset behavior "hellfirebreath", two effects (Houndoom, 2026-12-31):
#   1. The holder's special Fire damaging moves gain a 30% chance to burn.
#   2. The holder's physical damaging moves deal 1.3x damage to a burned target.
# The special side sets up the burn, the physical side cashes it in.
#
# HAND-WRITTEN: a template generates exactly one effect, and this spec has two.
#
# Effect 1, Seam Battle::AbilityEffects::OnDealingHit, which Nova fires for the
# user's ability only after a hit that dealt damage and missed any substitute.
# Shaped like Nova's Poison Touch and the Infernal Maw port: no effect on a target
# unaffected by additional effects or holding Shield Dust (unless mold-broken);
# pbCanBurn? is asked before the roll (Fire types, Water Veil, Water Bubble, an
# existing status, Safeguard...). Essentials runs OnDealingHit (pbEffectsOnMakingHit)
# before the move's own added effect, so the two chances roll independently: this
# 30% first, then the move's own roll, which cannot burn an already-burned target
# (Flamethrower: 30% then 10%, ~37% combined, never a double burn).
# Gated on move.calcType == :FIRE and move.specialMove? (the move as used).
#
# Effect 2, Seam Battle::AbilityEffects::DamageCalcFromUser: power x1.3 when the
# move is physical (as typed for this hit) and target.status == :BURN. The AI's
# rough_damage reads the same registry, so it models the payoff.
#
# Install, load order, the marker-gated oracle, the OBS/EST split and the
# self-test registration at the end: references/essentials21-harness/README.md.
#     [chrooked:hellfirebreath] OBS move=<ID> ability=true category=<Physical|other> target_burned=<bool> result=<BOOSTED|NORMAL>
#     [chrooked:hellfirebreath] OBS move=<ID> ability=true hit=true can_burn=<bool> burned=<bool>
# The chance and payoff cases are measured by the lab self-test (chance phase and
# this port's own checks) and logged with source=selftest.
# ---------------------------------------------------------------------------

unless defined?(ChrookedLog)
  module ChrookedLog
    # Resolved once, at load, while the working directory is the game folder.
    LOG     = File.expand_path("chrooked_load.log")
    ENABLED = File.exist?(File.expand_path("chrooked-oracle.on"))

    def self.line(msg)
      write(msg) if ENABLED
    end

    def self.error(msg)
      write(msg)
    end

    def self.write(msg)
      File.open(LOG, "a") { |f| f.puts(msg) }
    rescue StandardError
      nil
    end
  end
end

module ChrookedHellfireBreath
  ABILITY    = :HELLFIREBREATH
  CHANCE     = 30
  MULTIPLIER = 1.3

  # One hit's damage from the holder (with / without the ability) into a target in
  # `status`, for the self-test's payoff checks.
  def self.payoff(t, spec, move_id, status)
    b, user, target = t.pair(spec, move_id)
    target.status = status if status
    user.ability = nil
    none = t.hit(b, user, target, move_id)
    user.ability = spec[:ability]
    with = t.hit(b, user, target, move_id)
    "move=#{move_id} target_status=#{status || 'NONE'} with=#{with} none=#{none} " \
    "ratio=#{format('%.2f', with.to_f / none)} boosted=#{with > none}"
  end
end

begin
  ChrookedLog.line("[chrooked:hellfirebreath] load " \
                   "prior_handler=#{!Battle::AbilityEffects::DamageCalcFromUser[:HELLFIREBREATH].nil?} " \
                   "prior_on_hit=#{!Battle::AbilityEffects::OnDealingHit[:HELLFIREBREATH].nil?}")
  Battle::AbilityEffects::DamageCalcFromUser.add(:HELLFIREBREATH,
    proc { |ability, user, target, move, mults, power, type|
      physical = move.damagingMove? && move.physicalMove?(type)
      burned = target.status == :BURN
      boosted = physical && burned
      mults[:power_multiplier] *= ChrookedHellfireBreath::MULTIPLIER if boosted
      if ChrookedLog::ENABLED
        tag = caller_locations(1, 6).any? { |l| l.path.to_s.include?("AIMove") } ? "EST" : "OBS"
        ChrookedLog.line("[chrooked:hellfirebreath] #{tag} move=#{move.id} ability=true " \
                         "category=#{physical ? 'Physical' : 'other'} target_burned=#{burned} " \
                         "result=#{boosted ? 'BOOSTED' : 'NORMAL'}")
      end
    }
  )
  Battle::AbilityEffects::OnDealingHit.add(:HELLFIREBREATH,
    proc { |ability, user, target, move, battle|
      next if move.calcType != :FIRE || !move.specialMove?
      next if !target.affectedByAdditionalEffects?
      next if target.hasActiveAbility?(:SHIELDDUST) && !target.beingMoldBroken?
      can_burn = target.pbCanBurn?(user, false, move)
      burned = false
      if can_burn && battle.pbRandom(100) < ChrookedHellfireBreath::CHANCE
        battle.pbShowAbilitySplash(user)
        msg = nil
        if !Battle::Scene::USE_ABILITY_SPLASH
          msg = _INTL("{1}'s {2} burned {3}!", user.pbThis, user.abilityName, target.pbThis(true))
        end
        target.pbBurn(user, msg)
        battle.pbHideAbilitySplash(user)
        burned = true
      end
      ChrookedLog.line("[chrooked:hellfirebreath] OBS move=#{move.id} ability=true hit=true " \
                       "can_burn=#{can_burn} burned=#{burned}")
    }
  )
  ($chrooked_selftest_cases ||= {})["hellfirebreath"] = {
    ability: :HELLFIREBREATH, control: nil, user: :NUMEL, foe: :SNORLAX, neutral: true,
    calc: [],
    chance: [
      [:FLAMETHROWER, {status: :BURN, status_rate: 0.3, flinch_rate: 0}],
      [:FLAMETHROWER, {status: :BURN, status_rate: 0, flinch_rate: 0, setup: {target_types: [:FIRE]}}],
      [:FIREFANG, {status: :BURN, status_rate: 0, flinch_rate: 0}]
    ],
    checks: [
      ["physical_burned", ->(t, spec) { ChrookedHellfireBreath.payoff(t, spec, :CRUNCH, :BURN) }],
      ["physical_healthy", ->(t, spec) { ChrookedHellfireBreath.payoff(t, spec, :CRUNCH, nil) }],
      ["special_burned", ->(t, spec) { ChrookedHellfireBreath.payoff(t, spec, :DARKPULSE, :BURN) }]
    ],
    without: [],
    fight: [:FLAMETHROWER, :CRUNCH]
  }
  ChrookedLog.line("[chrooked:hellfirebreath] installed on DamageCalcFromUser and OnDealingHit")
rescue StandardError => e
  ChrookedLog.error("[chrooked:hellfirebreath] ERROR #{e.class}: #{e.message}")
end
