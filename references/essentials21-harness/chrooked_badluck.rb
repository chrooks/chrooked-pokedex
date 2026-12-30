# chrooked:badluck
# ---------------------------------------------------------------------------
# Ruleset behavior "badluck" (Elite Redux port): while the holder is on the field and
# not fainted, every Pokemon opposing it cannot land critical hits, always rolls the
# minimum damage roll, has its accuracy multiplied by 0.95, and gets no added effects
# from its moves. The holder's allies are unaffected; a user with Mold Breaker, Teravolt or
# Turboblaze (hasMoldBreaker?) bypasses the whole aura (Chris, 2026-12-30).
#
# HAND-WRITTEN. "Facing Bad Luck" is user.allOpposing.any? { |b|
# b.hasActiveAbility?(:BADLUCK) }: allOpposing drops fainted battlers, and
# hasActiveAbility? lets Gastro Acid and Neutralizing Gas switch it off (and answers
# for a composed holder). The registries only ask the user's, its allies' or the
# target's ability, never a foe-side aura on a battler that is not the target, so each
# clause wraps the one Battle::Move method that decides it:
#   - pbIsCritical?: false (never a critical hit), before Nova's own checks.
#   - pbCalcAccuracyModifiers: accuracy_multiplier x0.95 after every other modifier;
#     a move that cannot miss (base_accuracy 0, No Guard, Lock-On) is untouched.
#   - pbCalcDamageMultipliers: arms a flag on the battle for the call; Battle#pbRandom
#     answers 0 to the one pbRandom(16) the random variance draws
#     (`random = 85 + @battle.pbRandom(16)`), so the roll is 85.
#   - pbAdditionalEffectChance: 0, so no added effect rolls, 100% chances and
#     self-boosts included (Flame Charge's Speed).
# SUBSET / limits: King's Rock, Razor Fang and Stench flinch (pbFlinchChance) is not a
# move's added effect and is left alone, as in the Rejuvenation port. The AI's
# rough_damage does not model the roll or the crit change.
#
# Install, load order, the marker-gated oracle and the self-test registration at the
# end: references/essentials21-harness/README.md.
#     [chrooked:badluck] OBS move=<ID> clause=<crit|roll|accuracy|effect> user=<index>   each clause that fires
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

module ChrookedBadLuck
  ABILITY        = :BADLUCK
  ACCURACY       = 0.95
  ROLL_SIDES     = 16   # the random variance draws pbRandom(16)

  def self.facing?(user)
    return false if user.nil?
    return false if user.respond_to?(:hasMoldBreaker?) && user.hasMoldBreaker?
    user.allOpposing.any? { |b| b.hasActiveAbility?(ABILITY) }
  end

  def self.obs(move, clause, user)
    ChrookedLog.line("[chrooked:badluck] OBS move=#{move.id} clause=#{clause} user=#{user.index}")
  end
end

begin
  Battle::Move.class_eval do
    unless method_defined?(:chrooked_badluck_pbIsCritical?)
      alias_method :chrooked_badluck_pbIsCritical?, :pbIsCritical?
      def pbIsCritical?(user, target)
        if ChrookedBadLuck.facing?(user)
          ChrookedBadLuck.obs(self, "crit", user)
          return false
        end
        chrooked_badluck_pbIsCritical?(user, target)
      end
    end

    unless method_defined?(:chrooked_badluck_pbCalcAccuracyModifiers)
      alias_method :chrooked_badluck_pbCalcAccuracyModifiers, :pbCalcAccuracyModifiers
      def pbCalcAccuracyModifiers(user, target, modifiers)
        chrooked_badluck_pbCalcAccuracyModifiers(user, target, modifiers)
        return if modifiers[:base_accuracy] == 0 || !ChrookedBadLuck.facing?(user)
        modifiers[:accuracy_multiplier] *= ChrookedBadLuck::ACCURACY
        ChrookedBadLuck.obs(self, "accuracy", user)
      end
    end

    unless method_defined?(:chrooked_badluck_pbCalcDamageMultipliers)
      alias_method :chrooked_badluck_pbCalcDamageMultipliers, :pbCalcDamageMultipliers
      def pbCalcDamageMultipliers(user, target, *args)
        return chrooked_badluck_pbCalcDamageMultipliers(user, target, *args) unless ChrookedBadLuck.facing?(user)
        prior = @battle.chrooked_badluck_min_roll
        @battle.chrooked_badluck_min_roll = true
        ChrookedBadLuck.obs(self, "roll", user)
        begin
          chrooked_badluck_pbCalcDamageMultipliers(user, target, *args)
        ensure
          @battle.chrooked_badluck_min_roll = prior
        end
      end
    end

    unless method_defined?(:chrooked_badluck_pbAdditionalEffectChance)
      alias_method :chrooked_badluck_pbAdditionalEffectChance, :pbAdditionalEffectChance
      def pbAdditionalEffectChance(user, target, *args)
        if ChrookedBadLuck.facing?(user)
          ChrookedBadLuck.obs(self, "effect", user)
          return 0
        end
        chrooked_badluck_pbAdditionalEffectChance(user, target, *args)
      end
    end
  end

  Battle.class_eval do
    attr_accessor :chrooked_badluck_min_roll

    unless method_defined?(:chrooked_badluck_pbRandom)
      alias_method :chrooked_badluck_pbRandom, :pbRandom
      def pbRandom(x)
        return 0 if @chrooked_badluck_min_roll && x == ChrookedBadLuck::ROLL_SIDES
        chrooked_badluck_pbRandom(x)
      end
    end
  end

  # The foe (battler 1 of t.pair) uses its move into the Bad Luck holder (battler 0),
  # or, with holder_moves, the holder into the foe. holder_hp: 0 faints the holder.
  chrooked_badluck_scene = lambda do |t, spec, move_id, holder_ability: true, holder_hp: nil|
    b, holder, foe = t.pair(spec, move_id)
    holder.ability = holder_ability ? spec[:ability] : nil
    holder.hp = holder_hp unless holder_hp.nil?
    move = Battle::Move.from_pokemon_move(b, Pokemon::Move.new(move_id))
    move.calcType = move.pbCalcType(foe)
    [b, holder, foe, move]
  end
  # One hit's damage with a given seed, no critical hit (Lucky Chant, as t.hit does).
  chrooked_badluck_damage = lambda do |b, user, target, move, seed|
    target.damageState.reset
    target.damageState.typeMod = move.pbCalcTypeMod(move.calcType, user, target)
    side = target.pbOwnSide
    chant = side.effects[PBEffects::LuckyChant]
    side.effects[PBEffects::LuckyChant] = 1
    srand(seed)
    move.pbCalcDamage(user, target)
    target.damageState.calcDamage
  ensure
    side.effects[PBEffects::LuckyChant] = chant if side
  end
  chrooked_badluck_crits = lambda do |t, spec, holder_ability|
    b, holder, foe, move = chrooked_badluck_scene.call(t, spec, :SLASH, holder_ability: holder_ability)
    foe.effects[PBEffects::FocusEnergy] = 2
    srand(t::SEED)
    30.times.count { move.pbIsCritical?(foe, holder) }
  end
  chrooked_badluck_rolls = lambda do |t, spec, holder_ability|
    b, holder, foe, move = chrooked_badluck_scene.call(t, spec, :TACKLE, holder_ability: holder_ability)
    (1..16).map { |seed| chrooked_badluck_damage.call(b, foe, holder, move, t::SEED + seed) }
  end
  chrooked_badluck_chance = lambda do |t, spec, holder_ability: true, holder_hp: nil, holder_attacks: false|
    b, holder, foe, move = chrooked_badluck_scene.call(t, spec, :EMBER, holder_ability: holder_ability,
                                                       holder_hp: holder_hp)
    holder_attacks ? move.pbAdditionalEffectChance(holder, foe) : move.pbAdditionalEffectChance(foe, holder)
  end

  ($chrooked_selftest_cases ||= {})["badluck"] = {
    ability: :BADLUCK, control: nil, user: :NUMEL, foe: :SNORLAX, neutral: true,
    calc: [],
    checks: [
      ["foe_crit", ->(t, spec) {
        crits = chrooked_badluck_crits.call(t, spec, true)
        crits_without = chrooked_badluck_crits.call(t, spec, false)
        "move=SLASH crits=#{crits} crits_without=#{crits_without} never_crits=#{crits == 0}"
      }],
      ["foe_roll", ->(t, spec) {
        with = chrooked_badluck_rolls.call(t, spec, true)
        without = chrooked_badluck_rolls.call(t, spec, false)
        "move=TACKLE with=#{with.uniq.join('/')} without_min=#{without.min} without_max=#{without.max} " \
        "uniform=#{with.uniq.size == 1} minimum=#{with.max <= without.min}"
      }],
      ["foe_accuracy", ->(t, spec) {
        b, holder, foe, move = chrooked_badluck_scene.call(t, spec, :TACKLE)
        mods = {base_accuracy: move.pbBaseAccuracy(foe, holder), accuracy_stage: 0, evasion_stage: 0,
                accuracy_multiplier: 1.0, evasion_multiplier: 1.0}
        move.pbCalcAccuracyModifiers(foe, holder, mods)
        "move=TACKLE acc_mult=#{format('%.2f', mods[:accuracy_multiplier])}"
      }],
      ["foe_effect", ->(t, spec) {
        "move=EMBER chance=#{chrooked_badluck_chance.call(t, spec)} " \
        "chance_without=#{chrooked_badluck_chance.call(t, spec, holder_ability: false)}"
      }],
      ["holder_fainted", ->(t, spec) {
        "move=EMBER chance=#{chrooked_badluck_chance.call(t, spec, holder_hp: 0)}"
      }],
      ["holder_own", ->(t, spec) {
        "move=EMBER chance=#{chrooked_badluck_chance.call(t, spec, holder_attacks: true)}"
      }]
    ],
    without: [],
    fight: [:TACKLE, :EMBER]
  }
  ChrookedLog.line("[chrooked:badluck] installed on Battle::Move#pbIsCritical?, #pbCalcAccuracyModifiers, " \
                   "#pbCalcDamageMultipliers, #pbAdditionalEffectChance and Battle#pbRandom")
rescue StandardError => e
  ChrookedLog.error("[chrooked:badluck] ERROR #{e.class}: #{e.message}")
end
