<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/pictures/gcdev-dark.svg">
  <img src="docs/pictures/gcdev-light.svg" height="72" alt="gcdev">
</picture>

# Know that it works before you carry it to the TV

gcdev builds your GameCube program, plays it from a script, and shows what happened. It is for people who write in C.

![Two cubes turn side by side, one from before a change and one from after it. The front of the second is pinker](docs/pictures/compare.webp)

*`gcdev compare` plays the same script on two versions.*

**An early preview.** It has run in Dolphin, and not yet on a real console. If you would like to write in Rust, look at [Porpoise](https://gamecube.guide/porpoise/), which uses gcdev underneath. These docs are also [on gamecube.guide](https://gamecube.guide/gcdev/docs/), with a search.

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

You need a Mac with [Docker](https://www.docker.com/products/docker-desktop/), Python 3.12 or later, and a few tools:

```sh
brew install ffmpeg imagemagick cmake ninja pkg-config
```

1. Get gcdev, and put it on your path:

   ```sh
   git clone https://github.com/PorpoiseGC/gcdev
   ```
   ```sh
   ln -s "$PWD/gcdev/bin/gcdev" /opt/homebrew/bin/gcdev
   ```
2. Build its Dolphin once. This downloads the source of the right version and takes a few minutes. It is a copy for gcdev alone, without windows, and your own Dolphin stays as it is:

   ```sh
   gcdev setup-dolphin
   ```
3. Check that everything is there:

   ```sh
   gcdev doctor
   ```

Now make [your first program](docs/first-program.md). To add gcdev to a program that you already have, see [projects](docs/projects.md).

Why a Dolphin of its own? The usual one cannot pretend that a GameCube has an SD card. This one can, and it has five fixes that programs with cards and networks need. It is [our fork of Dolphin](https://github.com/PorpoiseGC/dolphin), where each fix is a commit that says what it does and why. It is not official Dolphin: if something goes wrong with it, tell us and not the Dolphin team.

## More to read

| | |
|---|---|
| [Everything it does](docs/features.md) | the whole list |
| [Tests](docs/testing.md) and [flows](docs/flows.md) | how to write them |
| [Crashes](docs/crashes.md) | from an address to a line of your code |
| [Profiling](docs/profiling.md) | what a picture costs |
| [The console](docs/console.md) | the same tests on the real thing |
| [Releases](docs/releases.md) | the files that people download |
| [Reference](docs/api/README.md) | every command and call |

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

## How this was made

Claude wrote most of the code and text, directed and checked by Luke Towers. "What is verified" above says what was tested, and on what. Please check it as you would check anything else.

## Taking part

A report that it worked on your console helps as much as code. [CONTRIBUTING.md](https://github.com/PorpoiseGC/.github/blob/main/CONTRIBUTING.md) says how. Coding agents should read [the skill](skill/SKILL.md) first.

## Licence

[MIT](LICENSE). The Dolphin that `gcdev setup-dolphin` downloads and builds is a separate program with its own licence, GPL-2.0-or-later. Programs that you make with gcdev are yours.

Not connected with Nintendo.
