# chrooked:festeringfang
# ---------------------------------------------------------------------------
# Ruleset behavior "festeringfang", two effects (Houndoom, 2026-12-31):
#   1. The holder's physical damaging moves gain a 30% chance to badly poison.
#   2. The holder's special damaging moves deal 1.3x damage to a poisoned or
#      badly poisoned target.
# The physical side sets up the poison, the special side cashes it in.
#
# HAND-WRITTEN: a template generates exactly one effect, and this spec has two
# (and the hit_status shape inflicts plain poison, not bad poison).
#
# Effect 1, Seam Battle::AbilityEffects::OnDealingHit, which Nova fires for the
# user's ability only after a hit that dealt damage and missed any substitute.
# Shaped like Nova's Poison Touch: no effect on a target unaffected by additional
# effects or holding Shield Dust (unless mold-broken); pbCanPoison? is asked before
# the roll (Poison and Steel types unless Corrosion, Immunity, Pastel Veil, an
# existing status, Safeguard...). pbPoison(user, msg, true) is Nova's bad poison
# (statusCount 1). Gated on move.physicalMove? (the move as used). OnDealingHit runs
# before the move's own added effect, so the two roll independently and the move's
# own status cannot land on a target this already poisoned.
#
# Effect 2, Seam Battle::AbilityEffects::DamageCalcFromUser: power x1.3 when the
# move is special (as typed for this hit) and target.status == :POISON, which
# covers plain and bad poison. The AI's rough_damage reads the same registry.
#
# Install, load order, the marker-gated oracle, the OBS/EST split and the
# self-test registration at the end: references/essentials21-harness/README.md.
#     [chrooked:festeringfang] OBS move=<ID> ability=true category=<Special|other> target_poisoned=<bool> result=<BOOSTED|NORMAL>
#     [chrooked:festeringfang] OBS move=<ID> ability=true hit=true can_poison=<bool> poisoned=<bool>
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

module ChrookedFesteringFang
  ABILITY    = :FESTERINGFANG
  CHANCE     = 30
  MULTIPLIER = 1.3

  # One hit's damage from the holder (with / without the ability) into a target in
  # `status` (toxic: bad poison), for the self-test's payoff checks.
  def self.payoff(t, spec, move_id, status, toxic: false)
    b, user, target = t.pair(spec, move_id)
    if status
      target.status = status
      target.statusCount = toxic ? 1 : 0
    end
    user.ability = nil
    none = t.hit(b, user, target, move_id)
    user.ability = spec[:ability]
    with = t.hit(b, user, target, move_id)
    "move=#{move_id} target_status=#{status || 'NONE'} toxic=#{toxic} with=#{with} none=#{none} " \
    "ratio=#{format('%.2f', with.to_f / none)} boosted=#{with > none}"
  end

  # n physical hits handed to the holder's OnDealingHit on a fresh target: how many
  # poisoned it (rate checked against 30%), and whether every one was bad poison.
  def self.toxic_rolls(t, spec, move_id, n = 400)
    b, user, target = t.pair(spec, move_id)
    user.ability = spec[:ability]
    move = Battle::Move.from_pokemon_move(b, Pokemon::Move.new(move_id))
    move.calcType = move.pbCalcType(user)
    srand(t::SEED)
    poisoned = bad = 0
    n.times do
      target.status = :NONE
      target.statusCount = 0
      Battle::AbilityEffects.triggerOnDealingHit(user.ability, user, target, move, b)
      next if target.status != :POISON
      poisoned += 1
      bad += 1 if target.statusCount > 0
    end
    "move=#{move_id} n=#{n} poisoned=#{poisoned} bad=#{bad} rate_ok=#{t.rate_ok?(poisoned, n, CHANCE / 100.0)} " \
    "all_bad=#{poisoned > 0 && bad == poisoned}"
  end
end

begin
  ChrookedLog.line("[chrooked:festeringfang] load " \
                   "prior_handler=#{!Battle::AbilityEffects::DamageCalcFromUser[:FESTERINGFANG].nil?} " \
                   "prior_on_hit=#{!Battle::AbilityEffects::OnDealingHit[:FESTERINGFANG].nil?}")
  Battle::AbilityEffects::DamageCalcFromUser.add(:FESTERINGFANG,
    proc { |ability, user, target, move, mults, power, type|
      special = move.damagingMove? && move.specialMove?(type)
      poisoned = target.status == :POISON
      boosted = special && poisoned
      mults[:power_multiplier] *= ChrookedFesteringFang::MULTIPLIER if boosted
      if ChrookedLog::ENABLED
        tag = caller_locations(1, 6).any? { |l| l.path.to_s.include?("AIMove") } ? "EST" : "OBS"
        ChrookedLog.line("[chrooked:festeringfang] #{tag} move=#{move.id} ability=true " \
                         "category=#{special ? 'Special' : 'other'} target_poisoned=#{poisoned} " \
                         "result=#{boosted ? 'BOOSTED' : 'NORMAL'}")
      end
    }
  )
  Battle::AbilityEffects::OnDealingHit.add(:FESTERINGFANG,
    proc { |ability, user, target, move, battle|
      next if !move.physicalMove?
      next if !target.affectedByAdditionalEffects?
      next if target.hasActiveAbility?(:SHIELDDUST) && !target.beingMoldBroken?
      can_poison = target.pbCanPoison?(user, false, move)
      poisoned = false
      if can_poison && battle.pbRandom(100) < ChrookedFesteringFang::CHANCE
        battle.pbShowAbilitySplash(user)
        msg = nil
        if !Battle::Scene::USE_ABILITY_SPLASH
          msg = _INTL("{1}'s {2} badly poisoned {3}!", user.pbThis, user.abilityName, target.pbThis(true))
        end
        target.pbPoison(user, msg, true)
        battle.pbHideAbilitySplash(user)
        poisoned = true
      end
      ChrookedLog.line("[chrooked:festeringfang] OBS move=#{move.id} ability=true hit=true " \
                       "can_poison=#{can_poison} poisoned=#{poisoned}")
    }
  )
  ($chrooked_selftest_cases ||= {})["festeringfang"] = {
    ability: :FESTERINGFANG, control: nil, user: :NUMEL, foe: :SNORLAX, neutral: true,
    calc: [],
    chance: [
      [:CRUNCH, {status: :POISON, status_rate: 0, flinch_rate: 0, setup: {target_types: [:STEEL]}}]
    ],
    checks: [
      ["bad_poison", ->(t, spec) { ChrookedFesteringFang.toxic_rolls(t, spec, :CRUNCH) }],
      ["special_poisoned", ->(t, spec) { ChrookedFesteringFang.payoff(t, spec, :DARKPULSE, :POISON) }],
      ["special_toxic", ->(t, spec) { ChrookedFesteringFang.payoff(t, spec, :DARKPULSE, :POISON, toxic: true) }],
      ["special_healthy", ->(t, spec) { ChrookedFesteringFang.payoff(t, spec, :DARKPULSE, nil) }],
      ["physical_poisoned", ->(t, spec) { ChrookedFesteringFang.payoff(t, spec, :CRUNCH, :POISON) }]
    ],
    without: [],
    fight: [:CRUNCH, :DARKPULSE]
  }
  ChrookedLog.line("[chrooked:festeringfang] installed on DamageCalcFromUser and OnDealingHit")
rescue StandardError => e
  ChrookedLog.error("[chrooked:festeringfang] ERROR #{e.class}: #{e.message}")
end
