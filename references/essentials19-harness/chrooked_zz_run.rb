# chrooked:zz_run
# mod-group: convenience
# mod-summary: Press B in a wild battle to pick Run.
# Static QoL mod (not a Ruleset behavior), installed unless turned off for the Target.
# Essentials v19 + Elite Battle DX (Solar Eclipse, #139). Overrides ONE method, EBDX's
# PokeBattle_Scene#pbCommandMenuEx: B on the first battler in a wild battle returns Run.
# Trainer battles and the second battler's B (cancel) work as before. The "got away"
# message that follows a B-run closes by itself; the game still decides the escape.
# ponytail: full-method override -- re-sync from EBDX UI Command.rb if EBDX changes
# pbCommandMenuEx (its loop reads B inline, so there is no narrower seam).
class PokeBattle_Scene
  def pbCommandMenuEx(idxBattler, texts, mode = 0)
    $chrooked_quickrun = false # chrooked: cleared each time the command menu opens
    self.clearMessageWindow
    # set starting variables
    @ret = 0; @vector.reset; @inCMx = true
    @commandWindow.refreshCommands(idxBattler)
    # show command window
    #name = (@safaribattle) ? $Trainer.name : @battle.battlers[idxBattler].name
    pbSEPlay("EBDX/SE_Zoom4", 50)
    @commandWindow.showPlay
    @sprites["dataBox_#{idxBattler}"].selected = true
    loop do
      oldIndex = @commandWindow.index
      # main update
      self.updateWindow(@commandWindow)
      # Update selected command
      if Input.trigger?(Input::LEFT)
        @commandWindow.index = (@commandWindow.index > 0) ? (@commandWindow.index - 1) : (@commandWindow.indexes.length - 1)
      elsif Input.trigger?(Input::RIGHT)
        @commandWindow.index = (@commandWindow.index < @commandWindow.indexes.length - 1) ? (@commandWindow.index + 1) : 0
      end
      # play SE
      pbSEPlay("EBDX/SE_Select1") if @commandWindow.index != oldIndex
      if Input.trigger?(Input::C)                                               # Confirm choice
        if @commandWindow.index == 4 && $DEBUG
          ebsDebugMenu
        else
          pbSEPlay("EBDX/SE_Select2")
          @ret = @commandWindow.indexes[@commandWindow.index]
          @inCMx = false if @battle.doublebattle? && @ret > 0
          @lastcmd[idxBattler] = @ret
          break
        end
      # chrooked: B runs from a wild battle (command id 3 is Run, also in the Safari
      # Zone), unless the game's BATTLE_COMMANDS metrics took Run off the menu.
      elsif Input.trigger?(Input::B) && idxBattler == 0 && @battle.wildBattle? &&
            @commandWindow.indexes.include?(3)
        pbSEPlay("EBDX/SE_Select2")
        @ret = 3
        @inCMx = false if @battle.doublebattle?
        $chrooked_quickrun = true
        break
      elsif Input.trigger?(Input::B) && idxBattler > 0 && @lastcmd[0] != 2      # Cancel
        pbSEPlay("EBDX/SE_Select2")
        @ret = -1
        break
      elsif Input.trigger?(Input::F9) && $DEBUG                                 # Debug menu
        pbPlayDecisionSE
        ret = -2
        break
      end
    end
    # hide command window
    @commandWindow.hidePlay
    # reset vector
    if @ret > 0
      @vector.set(EliteBattle.get_vector(:MAIN, @battle))
      @vector.inc = 0.2
    end
    # unselect databoxes
    self.pbDeselectAll
    # return output
    return @ret
  end

  # v19 shows "You got away safely!" paused (PokeBattle_Battle#pbRun). After a B-run the
  # next paused message shows as a regular one, which closes by itself. One-shot, so the
  # next battle's intro (shown before any command menu opens) still waits.
  unless method_defined?(:chrooked_run_pbDisplayPausedMessage)
    alias_method :chrooked_run_pbDisplayPausedMessage, :pbDisplayPausedMessage
  end

  def pbDisplayPausedMessage(msg, &block)
    return chrooked_run_pbDisplayPausedMessage(msg, &block) unless $chrooked_quickrun
    $chrooked_quickrun = false
    pbDisplayMessage(msg, &block)
  end
end
