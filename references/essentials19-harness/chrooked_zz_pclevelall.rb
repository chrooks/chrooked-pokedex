# chrooked:zz_pclevelall
# mod-group: convenience
# mod-summary: PC and party menus: raise every Pokémon (party + boxes, or party only) to the level cap, your highest level or a level you pick, evolving as they go.
# Static QoL mod (not a Ruleset behavior), installed unless turned off for the Target.
# Essentials v19 (Solar Eclipse, #140) port of ../essentials21-harness/chrooked_zz_pclevelall.rb,
# with the Rejuvenation original's "Level cap" choice back (../rejuv-harness/).
#
# Adds "Level up all" (party + every box) to the PC menu, before "Turn Off", and
# "Level up party" (party only) to the party screen's per-Pokémon menu, before
# "Cancel". Each asks the target level: the level cap (LevelCap.current(true, true),
# the number Peti's Trainer Card shows), the highest level in the set, or a level the
# player picks (1..the larger of the two). It never lowers a level; eggs, shadow mons
# and mons already at or above the target are skipped. New level-up moves go through
# pbLearnMove (a full moveset still prompts) unless the player skips them all.
# Evolution is silent: no scene, one text list of who became what at the end.
# Everstone and the game's no-evolution switch stay vanilla (levels, does not evolve).
#
# Seams (no game method is overridden):
#   - PC: SE's pbPokeCenterPC calls pbStoragePCMenu directly (PokemonPCList is
#     commented out), and that menu is an inline pbMessage call. The mod wraps
#     pbStoragePCMenu to mark the menu open, and pbMessage to add the entry while it
#     is, only for the exact four-entry list. Re-check if SE changes that list.
#   - Party: PokemonPartyScreen#pbPokemonScreen builds the per-Pokémon list inline
#     and shows it with @scene.pbShowCommands. The mod marks pbPokemonScreen open and
#     wraps PokemonParty_Scene#pbShowCommands for the list that starts with "Summary".
#   Not reached: the Bag screen's party panel (its own scene), Pokeventures' Box Link.
#
# Why not pbChangeLevel (Item_Utilities)? One message plus two stat windows per
# Pokémon and a full evolution scene; across a PC that is hundreds of clicks. This
# file carries its quiet core and reports once at the end.
#
# Test cases (scripts/solar_eclipse_selftest.sh pclevelall drives the logic; the
# look is proven on a device):
#   - PC -> "Level up all" sits before "Turn Off"; the other four entries still work.
#   - party -> pick a Pokémon -> "Level up party" sits before "Cancel".
#   - each target choice raises every eligible mon to it; nobody drops a level.
#   - everyone already at/above the target => one message, nothing changes.
#   - cancel at any prompt => nothing changes.
#   - "Skip them all" => no move prompts; levels and evolutions still happen.

module ChrookedPCLevelAll
  PC_LABEL = "Level up all"
  PARTY_LABEL = "Level up party"
  SUMMARY_LINES = 6

  # Plain message boxes: they draw over the PC menu and the party screen alike.
  module Messages
    def self.show_message(text); pbMessage(text); end
    def self.show_confirm_message(text); pbConfirmMessage(text); end
    def self.show_choice_message(text, choices); pbMessage(text, choices, -1); end

    # 0 when cancelled (the range starts at 1). No setMaxDigits: on v19 it replaces
    # the range with 0..99 (ChooseNumberParams#maxNumber).
    def self.choose_number(text, max, initial)
      params = ChooseNumberParams.new
      params.setRange(1, max)
      params.setInitialValue(initial)
      params.setCancelValue(0)
      pbMessageChooseNumber(text, params)
    end
  end

  def self.all_mons(storage)
    mons = storage.party.to_a.dup
    storage.boxes.each { |box| box.each { |mon| mons << mon if mon } }
    mons.compact
  end

  def self.eligible(mons, target)
    mons.reject { |mon| mon.egg? || (mon.shadowPokemon? rescue false) || mon.level >= target }
  end

  def self.max_level
    GameData::GrowthRate.max_level
  end

  # The badge cap Peti's Trainer Card shows (it shows "Off" while the forced-cap
  # switch is off; this still reads the badge cap). The hard max post-game.
  def self.level_cap
    cap = defined?(LevelCap) ? LevelCap.current(true, true) : Settings::MAXIMUM_LEVEL
    cap.to_i.clamp(1, max_level)
  end

  def self.highest(mons)
    mons.reject(&:egg?).map(&:level).max || 1
  end

  # The target level, or nil when the player backs out.
  def self.choose_target(ui, mons)
    cap = level_cap
    top = highest(mons)
    pick = ui.show_choice_message(_INTL("Raise them to which level?"), [
      _INTL("Level cap (Lv. {1})", cap), _INTL("Highest level (Lv. {1})", top),
      _INTL("Pick a level"), _INTL("Cancel")])
    case pick
    when 0 then cap
    when 1 then top
    when 2
      ceiling = [cap, top].max
      level = ui.choose_number(_INTL("Raise them to which level? (1-{1})", ceiling), ceiling, ceiling)
      level.to_i.between?(1, ceiling) ? level.to_i : nil
    end
  end

  # The quiet core of pbChangeLevel: no per-mon message, no stat window.
  # Returns "Name: Old → New" when it evolved (chained evolutions walk to the
  # end), else nil.
  def self.raise_to(mon, target, learn_moves)
    old_level = mon.level
    mon.level = target # also sets exp (Pokemon#level=)
    mon.calc_stats
    mon.hp = 1 if mon.species_data.base_stats[:HP] == 1
    mon.changeHappiness("vitamin")
    if learn_moves
      mon.getMoveList.each do |row|
        next if row[0] <= old_level || row[0] > mon.level

        pbLearnMove(mon, row[1], true)
      end
    end
    evolve_quietly(mon, learn_moves)
  end

  # PokemonEvolutionScene#pbEvolutionSuccess without the scene: no animation,
  # cry, jingle, or Pokédex page. Evolution moves (L0 + current level) prompt
  # only when the player asked for move prompts.
  def self.evolve_quietly(mon, learn_moves)
    first = mon.speciesName
    name = mon.name
    hops = 0
    while (new_species = mon.check_evolution_on_level_up) && hops < 3
      mon.action_after_evolution(new_species)
      was_fainted = mon.fainted?
      mon.species = new_species
      mon.form = 0 if mon.isSpecies?(:MOTHIM)
      mon.calc_stats
      mon.hp = 0 if was_fainted
      $Trainer.pokedex.register(mon)
      $Trainer.pokedex.set_owned(new_species)
      if learn_moves
        mon.getMoveList.each do |row|
          pbLearnMove(mon, row[1], true) if [0, mon.level].include?(row[0])
        end
      end
      hops += 1
    end
    return nil if hops == 0

    "#{name}: #{first} → #{mon.speciesName}"
  end

  # Raise `mons` (party + boxes, or party only) to the target the player picks.
  # `ui` shows the prompts (Messages); the block refreshes the screen after.
  def self.run(ui, mons)
    target = choose_target(ui, mons)
    return if target.nil?

    todo = eligible(mons, target)
    return ui.show_message(_INTL("Everyone is already at Lv. {1} or above.", target)) if todo.empty?
    return unless ui.show_confirm_message(_INTL("Raise {1} Pokémon to Lv. {2}?", todo.length, target))

    # Move prompts are the slow part of a big batch; let the player skip them.
    learn = ui.show_choice_message(_INTL("New level-up moves?"), [_INTL("Ask for each"), _INTL("Skip them all")])
    return if learn.nil? || learn < 0

    evolved = todo.map { |mon| raise_to(mon, target, learn == 0) }.compact
    yield if block_given?
    ui.show_message(_INTL("Raised {1} Pokémon to Lv. {2}. {3} evolved.", todo.length, target, evolved.length))
    # One message per six lines so a big box stays readable.
    evolved.each_slice(SUMMARY_LINES) { |lines| ui.show_message(lines.join("\n")) }
  end

  # The PC menu's four entries, as pbStoragePCMenu passes them.
  def self.pc_menu?(commands)
    commands == [_INTL("Organize Boxes"), _INTL("Withdraw Pokémon"), _INTL("Deposit Pokémon"), _INTL("Turn Off")]
  end

  # The party screen's per-Pokémon list: "Summary" first, "Cancel" last.
  def self.party_menu?(commands)
    commands.is_a?(Array) && commands.first == _INTL("Summary") && commands.last == _INTL("Cancel")
  end

  # Shows `commands` with `label` before the last entry, via `show` (index in, index
  # out). Picking it runs `action` and returns `on_ours`; any other pick returns the
  # index in the game's own list (cancel stays negative).
  def self.with_entry(commands, label, on_ours, action)
    last = commands.length - 1
    shown = commands[0...last] + [_INTL(label), commands[last]]
    ret = yield shown
    return action.call || on_ours if ret == last
    ret.is_a?(Integer) && ret > last ? ret - 1 : ret
  end
end

# PC: the Storage System menu (pbPokeCenterPC -> pbStoragePCMenu).
alias chrooked_pclevelall_pbStoragePCMenu pbStoragePCMenu unless defined?(chrooked_pclevelall_pbStoragePCMenu)
def pbStoragePCMenu(*args)
  $chrooked_pclevelall_pc = true
  chrooked_pclevelall_pbStoragePCMenu(*args)
ensure
  $chrooked_pclevelall_pc = false
end

alias chrooked_pclevelall_pbMessage pbMessage unless defined?(chrooked_pclevelall_pbMessage)
def pbMessage(message, commands = nil, cmdIfCancel = 0, skin = nil, defaultCmd = 0, &block)
  unless $chrooked_pclevelall_pc && commands && ChrookedPCLevelAll.pc_menu?(commands)
    return chrooked_pclevelall_pbMessage(message, commands, cmdIfCancel, skin, defaultCmd, &block)
  end

  # The menu stays open after a level-up, cursor on the entry, like the game's own picks.
  default = defaultCmd
  loop do
    ret = ChrookedPCLevelAll.with_entry(commands, ChrookedPCLevelAll::PC_LABEL, :again, proc {
      $chrooked_pclevelall_pc = false
      ChrookedPCLevelAll.run(ChrookedPCLevelAll::Messages, ChrookedPCLevelAll.all_mons($PokemonStorage))
      $chrooked_pclevelall_pc = true
      nil
    }) { |shown| chrooked_pclevelall_pbMessage(message, shown, cmdIfCancel, skin, default, &block) }
    return ret unless ret == :again

    default = commands.length - 1
  end
end

# Party: the per-Pokémon menu PokemonPartyScreen#pbPokemonScreen shows.
module ChrookedPartyLevelAllScreen
  def pbPokemonScreen(*args)
    $chrooked_pclevelall_party = self
    super
  ensure
    $chrooked_pclevelall_party = nil
  end
end
PokemonPartyScreen.prepend(ChrookedPartyLevelAllScreen)

module ChrookedPartyLevelAllScene
  def pbShowCommands(helptext, commands, index = 0)
    screen = $chrooked_pclevelall_party
    return super unless screen && ChrookedPCLevelAll.party_menu?(commands)

    # Picking the entry closes the menu as "Cancel" would, back to choosing a Pokémon.
    ChrookedPCLevelAll.with_entry(commands, ChrookedPCLevelAll::PARTY_LABEL, commands.length - 1, proc {
      $chrooked_pclevelall_party = nil
      ChrookedPCLevelAll.run(ChrookedPCLevelAll::Messages, screen.party.compact) { screen.pbHardRefresh }
      $chrooked_pclevelall_party = screen
      nil
    }) { |shown| super(helptext, shown, index) }
  end
end
PokemonParty_Scene.prepend(ChrookedPartyLevelAllScene)
