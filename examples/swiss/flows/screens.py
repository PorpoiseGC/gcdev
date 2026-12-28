"""A tour of the main screens, for looking at a change to the interface."""
WATCH = ['curMenuLocation', 'curMenuSelection']

def flow(gc):
    gc.step('First start: settings'); gc.wait_log(r'recent\.ini', 25); gc.wait(1); gc.shot('first start')
    gc.press('B'); gc.wait(.3); gc.press('A'); gc.wait_log(r'Found \d+ entries'); gc.wait(1)
    gc.step('The file list'); gc.shot('files'); gc.press('D_DOWN'); gc.wait(.5); gc.shot('second file')
    gc.step('The menu bar'); gc.press('B'); gc.wait(.5); gc.shot('menu bar')
    for name in ('device', 'settings', 'information'):
        while gc.value('curMenuSelection') != ('device', 'settings', 'information').index(name): gc.press('D_RIGHT')
        gc.step(name.capitalize()); gc.press('A'); gc.wait(1); gc.shot(name); gc.press('B'); gc.wait(.8)
        if name == 'settings': gc.press('A'); gc.wait(.8)      # B only moves to Discard & Exit
