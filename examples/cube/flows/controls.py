WATCH = ['yaw', 'spinning']

def flow(gc):
    gc.step('The cube spins on its own')
    gc.wait_mark('ready'); gc.wait_value('yaw', lambda v: v > 30, 'f32'); gc.shot('spinning')
    gc.step('A pauses it')
    gc.press('A'); gc.wait_value('spinning', 0); held = gc.value('yaw', 'f32'); gc.wait(.3)
    gc.expect(gc.value('yaw', 'f32') == held, 'the cube kept turning after A'); gc.shot('paused')
    gc.step('The stick turns it by hand')
    gc.stick(1, 0); gc.wait(.5); gc.stick(0, 0); gc.expect(gc.value('yaw', 'f32') > held + 5, 'the stick did not turn the cube'); gc.shot('turned')
