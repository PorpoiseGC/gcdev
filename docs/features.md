# What is in the box

gcdev is one command with everything around your C code: building, running, testing, looking, measuring and packing. Your program stays a normal [libogc2](https://github.com/extremscorner/libogc2) program with a Makefile.

## While you write

| | |
|---|---|
| [A project that works](first-program.md) | `gcdev new` makes one with tests, a script that plays it, and automatic checks for GitHub |
| [Rebuild on save](first-program.md#change-it) | `gcdev dev` builds and starts it again each time you save, and shows what it prints |
| [Crashes as source lines](crashes.md) | the function, the line and who called it, without a debugger |
| [Hangs too](crashes.md#it-hangs) | when nothing happens any more, it says in which line |

## To know that it works

| | |
|---|---|
| [Tests on your Mac](testing.md#on-the-mac) | the rules of your game, checked in a third of a second |
| [Self-tests](testing.md#inside-the-program) | the program checks itself where only a GameCube can tell |
| [Flows](flows.md) | a Python file plays the program with a controller, and reads its variables |
| [Approved pictures](testing.md#pictures) | the screen must look as you said it should |
| [Before and after](testing.md#show-it-to-somebody) | the same flow on two commits, side by side in a film, with a page to review |

## To make it fast

| | |
|---|---|
| [Profiling](profiling.md) | your own zones, passes of the graphics chip, and the busiest functions |
| [Budgets](profiling.md#budgets) | a scene that draws too much fails |
| [Limits](profiling.md#limits) | measures what the console itself can do |

## To let it out

| | |
|---|---|
| [The console](console.md) | the same commands on a real GameCube over the network. Prepared, and not yet tried on one |
| [Releases](releases.md) | an SD card ZIP, a disc image and a memory card file, each started before you get it |

## How it is built

- **No window.** Tests run in a Dolphin without one, several at a time. You can go on working.
- **Nothing to install in your program.** The runtime is one C file, and a release build has none of it.
- **It says what it did not check.** A time measured in Dolphin is never judged, because Dolphin does not know how fast a console is.
- **Every run leaves its evidence** in `.gcdev/runs`: the pictures, the film, the log and the result as text and as JSON.

Everything has a page in the [reference](api/README.md): each command, each function for flows, and each one for C.
