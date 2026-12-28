# @TITLE@

A GameCube program built with libogc2 and [gcdev](https://github.com/LukeTowers/gcdev).

| | |
|---|---|
| `gcdev dev` | rebuild and relaunch on save |
| `gcdev test` | unit tests on this computer, self-test and flows in Dolphin |
| `gcdev perf` | profile and check the budget |
| `make` | the release build, inside the libogc2 container |

Put rules in `source/game.c`, which knows nothing about the GameCube, and test them in `tests/`. Drawing and input live in `source/main.c`. Flows in `flows/` play the program.
