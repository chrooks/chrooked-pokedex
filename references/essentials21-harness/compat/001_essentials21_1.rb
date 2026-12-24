# chrooked compat: names the ports wrap that only the 21.99 line has, for a stock
# Essentials 21.1 game (first: Pokémon Revival, with the Deluxe Battle Kit plugin).
#
# 21.99 split its battle code into small methods; 21.1 has the same steps inline or,
# under the Deluxe Battle Kit, in methods with other names. Each block below gives
# the engine the 21.99 name and makes the engine really call it, so a port that wraps
# it takes effect. A name that already exists is left alone, so this file is inert on
# Nova. Installed in Data/Scripts/998_ChrookedCompat/, which loads before the ports.
module ChrookedCompat
  # The hit goes through although the target is off the ground.
  module ReachesAirborne
    def hitsFlyingTargets?
      true
    end
  end
end

# Burn's halving and the like.
Battle::Move.class_eval do
  if !method_defined?(:pbCalcDamageMultipliersStatusConditions) && method_defined?(:pbCalcDamageMults_Status)
    alias_method :pbCalcDamageMultipliersStatusConditions, :pbCalcDamageMults_Status
    def pbCalcDamageMults_Status(user, target, numTargets, type, baseDmg, multipliers)
      pbCalcDamageMultipliersStatusConditions(user, target, numTargets, type, baseDmg, multipliers)
    end
  end
end

# A Ground move missing a target that is off the ground. The engine's own inline check
# still decides and shows the message; when a port says "not immune", the move counts
# as one that reaches airborne targets for that check only.
Battle::Battler.class_eval do
  if !method_defined?(:pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?)
    def pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?(move, _user, target, _targets, _typeMod, _show_message)
      move.damagingMove? && move.calcType == :GROUND && target.airborne? && !move.hitsFlyingTargets?
    end

    alias_method :chrooked_compat_pbSuccessCheckAgainstTarget, :pbSuccessCheckAgainstTarget
    def pbSuccessCheckAgainstTarget(move, user, target, targets)
      grounded = move.damagingMove? && move.calcType == :GROUND && target.airborne? && !move.hitsFlyingTargets?
      if grounded && !pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?(
        move, user, target, targets, target.damageState.typeMod, false)
        # A copy, so the reach never outlives this check (a move object is reused).
        reaching = move.clone
        reaching.extend(ChrookedCompat::ReachesAirborne)
        return chrooked_compat_pbSuccessCheckAgainstTarget(reaching, user, target, targets)
      end
      chrooked_compat_pbSuccessCheckAgainstTarget(move, user, target, targets)
    end
  end
end

# Small helpers 21.99 added.
Battle::Battler.class_eval do
  def beingMoldBroken?
    @battle.moldBreaker
  end if !method_defined?(:beingMoldBroken?)

  # Shield Dust is the caller's own test; Covert Cloak is the item half of it.
  def affectedByAdditionalEffects?
    !hasActiveItem?(:COVERTCLOAK)
  end if !method_defined?(:affectedByAdditionalEffects?)

  def canBeForcedOutOfBattle?(_show_message = true)
    return false if hasActiveAbility?([:SUCTIONCUPS, :GUARDDOG]) && !@battle.moldBreaker
    !effects[PBEffects::Ingrain]
  end if !method_defined?(:canBeForcedOutOfBattle?)

  # 21.99 records stage changes for its message batching; nothing in 21.1 reads it.
  def stagesChangeRecord
    @chrooked_stages_change_record ||= [{}, {}]
  end if !method_defined?(:stagesChangeRecord)

  def pbOfThis(lower_case = false)
    _INTL("{1}'s", pbThis(lower_case))
  end if !method_defined?(:pbOfThis)

  def pbOfTeam(lower_case = false)
    _INTL("{1}'s", pbTeam(lower_case))
  end if !method_defined?(:pbOfTeam)

  def pbOfOpposingTeam(lower_case = false)
    _INTL("{1}'s", pbOpposingTeam(lower_case))
  end if !method_defined?(:pbOfOpposingTeam)
end

Battle::Move.class_eval do
  # Read only: 21.1 calls the step pbBaseDamage, and each move class overrides that.
  def pbBasePower(base_power, user, target)
    pbBaseDamage(base_power, user, target)
  end if !method_defined?(:pbBasePower)
end

# Critical hit handlers take the move in 21.99 (ability, user, target, move, stage) and
# do not in 21.1 (ability, user, target, stage). Both kinds are in the table once the
# ports load, so each is called by its own arity.
if Battle::AbilityEffects.method(:triggerCriticalCalcFromUser).arity == 4
  module ChrookedCompat
    class << self
      attr_accessor :crit_move

      def crit_stage(table, ability, user, target, rest)
        stage = rest.last
        move = rest.length > 1 ? rest.first : crit_move
        handler = table[ability]
        return stage if !handler
        ret = if handler.arity.abs >= 5
                move ? handler.call(ability, user, target, move, stage) : nil
              else
                handler.call(ability, user, target, stage)
              end
        ret.nil? ? stage : ret
      end
    end
  end

  module Battle::AbilityEffects
    def self.triggerCriticalCalcFromUser(ability, user, target, *rest)
      ChrookedCompat.crit_stage(CriticalCalcFromUser, ability, user, target, rest)
    end

    def self.triggerCriticalCalcFromTarget(ability, user, target, *rest)
      ChrookedCompat.crit_stage(CriticalCalcFromTarget, ability, user, target, rest)
    end
  end

  Battle::Move.class_eval do
    alias_method :chrooked_compat_pbIsCritical?, :pbIsCritical?
    def pbIsCritical?(user, target)
      before = ChrookedCompat.crit_move
      ChrookedCompat.crit_move = self
      chrooked_compat_pbIsCritical?(user, target)
    ensure
      ChrookedCompat.crit_move = before
    end
  end
end

Battle::Battler.class_eval do
  # 21.99 takes (user, msg) as every other status does; 21.1's freeze takes only (msg).
  if instance_method(:pbFreeze).arity == -1 && instance_method(:pbFreeze).parameters.length == 1
    def pbFreeze(*args)
      user, msg = args.length >= 2 ? args : [nil, args.first]
      user, msg = msg, nil if msg.is_a?(Battle::Battler)
      pbInflictStatus(:FROZEN, 0, msg, user)
    end
  end

  # 21.1 has no separate step: pbSuccessCheckPerHit tests semi-invulnerability itself.
  def pbSuccessCheckAgainstTarget_CanHitSemiInvulnerableTarget?(_move, _user, _target)
    true
  end if !method_defined?(:pbSuccessCheckAgainstTarget_CanHitSemiInvulnerableTarget?)
end

# A repair, not a name: Pokémon Revival's pbHasStatus? added a frostbite clause and
# lost the stock last line, `@status == checkStatus`, so poisoned?, burned?, asleep?,
# paralyzed? and frozen? answered false for a Pokemon in that status (Toxic Boost,
# Flare Boost, Merciless, Venoshock, Dream Eater and Sleep Talk never saw it). This
# restores the stock answer after the game's own; on an engine that already gives
# it (Nova, stock 21.1) the extra test changes nothing.
Battle::Battler.class_eval do
  unless method_defined?(:chrooked_compat_pbHasStatus?)
    alias_method :chrooked_compat_pbHasStatus?, :pbHasStatus?
    def pbHasStatus?(checkStatus)
      chrooked_compat_pbHasStatus?(checkStatus) || @status == checkStatus
    end
  end
end

# A repair: canon Thermal Exchange cannot be burned (Gen 9). Revival's only cures a
# burn after it lands (StatusCure); the Ruleset's Thermal Exchange keeps the game's
# own burn immunity, so a game without one gets the canon one. Inert where it exists.
if Battle::AbilityEffects::StatusImmunity[:THERMALEXCHANGE].nil?
  Battle::AbilityEffects::StatusImmunity.add(:THERMALEXCHANGE,
    proc { |ability, battler, status|
      next true if status == :BURN
    }
  )
end
