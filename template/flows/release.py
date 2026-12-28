"""Played on the finished files as well, which have no gcdev parts, so it uses no marks: only variables, buttons and pictures."""
WATCH = ['game', 'game+8']

def flow(gc):
    gc.step('It starts'); gc.wait_value('game', 296, 'f32'); gc.match('start')
    gc.step('A changes the colour'); gc.wait(.3); gc.press('A'); gc.wait_value('game+8', 1); gc.match('second colour')
