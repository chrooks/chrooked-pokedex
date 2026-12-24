# chrooked:frostbite
# ---------------------------------------------------------------------------
# Ruleset behavior "frostbite" (a status; mjolnir NV-12, Chris's decision
# 2026-10-22: bring the Ruleset's frostbite to Nova). A RESKIN of freeze, as the
# spec itself prescribes: the engine keeps :FROZEN (saves, items, Ice-type
# immunity, the freeze clause, every move that freezes all keep working), and only
# its behavior and text change. Every freeze in Nova is now frostbite.
#
#   1. Special damage is halved, unless the holder has Guts or Quick Feet: a wrapper
#      on Battle::Move#pbCalcDamageMultipliersStatusConditions, where Nova halves
#      burn's physical damage.
#   2. 1/16 of max HP at the end of each round, skipped by the Magic Guard family
#      (takesIndirectDamage?): a wrapper on Battle#pbEORStatusProblemDamage that runs
#      right after Nova's burn chip, with the same gates.
#   3. It never costs a turn and never randomly thaws: Battle::Battler#pbTryUseMove
#      runs with @status cleared (the ivar, not the setter, whose side effects touch
#      Truant and Toxic) so its freeze branch is skipped, then restored in an ensure.
#      The same goes for the multi-hit cut-off (pbUseMove_StopPerformingHits?) and
#      the AI's can_attack?, which otherwise treat the holder as unable to act.
#   4. Only a move that thaws its user cures it (Nova's ThawsUser: Flame Wheel,
#      Scald, Steam Eruption...; Chris, 2026-12-24, adopting Revival's rule — a
#      plain Fire move no longer does). A wrapper on pbUseMove_CureUserStatus, which
#      pbUseMove calls before the move resolves.
# Text: being afflicted, the end-of-round chip, the cure, the self-cure and the
# status's name say frostbite.
#
# Kept from Nova as found (the spec says nothing): a hit by a Fire move still cures
# the target (pbEffectsAfterMove); harsh sun still prevents it; Ice types are
# immune; Ice Heal, Aspear Berry and every full cure cure it; its catch-rate bonus;
# the status icon graphic (still FRZ); Pursuit still skips a frostbitten pursuer;
# the rarely shown "already frozen" / "cannot be frozen" / "prevents freezing"
# lines of pbCanInflictStatus.
#
# Install, load order, the marker-gated oracle and the self-test registration at
# the end: references/essentials21-harness/README.md. The behavior cases (turn,
# damage, chip) are measured by the lab self-test and logged on this mechanic's
# behalf with source=selftest.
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

# A game with its own frostbite (Pokémon Revival, Essentials 21.1) keeps it: its
# setting turns every freeze into :FROSTBITE, which already never costs a turn,
# chips 1/16 (Magic Guard exempt) and is cured by a move that thaws its user. The
# port turns that setting on and adds only what the Ruleset says and the game lacks
# (Chris, 2026-12-24):
#   N1. Guts and Quick Feet exempt the holder from the special-damage halving. The
#       game halves in pbCalcDamageMults_Status (Deluxe Battle Kit) or, without the
#       kit, in pbCalcDamageMultipliers; the wrapper undoes the halving for them.
#       The AI's estimate (calc_status_condition_mults) gets the same exemption.
#   N2. A move that thaws its user cures it before the move resolves, as the spec
#       says. The game cures only after the move (pbEffectsAfterMove), so its first
#       hit would still be halved; a wrapper on pbTryUseMove cures it first.
#   N3. Ice types are immune. Revival's pbCanInflictStatus? turns :FROZEN into
#       :FROSTBITE before its type check, which only knows :FROZEN, so Ice types
#       could be frostbitten; a wrapper restores the immunity.
module ChrookedFrostbite
  EXEMPT = [:GUTS, :QUICKFEET].freeze

  def self.use_native
    return false if !defined?(Settings::FREEZE_EFFECTS_CAUSE_FROSTBITE)
    if !Settings::FREEZE_EFFECTS_CAUSE_FROSTBITE
      Settings.send(:remove_const, :FREEZE_EFFECTS_CAUSE_FROSTBITE)
      Settings.const_set(:FREEZE_EFFECTS_CAUSE_FROSTBITE, true)
    end
    if !GameData::Status.exists?(:FROSTBITE)
      GameData::Status.register({
        :id => :FROSTBITE, :name => _INTL("Frostbite"), :animation => "Frozen", :icon_position => 4
      })
    end
    install_native
    ChrookedLog.line("[chrooked:frostbite] the game's own frostbite is on; Guts/Quick Feet " \
                     "exemption, pre-move thaw cure and Ice immunity installed")
    true
  rescue StandardError => e
    ChrookedLog.error("[chrooked:frostbite] ERROR #{e.class}: #{e.message}")
    true
  end

  def self.install_native
    # N1, the battle: undo the game's halving for an exempt holder.
    Battle::Move.class_eval do
      target = method_defined?(:pbCalcDamageMults_Status) ? :pbCalcDamageMults_Status : :pbCalcDamageMultipliers
      orig = :"chrooked_frostbite_native_#{target}"
      unless method_defined?(orig)
        alias_method orig, target
        define_method(target) do |user, target_b, numTargets, type, baseDmg, multipliers|
          send(orig, user, target_b, numTargets, type, baseDmg, multipliers)
          if user.status == :FROSTBITE && specialMove? && user.hasActiveAbility?(ChrookedFrostbite::EXEMPT)
            multipliers[:final_damage_multiplier] *= 2
          end
        end
      end
    end
    # N1, the AI's estimate (only where the kit's AI refactor exists).
    if defined?(Battle::AI::AIMove) && Battle::AI::AIMove.method_defined?(:calc_status_condition_mults)
      Battle::AI::AIMove.class_eval do
        unless method_defined?(:chrooked_frostbite_native_calc_status_condition_mults)
          alias_method :chrooked_frostbite_native_calc_status_condition_mults, :calc_status_condition_mults
          def calc_status_condition_mults(user, target, base_dmg, calc_type, is_critical, multipliers)
            chrooked_frostbite_native_calc_status_condition_mults(user, target, base_dmg, calc_type, is_critical, multipliers)
            if @ai.trainer.high_skill? && user.status == :FROSTBITE && specialMove?(calc_type) &&
               user.has_active_ability?(ChrookedFrostbite::EXEMPT)
              multipliers[:final_damage_multiplier] *= 2
            end
          end
        end
      end
    end
    # N3: Ice types cannot be frostbitten.
    Battle::Battler.class_eval do
      unless method_defined?(:chrooked_frostbite_native_pbCanInflictStatus?)
        alias_method :chrooked_frostbite_native_pbCanInflictStatus?, :pbCanInflictStatus?
        def pbCanInflictStatus?(newStatus, user, showMessages, move = nil, ignoreStatus = false)
          if [:FROZEN, :FROSTBITE].include?(newStatus) && !fainted? && self.status == :NONE && pbHasType?(:ICE)
            @battle.pbDisplay(_INTL("No afecta a {1}...", pbThis(true))) if showMessages
            return false
          end
          chrooked_frostbite_native_pbCanInflictStatus?(newStatus, user, showMessages, move, ignoreStatus)
        end
      end
    end
    # N2: a thawing move cures it before the move resolves.
    Battle::Battler.class_eval do
      unless method_defined?(:chrooked_frostbite_native_pbTryUseMove)
        alias_method :chrooked_frostbite_native_pbTryUseMove, :pbTryUseMove
        def pbTryUseMove(choice, move, specialUsage, skipAccuracyCheck)
          if @status == :FROSTBITE && move.thawsUser?
            pbCureStatus(false)
            @battle.pbDisplay(_INTL("¡{1} se calentó!", pbThis))
          end
          chrooked_frostbite_native_pbTryUseMove(choice, move, specialUsage, skipAccuracyCheck)
        end
      end
    end
    ($chrooked_selftest_cases ||= {})["frostbite"] = {
      ability: nil, user: :NUMEL, foe: :SNORLAX, neutral: true, status: :FROSTBITE,
      turn: [[:TACKLE, 50]],
      status_damage: [[:SURF, nil], [:TACKLE, nil], [:SURF, :GUTS], [:SURF, :QUICKFEET]],
      chip: [nil, :MAGICGUARD],
      cure: [:EMBER, :FLAMEWHEEL, :SCALD, :TACKLE],
      immune: [[:ICE], [:NORMAL]],
      calc: [], without: [], fight: []
    }
  end
end

if !ChrookedFrostbite.use_native
begin
  ChrookedLog.line("[chrooked:frostbite] load prior=#{Battle::Battler.method_defined?(:chrooked_frostbite_pbTryUseMove)}")

  # class_eval, not `class ... end`: reopening a class this game lacks would quietly
  # create an empty one; class_eval raises instead, and the rescue logs it.
  Battle::Battler.class_eval do
    unless method_defined?(:chrooked_frostbite_pbTryUseMove)
      # 3. No turn skip and no random thaw.
      alias_method :chrooked_frostbite_pbTryUseMove, :pbTryUseMove
      def pbTryUseMove(choice, move, specialUsage, skipStatusFailureChecks)
        return chrooked_frostbite_pbTryUseMove(choice, move, specialUsage, skipStatusFailureChecks) if @status != :FROZEN
        @status = :NONE
        begin
          chrooked_frostbite_pbTryUseMove(choice, move, specialUsage, skipStatusFailureChecks)
        ensure
          @status = :FROZEN if @status == :NONE
        end
      end

      alias_method :chrooked_frostbite_pbUseMove_StopPerformingHits?, :pbUseMove_StopPerformingHits?
      def pbUseMove_StopPerformingHits?(move, user, targets)
        frozen = user.status == :FROZEN
        user.instance_variable_set(:@status, :NONE) if frozen
        chrooked_frostbite_pbUseMove_StopPerformingHits?(move, user, targets)
      ensure
        user.instance_variable_set(:@status, :FROZEN) if frozen && user.status == :NONE
      end

      # Text.
      alias_method :chrooked_frostbite_pbInflictStatus, :pbInflictStatus
      def pbInflictStatus(newStatus, newStatusCount = 0, msg = nil, user = nil)
        msg = _INTL("{1} was frostbitten!", pbThis) if newStatus == :FROZEN && (msg.nil? || msg.empty?)
        chrooked_frostbite_pbInflictStatus(newStatus, newStatusCount, msg, user)
      end

      alias_method :chrooked_frostbite_pbContinueStatus, :pbContinueStatus
      def pbContinueStatus(&block)
        return chrooked_frostbite_pbContinueStatus(&block) if self.status != :FROZEN
        anim_name = GameData::Status.get(:FROZEN).animation
        @battle.pbCommonAnimation(anim_name, self) if anim_name
        yield if block_given?
        @battle.pbDisplay(_INTL("{1} was hurt by its frostbite!", pbThis))
      end

      alias_method :chrooked_frostbite_pbCureStatus, :pbCureStatus
      def pbCureStatus(showMessages = true)
        return chrooked_frostbite_pbCureStatus(showMessages) if self.status != :FROZEN || !showMessages
        chrooked_frostbite_pbCureStatus(false)
        @battle.pbDisplay(_INTL("{1}'s frostbite was healed.", pbThis))
      end

      # 4. Any Fire-type move cures it, as does a move that thaws its user.
      alias_method :chrooked_frostbite_pbUseMove_CureUserStatus, :pbUseMove_CureUserStatus
      def pbUseMove_CureUserStatus(move)
        if @status == :FROZEN && move.thawsUser?
          pbCureStatus(false)
          @battle.pbDisplay(_INTL("{1}'s attack healed its frostbite!", pbThis))
        end
        chrooked_frostbite_pbUseMove_CureUserStatus(move)
      end
    end
  end

  # 1. Special damage halved (Guts and Quick Feet exempt), beside burn's physical halving.
  Battle::Move.class_eval do
    unless method_defined?(:chrooked_frostbite_pbCalcDamageMultipliersStatusConditions)
      alias_method :chrooked_frostbite_pbCalcDamageMultipliersStatusConditions, :pbCalcDamageMultipliersStatusConditions
      def pbCalcDamageMultipliersStatusConditions(user, target, numTargets, type, baseDmg, multipliers)
        chrooked_frostbite_pbCalcDamageMultipliersStatusConditions(user, target, numTargets, type, baseDmg, multipliers)
        if user.status == :FROZEN && specialMove? && !user.hasActiveAbility?([:GUTS, :QUICKFEET])
          multipliers[:final_damage_multiplier] /= 2
        end
      end
    end
  end

  # 2. 1/16 chip at the end of each round, right after burn's, with burn's gates.
  Battle.class_eval do
    unless method_defined?(:chrooked_frostbite_pbEORStatusProblemDamage)
      alias_method :chrooked_frostbite_pbEORStatusProblemDamage, :pbEORStatusProblemDamage
      def pbEORStatusProblemDamage(priority)
        chrooked_frostbite_pbEORStatusProblemDamage(priority)
        priority.each do |battler|
          next if battler.fainted?
          next if battler.status != :FROZEN || !battler.takesIndirectDamage?
          battler.droppedBelowHalfHP = false
          dmg = battler.totalhp / 16
          battler.pbContinueStatus { battler.pbReduceHP(dmg, false) }
          battler.pbItemHPHealCheck
          battler.pbAbilitiesOnDamageTaken
          battler.pbFaint if battler.fainted?
          battler.droppedBelowHalfHP = false
        end
      end
    end
  end

  # 3, for the AI: a frostbitten battler can still attack.
  Battle::AI::AIBattler.class_eval do
    unless method_defined?(:chrooked_frostbite_can_attack?)
      alias_method :chrooked_frostbite_can_attack?, :can_attack?
      def can_attack?
        b = battler
        frozen = b.status == :FROZEN
        b.instance_variable_set(:@status, :NONE) if frozen
        chrooked_frostbite_can_attack?
      ensure
        b.instance_variable_set(:@status, :FROZEN) if frozen && b.status == :NONE
      end
    end
  end

  # The status's name, wherever the game shows it.
  GameData::Status.get(:FROZEN).instance_variable_set(:@real_name, "Frostbite")

  ($chrooked_selftest_cases ||= {})["frostbite"] = {
    ability: nil, user: :NUMEL, foe: :SNORLAX, neutral: true, status: :FROZEN,
    turn: [[:TACKLE, 50]],
    status_damage: [[:SURF, nil], [:TACKLE, nil], [:SURF, :GUTS], [:SURF, :QUICKFEET]],
    chip: [nil, :MAGICGUARD],
    cure: [:EMBER, :FLAMEWHEEL, :SCALD, :TACKLE],
    immune: [[:ICE], [:NORMAL]],
    calc: [], without: [], fight: []
  }
  ChrookedLog.line("[chrooked:frostbite] installed on pbTryUseMove, pbUseMove_StopPerformingHits?, " \
                   "status text, pbCalcDamageMultipliersStatusConditions, pbEORStatusProblemDamage, AI can_attack?")
rescue StandardError => e
  ChrookedLog.error("[chrooked:frostbite] ERROR #{e.class}: #{e.message}")
end
end
