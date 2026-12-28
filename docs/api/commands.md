<!-- Made by tools/api_docs.py from the code. Change the comments there, and not this file. -->

# Commands

Run them in the folder with your `gcdev.toml`. Each ends with 0 only if all went well.

## `build`

Compile.

```sh
gcdev build
```

| | |
|---|---|
| `--release` | without the runtime, as players get it |

## `dev`

Rebuild and relaunch on save.

```sh
gcdev dev
```

| | |
|---|---|
| `--test` | run the tests instead of the program |
| `--for SECONDS` | stop by itself after this many seconds |

Also takes the [options for running](#options-for-running).

## `test`

Run every test in parallel.

```sh
gcdev test [NAMES ...]
```

Also takes the [options for running](#options-for-running).

## `flow`

Run scripted scenarios and record them.

```sh
gcdev flow [NAMES ...]
```

| | |
|---|---|
| `--no-video` | no film |

Also takes the [options for running](#options-for-running).

## `perf`

Profile, and check the budget.

```sh
gcdev perf [SCENE]
```

| | |
|---|---|
| `--frames FRAMES` | how many to record (usually 240) |
| `--warmup WARMUP` | how many to skip first (usually 30) |
| `--hz HZ` | how often a second to look at the program (usually 1009) |
| `--flow FLOW` | drive the program with this flow meanwhile |
| `--save` | keep as the baseline |

Also takes the [options for running](#options-for-running).

## `limits`

Measure what the console can do.

```sh
gcdev limits
```

Also takes the [options for running](#options-for-running).

## `compare`

One flow on two commits, side by side.

```sh
gcdev compare FLOW BEFORE [AFTER]
```

| | |
|---|---|
| `FLOW` | a flow, several with commas, or all |

Also takes the [options for running](#options-for-running).

## `new`

Start a project from the template.

```sh
gcdev new FOLDER
```

| | |
|---|---|
| `--title TITLE` | the name that people read |

## `approve`

Accept the pictures of the last run.

```sh
gcdev approve [NAMES ...]
```

## `release`

Package a version and prove that the files start; publishes nothing.

```sh
gcdev release VERSION
```

| | |
|---|---|
| `--schema SCHEMA` | the Depot manifest schema |

Also takes the [options for running](#options-for-running).

## `report`

One page for a person to review.

```sh
gcdev report [TITLE]
```

| | |
|---|---|
| `--note NOTE` | words under the title |

## `hw`

Console: set ADDRESS, send [FILE], check, checklist, rehearse.

```sh
gcdev hw WHAT [VALUE]
```

| | |
|---|---|
| `--loader LOADER` | gekkoboot.dol, kept for later rehearsals |
| `--swiss SWISS` | swiss.dol, kept for later rehearsals |
| `--again` | ask every checklist step again |
| `WHAT` | `set`, `send`, `check`, `checklist`, `rehearse` |

## `decode`

Turn crash addresses into source lines.

```sh
gcdev decode ADDRESS ...
```

| | |
|---|---|
| `--elf ELF` | the program that the addresses belong to |

## `doctor`

Check the tools.

```sh
gcdev doctor
```

## `setup-dolphin`

Build the windowless Dolphin once.

```sh
gcdev setup-dolphin [SOURCE]
```

| | |
|---|---|
| `SOURCE` | a Dolphin source folder. Without it, the right version is downloaded |
| `--build-dir BUILD_DIR` | where to build it |

## `sd`

Make an SD card image, blank or with files.

```sh
gcdev sd FILE [FILES ...]
```

| | |
|---|---|
| `FILES` | files for its top folder |
| `--size SIZE` | in MB (usually 256) |

## `stop`

Remove the build containers.

```sh
gcdev stop
```

## Options for running

For every command that starts your program.

| | |
|---|---|
| `--console` | run on the console instead of Dolphin |
| `--rehearse` | use the console link, but with Dolphin standing in for the console |
| `--backend` | which Dolphin: `headless` without a window, `stock` for the installed one |
| `--no-build` | run what is there already |
| `--arg K=V` | a setting the program reads with gc_arg |
| `--set K=V` | a Dolphin [Core] setting |
| `--jobs JOBS` | how many at a time (usually 6) |
