# Flows

A flow is a Python file in `flows/` that plays the program like a person would and checks what happens. The same file runs in Dolphin and on the console.

```python
WATCH = ['yaw', 'paused']                 # global or static variables to follow
ARGS = {'scene': 'menu'}                  # optional settings for the program
SD = 'card.img'                           # optional

def flow(gc):
    gc.step('A pauses the game')          # becomes the caption in the video
    gc.wait_mark('ready')
    gc.press('A'); gc.wait_value('paused', 1)
    gc.shot('paused')
```

| Call | Does |
|---|---|
| `step(title)` | starts a captioned step |
| `press(b)`, `hold(b)`, `release(b)` | `A B X Y Z START L R D_UP D_DOWN D_LEFT D_RIGHT` |
| `stick(x, y)` | -1 to 1; `which='C'` for the C-stick |
| `wait_mark(name)` | until the program calls `gc_mark(name)` |
| `wait_log(regex)` | until the program prints it; returns the match |
| `wait_value(name, value or test, type)` | until a variable has the value. Types: `u32`, `s32`, `f32` |
| `value(name, type)` | the variable now |
| `expect(ok, message)` | fails the flow unless true |
| `shot(name)` | a picture |
| `wait(seconds)` | a pause; prefer the waits above |

**Wait for what you need, not for a time.** Speed varies between machines, and a flow that sleeps will fail one day. End each step by checking a value or text: a picture alone proves nothing until someone looks at it.

Variables must be 32 bits wide, and the compiler must keep them in memory. If gcdev cannot find one, add `volatile`. Use `player+8` for a field.

A flow fails on a crash, even if every check before it passed. When a wait times out in a program built with the runtime, the message says whether the program was idle or stuck in a loop, and on which line.
