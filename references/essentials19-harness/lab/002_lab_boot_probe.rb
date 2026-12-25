# chrooked dex lab (mjolnir runbook 40, Solar Eclipse): prove a lab boot gets past the
# compile and data load to the title scene, without a screen. LAB-ONLY - never deploy.
#
# The packed loader evals this after PluginManager.runPlugins; Main has defined
# pbCallTitle by then, and mainFunctionDebug calls it only after Compiler.main,
# Game.initialize and Game.set_up_system succeed. The line it writes to
# chrooked_load.log names the loaded data counts and one created Ruleset ability,
# so the log shows the applied data, not the vanilla .dat files, reached the game.
module ChrookedLabBootProbe
  def self.line
    species = GameData::Species.keys.count { |k| k.is_a?(Symbol) } rescue "?"
    moves = GameData::Move.keys.count { |k| k.is_a?(Symbol) } rescue "?"
    abilities = GameData::Ability.keys.count { |k| k.is_a?(Symbol) } rescue "?"
    created = (GameData::Ability.exists?(:AIRBORNE) rescue "?")
    "[chrooked:lab] title reached: species=#{species} moves=#{moves} " \
      "abilities=#{abilities} AIRBORNE=#{created}"
  end
end

alias chrooked_lab_pbCallTitle pbCallTitle
def pbCallTitle
  File.open("chrooked_load.log", "a") { |f| f.puts(ChrookedLabBootProbe.line) } rescue nil
  chrooked_lab_pbCallTitle
end
