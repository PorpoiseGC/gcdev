/* Checks the gcdev runtime against known answers, and shows what a self-test looks like. `scene` picks what to run. */
#include <gccore.h>
#include <fat.h>
#include <malloc.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gcdev.h"

static GXRModeObj *rm; static void *xfb; static volatile u32 sink;
volatile u32 presses, held_now; volatile s32 stick_x, trigger_l, trigger_r; volatile f32 ratio = 1.5f;

static void video(void) {
	VIDEO_Init(); PAD_Init(); rm = VIDEO_GetPreferredMode(NULL); xfb = MEM_K0_TO_K1(SYS_AllocateFramebuffer(rm));
	VIDEO_Configure(rm); VIDEO_ClearFrameBuffer(rm, xfb, COLOR_BLACK); VIDEO_SetNextFramebuffer(xfb); VIDEO_SetBlack(FALSE); VIDEO_Flush(); VIDEO_WaitVSync();
	void *fifo = memalign(32, 256 << 10); memset(fifo, 0, 256 << 10); GX_Init(fifo, 256 << 10); GX_SetCopyClear((GXColor){0, 40, 90, 255}, GX_MAX_Z24);
	GX_SetViewport(0, 0, rm->fbWidth, rm->efbHeight, 0, 1); GX_SetScissor(0, 0, rm->fbWidth, rm->efbHeight); GX_SetDispCopyYScale(1); GX_SetDispCopySrc(0, 0, rm->fbWidth, rm->efbHeight); GX_SetDispCopyDst(rm->fbWidth, rm->xfbHeight);
	GX_ClearVtxDesc(); GX_SetVtxDesc(GX_VA_POS, GX_DIRECT); GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT); GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0); GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0);
	GX_SetNumChans(1); GX_SetNumTexGens(0); GX_SetNumTevStages(1); GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORDNULL, GX_TEXMAP_NULL, GX_COLOR0A0); GX_SetTevOp(GX_TEVSTAGE0, GX_PASSCLR); GX_SetCullMode(GX_CULL_NONE); GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE);
	Mtx44 p; guOrtho(p, 0, 480, 0, 640, 0, 10); GX_LoadProjectionMtx(p, GX_ORTHOGRAPHIC); Mtx m; guMtxIdentity(m); GX_LoadPosMtxImm(m, GX_PNMTX0);
}
static void layer(u8 r, u8 g, u8 b) { GX_Begin(GX_QUADS, GX_VTXFMT0, 4); for (int k = 0; k < 4; k++) { GX_Position3f32((k == 1 || k == 2) ? 640 : 0, k > 1 ? 480 : 0, -1); GX_Color4u8(r, g, b, 255); } GX_End(); }

__attribute__((noinline)) void busy_three(void) { for (u32 i = 0; i < 300000; i++) sink = sink * 3 + i; }
__attribute__((noinline)) void busy_one(void)   { for (u32 i = 0; i < 100000; i++) sink = sink * 5 + i; }

/* A known load: three quarters of the CPU work in one function, and exactly three full layers of pixels */
static void known_load(void) {
	for (;;) {
		{ GC_ZONE("work"); { GC_ZONE("three"); busy_three(); } { GC_ZONE("one"); busy_one(); } }
		{ GC_ZONE("draw"); layer(200, 0, 0); layer(0, 200, 0); layer(0, 0, 200); gc_gpu("layers"); GX_CopyDisp(xfb, GX_TRUE); gc_gpu("copy"); }
		GX_DrawDone(); gc_frame(); VIDEO_WaitVSync();
	}
}

struct thing { int a[4]; int *next; };
__attribute__((noinline)) static int follow(struct thing *t) { return *t->next + 1; }
__attribute__((noinline)) static int update_things(struct thing *t) { int n __attribute__((unused)) = follow(t); sink = n; (void)n; return n * 2; }

static void self_test(void) {
	GC_CHECK(1 + 1 == 2, "arithmetic"); GC_CHECK(ratio == 1.5f, "ratio is %.2f", ratio);
	void *p = memalign(32, 100); GC_CHECK(p && !((u32)p & 31), "memalign gave %p", p); free(p);
	if (gc_arg_int("fail", 0)) GC_CHECK(0, "failing on request, code %d", 42);
	gc_done(); for (;;) VIDEO_WaitVSync();
}
static void files(void) {
	bool ok = fatInitDefault(); GC_CHECK(ok, "an SD card mounts"); char b[32] = "";
	if (ok) { FILE *f = fopen("gcdev.txt", "w"); GC_CHECK(f, "create a file"); if (f) { fputs("hello card", f); fclose(f); } f = fopen("gcdev.txt", "r"); GC_CHECK(f, "open it again"); if (f) { fgets(b, sizeof b, f); fclose(f); } GC_CHECK(!strcmp(b, "hello card"), "read back '%s'", b); }
	gc_done(); for (;;) VIDEO_WaitVSync();
}
static void controls(void) {
	gc_mark("ready");
	for (;;) {
		PAD_ScanPads(); presses += !!(PAD_ButtonsDown(0) & PAD_BUTTON_A); held_now = PAD_ButtonsHeld(0); stick_x = PAD_StickX(0); trigger_l = PAD_TriggerL(0); trigger_r = PAD_TriggerR(0);
		layer(presses * 60, 90, 160); GX_CopyDisp(xfb, GX_TRUE); GX_DrawDone(); VIDEO_WaitVSync();
	}
}

int main(void) {
	gc_init(); video(); const char *s = gc_arg("scene"); if (!s) s = "self";
	if (!strcmp(s, "load")) known_load();
	if (!strcmp(s, "files")) files();
	if (!strcmp(s, "controls")) controls();
	if (!strcmp(s, "crash")) { struct thing t = {{0}, NULL}; printf("following a null pointer\n"); update_things(&t); }
	if (!strcmp(s, "hang")) for (;;) sink++;
	if (!strcmp(s, "freeze")) { printf("freezing now\n"); for (int i = 0; i < 60; i++) VIDEO_WaitVSync(); IRQ_Disable(); for (;;) sink++; }        /* worse than a hang: nothing else runs either, not even the link */
	self_test();
}
