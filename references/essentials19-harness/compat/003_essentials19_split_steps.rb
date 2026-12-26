# chrooked compat: the small battle methods 21.99 split out, for an Essentials v19 game
# (first: Pokémon Solar Eclipse; mjolnir SE-6). Loads after 001 (the v21 names) and 002
# (the move flag table), before the ports.
#
# Several ports wrap a step that v19 runs inline inside a larger method: entry hazards
# (inside pbOnActiveOne), the end-of-round status and effect damage (inside
# pbEndOfRoundPhase), burn's damage halving (inside pbCalcDamageMultipliers) and a
# Ground move missing an airborne target (inside pbSuccessCheckAgainstTarget). Each block
# below gives v19 the 21.99 method and makes the engine really call it, so a port that
# wraps it takes effect.
#
# The two big methods (pbOnActiveOne, pbEndOfRoundPhase) are restated from the game's
# own text: it is read from Data/Scripts.rxdata at load, the step's lines move verbatim
# into the new method, and the method is evaluated again with a call in their place. So
# no game code is copied into this repo, and the game's own edits (Solar Eclipse's map
# statuses, ZUD, Salt Cure) stay. Each anchor must match exactly once, and the method
# being replaced must still be the one the game defined (no wrapper on it); otherwise
# the block logs ERROR, changes nothing, and the apply script stops on it.
#
# A name that already exists is left alone, so this file is inert on a game that has it.

# Every Essentials runtime has Zlib (it reads Scripts.rxdata with it); if one did not,
# the splits below log ERROR instead of this line stopping the file.
begin
  require "zlib" if !defined?(Zlib)
rescue LoadError
  nil
end

module ChrookedV19
  module Restate
    SCRIPTS = "Data/Scripts.rxdata"

    def self.sections
      @sections ||= File.open(SCRIPTS, "rb") { |f| Marshal.load(f) }.map do |entry|
        # RMXP stores sections with CRLF line ends; lines count the same either way.
        Zlib::Inflate.inflate(entry[2]).force_encoding("UTF-8").gsub("\r\n", "\n")
      rescue StandardError
        ""
      end
    end

    # [text, line] of `def name` (two-space indent, as Essentials writes battle methods)
    # in the one script section holding it and every anchor.
    def self.method_text(name, anchors)
      head = /^  def #{Regexp.escape(name)}\b/
      found = sections.select { |s| s =~ head && anchors.all? { |a| s.include?(a) } }
      raise "#{name}: #{found.length} script sections hold it and its anchors" if found.length != 1
      src = found[0]
      start = src.index(head)
      stop = src.index(/^  end\b.*$/, start)
      raise "#{name}: no end" if !stop
      stop = src.index("\n", stop) || src.length
      [src[start...stop] + "\n", src[0...start].count("\n") + 1]
    end

    # [before, from...to, after]; each anchor exactly once.
    def self.cut(text, from, to)
      [from, to].each do |a|
        n = text.scan(a).length
        raise "anchor #{a.strip.inspect} found #{n} times" if n != 1
      end
      i = text.index(from)
      j = text.index(to)
      raise "anchor #{to.strip.inspect} before #{from.strip.inspect}" if j < i
      [text[0...i], text[i...j], text[j..-1]]
    end

    # The method `name` of klass is still the game's own (its line is the def's line).
    def self.check_original(klass, name, line)
      loc = klass.instance_method(name).source_location
      return if loc && loc[1] == line
      raise "#{klass}##{name} is not the game's own (#{loc.inspect}, def at line #{line})"
    end
  end
end

#===============================================================================
# Entry hazards (21.99: Battle#pbEntryHazards). v19 runs Stealth Rock, Spikes, Toxic
# Spikes and Sticky Web inline in pbOnActiveOne, and calls pbOnActiveOne again for the
# replacement when a hazard makes the battler switch out (Emergency Exit). The restated
# pbEntryHazards returns true in that case, and pbOnActiveOne then does as before.
#===============================================================================
begin
  if !PokeBattle_Battle.method_defined?(:pbEntryHazards)
    r = ChrookedV19::Restate
    text, line = r.method_text("pbOnActiveOne", ["    # Stealth Rock\n", "    # Battler faints if it is knocked out"])
    r.check_original(PokeBattle_Battle, :pbOnActiveOne, line)
    head, hazards, tail = r.cut(text, "    # Stealth Rock\n", "    # Battler faints if it is knocked out")
    again = "return pbOnActiveOne(battler)"
    raise "hazards: #{hazards.scan(again).length} replacement calls, expected 2" if hazards.scan(again).length != 2
    entry = "def pbEntryHazards(battler)\n#{hazards.gsub(again, 'return true')}    return false\n  end\n"
    active = "#{head}    return pbOnActiveOne(battler) if pbEntryHazards(battler) == true   # For replacement battler\n#{tail}"
    PokeBattle_Battle.class_eval(entry, "chrooked:v19 pbEntryHazards", 1)
    PokeBattle_Battle.class_eval(active, "chrooked:v19 pbOnActiveOne", line)
    ChrookedV19.log("split Battle#pbEntryHazards out of pbOnActiveOne (game line #{line})")
  end
rescue StandardError, SyntaxError => e
  ChrookedV19.log("ERROR split pbEntryHazards: #{e.class}: #{e.message}")
end

#===============================================================================
# End-of-round damage (21.99: Battle#pbEORStatusProblemDamage for poison, burn and the
# game's freeze damage; Battle#pbEOREffectDamage for Nightmare and Curse). v19 runs them
# inline in pbEndOfRoundPhase over its local `priority`; the restated phase passes it.
# The game's own body sits under the first alias a wrapper made (Battle Clauses:
# __clauses__pbEndOfRoundPhase; Elite Battle DX wraps that), so that name is replaced
# and every wrapper stays.
#===============================================================================
begin
  if !PokeBattle_Battle.method_defined?(:pbEORStatusProblemDamage)
    r = ChrookedV19::Restate
    poison = "    # Damage from poisoning\n"
    nightmare = "    # Damage from sleep (Nightmare)\n"
    curse = "    # Curse\n"
    text, line = r.method_text("pbEndOfRoundPhase", [poison, nightmare, curse])
    name = %i[__clauses__pbEndOfRoundPhase pbEndOfRoundPhase_ebdx pbEndOfRoundPhase].find do |n|
      loc = PokeBattle_Battle.method_defined?(n) && PokeBattle_Battle.instance_method(n).source_location
      loc && loc[1] == line
    end
    raise "no method of PokeBattle_Battle is the game's pbEndOfRoundPhase (def at line #{line})" if !name
    head, status, rest = r.cut(text, poison, nightmare)
    after_curse = rest.index(/^    # /, rest.index(curse) + curse.length)
    raise "no step after Curse" if !after_curse
    effect, tail = rest[0...after_curse], rest[after_curse..-1]
    head = head.sub(/^  def pbEndOfRoundPhase\b/, "  def #{name}")
    phase = "#{head}    pbEORStatusProblemDamage(priority)\n    pbEOREffectDamage(priority)\n#{tail}"
    PokeBattle_Battle.class_eval("def pbEORStatusProblemDamage(priority)\n#{status}  end\n",
                                 "chrooked:v19 pbEORStatusProblemDamage", 1)
    PokeBattle_Battle.class_eval("def pbEOREffectDamage(priority)\n#{effect}  end\n",
                                 "chrooked:v19 pbEOREffectDamage", 1)
    PokeBattle_Battle.class_eval(phase, "chrooked:v19 pbEndOfRoundPhase", line)
    ChrookedV19.log("split Battle#pbEORStatusProblemDamage and #pbEOREffectDamage out of #{name} (game line #{line})")
  end
rescue StandardError, SyntaxError => e
  ChrookedV19.log("ERROR split end-of-round damage: #{e.class}: #{e.message}")
end

#===============================================================================
# Burn's (and the game's freeze's) damage halving (21.99:
# Battle::Move#pbCalcDamageMultipliersStatusConditions). v19 applies it inline near the
# end of pbCalcDamageMultipliers; the wrapper undoes exactly that factor, then calls the
# named step, which applies it again unless a port's wrapper changes it.
#===============================================================================
class PokeBattle_Move
  if !method_defined?(:pbCalcDamageMultipliersStatusConditions)
    def chrooked_v19_burn_halves?(user)
      user.status == :BURN && physicalMove? && damageReducedByBurn? && !user.hasActiveAbility?(:GUTS)
    end

    def chrooked_v19_freeze_halves?(user)
      user.status == :FROZEN && specialMove?
    end

    def pbCalcDamageMultipliersStatusConditions(user, _target, _numTargets, _type, _baseDmg, multipliers)
      multipliers[:final_damage_multiplier] /= 2 if chrooked_v19_burn_halves?(user)
      multipliers[:final_damage_multiplier] /= 2 if chrooked_v19_freeze_halves?(user)
    end

    alias chrooked_v19_pbCalcDamageMultipliers pbCalcDamageMultipliers
    def pbCalcDamageMultipliers(user, target, numTargets, type, baseDmg, multipliers)
      burn = chrooked_v19_burn_halves?(user)
      freeze = chrooked_v19_freeze_halves?(user)
      chrooked_v19_pbCalcDamageMultipliers(user, target, numTargets, type, baseDmg, multipliers)
      multipliers[:final_damage_multiplier] *= 2 if burn
      multipliers[:final_damage_multiplier] *= 2 if freeze
      pbCalcDamageMultipliersStatusConditions(user, target, numTargets, type, baseDmg, multipliers)
    end
  end
end

#===============================================================================
# A Ground move missing an airborne target (21.99:
# Battler#pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?). As in the 21.1
# compat (references/essentials21-harness/compat/001_essentials21_1.rb): v19's own inline
# check still decides and shows its message; when a port says "not immune", the move
# counts as one that reaches airborne targets, for that check only.
#===============================================================================
module ChrookedV19
  module ReachesAirborne
    def hitsFlyingTargets?
      true
    end
  end
end

class PokeBattle_Battler
  if !method_defined?(:pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?)
    def pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?(move, _user, target, _targets, _typeMod, _show_message)
      move.damagingMove? && move.calcType == :GROUND && target.airborne? && !move.hitsFlyingTargets?
    end

    alias chrooked_v19_pbSuccessCheckAgainstTarget pbSuccessCheckAgainstTarget
    def pbSuccessCheckAgainstTarget(move, user, target)
      grounded = move.damagingMove? && move.calcType == :GROUND && target.airborne? && !move.hitsFlyingTargets?
      if grounded && !pbSuccessCheckAgainstTarget_TargetImmunityByBeingAirborne?(
        move, user, target, [target], target.damageState.typeMod, false)
        # A copy, so the reach never outlives this check (a move object is reused).
        reaching = move.clone
        reaching.extend(ChrookedV19::ReachesAirborne)
        return chrooked_v19_pbSuccessCheckAgainstTarget(reaching, user, target)
      end
      chrooked_v19_pbSuccessCheckAgainstTarget(move, user, target)
    end
  end
end

#===============================================================================
# The v21 AI's methods some ports wrap for their AI part (Order Taker and Phantom:
# rate_replacement_pokemon; Truant: pbPredictMoveFailure). v19's AI is the older
# design: it picks a replacement by its damaging moves' effectiveness only
# (pbChooseBestNewEnemy) and has no failure prediction, so it never calls these. They
# exist so those ports install whole; their battle effect works and their AI part does
# nothing on v19 (logged once).
#===============================================================================
class PokeBattle_AI
  if !method_defined?(:rate_replacement_pokemon)
    def rate_replacement_pokemon(_idxBattler, _pkmn, score)
      score
    end
  end

  if !method_defined?(:pbPredictMoveFailure)
    def pbPredictMoveFailure
      false
    end
  end
end
ChrookedV19.log("v21 AI methods rate_replacement_pokemon and pbPredictMoveFailure are present but v19's AI never calls them")
