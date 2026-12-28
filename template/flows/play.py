"""Move, change colour, and look as approved."""
WATCH = ['game.x', 'game.color']      # fields of the global `game`

def flow(gc):
    gc.step('It starts in the middle'); gc.wait_mark('ready'); gc.wait_value('game.x', 296, 'f32'); gc.match('start')
    gc.step('The stick moves the square'); gc.stick(1, 0); gc.wait_value('game.x', 592, 'f32'); gc.stick(0, 0); gc.match('right edge')
    gc.step('A changes the colour'); gc.press('A'); gc.wait_value('game.color', 1); gc.match('second colour')
