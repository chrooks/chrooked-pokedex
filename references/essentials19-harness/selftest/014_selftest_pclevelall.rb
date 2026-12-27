# chrooked dex lab (Solar Eclipse): the Level Up All probe (#140). LAB-ONLY - never deploy.
# `scripts/solar_eclipse_selftest.sh pclevelall` opens the game's own PC menu
# (pbStoragePCMenu) and party screen (PokemonPartyScreen#pbPokemonScreen) through the
# loaded mod, with message boxes and the party scene's command window stubbed to
# scripted answers, then checks levels, skips, moves and evolutions. A static mod has
# no spec, so these PCLEVELALL lines, result=PASS/FAIL, are its score.
module ChrookedSelfTest
  LEVELALL_BADGES = 3      # with story progress 11: Zimbani Gym's cap, Lv. 48
  LEVELALL_STORY = 11
  LevelAllMap = Struct.new(:map_id) # changeHappiness reads the map the player is on

  # Swaps a private Object method (a game-wide function) for the block while it runs.
  def self.levelall_stub(name, impl)
    saved = Object.instance_method(name)
    Object.send(:define_method, name, &impl)
    Object.send(:private, name)
    yield
  ensure
    Object.send(:define_method, name, saved)
    Object.send(:private, name)
  end

  # Every message box, answered by `answer.call(text, commands)` (nil => 0), recorded.
  def self.levelall_messages(seen, answer, &block)
    levelall_stub(:chrooked_pclevelall_pbMessage, proc { |msg, cmds = nil, *_rest, &_b|
      seen << [msg, cmds && cmds.dup]
      answer.call(msg, cmds) || 0
    }, &block)
  end

  def self.levelall_mon(species, level, moves: [:TACKLE], egg: false, shadow: false, item: nil)
    pkmn = mon(species, moves)
    pkmn.level = level
    pkmn.calc_stats
    pkmn.steps_to_hatch = 100 if egg
    # makeShadow wants SE's Shadow moves; shadowPokemon? reads only these two.
    pkmn.instance_variable_set(:@shadow, true) if shadow
    pkmn.instance_variable_set(:@heart_gauge, 1) if shadow
    pkmn.item = item if item
    pkmn
  end

  def self.levelall_world
    old = [$PokemonStorage, $Trainer.party, $Trainer.badges.dup, $game_variables[15],
           $game_variables[Settings::OPPONENT_LEVEL_MOD], $game_switches[Settings::FORCED_LEVELCAP],
           $game_switches[12], $game_map]
    $game_map = LevelAllMap.new(1)
    LEVELALL_BADGES.times { |i| $Trainer.badges[i] = true }
    $game_variables[15] = LEVELALL_STORY
    $game_variables[Settings::OPPONENT_LEVEL_MOD] = 0
    $game_switches[Settings::FORCED_LEVELCAP] = false # the cap reads even with the switch off
    $game_switches[12] = false
    $PokemonStorage = PokemonStorage.new
    yield
  ensure
    $PokemonStorage, $Trainer.party, badges, $game_variables[15],
      $game_variables[Settings::OPPONENT_LEVEL_MOD], $game_switches[Settings::FORCED_LEVELCAP],
      $game_switches[12], $game_map = old
    $Trainer.badges.replace(badges)
  end

  def self.levelall_text(seen, pattern)
    seen.map(&:first).grep(pattern)
  end

  # ac2 + ac3 + ac4 through the PC: "Level cap", "Skip them all", party + boxes.
  def self.levelall_pc
    cap = LevelCap.current(true, true)
    tauros = levelall_mon(:TAUROS, 10)
    egg = levelall_mon(:TOGEPI, 1, egg: true)
    above = levelall_mon(:TAUROS, 60)
    shadow = levelall_mon(:ZANGOOSE, 10, shadow: true)
    charmander = levelall_mon(:CHARMANDER, 10)
    everstone = levelall_mon(:CHARMANDER, 10, item: :EVERSTONE)
    $Trainer.party = [tauros, egg, above, shadow]
    $PokemonStorage.boxes[0][0] = charmander
    $PokemonStorage.boxes[1][5] = everstone
    menus = []
    seen = []
    answer = proc do |msg, cmds|
      if cmds && cmds.include?(_INTL("Turn Off"))
        menus << cmds
        menus.length == 1 ? cmds.index(_INTL("Level up all")) : cmds.index(_INTL("Turn Off"))
      elsif msg == _INTL("Raise them to which level?") then 0
      elsif msg == _INTL("New level-up moves?") then 1
      end
    end
    levelall_messages(seen, answer) { pbStoragePCMenu }
    menu = menus.first || []
    shown_ok = menu == [_INTL("Organize Boxes"), _INTL("Withdraw Pokémon"), _INTL("Deposit Pokémon"),
                        _INTL("Level up all"), _INTL("Turn Off")]
    # The game's own picks still reach the game: Withdraw stays 1, Turn Off still 3.
    game = menu - [_INTL("Level up all")]
    mapped = [0, 1, 2, 4, -1].map { |i| ChrookedPCLevelAll.with_entry(game, "Level up all", :ours, proc {}) { i } }
    choice = seen.find { |m, _c| m == _INTL("Raise them to which level?") }
    choices = choice ? choice[1] : []
    levels = [tauros, egg, above, shadow, charmander, everstone].map(&:level)
    learned = levelall_text(seen, /learned|forget/).length
    summary = levelall_text(seen, /Raised \d+ Pokémon/).first.to_s
    evo_line = levelall_text(seen, /→/).first.to_s
    ok = shown_ok && menus.length == 2 && mapped == [0, 1, 2, 3, -1] && cap == 48 &&
         choices.first == _INTL("Level cap (Lv. {1})", cap) && choices[1] == _INTL("Highest level (Lv. {1})", 60) &&
         choices[2] == _INTL("Pick a level") &&
         levels == [48, 1, 60, 10, 48, 48] && egg.egg? && charmander.isSpecies?(:CHARIZARD) &&
         everstone.isSpecies?(:CHARMANDER) && learned == 0 &&
         summary == _INTL("Raised {1} Pokémon to Lv. {2}. {3} evolved.", 3, 48, 1) &&
         evo_line == "Charmander: Charmander → Charizard" && $Trainer.pokedex.owned?(:CHARIZARD)
    log("PCLEVELALL pc menu=#{menu.join('/')} reopened=#{menus.length == 2} mapped=#{mapped.join(',')} " \
        "cap=#{cap} choices=#{choices.join('/')} levels=#{levels.join(',')} " \
        "charmander=#{charmander.species} everstone=#{everstone.species} move_messages=#{learned} " \
        "summary=\"#{summary}\" evolved=\"#{evo_line}\" result=#{ok ? 'PASS' : 'FAIL'}")
  end

  # ac2 + ac3 + ac4 through the party screen: "Highest level", "Ask for each", party only.
  def self.levelall_party
    top = levelall_mon(:TAUROS, 30)
    learner = levelall_mon(:CHARMANDER, 10, moves: [:SCRATCH])
    full = levelall_mon(:BULBASAUR, 10, moves: [:TACKLE, :GROWL, :VINEWHIP, :LEECHSEED])
    full_moves = full.moves.map(&:id)
    boxed = levelall_mon(:TAUROS, 5)
    $Trainer.party = [top, learner, full]
    $PokemonStorage.boxes[0][0] = boxed
    expected = learner.getMoveList.select { |lvl, _m| lvl > 10 && lvl <= 16 }.map { |_l, m| m }.first
    shown = []
    refreshed = 0
    picks = [0, -1]
    scene = PokemonParty_Scene.allocate
    %i[pbStartScene pbSetHelpText pbEndScene pbRefresh pbSelect pbPreSelect update allowBox=].each do |m|
      scene.define_singleton_method(m) { |*_a| nil }
    end
    scene.define_singleton_method(:pbHardRefresh) { |*_a| refreshed += 1 }
    scene.define_singleton_method(:pbChoosePokemon) { |*_a| picks.shift || -1 }
    original = PokemonParty_Scene.instance_method(:pbShowCommands)
    PokemonParty_Scene.send(:define_method, :pbShowCommands) do |_help, cmds, _i = 0|
      shown << cmds.dup
      shown.length == 1 ? cmds.index(_INTL("Level up party")) : cmds.length - 1
    end
    seen = []
    answer = proc do |msg, cmds|
      if msg == _INTL("Raise them to which level?") then 1
      elsif msg == _INTL("New level-up moves?") then 0
      elsif msg.to_s.include?("forget a move") then 1   # no: keep the four moves
      elsif msg.to_s.include?("Give up on learning") then 0
      end
    end
    levelall_messages(seen, answer) { PokemonPartyScreen.new(scene, $Trainer.party).pbPokemonScreen }
    menu = shown.first || []
    shown_ok = menu.first == _INTL("Summary") && menu[-2] == _INTL("Level up party") &&
               menu.last == _INTL("Cancel") && shown.length == 1
    levels = [top, learner, full, boxed].map(&:level)
    forget_prompts = levelall_text(seen, /forget a move/).length
    learned = learner.moves.map(&:id)
    evo_lines = levelall_text(seen, /→/)
    ok = shown_ok && levels == [30, 30, 30, 5] && refreshed >= 1 &&
         (expected.nil? || learned.include?(expected)) && learned.include?(:SCRATCH) &&
         full.moves.map(&:id) == full_moves && forget_prompts >= 1 &&
         learner.isSpecies?(:CHARMELEON) && full.isSpecies?(:IVYSAUR) && evo_lines.length == 1 &&
         evo_lines.first.include?("Charmander: Charmander → Charmeleon") &&
         evo_lines.first.include?("Bulbasaur: Bulbasaur → Ivysaur")
    log("PCLEVELALL party menu=#{menu.map { |c| c.is_a?(Array) ? c[0] : c }.join('/')} levels=#{levels.join(',')} " \
        "learned=#{learned.join('/')} expected=#{expected} full_kept=#{full.moves.map(&:id) == full_moves} " \
        "forget_prompts=#{forget_prompts} learner=#{learner.species} full=#{full.species} " \
        "refreshed=#{refreshed} result=#{ok ? 'PASS' : 'FAIL'}")
  ensure
    PokemonParty_Scene.send(:define_method, :pbShowCommands, original) if original
  end

  # ac3 + ac4: "Pick a level" range and cancel, everyone above, and the post-game cap.
  def self.levelall_pick
    low = levelall_mon(:TAUROS, 10)
    high = levelall_mon(:TAUROS, 40)
    asked = []
    number = 25
    picked = proc do |pick_choice|
      seen = []
      answer = proc { |msg, _c| msg == _INTL("Raise them to which level?") ? pick_choice : nil }
      levelall_stub(:pbMessageChooseNumber, proc { |_text, params, &_b|
        asked << [params.minNumber, params.maxNumber]
        number
      }) { levelall_messages(seen, answer) { ChrookedPCLevelAll.run(ChrookedPCLevelAll::Messages, [low, high]) } }
      seen
    end
    picked.call(2)
    pick_levels = [low.level, high.level]
    number = 0 # cancel the number picker
    low.level = 10
    cancel_seen = picked.call(2)
    cancel_ok = low.level == 10 && levelall_text(cancel_seen, /Raise \d+ Pokémon/).empty?
    above = levelall_mon(:TAUROS, 50)
    seen = []
    levelall_messages(seen, proc { |_m, _c| nil }) { ChrookedPCLevelAll.run(ChrookedPCLevelAll::Messages, [above]) }
    above_msgs = seen.map(&:first) - [_INTL("Raise them to which level?")]
    $game_switches[12] = true
    postgame = ChrookedPCLevelAll.level_cap
    $game_switches[12] = false
    ok = asked.first == [1, 48] && pick_levels == [25, 40] && cancel_ok && above.level == 50 &&
         above_msgs == [_INTL("Everyone is already at Lv. {1} or above.", 48)] && postgame == Settings::MAXIMUM_LEVEL
    log("PCLEVELALL pick range=#{asked.first&.join('..')} levels=#{pick_levels.join(',')} cancel_kept=#{cancel_ok} " \
        "above=#{above.level} above_messages=#{above_msgs.length} postgame_cap=#{postgame} " \
        "result=#{ok ? 'PASS' : 'FAIL'}")
  end

  def self.levelall_probe
    levelall_world do
      guard("pclevelall pc") { levelall_pc }
      guard("pclevelall party") { levelall_party }
      guard("pclevelall pick") { levelall_pick }
    end
  end

  class << self
    alias chrooked_levelall_probe_run run
    def run(mechanic)
      return guard("pclevelall probe") { levelall_probe } if mechanic == "pclevelall"
      chrooked_levelall_probe_run(mechanic)
    end
  end
end
