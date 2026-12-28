"""The cube at its starting angle must look exactly as approved. `still` stops it from turning, so every run draws the same picture."""
WATCH = ['spinning', 'yaw']
ARGS = {'still': 1}

def flow(gc):
    gc.step('Compare the cube with the approved picture'); gc.wait_mark('ready'); gc.wait_value('spinning', 0); gc.match('starting angle')
    gc.step('Turn it, and it must differ'); gc.stick(1, 0); gc.wait_value('yaw', lambda v: v > 20, 'f32'); gc.stick(0, 0); gc.shot('turned')
