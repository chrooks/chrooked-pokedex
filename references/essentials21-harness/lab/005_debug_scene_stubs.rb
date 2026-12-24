# chrooked dex lab: LAB-ONLY. The Deluxe Battle Kit (Pokémon Revival) calls a scene
# method that Essentials' picture-less simulator scene never had. It only draws, so
# here it does nothing, and the self-test's measured checks can run.
#
# pbUpdateSubstituteSprite is deliberately NOT stubbed: with it the FIGHT phase plays
# whole AI battles, and the borrowed Mac engine (mkxp-z afce4ce) then segfaults inside
# Ruby at a different line each run. Without it FIGHT stops early with a logged error.
class Battle::DebugSceneNoVisuals
  def pbForceEndSpeech(*_args); end if !method_defined?(:pbForceEndSpeech)
end
