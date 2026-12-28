# gcdev

A fast development loop for GameCube homebrew: build in under a second, run without a window, drive the controller from a script, read the logs, get crashes as source lines, profile, and do the same on a real console over the network.

```sh
gcdev new my-game            # a project that passes its tests on the first run
gcdev dev                    # rebuild and relaunch on every save, with the log
gcdev test                   # every self-test and flow, in parallel
gcdev flow controls          # one scripted scenario, with pictures and a captioned video with sound
gcdev compare controls main  # the same scenario before and after a change, side by side
gcdev report 'New menu'      # one page for a person to review
gcdev release 1.0.0          # SD zip, disc image, card file; started and checked, not published
gcdev perf --save            # zones, GPU passes, hot functions, budget; keeps a baseline
gcdev test --console         # the same tests on the console
gcdev limits --console       # what this console can do
```

Every run leaves `report.md`, `result.json`, `console.log`, pictures and a video in `.gcdev/runs/NAME`, and `.gcdev/last.json` sums up the last command. The exit code is 0 only if everything passed.

## Set up

Needs a Mac with Docker, `brew install ffmpeg imagemagick`, Python 3.12 or later, and a Dolphin source folder.

1. Put `bin/gcdev` on your path: `ln -s "$PWD/bin/gcdev" /opt/homebrew/bin/gcdev`
2. Build the windowless Dolphin once, about 3 minutes: `gcdev setup-dolphin PATH-TO-DOLPHIN-SOURCE`. SD card tests need a Dolphin that emulates SD cards on a GameCube; the stock one does not. It builds a private copy with the fixes from `patches/dolphin` and leaves your source folder alone. **`gcdev doctor` should show `3d76e32+5`.** With no `+5`, build it again: older ones can crash or freeze on the network link.
3. Check: `gcdev doctor`, then `cd examples/selftest && gcdev sd sd.img && gcdev test`

Then make [your first program](docs/first-program.md), or look at [what is in the box](docs/features.md). When something goes wrong there are [tests](docs/testing.md) and [crashes](docs/crashes.md), and the [reference](docs/api/README.md) has every command and function.

See [projects](docs/projects.md) to add it to a program, [flows](docs/flows.md) to write tests, [profiling](docs/profiling.md), [the console](docs/console.md), and [releases](docs/releases.md). Agents should read [the skill](skill/SKILL.md).

## What to trust

| Question | Dolphin | Console |
|---|---|---|
| Does it work, does it look right? | yes | yes, the final word |
| Pixels drawn, draw calls, vertices | exact | should match; not checked yet |
| Which function uses the CPU? | good guide | yes |
| How many milliseconds? | **no** | yes |

Dolphin does not model graphics or cache timing, so gcdev never judges a time budget there.

## What is verified

Checked in Dolphin 3d76e32 on 27 December 2026: everything above, including the console link, with Dolphin's network adapter standing in for the console (`--rehearse`), and the first console session with the real gekkoboot and Swiss (`gcdev hw rehearse`). **gcdev has not run anything on a real console yet.** [The console page](docs/console.md) has the first-run checklist.
