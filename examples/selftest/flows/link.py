"""Pictures and input at the same time. Over the console link this once lost presses and dropped the connection."""
WATCH = ['presses']
ARGS = {'scene': 'controls'}

def flow(gc):
    gc.step('Pictures and input at once'); gc.wait_mark('ready')
    seen = 0

    def tap():                            # held until the program has seen it, because a busy computer runs Dolphin slowly
        nonlocal seen
        seen += 1; gc.hold('A'); gc.wait_value('presses', seen); gc.release('A'); gc.wait(.08)

    for i in range(20):
        tap(); n = len(getattr(gc, 'pictures', []))
        if hasattr(gc, 'pictures'): gc.tell('shot')
        gc.stick((i % 21 - 10) / 10, 0); tap()
        if hasattr(gc, 'pictures'): gc.until(f'picture {i}', lambda: len(gc.pictures) > n, 15)
    gc.expect(gc.value('presses') == 40, 'every press counts once')
