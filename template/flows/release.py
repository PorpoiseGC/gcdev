"""Played on the finished files as well, which have no gcdev parts, so it uses no marks: only variables, buttons and pictures."""
WATCH = ['game.x', 'game.color']

def flow(gc):
    gc.step('It starts'); gc.wait_value('game.x', 296, 'f32'); gc.match('start')
    gc.step('A changes the colour'); gc.wait(.3); gc.press('A'); gc.wait_value('game.color', 1); gc.match('second colour')
