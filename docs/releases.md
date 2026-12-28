# Releases

`gcdev release 1.0.0` turns a commit into files other people can use, then starts those exact files. It publishes nothing: it ends by printing the command for you to run.

1. Refuses if anything is uncommitted, missing or still template text, and lists everything at once.
2. Runs all the tests.
3. Builds in a fresh checkout of the commit, with `VERSION` set.
4. Packages into `dist/VERSION`.
5. Checks that the disc image and the memory card file hold the same program, byte for byte.
6. Unpacks the SD card zip like a user would, and plays the release flow on the program file, the unpacked program and the disc image, in Dolphin.

| File | For |
|---|---|
| `NAME-VERSION-sd.zip` | an SD card, for Swiss: `apps/NAME/default.dol` with banner and licences |
| `NAME-VERSION.dol` | any loader |
| `NAME-VERSION.iso` | Dolphin or a disc drive replacement |
| `NAME-VERSION.gci` | a memory card, for save game exploits that start `boot.dol` |
| `NAME-VERSION.elf` | keep it: it turns a crash photo from a user into source lines with `gcdev decode --elf` |
| `depot-manifest.json` | a draft for the [Dolphin Depot](https://github.com/DolphinDepot/registry) catalogue, checked against its schema when that is on this computer |
| `NOTES.md`, `SHA256SUMS`, `LICENSE`, `THIRD-PARTY.txt` | release text, checksums, licences |

```toml
[release]
elf = "my-game.elf"          # from release_build, with a .dol beside it
flow = "release"             # optional; else it must start, draw something and not crash
title = "My game"
author = "Your name"
description = "One line, up to 160 characters."
category = "games"           # games, emulators, utilities, demos, media
license = "MIT"              # an SPDX name, with a LICENSE file
repository = "you/my-game"   # optional, for the Depot manifest
banner = "art/banner.png"    # optional, 96 by 32; icon = "..." is 32 by 32
serial = "ZMG"               # optional, first three letters of the disc's ID
notices = []                 # licence files of other libraries you link, as paths in the build image
```

The release flow may not use marks, `printf` lines from gcdev or `gc_arg`, since the released program has none of the runtime. Variables, buttons and pictures work.

**Check `notices` yourself.** gcdev adds the licences of libogc2, the C library and the compiler's helpers, but cannot see what else you link, or whether those licences allow it.

Not checked on a real GameCube: the disc image's own loader, and starting from the memory card file. The card file is laid out like the ones Swiss's build makes.
