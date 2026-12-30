# Your first program

From nothing to a program that is tested, in a few minutes. You need [gcdev set up](../README.md#set-up).

## Make it

```bash
gcdev new moon-lander --title "Moon Lander"
```

```text
moon-lander/
├── Makefile
├── gcdev.toml         # Settings, a budget, and what a release needs
├── source/
│   ├── game.c         # The rules. It knows nothing about the GameCube
│   ├── game.h
│   └── main.c         # The picture and the controller
├── tests/test_game.c  # Tests of the rules
├── flows/
│   ├── play.py        # Plays the program
│   ├── release.py     # Plays the finished files
│   └── approved/      # How the screen should look
├── lib/gcdev/         # The runtime
└── .github/           # Builds and tests every change on GitHub
```

It is a square that you move with the stick, and A changes its colour. That is little, but every part is there.

## Test it

```bash
cd moon-lander && gcdev test
```

```text
PASS unit tests on the Mac (0.5s)
PASS self (0.35s)
PASS play (2.06s)
PASS release (1.31s)

3 of 3 passed.
```

In these four seconds it compiled the program, tried the rules on the Mac, and played it twice in Dolphin with the stick and the A button.

## Change it

```bash
gcdev dev
```

Dolphin opens with your program. Leave it open and make the square faster in `source/game.c`:

```c
#define SPEED 8.0f
```

Save, and it starts again with the change. A build takes about a tenth of a second. What the program prints with `printf` appears in the terminal.

## Break it

Let the square leave the screen, by taking `- PLAYER_SIZE` out of `game_step`:

```c
g->x = clamp(g->x + in.x * SPEED, 0, GAME_WIDTH);
```

```bash
gcdev test
```

```text
FAIL unit tests on the Mac (0.3s)
tests/test_game.c:13: failed: g.x == GAME_WIDTH - PLAYER_SIZE
```

The rules live in a file of their own for this reason: such a mistake is found without starting a GameCube at all.

## Where to go now

- [Tests](testing.md): the four kinds, and when to use which.
- [When it crashes](crashes.md).
- [Flows](flows.md): let a script play it.
- You have a program already? [Add gcdev to it](projects.md).
