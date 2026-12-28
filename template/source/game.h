/* The rules of the game. No GameCube headers here, so the tests can run on any computer. */
#ifndef GAME_H
#define GAME_H

#define GAME_WIDTH 640.0f
#define GAME_HEIGHT 480.0f
#define PLAYER_SIZE 48.0f

typedef struct { float x, y; int color; } Game;
typedef struct { float x, y; int next_color; } Input; /* x and y from -1 to 1 */

void game_start(Game *g);
void game_step(Game *g, Input in);
float game_stick(int raw); /* a stick reading to -1..1, ignoring the wobble around the centre */

#endif
