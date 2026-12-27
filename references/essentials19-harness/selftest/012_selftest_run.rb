# chrooked dex lab (Solar Eclipse): the B-to-Run probe (#139). LAB-ONLY - never deploy.
# `scripts/solar_eclipse_selftest.sh run` drives the loaded Elite Battle DX
# pbCommandMenuEx on a real battle, with a scene that draws nothing and scripted key
# presses, then escapes through the game's own pbRun. A static mod has no spec, so
# the one RUN line it logs, result=PASS/FAIL, is its score.
module ChrookedSelfTest
  # The command window and camera the menu drives; it offers Fight/Bag/Party/Run.
  class RunProbeWindow
    attr_accessor :index
    attr_reader :indexes

    def initialize; @index = 0; @indexes = [0, 1, 2, 3]; end
    def refreshCommands(_i); end
    def showPlay; end
    def hidePlay; end
  end

  class RunProbeVector
    attr_writer :inc
    def reset; end
    def set(*_args); end
  end

  RunProbeBox = Struct.new(:selected)

  def self.run_probe_scene(battle, keys, seen)
    scene = PokeBattle_Scene.allocate
    { :@battle => battle, :@vector => RunProbeVector.new, :@commandWindow => RunProbeWindow.new,
      :@sprites => Hash.new { |h, k| h[k] = RunProbeBox.new(false) },
      :@lastcmd => [0, 0, 0, 0], :@briefmessage => false }.each { |k, v| scene.instance_variable_set(k, v) }
    scene.define_singleton_method(:clearMessageWindow) { |*_a| }
    scene.define_singleton_method(:pbDeselectAll) { |*_a| }
    scene.define_singleton_method(:pbSEPlay) { |name, *_a| seen << name }
    # One scripted key per frame of the menu loop; running out is a stuck menu.
    scene.define_singleton_method(:updateWindow) do |_cw|
      raise "the command menu did not close" if keys.empty?
      $chrooked_probe_key = keys.shift
    end
    # The game's two message styles: record which one a paused message became.
    scene.define_singleton_method(:pbDisplayMessage) { |_msg, *_a| seen << :closes_itself }
    scene.define_singleton_method(:chrooked_run_pbDisplayPausedMessage) { |_msg| seen << :waits }
    scene
  end

  def self.run_probe_battle(trainer:)
    b = battle(mon(:MIGHTYENA, [:TACKLE]), mon(:RATTATA, [:TACKLE]))
    b.pbCreateBattler(0, b.pbParty(0)[0], 0)
    b.pbCreateBattler(1, b.pbParty(1)[0], 0)
    b.instance_variable_set(:@opponent, trainer ? [:probe] : nil)
    b
  end

  # [return value, scene, what the scene saw] for one opening of the command menu.
  def self.run_probe_menu(battle, idx, keys, lastcmd0 = 0)
    seen = []
    scene = run_probe_scene(battle, keys, seen)
    scene.instance_variable_get(:@lastcmd)[0] = lastcmd0
    [scene.pbCommandMenuEx(idx, [], 0), scene, seen]
  end

  def self.quickrun_probe
    real = Input.method(:trigger?)
    Input.define_singleton_method(:trigger?) { |key| key == $chrooked_probe_key }
    b_key, confirm = Input::B, Input::C
    wild = run_probe_battle(trainer: false)

    $chrooked_quickrun = true # left over: opening the menu clears it
    run_probe_menu(wild, 0, [confirm])
    cleared = $chrooked_quickrun == false

    # A trainer battle ignores B: the menu stays open until confirm picks Fight (0).
    trainer = run_probe_menu(run_probe_battle(trainer: true), 0, [b_key, confirm])[0]
    second = run_probe_menu(wild, 2, [b_key])[0]              # second battler: cancel
    locked = run_probe_menu(wild, 2, [b_key, confirm], 2)[0]  # partner switched: B ignored

    ret, scene, seen = run_probe_menu(wild, 0, [b_key])
    flag = $chrooked_quickrun
    se = seen.include?("EBDX/SE_Select2")
    wild.instance_variable_set(:@scene, scene)
    escaped = wild.pbRun(0)
    escape_message = seen.last
    wild.pbDisplayPaused("next battle's intro")
    after = seen.last
    source = PokeBattle_Scene.instance_method(:pbCommandMenuEx).source_location.first

    ok = cleared && trainer == 0 && second == -1 && locked == 0 && ret == 3 && flag == true && se &&
         escaped == 1 && escape_message == :closes_itself && after == :waits &&
         source.include?("chrooked_zz_run")
    log("RUN wild=#{ret} se=#{se} flag=#{flag} cleared=#{cleared} trainer=#{trainer} second=#{second} " \
        "partner_switched=#{locked} pbRun=#{escaped} escape_message=#{escape_message} " \
        "next_message=#{after} method=#{File.basename(source)} result=#{ok ? 'PASS' : 'FAIL'}")
  ensure
    Input.define_singleton_method(:trigger?, real) if real
    $chrooked_quickrun = false
  end

  class << self
    alias chrooked_run_probe_run run
    def run(mechanic)
      return guard("run probe") { quickrun_probe } if mechanic == "run"
      chrooked_run_probe_run(mechanic)
    end
  end
end
