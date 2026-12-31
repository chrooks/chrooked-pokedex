# chrooked:burnout
# ---------------------------------------------------------------------------
# Ruleset behavior "burnout", two effects (Mega Houndoom, 2026-12-31): a Life Orb
# as an ability.
#   1. The holder's damaging moves deal 1.3x damage.
#   2. After a damaging move that hit, the holder loses 1/10 of its max HP
#      (rounded down, min 1), once per move.
#
# HAND-WRITTEN: a template generates exactly one effect, and this spec has two.
# Both halves copy Essentials' own Life Orb (010_Battle_ItemEffects.rb):
#
# Effect 1, Seam Battle::AbilityEffects::DamageCalcFromUser: final_damage_multiplier
# x1.3 unless the move is the confusion self-hit (Battle::Move::Confusion), exactly
# ItemEffects::DamageCalcFromUser[:LIFEORB]. The AI's rough_damage reads the ability
# registry, so it models the boost.
#
# Effect 2, Seam Battle::AbilityEffects::OnEndOfUsingMove (pbEffectsAfterMove fires it
# once per move for the user's active ability): the body of
# ItemEffects::AfterMoveUseFromUser[:LIFEORB] — user.takesIndirectDamage? (Magic Guard,
# and not fainted), move.pbDamagingMove?, and a target neither unaffected (missed,
# immune, protected) nor behind a substitute; pbReduceHP, pbItemHPHealCheck, pbFaint.
# Life Orb's recoil sits in pbEffectsAfterMove2, which Sheer Force negates when the
# move has an added effect; this registry is not negated, so the handler checks
# user.hasActiveAbility?(:SHEERFORCE) && move.addlEffect > 0 itself (a composed holder).
# Life Orb has no min-1 clamp; Burnout clamps to 1 per the spec.
#
# Life Orb and Burnout STACK: two registries, so both boosts multiply (~1.69x) and
# both recoils land, Burnout's first (OnEndOfUsingMove runs before
# pbEffectsAfterMove2).
#
# Install, load order, the marker-gated oracle, the OBS/EST split and the
# self-test registration at the end: references/essentials21-harness/README.md.
#     [chrooked:burnout] OBS move=<ID> ability=true result=<BOOSTED|NORMAL>   a hit's damage
#     [chrooked:burnout] OBS move=<ID> ability=true recoil=<bool> lost=<HP>   after the move
# The cases are measured by this port's own checks, run by the lab self-test, and
# logged with source=selftest.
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

module ChrookedBurnout
  ABILITY    = :BURNOUT
  MULTIPLIER = 1.3

  def self.recoil_amount(user)
    [user.totalhp / 10, 1].max
  end

  # One hit's damage with and without the ability (and, with item:, both holding it).
  def self.boost(t, spec, move_id, item: nil)
    b, user, target = t.pair(spec, move_id)
    user.item = item if item
    user.ability = nil
    none = t.hit(b, user, target, move_id)
    user.ability = spec[:ability]
    with = t.hit(b, user, target, move_id)
    "move=#{move_id} item=#{item || 'NONE'} with=#{with} none=#{none} " \
    "ratio=#{format('%.2f', with.to_f / none)} boosted=#{with > none}"
  end

  # One move use's end: the target's damage state set as the hit left it, then the
  # holder's OnEndOfUsingMove (and, with item:, its item's AfterMoveUseFromUser, as
  # pbEffectsAfterMove2 runs it). Returns the HP the holder lost.
  def self.recoil(t, spec, move_id, hit: true, item: nil, num_hits: 1)
    b, user, target = t.pair(spec, move_id)
    user.ability = spec[:ability]
    user.item = item if item
    move = Battle::Move.from_pokemon_move(b, Pokemon::Move.new(move_id))
    move.calcType = move.pbCalcType(user)
    target.damageState.reset
    if hit
      target.damageState.calcDamage = 40
    else
      target.damageState.missed = true
      target.damageState.unaffected = true
    end
    before = user.hp
    Battle::AbilityEffects.triggerOnEndOfUsingMove(user.ability, user, [target], move, b)
    if item
      Battle::ItemEffects.triggerAfterMoveUseFromUser(user.item, user, [target], move, hit ? num_hits : 0, b)
    end
    tenth = recoil_amount(user)
    lost = before - user.hp
    "move=#{move_id} hit=#{hit} item=#{item || 'NONE'} lost=#{lost} tenth=#{tenth} " \
    "one_tenth=#{lost == tenth} two_tenths=#{lost == 2 * tenth} none_lost=#{lost == 0}"
  end
end

begin
  ChrookedLog.line("[chrooked:burnout] load " \
                   "prior_handler=#{!Battle::AbilityEffects::DamageCalcFromUser[:BURNOUT].nil?} " \
                   "prior_end=#{!Battle::AbilityEffects::OnEndOfUsingMove[:BURNOUT].nil?}")
  Battle::AbilityEffects::DamageCalcFromUser.add(:BURNOUT,
    proc { |ability, user, target, move, mults, power, type|
      boosted = !move.is_a?(Battle::Move::Confusion)
      mults[:final_damage_multiplier] *= ChrookedBurnout::MULTIPLIER if boosted
      if ChrookedLog::ENABLED
        tag = caller_locations(1, 6).any? { |l| l.path.to_s.include?("AIMove") } ? "EST" : "OBS"
        ChrookedLog.line("[chrooked:burnout] #{tag} move=#{move.id} ability=true " \
                         "result=#{boosted ? 'BOOSTED' : 'NORMAL'}")
      end
    }
  )
  Battle::AbilityEffects::OnEndOfUsingMove.add(:BURNOUT,
    proc { |ability, user, targets, move, battle|
      next if !user.takesIndirectDamage?
      next if !move.pbDamagingMove?
      next if user.hasActiveAbility?(:SHEERFORCE) && move.addlEffect > 0
      next if !targets.any? { |b| !b.damageState.unaffected && !b.damageState.substitute }
      lost = ChrookedBurnout.recoil_amount(user)
      battle.pbShowAbilitySplash(user)
      user.pbReduceHP(lost)
      battle.pbDisplay(_INTL("{1} lost some of its HP!", user.pbThis))
      battle.pbHideAbilitySplash(user)
      user.pbItemHPHealCheck
      user.pbFaint if user.fainted?
      ChrookedLog.line("[chrooked:burnout] OBS move=#{move.id} ability=true recoil=true lost=#{lost}")
    }
  )
  ($chrooked_selftest_cases ||= {})["burnout"] = {
    ability: :BURNOUT, control: nil, user: :NUMEL, foe: :SNORLAX, neutral: true,
    calc: [],
    checks: [
      ["boost", ->(t, spec) { ChrookedBurnout.boost(t, spec, :TACKLE) }],
      ["recoil", ->(t, spec) { ChrookedBurnout.recoil(t, spec, :TACKLE) }],
      ["recoil_multi", ->(t, spec) { ChrookedBurnout.recoil(t, spec, :DOUBLEHIT) }],
      ["no_damage", ->(t, spec) { ChrookedBurnout.recoil(t, spec, :TACKLE, hit: false) }],
      ["status_move", ->(t, spec) { ChrookedBurnout.recoil(t, spec, :SWORDSDANCE) }],
      ["life_orb_boost", ->(t, spec) { ChrookedBurnout.boost(t, spec, :TACKLE, item: :LIFEORB) }],
      ["life_orb_recoil", ->(t, spec) { ChrookedBurnout.recoil(t, spec, :TACKLE, item: :LIFEORB) }]
    ],
    without: [],
    fight: [:TACKLE, :DOUBLEHIT]
  }
  ChrookedLog.line("[chrooked:burnout] installed on DamageCalcFromUser and OnEndOfUsingMove")
rescue StandardError => e
  ChrookedLog.error("[chrooked:burnout] ERROR #{e.class}: #{e.message}")
end
