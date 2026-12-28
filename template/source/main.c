#include <gccore.h>
#include <malloc.h>
#include <stdlib.h>
#include <string.h>
#include "game.h"
#include "gcdev.h"

#define FIFO_SIZE (256 * 1024)

static GXRModeObj *mode;
static void *screens[2];

/* Globals, so a flow can read them by name */
Game game;

static void start_video(void) {
	VIDEO_Init();
	PAD_Init();
	mode = VIDEO_GetPreferredMode(NULL);
	for (int i = 0; i < 2; i++) {
		screens[i] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(mode));
		VIDEO_ClearFrameBuffer(mode, screens[i], COLOR_BLACK);
	}
	VIDEO_Configure(mode);
	VIDEO_SetNextFramebuffer(screens[0]);
	VIDEO_SetBlack(FALSE);
	VIDEO_Flush();
	VIDEO_WaitVSync();
	if (mode->viTVMode & VI_NON_INTERLACE) VIDEO_WaitVSync();
}

static void start_graphics(void) {
	void *fifo = memalign(32, FIFO_SIZE); /* the GPU reads its commands from here */
	memset(fifo, 0, FIFO_SIZE);
	GX_Init(fifo, FIFO_SIZE);
	GX_SetCopyClear((GXColor){18, 20, 30, 255}, GX_MAX_Z24);

	GX_SetViewport(0, 0, mode->fbWidth, mode->efbHeight, 0, 1);
	GX_SetScissor(0, 0, mode->fbWidth, mode->efbHeight);
	GX_SetDispCopySrc(0, 0, mode->fbWidth, mode->efbHeight);
	GX_SetDispCopyDst(mode->fbWidth, GX_SetDispCopyYScale(GX_GetYScaleFactor(mode->efbHeight, mode->xfbHeight)));
	GX_SetCopyFilter(mode->aa, mode->sample_pattern, GX_TRUE, mode->vfilter);
	GX_SetFieldMode(mode->field_rendering, mode->viHeight == 2 * mode->xfbHeight ? GX_ENABLE : GX_DISABLE);

	/* Flat coloured shapes: a position and a colour per corner, no textures */
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XY, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	GX_SetNumChans(1);
	GX_SetNumTexGens(0);
	GX_SetNumTevStages(1);
	GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0);
	GX_SetTevOp(GX_TEVSTAGE0, GX_PASSCLR);
	GX_SetCullMode(GX_CULL_NONE);
	GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE);

	Mtx44 projection;
	guOrtho(projection, 0, GAME_HEIGHT, 0, GAME_WIDTH, 0, 1);
	GX_LoadProjectionMtx(projection, GX_ORTHOGRAPHIC);
	Mtx view;
	guMtxIdentity(view);
	GX_LoadPosMtxImm(view, GX_PNMTX0);
}

static void rectangle(f32 x, f32 y, f32 w, f32 h, GXColor c) {
	GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
	GX_Position2f32(x, y);         GX_Color4u8(c.r, c.g, c.b, c.a);
	GX_Position2f32(x + w, y);     GX_Color4u8(c.r, c.g, c.b, c.a);
	GX_Position2f32(x + w, y + h); GX_Color4u8(c.r, c.g, c.b, c.a);
	GX_Position2f32(x, y + h);     GX_Color4u8(c.r, c.g, c.b, c.a);
	GX_End();
}

static void draw(void) {
	static const GXColor colors[3] = {{230, 90, 80, 255}, {90, 200, 140, 255}, {100, 150, 240, 255}};
	rectangle(0, GAME_HEIGHT - 24, GAME_WIDTH, 24, (GXColor){44, 48, 66, 255});
	rectangle(game.x, game.y, PLAYER_SIZE, PLAYER_SIZE, colors[game.color]);
}

/* What can only be checked on a GameCube, real or emulated. Rules belong in tests/ instead. */
static void self_test(void) {
	GC_CHECK(mode->fbWidth == 640, "the screen is %d wide", mode->fbWidth);
	GC_CHECK(((u32)memalign(32, 64) & 31) == 0, "aligned memory");
	gc_done();
	for (;;) VIDEO_WaitVSync();
}

int main(void) {
	gc_init();
	start_video();
	if (gc_arg_int("selftest", 0)) self_test();
	start_graphics();
	game_start(&game);
	gc_mark("ready");

	for (int back = 1;; back ^= 1) {
		{
			GC_ZONE("logic");
			PAD_ScanPads();
			if (PAD_ButtonsDown(0) & PAD_BUTTON_START) exit(0); /* back to the loader */
			game_step(&game, (Input){game_stick(PAD_StickX(0)), game_stick(PAD_StickY(0)), PAD_ButtonsDown(0) & PAD_BUTTON_A});
		}
		{
			GC_ZONE("draw");
			draw();
			GX_CopyDisp(screens[back], GX_TRUE);
			gc_gpu("scene");
			GX_DrawDone();
		}
		gc_frame();
		VIDEO_SetNextFramebuffer(screens[back]);
		VIDEO_Flush();
		VIDEO_WaitVSync();
	}
}
