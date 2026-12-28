"""For programs without a release flow: it starts, draws something, and does not crash."""
def flow(gc): gc.wait(4); gc.shot('started'); assert gc.colors() > 1, 'the screen is still blank after 4 seconds'
