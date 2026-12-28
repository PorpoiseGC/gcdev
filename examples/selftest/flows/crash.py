"""The runtime must notice a crash and say where it was. Passes when it does."""
ARGS = {'scene': 'crash'}

def flow(gc):
    gc.step('Follow a null pointer'); gc.wait_log('following a null pointer'); gc.expect_crash('follow'); gc.shot('crash screen', force=True)
