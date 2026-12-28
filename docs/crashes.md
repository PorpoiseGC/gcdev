# When it crashes

On a GameCube a crash is a screen full of numbers. gcdev turns them into the place in your code.

This line writes through an empty pointer when you press A:

```c
if (in.next_color) *(volatile int *)0x20 = g->color;
```

```text
    0.00s  It starts in the middle
    0.48s  The stick moves the square
    1.65s  A changes the colour
FAIL play (1.98s): the program crashed while waiting for 0.1s to pass
  bad memory access at 0x00000020, a null pointer or a field of one
    1. game_step at source/game.c:18
    2. main at source/main.c:103
```

What happened, where, and who called it. The steps above it say what the player was doing.

A crash always fails the run, also when every check before it had passed. In `gcdev dev` you get the same message, and the program starts again when you save the repair.

## It hangs

A loop that never ends does not crash. The program simply stops answering, and the flow waits in vain:

```text
FAIL play (12.53s): timed out after 10s waiting for game+8 == 1. The program is busy in game_step at source/game.c:18 (100% of 25 looks), so it may be stuck there
```

gcdev looked 25 times where the processor was, and it was always in the same line. When the program is healthy and only waits for something, the message says that instead:

```text
The program is alive and mostly idle, so it is waiting for something
```

Both need the [runtime](projects.md#the-runtime) in the program.

## A photo from somebody else

The player of your release sends a photo of the screen. Type the addresses in, together with the ELF file of that version:

```bash
gcdev decode 0x800038a4 --elf dist/1.0.0/moon-lander-1.0.0.elf
```

```text
800038a4  game_step at source/game.c:17
```

`gcdev release` puts that ELF file beside the others. Keep it for each version, because the addresses only fit that one.

## No line numbers?

Build with `-g`. It does not make the finished DOL file larger.
