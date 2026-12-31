# Standalone check of Burnout. Loads chrooked_burnout.rb so the shipped code
# runs; the registry tables and the Rejuv battler / battle surface it touches are
# stubbed BEFORE the load. A "move" here is what Rejuv's pbUseMove does for the
# holder: pbEffectsOnDealingDamage once per target per landed hit, then the core's
# CHROOKED_AFTER_MOVE (or a switch-out first).
#   ruby references/rejuv-harness/burnout_check.rb

# --- engine stand-in --------------------------------------------------------
CHROOKED_DAMAGE_MODS = {}
CHROOKED_AFTER_MOVE = {}
module PBMults; RootOrb = 5324.0 / 4096; end
def _INTL(fmt, *args); args.each_with_index.reduce(fmt) { |s, (a, i)| s.sub("{#{i + 1}}", a.to_s) }; end

class Move
  attr_reader :basedamage, :effect
  def initialize(power, effect = 0); @basedamage, @effect = power, effect; end
  def pbIsStatus?; @basedamage == 0; end
end

class PokeBattle_Battler
  attr_accessor :ability, :hp, :totalhp, :pokemon, :switched, :fainted_calls
  def initialize(battle, ability, totalhp = 301)
    @battle, @ability, @hp, @totalhp, @pokemon, @fainted_calls = battle, ability, totalhp, totalhp, Object.new, 0
  end
  def isFainted?; @hp <= 0; end
  def pbThis; "Houndoom"; end
  def pbReduceHP(amt, _anim = false, _emer = true, message: nil); @hp -= amt; amt; end
  def pbFaint; @fainted_calls += 1; end
  def pbEffectsOnDealingDamage(move, user, target, damage, *args); end
  def carryOutUserSwitch(*args); @switched = true; end
  def carryOutForcedSwitch(*args); @switched = true; end
end

class Battle
  attr_accessor :turncount, :guards
  def initialize; @turncount, @guards = 1, [:MAGICGUARD]; end
  def magicGuardAbilities; @guards; end
  def pbShowAbilityBox(_b); end
  def pbHideAbilityBox(_b); end
end

require_relative "chrooked_burnout"

# --- assertions -------------------------------------------------------------
$pass = 0
$fail = 0
def check(label, actual, expected)
  if actual == expected
    $pass += 1
    puts "  ok   #{label}"
  else
    $fail += 1
    puts "  FAIL #{label} — expected #{expected.inspect}, got #{actual.inspect}"
  end
end

# One move use: `hits` landed hits (pbEffectsOnDealingDamage each), then after-move.
def use(battle, user, move, hits: 1, switch: false)
  before = user.hp
  hits.times { user.pbEffectsOnDealingDamage(move, user, :target, 50) }
  user.carryOutUserSwitch if switch
  CHROOKED_AFTER_MOVE[:BURNOUT].call(user, :MOVE, battle) unless user.isFainted?
  before - user.hp
end

tackle   = Move.new(50)
doublehit = Move.new(35)
swordsdance = Move.new(0)
mod = CHROOKED_DAMAGE_MODS[:BURNOUT]

puts "Burnout:"
check("Tackle => RootOrb (Life Orb's 1.3x)", mod.call(tackle, nil, nil), PBMults::RootOrb)
check("status move => no boost",            mod.call(swordsdance, nil, nil), 1.0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
check("Tackle hits => loses floor(301/10)=30", use(b, u, tackle), 30)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
check("Double Hit, 2 hits => loses 30 once", use(b, u, doublehit, hits: 2), 30)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
check("no landed hit => no recoil",          use(b, u, tackle, hits: 0), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
check("Swords Dance => no recoil",           use(b, u, swordsdance), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT, 9)
check("max HP 9 => min-1 recoil",            use(b, u, tackle), 1)
b = Battle.new; b.guards = [:MAGICGUARD, :BURNOUT]; u = PokeBattle_Battler.new(b, :BURNOUT)
check("Magic Guard (guard list holds it) => no recoil", use(b, u, tackle), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :STRONGJAW)
check("non-holder => no recoil",             use(b, u, tackle), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
check("U-turn: recoil before switch, once",  use(b, u, tackle, switch: true), 30)
check("  ...and the switch still happens",   u.switched, true)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
u.pbEffectsOnDealingDamage(tackle, u, :target, 50)   # armed, then the move never settles
b.turncount += 1
check("stale arm from a past turn never fires", use(b, u, swordsdance), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
u.pbEffectsOnDealingDamage(tackle, u, :target, 50)
u.pokemon = Object.new                               # a replacement took the slot
check("stale arm never fires on a replacement", use(b, u, swordsdance), 0)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT, 20); u.hp = 1
use(b, u, tackle)
check("recoil KO => pbFaint once",           u.fainted_calls, 1)
b = Battle.new; u = PokeBattle_Battler.new(b, :BURNOUT)
u.pbEffectsOnDealingDamage(tackle, u, :target, 50, true)
check("off-field hit (attackerNotPresent) => no arm", u.instance_variable_get(:@chrooked_burnout), nil)

puts "\n#{$pass}/#{$pass + $fail} passed"
exit($fail.zero? ? 0 : 1)
