#include <stdlib.h>
#include <string.h>
#include <malloc.h>
#include <gccore.h>
#include "gcdev.h"

#define FIFO_SIZE (256 * 1024)
#define STICK_DEADZONE 15

static void *xfb[2];
static GXRModeObj *rmode;

typedef struct {
	u8 corners[4];
	u8 r, g, b;
} Face;

static const f32 corners[8][3] = {
	{-1, -1, -1}, {1, -1, -1}, {1, 1, -1}, {-1, 1, -1},
	{-1, -1,  1}, {1, -1,  1}, {1, 1,  1}, {-1, 1,  1},
};

static const Face faces[6] = {
	{{4, 5, 6, 7}, 230,  57,  70}, // front
	{{1, 0, 3, 2}, 244, 162,  97}, // back
	{{0, 4, 7, 3},  69, 123, 157}, // left
	{{5, 1, 2, 6}, 131,  56, 236}, // right
	{{7, 6, 2, 3},  42, 157, 143}, // top
	{{0, 1, 5, 4}, 233, 196, 106}, // bottom
};

static void initVideo(void) {
	VIDEO_Init();
	PAD_Init();

	rmode = VIDEO_GetPreferredMode(NULL);
	xfb[0] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(rmode));
	xfb[1] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(rmode));

	VIDEO_Configure(rmode);
	VIDEO_ClearFrameBuffer(rmode, xfb[0], COLOR_BLACK);
	VIDEO_ClearFrameBuffer(rmode, xfb[1], COLOR_BLACK);
	VIDEO_SetNextFramebuffer(xfb[0]);
	VIDEO_SetBlack(FALSE);
	VIDEO_Flush();
	VIDEO_WaitVSync();
	if (rmode->viTVMode & VI_NON_INTERLACE) VIDEO_WaitVSync();
}

static void initGraphics(void) {
	// The CPU queues GPU commands in this buffer, which must be 32-byte aligned
	void *fifo = memalign(32, FIFO_SIZE);
	memset(fifo, 0, FIFO_SIZE);
	GX_Init(fifo, FIFO_SIZE);

	GXColor background = {16, 18, 32, 255};
	GX_SetCopyClear(background, GX_MAX_Z24);

	// The GPU draws into its embedded framebuffer, which is then copied (and scaled) to the XFB in main memory for display
	GX_SetViewport(0, 0, rmode->fbWidth, rmode->efbHeight, 0, 1);
	GX_SetScissor(0, 0, rmode->fbWidth, rmode->efbHeight);
	u32 xfbHeight = GX_SetDispCopyYScale(GX_GetYScaleFactor(rmode->efbHeight, rmode->xfbHeight));
	GX_SetDispCopySrc(0, 0, rmode->fbWidth, rmode->efbHeight);
	GX_SetDispCopyDst(rmode->fbWidth, xfbHeight);
	GX_SetCopyFilter(rmode->aa, rmode->sample_pattern, GX_TRUE, rmode->vfilter);
	GX_SetFieldMode(rmode->field_rendering, rmode->viHeight == 2 * rmode->xfbHeight ? GX_ENABLE : GX_DISABLE);
	GX_SetDispCopyGamma(GX_GM_1_0);

	GX_SetZMode(GX_TRUE, GX_LEQUAL, GX_TRUE);
	GX_SetColorUpdate(GX_TRUE);
	GX_SetCullMode(GX_CULL_NONE);

	// Each vertex is a float position followed by an RGB colour, sent directly
	GX_ClearVtxDesc();
	GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
	GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGB, GX_RGB8, 0);

	// No lighting or textures: output the vertex colour unchanged
	GX_SetNumChans(1);
	GX_SetNumTexGens(0);
	GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0);
	GX_SetTevOp(GX_TEVSTAGE0, GX_PASSCLR);

	Mtx44 projection;
	guPerspective(projection, 45, 4.0f / 3.0f, 0.1f, 100.0f);
	GX_LoadProjectionMtx(projection, GX_PERSPECTIVE);
}

static void drawCube(f32 pitch, f32 yaw) {
	Mtx rotX, rotY, modelView;

	guMtxRotDeg(rotX, 'x', pitch);
	guMtxRotDeg(rotY, 'y', yaw);
	guMtxConcat(rotX, rotY, modelView);
	guMtxTransApply(modelView, modelView, 0, 0, -6);
	GX_LoadPosMtxImm(modelView, GX_PNMTX0);

	GX_Begin(GX_QUADS, GX_VTXFMT0, 24);
	for (int f = 0; f < 6; f++) {
		for (int c = 0; c < 4; c++) {
			const f32 *p = corners[faces[f].corners[c]];
			GX_Position3f32(p[0], p[1], p[2]);
			GX_Color3u8(faces[f].r, faces[f].g, faces[f].b);
		}
	}
	GX_End();
}

static f32 stick(s8 value) {
	return abs(value) < STICK_DEADZONE ? 0 : value / 25.0f;
}

// Globals so a flow can read them by name
static volatile f32 pitch = 25, yaw = 0;
static volatile u32 spinning = 1;

int main(int argc, char **argv) {
	gc_init();
	int fb = 0;

	initVideo();
	initGraphics();
	if (gc_arg_int("still", 0)) spinning = 0; // a known picture, for tests that compare the screen
	gc_mark("ready");

	while (SYS_MainLoop()) {
		{
			GC_ZONE("logic");
			PAD_ScanPads();
			u32 pressed = PAD_ButtonsDown(0);

			if (pressed & PAD_BUTTON_START) exit(0);
			if (pressed & PAD_BUTTON_A) spinning = !spinning;

			if (spinning) yaw += 1;
			yaw += stick(PAD_StickX(0));
			pitch -= stick(PAD_StickY(0));
		}
		{
			GC_ZONE("submit");
			drawCube(pitch, yaw);
			gc_gpu("cube");
			fb ^= 1;
			GX_CopyDisp(xfb[fb], GX_TRUE);
			gc_gpu("copy");
		}
		{
			GC_ZONE("wait for GPU");
			GX_DrawDone();
		}
		gc_frame();
		VIDEO_SetNextFramebuffer(xfb[fb]);
		VIDEO_Flush();
		VIDEO_WaitVSync();
	}

	return 0;
}
