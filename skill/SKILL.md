---
name: gcdev
description: Build, run, test, debug and profile GameCube homebrew with the gcdev tool. Use when changing or investigating a GameCube program that has a gcdev.toml, when a GameCube program crashes, hangs or is slow, or when before/after evidence of a GameCube change is needed.
---

# Working on a GameCube program with gcdev

Nothing opens a window, so run it as often as you like. Work in the folder with `gcdev.toml`.

1. **Reproduce first.** Run `gcdev test`. For a bug, write a flow in `flows/` that fails because of it, before changing code.
2. **Read the result, not the screen.** `.gcdev/last.json` has every result; `.gcdev/runs/NAME/report.md` has the crash, steps and last output. Open the pictures: a flow can pass on the wrong screen.
3. Change the code. `gcdev flow NAME --no-video` takes a few seconds.
4. **Prove the test works.** Break the code on purpose once and see the flow fail.
5. `gcdev test`, then `gcdev perf SCENE` if the change touches drawing or a hot path.
6. For evidence: `gcdev compare FLOW main`, then `gcdev report TITLE` makes one page. Look at it before you share it.

## Rules

- **Open every picture before `gcdev approve`.** Never approve to make a test pass.
- `gcdev release` prints a publish command. Leave running it to the person, unless they asked you to publish.
- **Never quote milliseconds from Dolphin**, not even as a rough guide. Counts are exact there; times need `--console`.
- **Never say something works on hardware unless a `--console` run passed.** `--rehearse` is Dolphin.
- Wait for a mark, a line of output or a value; never sleep and hope.
- Ask before using `--console`: someone may be using it, and it needs a person to recover from a hang.
- Fix a flaky flow, do not retry it. The usual cause is a missing wait.

## Finding things out

| Question | Do |
|---|---|
| Where did it crash? | The report names the function, line and callers. Without line info, build with `-g` |
| Where does it hang? | The timeout message names the line |
| What is this variable? | Add it to `WATCH`, then `gc.value('name', 'f32')`. Fields work as in C: `app.camera.yaw`. Never use raw offsets |
| How many triangles does this draw? | Count them in the program with `gc_count("triangles", n)`: `vertices` does not see into display lists |
| What did it print? | `console.log`; `printf` works once `gc_init()` has run |
| A crash photo from a TV | `gcdev decode SRR0 LR ...` with the matching ELF |

More: `docs/flows.md`, `docs/projects.md`, `docs/profiling.md`, `docs/console.md`, `docs/releases.md` in the gcdev repo.
