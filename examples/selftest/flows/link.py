"""Pictures and input at the same time. Over the console link this once lost presses and dropped the connection."""
WATCH = ['presses']
ARGS = {'scene': 'controls'}

def flow(gc):
    gc.step('Pictures and input at once'); gc.wait_mark('ready')
    for i in range(20):
        gc.press('A', .04); n = len(getattr(gc, 'pictures', []))
        if hasattr(gc, 'pictures'): gc.tell('shot')
        gc.stick((i % 21 - 10) / 10, 0); gc.press('A', .04)
        if hasattr(gc, 'pictures'): gc.until(f'picture {i}', lambda: len(gc.pictures) > n, 15)
    gc.wait_value('presses', 40)
