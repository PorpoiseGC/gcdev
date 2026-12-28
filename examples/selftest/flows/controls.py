WATCH = ['presses', 'held_now', 'stick_x', 'trigger_l', 'trigger_r', 'ratio']
ARGS = {'scene': 'controls'}

def flow(gc):
    gc.step('Read variables of each kind'); gc.wait_mark('ready'); gc.expect(gc.value('ratio', 'f32') == 1.5, 'ratio is wrong'); gc.wait_value('presses', 0)
    gc.step('Press A three times')
    for _ in range(3): gc.press('A')
    gc.wait_value('presses', 3); gc.shot('three presses')
    gc.step('Hold B, push the stick left'); gc.hold('B'); gc.wait_value('held_now', 0x200); gc.stick(-1, 0); gc.wait_value('stick_x', lambda v: v < -60, 's32')
    gc.release('B'); gc.stick(0, 0); gc.wait_value('held_now', 0); gc.wait_value('stick_x', 0, 's32')
    gc.step('Squeeze R half way, then L fully'); gc.trigger('R', .5); gc.wait_value('trigger_r', lambda v: 110 < v < 145, 's32'); gc.expect(gc.value('held_now') == 0, 'an analog pull must not press the button')
    gc.trigger('R', 0); gc.trigger('L', 1); gc.wait_value('trigger_l', lambda v: v > 240, 's32'); gc.wait_value('trigger_r', 0, 's32'); gc.trigger('L', 0); gc.wait_value('trigger_l', 0, 's32')
