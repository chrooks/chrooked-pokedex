# Standalone check of Hellfire Breath and Festering Fang. Loads both shipped
# ports so their real lambdas run; the registry tables and the Rejuv move /
# battler / battle surface they touch are stubbed BEFORE the load. The engine's
# own pbCanBurn? / pbCanPoison? are stood in by a type + status gate here; in
# game they are Rejuv's (Battle_Effects.rb), unchanged.
#   ruby references/rejuv-harness/hellfirebreath_festeringfang_check.rb

# --- engine stand-in --------------------------------------------------------
CHROOKED_DAMAGE_MODS = {}
CHROOKED_ON_DEAL = {}

class Move
  attr_reader :basedamage
  def initialize(type, category, power = 80); @type, @category, @basedamage = type, category, power; end
  def pbType(_attacker, type = @type); @type; end
  def pbIsPhysical?(_attacker, _type = @type); @category == :physical; end
  def pbIsSpecial?(_attacker, _type = @type); @category == :special; end
end

class Battler
  attr_accessor :ability, :status, :statusCount, :types, :item, :moldbroken
  def initialize(ability: nil, types: [:NORMAL], status: nil, item: nil)
    @ability, @types, @status, @item, @statusCount, @moldbroken = ability, types, status, item, 0, false
  end
  def hasType?(t); @types.include?(t); end
  def hasWorkingItem(i); @item == i; end
  def pbCanBurn?(_a, _m); @status.nil? && !hasType?(:FIRE); end
  def pbCanPoison?(_a, _m); @status.nil? && !hasType?(:POISON) && !hasType?(:STEEL); end
  def pbBurn(_a); @status = :BURN; @statusCount = 0; end
  def pbPoison(_a, toxic = false); @status = :POISON; @statusCount = toxic ? 1 : 0; end
end

class Battle
  def initialize(seed); @rng = Random.new(seed); end
  def pbRandom(n); @rng.rand(n); end
  def pbShowAbilityBox(_b); end
  def pbHideAbilityBox(_b); end
end

require_relative "chrooked_hellfirebreath"
require_relative "chrooked_festeringfang"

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

N = 2000
# Fraction of N fresh hits that leave the target in `status` (and, if toxic, badly).
def rate(ability, move, target_opts = {}, status:, toxic: false)
  battle = Battle.new(12_345)
  user = Battler.new(ability: ability)
  hits = N.times.count do
    target = Battler.new(**target_opts)
    CHROOKED_ON_DEAL[ability].call(move, user, target, battle)
    target.status == status && (!toxic || target.statusCount > 0)
  end
  hits.to_f / N
end
def near?(r, p); (r - p).abs <= 3 * Math.sqrt(p * (1 - p) / N); end
def mult(ability, move, status)
  CHROOKED_DAMAGE_MODS[ability].call(move, Battler.new(ability: ability), Battler.new(status: status))
end

flamethrower = Move.new(:FIRE, :special, 90)
firefang     = Move.new(:FIRE, :physical, 65)
crunch       = Move.new(:DARK, :physical, 80)
darkpulse    = Move.new(:DARK, :special, 80)
willowisp    = Move.new(:FIRE, :status, 0)

puts "Hellfire Breath:"
check("Flamethrower burns ~30%",            near?(rate(:HELLFIREBREATH, flamethrower, status: :BURN), 0.3), true)
check("Flamethrower never burns a Fire type", rate(:HELLFIREBREATH, flamethrower, {types: [:FIRE]}, status: :BURN), 0.0)
check("Flamethrower vs Shield Dust: no burn", rate(:HELLFIREBREATH, flamethrower, {ability: :SHIELDDUST}, status: :BURN), 0.0)
check("Fire Fang (physical) never burns",   rate(:HELLFIREBREATH, firefang, status: :BURN), 0.0)
check("Crunch into burned foe => 1.3",      mult(:HELLFIREBREATH, crunch, :BURN), 1.3)
check("Crunch into healthy foe => 1.0",     mult(:HELLFIREBREATH, crunch, nil), 1.0)
check("Crunch into poisoned foe => 1.0",    mult(:HELLFIREBREATH, crunch, :POISON), 1.0)
check("Dark Pulse into burned foe => 1.0",  mult(:HELLFIREBREATH, darkpulse, :BURN), 1.0)
check("status move into burned foe => 1.0", mult(:HELLFIREBREATH, willowisp, :BURN), 1.0)
check("no opponent (AI probe) => 1.0",      CHROOKED_DAMAGE_MODS[:HELLFIREBREATH].call(crunch, Battler.new, nil), 1.0)

puts "\nFestering Fang:"
check("Crunch badly poisons ~30%",          near?(rate(:FESTERINGFANG, crunch, status: :POISON, toxic: true), 0.3), true)
check("every poison it lands is bad poison",
      rate(:FESTERINGFANG, crunch, status: :POISON), rate(:FESTERINGFANG, crunch, status: :POISON, toxic: true))
check("Crunch never poisons a Steel type",  rate(:FESTERINGFANG, crunch, {types: [:STEEL]}, status: :POISON), 0.0)
check("Crunch never poisons a Poison type", rate(:FESTERINGFANG, crunch, {types: [:POISON]}, status: :POISON), 0.0)
check("Crunch vs Covert Cloak: no poison",  rate(:FESTERINGFANG, crunch, {item: :COVERTCLOAK}, status: :POISON), 0.0)
check("Dark Pulse (special) never poisons", rate(:FESTERINGFANG, darkpulse, status: :POISON), 0.0)
check("Dark Pulse into poisoned foe => 1.3", mult(:FESTERINGFANG, darkpulse, :POISON), 1.3)
check("Dark Pulse into healthy foe => 1.0", mult(:FESTERINGFANG, darkpulse, nil), 1.0)
check("Dark Pulse into burned foe => 1.0",  mult(:FESTERINGFANG, darkpulse, :BURN), 1.0)
check("Crunch into poisoned foe => 1.0",    mult(:FESTERINGFANG, crunch, :POISON), 1.0)

puts "\n#{$pass}/#{$pass + $fail} passed"
exit($fail.zero? ? 0 : 1)
