# Tests

```bash
gcdev test
```

This runs everything the project has, several at a time, and ends with 0 only if all of it passed. There are four kinds. Use the first that can find the mistake, because it is the fastest.

| Kind | Where it runs | What it is good for |
|---|---|---|
| Unit tests | on the Mac | rules, scores, movement, reading files |
| Self-tests | in the program | memory, video modes, what the libraries do |
| Flows | in Dolphin or on the console, from outside | what a player does and sees |
| Pictures | in a flow | how it looks |

## On the Mac

Rules need no console. Keep them in a file that does not include `gccore.h`, and test them with plain C:

```c
for (int i = 0; i < 1000; i++) game_step(&g, (Input){1, 1, 0});
CHECK(g.x == GAME_WIDTH - PLAYER_SIZE); /* stops at the edge */
```

`unit = "make -s unit"` in `gcdev.toml` says how to run them, and `gcdev test` does that first. In a project from `gcdev new` they are compiled with checks for memory that is not yours and for sums that go wrong, so a mistake that would only show on a console now and then fails here every time.

## Inside the program

Some things only a GameCube can answer. The program checks itself and says when it is done:

```c
GC_CHECK(mode->fbWidth == 640, "the screen is %d wide", mode->fbWidth);
gc_done();
```

[Self-tests](projects.md#self-tests) shows the settings for it.

## From outside

A flow holds the controller:

```python
WATCH = ['paused']

def flow(gc):
    gc.wait_mark('ready')
    gc.step('A pauses the game')
    gc.press('A')
    gc.wait_value('paused', 1)
    gc.shot('paused')
```

It presses real buttons, and reads the real variables of the running program by their names in your code. When it ends, you have pictures and a film with sound, and with the steps as captions. [Flows](flows.md) has everything it can do.

## Pictures

`gc.match('second colour')` compares the screen with the picture that you approved. When it differs:

```text
FAIL play (6.03s): second colour: 0.77% of the picture changed. Look at them, then `gcdev approve` if they are right
```

![Three pictures: the approved one with a green square, the new one with a gold square, and one that shows where they differ in red](pictures/changed.png)

If you meant it, `gcdev approve` makes the new picture the right one. If not, you have just found a mistake that no other test looks for.

## Show it to somebody

```bash
gcdev compare play main
```

```bash
gcdev report 'The second colour is gold' --note 'Easier to see.'
```

The first plays the flow on two commits and puts the films side by side. The second makes one page of it all: the film, the pictures before and after, the test results, and what was *not* checked.

![Part of a report page: the screen before and after, the picture that waits for approval with its difference in red, the test result, and what was not checked](pictures/report.png)

`report.md` beside it is the text for a pull request.

## On a real console

`gcdev test --console` runs the same self-tests and flows on a GameCube. See [the console](console.md) for what that needs. Nothing has run on a real one yet.
