# Adding gcdev to a program

Put a `gcdev.toml` next to the Makefile. A program you only want to run and drive needs nothing else:

```toml
name = "game"
elf = "game.elf"
build = "make"
```

## Settings

| Key | Default | Meaning |
|---|---|---|
| `elf` | | the program to run, relative to `source`. Must be the ELF, since names and lines come from it |
| `source` | `.` | where the code is, if `gcdev.toml` lives elsewhere. Lets you drive someone else's project without adding files to it |
| `build` | `make GCDEV=1` | runs in the build container, from `source` |
| `release_build` | `make` | what `gcdev build --release` runs |
| `image` | `gcdev:1` | Docker image to build in |
| `region` | `NTSC-U` | `NTSC-U`, `NTSC-J` or `PAL` |
| `backend` | `headless` | `stock` for the installed Dolphin, in a window |
| `sd` | | SD card image. Each run gets its own copy |
| `flows` | `flows` | folder of flow scripts |
| `watch` | source, lib, flows, Makefile | what `gcdev dev` watches |
| `prepare` | | runs once before `build` in a fresh checkout, for files the build expects to find. `gcdev compare` and `gcdev release` use one |
| `checklist` | | steps for a person on a real console, see [the console](console.md) |
| `release` | | what `gcdev release` needs, see [releases](releases.md) |
| `unit` | | command for tests that run on the Mac; `gcdev test` runs it first |
| `test` | | self-tests, see below |
| `budget` | | performance limits, see [profiling](profiling.md) |
| `dolphin` | | extra Dolphin `[Core]` settings |

## The runtime

Adding `lib/gcdev.c` gives you exact crash locations in every case, profiling, checks, and the console link. With `lib/gcdev.mk` in the Makefile it is only compiled for `make GCDEV=1`; in a release build every call disappears. [examples/project.mk](../examples/project.mk) shows how. It needs libogc2, not libogc.

```c
#include "gcdev.h"
int main(void) {
    gc_init();                                    // first, before anything prints
    if (gc_arg_int("level", 0)) ...               // settings from the command line: --arg level=3
    gc_mark("ready");                             // a moment a flow can wait for
    for (;;) {
        { GC_ZONE("logic"); update(); }           // timed until the end of the block
        { GC_ZONE("draw"); draw(); gc_gpu("world"); }
        gc_frame();
    }
}
```

The runtime links in the network library, about 200 KB, and uses GX draw sync tokens `0x6C00` to `0x6CFF`. If your program sets its own draw sync callback, GPU pass times will be missing.

## Self-tests

A program that checks itself calls `GC_CHECK(condition, "message %d", x)` and ends with `gc_done()`. Each `[test.NAME]` is one run:

```toml
[test.physics]
args = { scene = "physics" }
timeout = 20          # seconds, 60 if left out

[test.saves]
args = { scene = "saves" }
sd = "card.img"
```

A run with no checks fails, so a test cannot pass by doing nothing.
