#include "game.h"

#define SPEED 5.0f
#define DEADZONE 15
#define STICK_FULL 72

static float clamp(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }

void game_start(Game *g) {
	g->x = (GAME_WIDTH - PLAYER_SIZE) / 2;
	g->y = (GAME_HEIGHT - PLAYER_SIZE) / 2;
	g->color = 0;
}

void game_step(Game *g, Input in) {
	g->x = clamp(g->x + in.x * SPEED, 0, GAME_WIDTH - PLAYER_SIZE);
	g->y = clamp(g->y - in.y * SPEED, 0, GAME_HEIGHT - PLAYER_SIZE);
	if (in.next_color) g->color = (g->color + 1) % 3;
}

float game_stick(int raw) {
	if (raw > -DEADZONE && raw < DEADZONE) return 0;
	return clamp((float)raw / STICK_FULL, -1, 1);
}
