# Flows

A flow is a Python file in `flows/` that plays the program like a person would and checks what happens. The same file runs in Dolphin and on the console.

```python
WATCH = ['yaw', 'app.menu.row']           # global or static variables to follow, or fields of them
ARGS = {'scene': 'menu'}                  # optional settings for the program
SD = 'card.img'                           # optional

def flow(gc):
    gc.step('Down moves to the next row')  # becomes the caption in the video
    gc.wait_mark('ready')
    gc.press('D_DOWN'); gc.wait_value('app.menu.row', 1)
    gc.shot('second row')
```

A watched variable must be global or static, and 32 bits wide. Fields are written as in C, `app.camera.yaw` or `player[1].x`, and are looked up in the debug information of the build, so they stay right when the struct changes. `player+8` also works, but breaks without a word when a field is added.

| Call | Does |
|---|---|
| `step(title)` | starts a captioned step |
| `press(b)`, `hold(b)`, `release(b)` | `A B X Y Z START L R D_UP D_DOWN D_LEFT D_RIGHT` |
| `stick(x, y)` | -1 to 1; `which='C'` for the C-stick |
| `trigger('L', amount)` | how far an analog trigger is pulled, 0 to 1. It does not click: a real trigger also presses the `L` or `R` button at the very end, so `hold('L')` too if that matters |
| `wait_mark(name)` | until the program calls `gc_mark(name)` |
| `wait_log(regex)` | until the program prints it; returns the match |
| `wait_value(name, value or test, type)` | until a variable has the value. Types: `u32`, `s32`, `f32` |
| `value(name, type)` | the variable now |
| `expect(ok, message)` | fails the flow unless true |
| `shot(name)` | a picture |
| `match(name)` | the screen must look like the approved picture, see below |
| `colors()` | how many colours the last picture has; 1 is a blank screen |
| `wait(seconds)` | a pause; prefer the waits above |

**Wait for what you need, not for a time.** Speed varies between machines, and a flow that sleeps will fail one day. End each step by checking a value or text: a picture alone proves nothing until someone looks at it.

The compiler must keep a watched variable in memory. If gcdev cannot find one, add `volatile`.

A flow fails on a crash, even if every check before it passed. When a wait times out in a program built with the runtime, the message says whether the program was idle or stuck in a loop, and on which line.

A whole run may take 90 seconds, so a loop in a flow cannot run for ever. Set `LIMIT = 200` in the flow if it needs longer.

## Approved pictures

`gc.match('menu')` compares the screen with `flows/approved/FLOW/menu.png`. It keeps trying for 4 seconds, so an animation may finish first. Every difference in a flow is collected before it fails.

1. The first run fails, because nothing is approved yet. It takes the picture once the screen has stopped changing, and says so if it never does. Open the pictures in `.gcdev/runs/FLOW`.
2. If they are right, run `gcdev approve` or `gcdev approve FLOW`, and commit the pictures.
3. After a change, `gcdev report` shows approved, now and difference next to each other. Approve again only if the change is meant.

**Look before you approve.** Approving makes whatever is on screen the right answer.

The scene must be the same on every run: stop animations with an argument, and hide a clock with `ignore=[(x, y, width, height)]`. `tolerance` is the share of pixels that may differ, 0.0005 unless you set it. Pictures are compared only in the windowless Dolphin that made them; on a console and in `gcdev compare` the picture is taken but not judged. `made-with.txt` names the Dolphin build: after changing Dolphin, look at the pictures again.

## Films

`gcdev flow` leaves `video.mp4`: the picture, the sound of the program, and your steps as captions. Your Mac stays quiet meanwhile. `--no-video` leaves the film out.

**The film plays at the speed of the console.** Dolphin may run slower on a busy Mac. The film goes by the sound, because the console plays an exact number of samples in a second. So picture and sound stay together. A program that never starts its sound has no such clock, and its film shows how fast it ran on your Mac.

A film from a console or a rehearsal does not exist, only pictures. Music that the disc drive streams by itself is not in the film.

## Showing the work

`gcdev compare FLOW BEFORE [AFTER]` plays flows on two commits; `now` is your uncommitted work. The sound is that of the second one. Name several flows with commas, or `all`. `gcdev report TITLE --note TEXT` then makes `.gcdev/report/index.html`: clips, before and after pictures, pictures waiting for approval, tests, the hardware checklist, and what was not checked. `report.md` beside it is the text for a pull request.
