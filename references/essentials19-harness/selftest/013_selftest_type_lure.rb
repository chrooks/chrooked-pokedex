# chrooked dex lab (Solar Eclipse): the Type Lure probe (#141). LAB-ONLY - never deploy.
# `scripts/solar_eclipse_selftest.sh type_lure` drives the loaded
# PokemonEncounters#choose_wild_pokemon on hand-made tables, then opens the game's own
# Options scene with a PokemonSystem that never set the option and saves a screenshot
# with the row selected (chrooked-type-lure-options.png in the game folder). A static
# mod has no spec, so these TYPE_LURE lines, result=PASS/FAIL, are its score.
module ChrookedSelfTest
  TYPE_LURE_SHOT = File.expand_path("chrooked-type-lure-options.png")
  TYPE_LURE_PICKS = 300
  TYPE_LURE_HELP = "Wild Pokémon are only the chosen type, where this area has any. Off by default."
  # The lead is stubbed: none (no ability branch can fire), or a Static holder.
  TypeLureLead = Struct.new(:ability_id, :species)
  TypeLureTrainer = Struct.new(:first_pokemon)
  TypeLureMap = Struct.new(:map_id)
  TypeLureFlutes = Struct.new(:blackFluteUsed, :whiteFluteUsed)

  # [species picked, was the stored table the same object with the same rows after
  # every pick].
  def self.type_lure_picks(table)
    encounters = PokemonEncounters.new
    tables = { :Land => table }
    encounters.instance_variable_set(:@encounter_tables, tables)
    before = table.map(&:dup)
    kept = true
    picks = Array.new(TYPE_LURE_PICKS) do
      species = encounters.choose_wild_pokemon(:Land)[0]
      kept &&= tables[:Land].equal?(table) && table == before
      species
    end
    [picks, kept]
  end

  def self.type_lure_dark?(species)
    data = GameData::Species.get(species)
    data.type1 == :DARK || data.type2 == :DARK
  end

  def self.type_lure_table_probe
    guard("type_lure table") do
      old = [$Trainer, $PokemonSystem, $game_variables, $game_map, $PokemonMap]
      begin
        $Trainer = TypeLureTrainer.new(nil)
        $PokemonSystem = PokemonSystem.new
        $game_variables = Hash.new(0)
        $game_map = TypeLureMap.new(1)
        $PokemonMap = TypeLureFlutes.new(false, false)
        dark = ChrookedTypeLure.types.index(:DARK) + 1
        # Off and the no-match fallback run the game's own pick, which sorts the
        # table in place, so those tables are already highest-weight first. The Dark
        # table is lowest first: the lure must leave even that order alone.
        mixed = [[40, :RATTATA, 3, 5], [30, :PIDGEY, 3, 5], [20, :POOCHYENA, 3, 5],
                 [10, :SPIRITOMB, 3, 5]]
        no_dark = [[40, :RATTATA, 3, 5], [30, :PIDGEY, 3, 5], [20, :CATERPIE, 3, 5]]

        unset = $PokemonSystem.instance_variable_get(:@chrooked_type_lure).nil?
        mode = $PokemonSystem.chrooked_type_lure
        picks, kept = type_lure_picks(mixed.map(&:dup))
        others = picks.reject { |s| type_lure_dark?(s) }
        ok = unset && mode == 0 && !others.empty? && kept
        log("TYPE_LURE ac1 unset=#{unset} mode=#{mode} picks=#{picks.length} " \
            "species=#{picks.uniq.join('/')} non_dark=#{others.length} table_kept=#{kept} " \
            "result=#{ok ? 'PASS' : 'FAIL'}")

        $PokemonSystem.chrooked_type_lure = dark
        picks, kept = type_lure_picks(mixed.reverse)
        all_dark = picks.all? { |s| type_lure_dark?(s) }
        $Trainer = TypeLureTrainer.new(TypeLureLead.new(:STATIC, :RATTATA))
        static_picks, static_kept = type_lure_picks(mixed.reverse)
        static_dark = static_picks.all? { |s| type_lure_dark?(s) }
        $Trainer = TypeLureTrainer.new(nil)
        ok = all_dark && picks.uniq.length == 2 && static_dark && kept && static_kept
        log("TYPE_LURE ac2 mode=#{dark} picks=#{picks.length} species=#{picks.uniq.join('/')} " \
            "all_dark=#{all_dark} static_lead_all_dark=#{static_dark} " \
            "table_kept=#{kept && static_kept} result=#{ok ? 'PASS' : 'FAIL'}")

        picks, kept = type_lure_picks(no_dark.map(&:dup))
        ok = picks.uniq.length > 1 && picks.none? { |s| type_lure_dark?(s) } && kept
        log("TYPE_LURE ac3 mode=#{dark} picks=#{picks.length} species=#{picks.uniq.join('/')} " \
            "table_kept=#{kept} result=#{ok ? 'PASS' : 'FAIL'}")

        # ac4: every mode on the same table, one stored object throughout.
        table = mixed.map(&:dup)
        kept_modes = (0..ChrookedTypeLure.types.length).count do |value|
          $PokemonSystem.chrooked_type_lure = value
          type_lure_picks(table)[1]
        end
        total = ChrookedTypeLure.types.length + 1
        log("TYPE_LURE ac4 modes_kept=#{kept_modes}/#{total} " \
            "result=#{kept_modes == total && table == mixed ? 'PASS' : 'FAIL'}")
      ensure
        $Trainer, $PokemonSystem, $game_variables, $game_map, $PokemonMap = old
      end
    end
  end

  def self.type_lure_options_probe
    guard("type_lure options") do
      old = $PokemonSystem
      $PokemonSystem = PokemonSystem.new
      scene = PokemonOption_Scene.new
      started = false
      begin
        scene.pbStartScene
        started = true
        options = scene.instance_variable_get(:@PokemonOptions)
        sprites = scene.instance_variable_get(:@sprites)
        row = options.index { |o| o.name == "Type Lure" }
        values = row ? options[row].values : []
        shown = row ? sprites["option"][row] : nil
        desc = ""
        if row
          sprites["option"].index = row
          scene.instance_variable_set(:@optionIndex, row)
          desc = scene.send(:getDescription).to_s
          sprites["textbox"].text = desc
          REDUX_FRAMES.times { Graphics.update; scene.pbUpdate }
          shot = Graphics.snap_to_bitmap
          shot.to_file(TYPE_LURE_SHOT) if shot.respond_to?(:to_file)
          shot.dispose
        end
        unset = $PokemonSystem.instance_variable_get(:@chrooked_type_lure).nil?
        sorted = values.drop(1) == values.drop(1).sort
        ok = !row.nil? && options[row].is_a?(EnumOption2) && values.length == 19 &&
             values.first == "Off" && sorted && shown == 0 && unset && desc == TYPE_LURE_HELP
        log("TYPE_LURE ac5 rows=#{options.length} row=#{row.inspect} values=#{values.length}:" \
            "#{values.join('/')} sorted=#{sorted} shown=#{shown.inspect} unset=#{unset} " \
            "desc=#{desc.inspect} shot=#{File.exist?(TYPE_LURE_SHOT)} result=#{ok ? 'PASS' : 'FAIL'}")
      ensure
        scene.pbEndScene if started
        $PokemonSystem = old
      end
    end
  end

  class << self
    alias chrooked_type_lure_probe_run run
    def run(mechanic)
      return chrooked_type_lure_probe_run(mechanic) if mechanic != "type_lure"
      type_lure_table_probe
      type_lure_options_probe
    end
  end
end
