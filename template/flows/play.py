"""Move, change colour, and look as approved."""
WATCH = ['game', 'game+4', 'game+8']      # x, y and color: fields of the global `game`

def flow(gc):
    gc.step('It starts in the middle'); gc.wait_mark('ready'); gc.wait_value('game', 296, 'f32'); gc.match('start')
    gc.step('The stick moves the square'); gc.stick(1, 0); gc.wait_value('game', 592, 'f32'); gc.stick(0, 0); gc.match('right edge')
    gc.step('A changes the colour'); gc.press('A'); gc.wait_value('game+8', 1); gc.match('second colour')
