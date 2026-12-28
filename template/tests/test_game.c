#include <stdio.h>
#include "game.h"

static int failed;
#define CHECK(x) do { if (!(x)) { printf("%s:%d: failed: %s\n", __FILE__, __LINE__, #x); failed = 1; } } while (0)

int main(void) {
	Game g;
	game_start(&g);
	CHECK(g.x == (GAME_WIDTH - PLAYER_SIZE) / 2);

	for (int i = 0; i < 1000; i++) game_step(&g, (Input){1, 1, 0});
	CHECK(g.x == GAME_WIDTH - PLAYER_SIZE); /* stops at the edge */
	CHECK(g.y == 0);

	for (int i = 0; i < 3; i++) game_step(&g, (Input){0, 0, 1});
	CHECK(g.color == 0); /* three colours, then the first again */

	CHECK(game_stick(10) == 0);
	CHECK(game_stick(127) == 1);
	CHECK(game_stick(-127) == -1);
	if (!failed) puts("all passed");
	return failed;
}
