# chrooked dex lab (mjolnir runbook 40, Solar Eclipse): turn on Essentials v19's
# debug mode so a lab boot compiles PBS/ into Data/*.dat. LAB-ONLY - never deploy
# to the live PC copy or thor: debug mode opens the debug menu and the debug intro.
#
# On v19.1 under the borrowed Mac mkxp-z, the `debug` launch argument does not set
# $DEBUG (the game boots to its normal title), and Compiler.main returns early when
# $DEBUG is off. The packed loader evals this right after PluginManager.runPlugins,
# which in v19's mainFunctionDebug runs just before Compiler.main, so the compile
# then sees debug mode and recompiles every PBS file newer than the .dat files.
$DEBUG = true
