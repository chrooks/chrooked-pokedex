# chrooked compat: the Essentials 21 names the ports use, for an Essentials v19 game
# (first: Pokémon Solar Eclipse, v19.1 + Elite Battle DX + Gen 8 Project; mjolnir SE-6).
#
# The ports in references/essentials21-harness/ (and the ones the dex generates from a
# spec's template: block) are written against v21: Battle::Battler,
# Battle::AbilityEffects::DamageCalcFromUser, mults[:power_multiplier], move.flags as a
# list of names. v19 has the same battle engine one rename earlier: PokeBattle_Battler,
# BattleHandlers::DamageCalcUserAbility, mults[:base_damage_multiplier], flags as a
# string of letters. This file gives v19 the v21 names, so the ports run unchanged:
#
#   - class names: Battle = PokeBattle_Battle, Battle::Battler = PokeBattle_Battler, ...
#     (v19 defines no top-level Battle, so nothing of the game's is renamed);
#   - Battle::AbilityEffects: one registry per v21 table. A port's .add goes into the
#     v19 table that the v19 engine reads, through an adapter for the few tables whose
#     arguments changed; [] returns any handler (the game's own too) with v21
#     arguments, so a port that wraps a game handler or a composition still works;
#   - move flags: @flags becomes a list of v21 names (Contact, Punching, Slicing, ...)
#     that still answers v19's @flags[/a/] letter tests, plus each Ruleset move's flags
#     its moves.txt row lacks, from 002_move_flags.rb (with their letters, where v19
#     has one); v19's flag tests answer true or false.
#
# The small methods 21.99 split out of bigger ones are in 003_essentials19_split_steps.rb.
#
# A v21 table v19 never consults (OnTargetedForHit, CopyStatChanges, OnWeatherChange)
# still takes .add, but nothing calls it; each add logs UNWIRED so a port that needs one
# is visible and stays unproven. Installed in Data/Scripts/998_ChrookedCompat/, which the
# packed loader runs before 998_ChrookedDexLab/ and 998_ChrookedMods/.
module ChrookedV19
  LOG = File.expand_path("chrooked_load.log")

  def self.log(text)
    File.open(LOG, "a") { |f| f.puts("[chrooked:v19] #{text}") }
  rescue StandardError
  end

  # The move whose critical hit chance is being calculated: v21's CriticalCalc tables
  # take the move, v19's do not.
  @crit_move = nil
  class << self
    attr_accessor :crit_move
  end
end

#===============================================================================
# Class names
#===============================================================================
Battle = PokeBattle_Battle if !defined?(Battle)

{
  Battler:             "PokeBattle_Battler",
  Move:                "PokeBattle_Move",
  Scene:               "PokeBattle_Scene",
  AI:                  "PokeBattle_AI",
  DebugSceneNoVisuals: "PokeBattle_DebugSceneNoLogging",
  ActiveField:         "PokeBattle_ActiveField",
  ActiveSide:          "PokeBattle_ActiveSide",
  ActivePosition:      "PokeBattle_ActivePosition",
  DamageState:         "PokeBattle_DamageState",
  Peer:                "PokeBattle_BattlePeer",
}.each do |name, v19|
  next if PokeBattle_Battle.const_defined?(name, false) || !Object.const_defined?(v19)
  PokeBattle_Battle.const_set(name, Object.const_get(v19))
end

# Move classes named by function code in v19, by effect in v21.
{
  Struggle:                                 "PokeBattle_Struggle",
  HealUserDependingOnWeather:               "PokeBattle_Move_0D8",
  HealUserByHalfOfDamageDoneIfTargetAsleep: "PokeBattle_Move_0DE",
  StartDamageTargetEachTurnIfTargetAsleep:  "PokeBattle_Move_10F",
}.each do |name, v19|
  next if PokeBattle_Move.const_defined?(name, false) || !Object.const_defined?(v19)
  PokeBattle_Move.const_set(name, Object.const_get(v19))
end

if !PokeBattle_Scene.const_defined?(:USE_ABILITY_SPLASH)
  PokeBattle_Scene.const_set(:USE_ABILITY_SPLASH, PokeBattle_SceneConstants::USE_ABILITY_SPLASH)
end

# v21 type effectiveness is a multiplier per type (1.0 normal); v19's per-type value is
# 0/1/2/4 (NORMAL_EFFECTIVE_ONE = 2). pbCalcTypeModSingle returns v19's scale, so a port
# that returns one of these from it hands the engine the value it expects.
module Effectiveness
  INEFFECTIVE_MULTIPLIER        = INEFFECTIVE if !const_defined?(:INEFFECTIVE_MULTIPLIER)
  NOT_VERY_EFFECTIVE_MULTIPLIER = NOT_VERY_EFFECTIVE_ONE if !const_defined?(:NOT_VERY_EFFECTIVE_MULTIPLIER)
  NORMAL_EFFECTIVE_MULTIPLIER   = NORMAL_EFFECTIVE_ONE if !const_defined?(:NORMAL_EFFECTIVE_MULTIPLIER)
  SUPER_EFFECTIVE_MULTIPLIER    = SUPER_EFFECTIVE_ONE if !const_defined?(:SUPER_EFFECTIVE_MULTIPLIER)
end

class PokeBattle_Battler
  STAT_STAGE_MAXIMUM     = 6 if !const_defined?(:STAT_STAGE_MAXIMUM)
  STAT_STAGE_MULTIPLIERS = [2, 2, 2, 2, 2, 2, 2, 3, 4, 5, 6, 7, 8] if !const_defined?(:STAT_STAGE_MULTIPLIERS)
  STAT_STAGE_DIVISORS    = [8, 7, 6, 5, 4, 3, 2, 2, 2, 2, 2, 2, 2] if !const_defined?(:STAT_STAGE_DIVISORS)
end

#===============================================================================
# Battle::AbilityEffects
#===============================================================================
# v21's handler table class. v19 has none of this name; the compositions test for it.
class HandlerHashSymbol
  def initialize
    @hash    = {}
    @add_ifs = {}
  end

  def [](sym)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    return @hash[sym] if sym && @hash[sym]
    @add_ifs.each_value { |add_if| return add_if[1] if add_if[0].call(sym) }
    nil
  end

  def keys
    @hash.keys
  end

  def add(sym, handler = nil, &block)
    raise ArgumentError, "#{self.class.name} for #{sym.inspect} has no valid handler" if !handler.is_a?(Proc) && !block
    @hash[sym] = handler || block if sym
  end

  def addIf(sym, condition, handler = nil, &block)
    @add_ifs[sym] = [condition, handler || block]
  end

  def copy(src, *dests)
    handler = self[src]
    return if !handler
    dests.each { |dest| add(dest, handler) }
  end

  def remove(key)
    @hash.delete(key)
  end

  def clear
    @hash.clear
    @add_ifs.clear
  end

  def trigger(sym, *args)
    sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
    handler = self[sym]
    handler&.call(sym, *args)
  end
end

module ChrookedV19
  # How a v21 table's arguments differ from its v19 table's. Each entry turns a handler
  # of one form into the other: :to_v19 wraps a v21 handler for the v19 engine to call,
  # :to_v21 wraps a v19 handler (the game's own) for a port or composition to call.
  ADAPTERS = {
    same: {
      to_v19: ->(h) { h },
      to_v21: ->(h) { h },
    },
    # mults[:power_multiplier] in v21 is mults[:base_damage_multiplier] in v19.
    damage: {
      to_v19: ->(h) {
        proc { |ability, user, target, move, mults, power, type|
          mults[:power_multiplier] = mults.delete(:base_damage_multiplier)
          begin
            h.call(ability, user, target, move, mults, power, type)
          ensure
            mults[:base_damage_multiplier] = mults.delete(:power_multiplier)
          end
        }
      },
      to_v21: ->(h) {
        proc { |ability, user, target, move, mults, power, type|
          mults[:base_damage_multiplier] = mults.delete(:power_multiplier)
          begin
            h.call(ability, user, target, move, mults, power, type)
          ensure
            mults[:power_multiplier] = mults.delete(:base_damage_multiplier)
          end
        }
      },
    },
    # v21 adds switch_in (true when the battler was switched in, not sent out first).
    switch_in: {
      to_v19: ->(h) { proc { |ability, battler, battle| h.call(ability, battler, battle, false) } },
      to_v21: ->(h) { proc { |ability, battler, battle, _switch_in| h.call(ability, battler, battle) } },
    },
    # v21 adds show_message; v19 always shows them.
    immunity: {
      to_v19: ->(h) { proc { |ability, user, target, move, type, battle| h.call(ability, user, target, move, type, battle, true) } },
      to_v21: ->(h) { proc { |ability, user, target, move, type, battle, _show| h.call(ability, user, target, move, type, battle) } },
    },
    # v21 adds the move, between the target and the crit stage.
    crit: {
      to_v19: ->(h) { proc { |ability, user, target, c| h.call(ability, user, target, ChrookedV19.crit_move, c) } },
      to_v21: ->(h) { proc { |ability, user, target, _move, c| h.call(ability, user, target, c) } },
    },
    # v21 adds the move's user, before the battle.
    hp_half: {
      to_v19: ->(h) { proc { |ability, battler, battle| h.call(ability, battler, nil, battle) } },
      to_v21: ->(h) { proc { |ability, battler, _move_user, battle| h.call(ability, battler, battle) } },
    },
    # v19 passes the sub-priority in and expects it back; v21 returns a bracket change.
    bracket: {
      to_v19: ->(h) { proc { |ability, battler, sub_pri, battle| r = h.call(ability, battler, battle); r.nil? || r == 0 ? sub_pri : r } },
      to_v21: ->(h) { proc { |ability, battler, battle| h.call(ability, battler, 0, battle) } },
    },
    # v21 adds the old terrain, before ability_changed.
    terrain: {
      to_v19: ->(h) { proc { |ability, battler, battle, changed| h.call(ability, battler, battle, nil, changed) } },
      to_v21: ->(h) { proc { |ability, battler, battle, _old, changed| h.call(ability, battler, battle, changed) } },
    },
  }

  # A v21 table that reads and writes a v19 one.
  class BridgedTable < HandlerHashSymbol
    attr_reader :v21_name

    def initialize(v21_name, v19_table, adapter)
      super()
      @v21_name = v21_name
      @v19 = v19_table
      @adapter = ADAPTERS.fetch(adapter)
      @v21_procs = {}.compare_by_identity   # v19 adapter proc -> the v21 handler it wraps
    end

    def [](sym)
      sym = sym.id if !sym.is_a?(Symbol) && sym.respond_to?("id")
      handler = @v19[sym]
      return nil if !handler
      @v21_procs[handler] || @adapter[:to_v21].call(handler)
    end

    def keys
      @v19.instance_variable_get(:@hash).keys
    end

    def add(sym, handler = nil, &block)
      handler ||= block
      raise ArgumentError, "#{@v21_name} for #{sym.inspect} has no valid handler" if !handler.is_a?(Proc)
      return if !sym
      wrapped = @adapter[:to_v19].call(handler)
      @v21_procs[wrapped] = handler
      @v19.add(sym, wrapped)
    end

    def addIf(_sym, condition, handler = nil, &block)
      @v19.addIf(condition, @adapter[:to_v19].call(handler || block))
    end

    def remove(key)
      @v19.instance_variable_get(:@hash).delete(key)
    end

    def clear
      @v19.clear
    end
  end

  # A v21 table v19's engine never reads.
  class UnwiredTable < HandlerHashSymbol
    def initialize(v21_name)
      super()
      @v21_name = v21_name
    end

    def add(sym, handler = nil, &block)
      ChrookedV19.log("UNWIRED #{@v21_name}.add(#{sym.inspect}): v19 has no such hook; this handler never runs")
      super
    end
  end
end

module Battle::AbilityEffects
  {
    SpeedCalc:                        [:SpeedCalcAbility, :same],
    WeightCalc:                       [:WeightCalcAbility, :same],
    OnHPDroppedBelowHalf:             [:AbilityOnHPDroppedBelowHalf, :hp_half],
    StatusCheckNonIgnorable:          [:StatusCheckAbilityNonIgnorable, :same],
    StatusImmunity:                   [:StatusImmunityAbility, :same],
    StatusImmunityNonIgnorable:       [:StatusImmunityAbilityNonIgnorable, :same],
    StatusImmunityFromAlly:           [:StatusImmunityAllyAbility, :same],
    OnStatusInflicted:                [:AbilityOnStatusInflicted, :same],
    OnDealingStatus:                  [:OnInflictingStatus, :same],
    StatusCure:                       [:StatusCureAbility, :same],
    StatLossImmunity:                 [:StatLossImmunityAbility, :same],
    StatLossImmunityNonIgnorable:     [:StatLossImmunityAbilityNonIgnorable, :same],
    StatLossImmunityFromAlly:         [:StatLossImmunityAllyAbility, :same],
    OnStatGain:                       [:AbilityOnStatGain, :same],
    OnStatLoss:                       [:AbilityOnStatLoss, :same],
    PriorityChange:                   [:PriorityChangeAbility, :same],
    PriorityBracketChange:            [:PriorityBracketChangeAbility, :bracket],
    PriorityBracketUse:               [:PriorityBracketUseAbility, :same],
    OnFlinch:                         [:AbilityOnFlinch, :same],
    MoveBlocking:                     [:MoveBlockingAbility, :same],
    MoveImmunity:                     [:MoveImmunityTargetAbility, :immunity],
    ModifyMoveBaseType:               [:MoveBaseTypeModifierAbility, :same],
    AccuracyCalcFromUser:             [:AccuracyCalcUserAbility, :same],
    AccuracyCalcFromAlly:             [:AccuracyCalcUserAllyAbility, :same],
    AccuracyCalcFromTarget:           [:AccuracyCalcTargetAbility, :same],
    DamageCalcFromUser:               [:DamageCalcUserAbility, :damage],
    DamageCalcFromAlly:               [:DamageCalcUserAllyAbility, :damage],
    DamageCalcFromTarget:             [:DamageCalcTargetAbility, :damage],
    DamageCalcFromTargetNonIgnorable: [:DamageCalcTargetAbilityNonIgnorable, :damage],
    DamageCalcFromTargetAlly:         [:DamageCalcTargetAllyAbility, :damage],
    CriticalCalcFromUser:             [:CriticalCalcUserAbility, :crit],
    CriticalCalcFromTarget:           [:CriticalCalcTargetAbility, :crit],
    OnBeingHit:                       [:TargetAbilityOnHit, :same],
    OnDealingHit:                     [:UserAbilityOnHit, :same],
    OnEndOfUsingMove:                 [:UserAbilityEndOfMove, :same],
    AfterMoveUseFromTarget:           [:TargetAbilityAfterMoveUse, :same],
    EndOfRoundWeather:                [:EORWeatherAbility, :same],
    EndOfRoundHealing:                [:EORHealingAbility, :same],
    EndOfRoundEffect:                 [:EOREffectAbility, :same],
    EndOfRoundGainItem:               [:EORGainItemAbility, :same],
    CertainSwitching:                 [:CertainSwitchingUserAbility, :same],
    TrappingByTarget:                 [:TrappingTargetAbility, :same],
    OnSwitchIn:                       [:AbilityOnSwitchIn, :switch_in],
    OnSwitchOut:                      [:AbilityOnSwitchOut, :same],
    ChangeOnBattlerFainting:          [:AbilityChangeOnBattlerFainting, :same],
    OnBattlerFainting:                [:AbilityOnBattlerFainting, :same],
    OnTerrainChange:                  [:AbilityOnTerrainChange, :terrain],
    OnIntimidated:                    [:AbilityOnIntimidated, :same],
    CertainEscapeFromBattle:          [:RunFromBattleAbility, :same],
  }.each do |name, (v19, adapter)|
    next if const_defined?(name, false)
    if BattleHandlers.const_defined?(v19, false)
      const_set(name, ChrookedV19::BridgedTable.new(name, BattleHandlers.const_get(v19), adapter))
    else
      const_set(name, ChrookedV19::UnwiredTable.new(name))
    end
  end
  [:CopyStatChanges, :OnTargetedForHit, :OnWeatherChange].each do |name|
    const_set(name, ChrookedV19::UnwiredTable.new(name)) if !const_defined?(name, false)
  end

  def self.trigger(hash, *args, ret: false)
    new_ret = hash.trigger(*args)
    (!new_ret.nil?) ? new_ret : ret
  end

  # v21's trigger<Table> methods: index of the argument returned when no handler
  # answers (nil: false), or :raw for the tables v21 returns the handler's value for.
  {
    SpeedCalc: 2, WeightCalc: 2, OnHPDroppedBelowHalf: nil, StatusCheckNonIgnorable: nil,
    StatusImmunity: nil, StatusImmunityNonIgnorable: nil, StatusImmunityFromAlly: nil,
    OnStatusInflicted: :raw, OnDealingStatus: :raw, StatusCure: nil, StatLossImmunity: nil,
    StatLossImmunityNonIgnorable: nil, StatLossImmunityFromAlly: nil, OnStatGain: :raw,
    OnStatLoss: :raw, CopyStatChanges: :raw, PriorityChange: 3, PriorityBracketChange: :zero,
    PriorityBracketUse: :raw, OnFlinch: :raw, MoveBlocking: nil, MoveImmunity: nil,
    ModifyMoveBaseType: 3, AccuracyCalcFromUser: :raw, AccuracyCalcFromAlly: :raw,
    AccuracyCalcFromTarget: :raw, DamageCalcFromUser: :raw, DamageCalcFromAlly: :raw,
    DamageCalcFromTarget: :raw, DamageCalcFromTargetNonIgnorable: :raw,
    DamageCalcFromTargetAlly: :raw, CriticalCalcFromUser: 4, CriticalCalcFromTarget: 4,
    OnTargetedForHit: :raw, OnBeingHit: :raw, OnDealingHit: :raw, OnEndOfUsingMove: :raw,
    AfterMoveUseFromTarget: :raw, EndOfRoundWeather: :raw, EndOfRoundHealing: :raw,
    EndOfRoundEffect: :raw, EndOfRoundGainItem: :raw, CertainSwitching: nil,
    TrappingByTarget: nil, OnSwitchIn: :raw, OnSwitchOut: :raw, ChangeOnBattlerFainting: :raw,
    OnBattlerFainting: :raw, OnWeatherChange: :raw, OnTerrainChange: :raw, OnIntimidated: :raw,
    CertainEscapeFromBattle: nil,
  }.each do |name, ret|
    table = const_get(name)
    define_singleton_method("trigger#{name}") do |*args|
      args << false if name == :OnSwitchIn && args.length == 3
      case ret
      when :raw  then table.trigger(*args)
      when :zero then trigger(table, *args, ret: 0)
      when nil   then trigger(table, *args)
      else            trigger(table, *args, ret: args[ret])
      end
    end
  end
end

class PokeBattle_Move
  alias chrooked_v19_pbIsCritical? pbIsCritical?
  def pbIsCritical?(user, target)
    prior = ChrookedV19.crit_move
    ChrookedV19.crit_move = self
    chrooked_v19_pbIsCritical?(user, target)
  ensure
    ChrookedV19.crit_move = prior
  end
end

# The AI's damage estimate calls the CriticalCalc tables too (AI_Move_Utilities,
# medium skill and up), outside pbIsCritical?, so it records its move as well; without
# it a v21 crit handler gets a nil move (Night Stalker's move.id crashed the first
# trainer turn of a battle).
class PokeBattle_AI
  alias chrooked_v19_pbRoughDamage pbRoughDamage
  def pbRoughDamage(move, user, target, skill, baseDmg)
    prior = ChrookedV19.crit_move
    ChrookedV19.crit_move = move
    chrooked_v19_pbRoughDamage(move, user, target, skill, baseDmg)
  ensure
    ChrookedV19.crit_move = prior
  end
end

#===============================================================================
# Move flags
#===============================================================================
module ChrookedV19
  # v19's flag letters (PokeBattle_Move#contactMove? etc.) and their v21 names.
  FLAG_LETTERS = {
    "a" => "Contact", "b" => "CanProtect", "c" => "CanMagicCoat", "d" => "CanSnatch",
    "e" => "CanMirrorMove", "f" => "CanKingsRock", "g" => "ThawsUser",
    "h" => "HighCriticalHitRate", "i" => "Biting", "j" => "Punching", "k" => "Sound",
    "l" => "Powder", "m" => "Pulse", "n" => "Bomb", "o" => "Dance", "p" => "Slicing",
    "q" => "Wind",
  }
  # The Ruleset's flags a move's own row lacks, by move (v21 names): filled by
  # 002_move_flags.rb, which loads after this file; a move's flags are built when its
  # battle object is. One with a v19 letter (Air Slash's Slicing) also gets the letter,
  # so the game's own letter tests (slicingMove?) see it; the rest (Kicking, Bone, ...)
  # have no letter and only the ports read them.
  EXTRA_FLAGS = {} if !const_defined?(:EXTRA_FLAGS)

  # A move's flags as v21 names, which still answers v19's own letter tests
  # (@flags[/a/]) with the letters it was built from.
  class MoveFlags < Array
    attr_reader :letters

    def initialize(letters, move_id)
      extra = EXTRA_FLAGS.fetch(move_id, [])
      @letters = letters.to_s + extra.map { |name| FLAG_LETTERS.key(name) }.compact.join
      @letters = @letters.chars.uniq.join
      names = @letters.chars.map { |c| FLAG_LETTERS[c] }.compact
      names |= extra
      super(names)
    end

    def [](*args)
      return @letters[args[0]] if args.length == 1 && (args[0].is_a?(Regexp) || args[0].is_a?(String))
      super
    end

    def to_s
      @letters
    end
  end
end

class PokeBattle_Move
  alias chrooked_v19_initialize initialize
  def initialize(*args)
    chrooked_v19_initialize(*args)
    @flags = ChrookedV19::MoveFlags.new(@flags, @id) if !@flags.is_a?(ChrookedV19::MoveFlags)
  end

  attr_reader :flags if !method_defined?(:flags)
end

# v19's flag tests answer with the matched letter ("k") or nil; v21's answer true or
# false, and the ports log and compare them as such. Same truth either way.
module ChrookedV19
  module BooleanFlagTests
    %i[contactMove? canProtectAgainst? canMagicCoat? canSnatch? canMirrorMove? canKingsRock?
       thawsUser? highCriticalRate? bitingMove? punchingMove? soundMove? powderMove? pulseMove?
       bombMove? danceMove? slicingMove? windMove?].each do |name|
      define_method(name) { |*args| !!super(*args) }
    end
  end
end
PokeBattle_Move.prepend(ChrookedV19::BooleanFlagTests)

#===============================================================================
# Small helpers v21 (and the 21.99 line the ports target) added. Bodies follow the
# 21.1 compat (references/essentials21-harness/compat/), in v19's own names.
#===============================================================================
class PokeBattle_Battler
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

  # 21.99 records stage changes for its message batching; nothing in v19 reads it.
  def stagesChangeRecord
    @chrooked_stages_change_record ||= [{}, {}]
  end if !method_defined?(:stagesChangeRecord)

  # v19 calls it statsRaised.
  def statsRaisedThisRound
    @statsRaised
  end if !method_defined?(:statsRaisedThisRound)

  def statsRaisedThisRound=(value)
    @statsRaised = value
  end if !method_defined?(:statsRaisedThisRound=)

  # 21.99 batches the below-half-HP abilities with it; v19 has no such flag.
  attr_accessor :droppedBelowHalfHP if !method_defined?(:droppedBelowHalfHP)

  def pbOfThis(lower_case = false)
    _INTL("{1}'s", pbThis(lower_case))
  end if !method_defined?(:pbOfThis)

  def pbOfTeam(lower_case = false)
    _INTL("{1}'s", pbTeam(lower_case))
  end if !method_defined?(:pbOfTeam)

  def pbOfOpposingTeam(lower_case = false)
    _INTL("{1}'s", pbOpposingTeam(lower_case))
  end if !method_defined?(:pbOfOpposingTeam)

  def allAllies(_with_commanders = false)
    allies = []
    eachAlly { |b| allies << b }
    allies
  end if !method_defined?(:allAllies)

  def pbGetMoveWithID(move_id)
    @moves.find { |m| m && m.id == move_id }
  end if !method_defined?(:pbGetMoveWithID)

  # v21's indirect damage step (weather, poison, a curse): what v19 writes inline.
  def pbTakeEffectDamage(amt, show_anim = true)
    old_hp = @hp
    hp_lost = pbReduceHP(amt, show_anim)
    yield hp_lost if block_given?
    pbItemHPHealCheck
    pbAbilitiesOnDamageTaken(old_hp)
    pbFaint if fainted?
    hp_lost
  end if !method_defined?(:pbTakeEffectDamage)

  # v21 names, v19's global functions (Volt Absorb's and Motor Drive's steps).
  def pbMoveImmunityHealingAbility(user, move, move_type, immune_type, _show_message = true)
    pbBattleMoveImmunityHealAbility(user, self, move, move_type, immune_type, @battle)
  end if !method_defined?(:pbMoveImmunityHealingAbility)

  def pbMoveImmunityStatRaisingAbility(user, move, move_type, immune_type, stat, increment, _show_message = true)
    pbBattleMoveImmunityStatAbility(user, self, move, move_type, immune_type, stat, increment, @battle)
  end if !method_defined?(:pbMoveImmunityStatRaisingAbility)

  # v19 has no separate step: pbSuccessCheckPerHit tests semi-invulnerability itself.
  def pbSuccessCheckAgainstTarget_CanHitSemiInvulnerableTarget?(_move, _user, _target)
    true
  end if !method_defined?(:pbSuccessCheckAgainstTarget_CanHitSemiInvulnerableTarget?)

  # v21 takes (user, msg) as every other status does; v19's freeze takes only (msg).
  if instance_method(:pbFreeze).parameters.length == 1
    def pbFreeze(*args)
      user, msg = args.length >= 2 ? args : [nil, args.first]
      user, msg = msg, nil if msg.is_a?(PokeBattle_Battler)
      pbInflictStatus(:FROZEN, 0, msg, user)
    end
  end
end

class PokeBattle_Move
  # Read only: v19 calls the step pbBaseDamage, and each move class overrides that.
  def pbBasePower(base_power, user, target)
    pbBaseDamage(base_power, user, target)
  end if !method_defined?(:pbBasePower)

  # A move aimed at a position rather than a battler: Future Sight and Doom Desire.
  def targetsPosition?
    @function == "111"
  end if !method_defined?(:targetsPosition?)
end

class PokeBattle_Battle
  # v21 splits v19's pbCanSwitch? into the battler half (this) and the party half.
  def pbCanSwitchOut?(idx_battler, party_screen = nil)
    battler = @battlers[idx_battler]
    return true if battler.fainted?
    return true if battler.abilityActive? &&
                   BattleHandlers.triggerCertainSwitchingUserAbility(battler.ability, battler, self)
    return true if battler.itemActive? &&
                   BattleHandlers.triggerCertainSwitchingUserItem(battler.item, battler, self)
    pbCanSwitch?(idx_battler, -1, party_screen)
  end if !method_defined?(:pbCanSwitchOut?)
end

# v21 keeps a battler's types as a list (types=) and calls the added third type
# ExtraType; v19 has @type1/@type2 and Type3.
module PBEffects
  ExtraType = Type3 if !const_defined?(:ExtraType) && const_defined?(:Type3)
end

class PokeBattle_Battler
  def types
    pbTypes
  end if !method_defined?(:types)

  def types=(value)
    value = Array(value)
    @type1 = value[0]
    @type2 = value[1] || value[0]
  end if !method_defined?(:types=)
end

class PokeBattle_Battle
  # v21 splits v19's end-of-round weather step; v19's one step ends the weather and
  # runs its damage and abilities.
  def pbEOREndWeather(priority)
    pbEORWeather(priority)
  end if !method_defined?(:pbEOREndWeather)
end

# v21 added a trailing show_message to two move methods (the AI asks them without
# messages); v19 has (user, target) and its engine calls them with two arguments. A
# port's wrapper takes three and calls the method under it with three. So every
# definition of these, the game's own (in any move class) and each later wrapper, is
# made to take either: v19's engine passes two, a port passes three, and a v19 body
# gets its two. Without this a port's wrapper raises ArgumentError on the engine's
# call: Bone Breaker's on every move used, Daydreamer's on every Dream Eater.
module ChrookedV19
  SHOW_MESSAGE_ADDED = %i[pbFailsAgainstTarget? pbImmunityByAbility].freeze

  def self.bridge_show_message(klass, name)
    return if !SHOW_MESSAGE_ADDED.include?(name) || Thread.current[:chrooked_v19_bridging]
    orig = klass.instance_method(name)
    return if orig.owner != klass
    kinds = orig.parameters.map(&:first)
    return if kinds.include?(:rest)
    takes = kinds.count { |k| k == :req || k == :opt }
    needs = kinds.count { |k| k == :req }
    return if needs <= 2 && takes >= 3   # already takes either
    Thread.current[:chrooked_v19_bridging] = true
    begin
      klass.send(:define_method, name) do |user, target, show_message = true|
        takes >= 3 ? orig.bind(self).call(user, target, show_message) : orig.bind(self).call(user, target)
      end
    ensure
      Thread.current[:chrooked_v19_bridging] = false
    end
  end
end

class PokeBattle_Move
  def self.method_added(name)
    super
    ChrookedV19.bridge_show_message(self, name)
  end
end
ObjectSpace.each_object(Class).select { |c| c <= PokeBattle_Move }.each do |klass|
  ChrookedV19::SHOW_MESSAGE_ADDED.each do |name|
    ChrookedV19.bridge_show_message(klass, name) if klass.instance_methods(false).include?(name)
  end
end

class PokeBattle_Move
  # v21 calls a move's base power `power`; v19 calls it baseDamage.
  def power
    @baseDamage
  end if !method_defined?(:power)

  def power=(value)
    @baseDamage = value
  end if !method_defined?(:power=)
end
