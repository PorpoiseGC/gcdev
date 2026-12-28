/* What can this console do? Each test runs seven times and prints `@gc bench GROUP|NAME|amount|unit|fastest ticks|median ticks`, where amount is the work done in one run. Checks compare what was drawn with what should have been, so a wrong test fails even in Dolphin, where the times mean nothing. */
#include <gccore.h>
#include <malloc.h>
#include <math.h>
#include <ogc/lwp_watchdog.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "gcdev.h"
#define RUNS 7
#define LAYERS 10
#define SCREEN (640 * 480)

static GXRModeObj *rm; static void *xfb, *texmem, *copymem, *list; static u8 *big, *big2; static volatile u32 sink; static volatile f32 fsink;
static int order(const void *a, const void *b) { u32 x = *(const u32 *)a, y = *(const u32 *)b; return x < y ? -1 : x > y; }
static void bench(const char *group, const char *name, u32 amount, const char *unit, void (*f)(int), int arg) {
	u32 t[RUNS]; f(arg);                                                                         /* once to warm up */
	for (int i = 0; i < RUNS; i++) { u64 s = gettime(); f(arg); t[i] = gettime() - s; }
	qsort(t, RUNS, 4, order); printf("@gc bench %s|%s|%u|%s|%u|%u\n", group, name, (unsigned)amount, unit, (unsigned)t[0], (unsigned)t[RUNS / 2]);
}

/* ---- processor and memory. Interrupts stay on: the fastest of seven runs is the clean one ---- */
#define BIG (4 << 20)
static void walk(int span) { u32 s = 0; for (u32 i = 0, p = 0; i < 200000; i++) { s += *(volatile u8 *)(big + p); p = (p + 32) & (span - 1); } sink = s; }
static void read_words(int n) { u32 s = 0; const u32 *p = (u32 *)big; for (int i = 0; i < n / 4; i += 8) s += p[i] + p[i+1] + p[i+2] + p[i+3] + p[i+4] + p[i+5] + p[i+6] + p[i+7]; sink = s; }
static void copy(int n) { memcpy(big2, big, n); }
static void zero(int n) { DCZeroRange(big2, n); }
static void flush(int n) { DCFlushRange(big2, n); }
static f32 va[1024] __attribute__((aligned(32))), vb[1024] __attribute__((aligned(32)));
static void floats(int n) { for (int r = 0; r < n; r++) for (int i = 0; i < 1024; i += 4) { vb[i] = va[i] * 1.5f + vb[i]; vb[i+1] = va[i+1] * 1.5f + vb[i+1]; vb[i+2] = va[i+2] * 1.5f + vb[i+2]; vb[i+3] = va[i+3] * 1.5f + vb[i+3]; } }
static void paired(int n) {
	f32 k[2] = { 1.5f, 1.5f }; register f32 *kp = k; asm volatile("psq_l 5,0(%0),0,0" :: "b"(kp) : "fr5");
	for (int r = 0; r < n; r++) { register f32 *a = va, *b = vb; for (int i = 0; i < 1024; i += 4, a += 4, b += 4)
		asm volatile("psq_l 1,0(%0),0,0; psq_l 2,8(%0),0,0; psq_l 3,0(%1),0,0; psq_l 4,8(%1),0,0; ps_madd 3,1,5,3; ps_madd 4,2,5,4; psq_st 3,0(%1),0,0; psq_st 4,8(%1),0,0" :: "b"(a), "b"(b) : "fr1", "fr2", "fr3", "fr4", "memory"); }
}
static void aram(int to_aram) { AR_StartDMA(to_aram ? AR_MRAMTOARAM : AR_ARAMTOMRAM, MEM_VIRTUAL_TO_PHYSICAL(big), 0x100000, 1 << 20); while (AR_GetDMAStatus()); }

/* ---- graphics ---- */
static void modulate(int stages, int textured) {
	GX_SetNumTevStages(stages); GX_SetNumTexGens(textured);
	for (int i = 0; i < stages; i++) { int tex = textured && i == 0; GX_SetTevOrder(GX_TEVSTAGE0 + i, tex ? GX_TEXCOORD0 : GX_TEXCOORDNULL, tex ? GX_TEXMAP0 : GX_TEXMAP_NULL, GX_COLOR0A0); GX_SetTevOp(GX_TEVSTAGE0 + i, tex ? GX_MODULATE : GX_PASSCLR); }
}
static void layers(int n) {
	for (int l = 0; l < n; l++) { GX_Begin(GX_QUADS, GX_VTXFMT0, 4); for (int k = 0; k < 4; k++) { int r = k == 1 || k == 2, b = k > 1; GX_Position3f32(r * 640, b * 480, -1); GX_Color4u8(l * 20, 80, 160, 128); GX_TexCoord2f32(r * 2.5f, b * 1.875f); } GX_End(); }
	GX_DrawDone();
}
static void fill(const char *name, int expect) {
	bench("fill", name, SCREEN * LAYERS, "pixels", layers, LAYERS);
	u32 ti, to, bi, bo, ci, cc; GX_ClearPixMetric(); layers(LAYERS); GX_ReadPixMetric(&ti, &to, &bi, &bo, &ci, &cc);
	GC_CHECK((int)ci == expect, "%s drew %u pixels, expected %d", name, (unsigned)ci, expect);
}
static void texture(int fmt) { GXTexObj t; GX_InitTexObj(&t, texmem, 256, 256, fmt, GX_REPEAT, GX_REPEAT, GX_FALSE); GX_InitTexObjFilterMode(&t, GX_LINEAR, GX_LINEAR); GX_InvalidateTexAll(); GX_LoadTexObj(&t, GX_TEXMAP0); }

#define TRIS 4000
static u32 list_size;
static void build_list(void) {                                                                   /* one-pixel triangles from memory, so the graphics chip is the limit and not the CPU */
	DCInvalidateRange(list, 512 << 10); GX_BeginDispList(list, 512 << 10); GX_Begin(GX_TRIANGLES, GX_VTXFMT1, TRIS * 3);
	for (int i = 0; i < TRIS; i++) { f32 x = i % 600 + 10, y = i / 600 * 4 + 10; for (int k = 0; k < 3; k++) { GX_Position3f32(x + (k == 1), y + (k == 2), -1); GX_Normal3f32(0, 0, 1); } }
	GX_End(); list_size = GX_EndDispList();
}
static void draw_list(int n) { GX_CallDispList(list, list_size); GX_DrawDone(); }
static void lights(int n) {
	for (int i = 0; i < n; i++) { GXLightObj l; GX_InitLightPos(&l, i * 100, 100, 50); GX_InitLightColor(&l, (GXColor){40, 40, 40, 255}); GX_InitLightAttn(&l, 1, 0, 0, 1, .001f, 0); GX_LoadLightObj(&l, 1 << i); }
	GX_SetChanCtrl(GX_COLOR0A0, n ? GX_TRUE : GX_FALSE, GX_SRC_REG, GX_SRC_REG, (1 << n) - 1, GX_DF_CLAMP, n ? GX_AF_SPOT : GX_AF_NONE);
}
static void copy_display(int n) { GX_CopyDisp(xfb, GX_FALSE); GX_DrawDone(); }
static void copy_texture(int fmt) { GX_SetTexCopySrc(0, 0, 640, 480); GX_SetTexCopyDst(640, 480, fmt, GX_FALSE); GX_CopyTex(copymem, GX_FALSE); GX_PixModeSync(); GX_DrawDone(); }

int main(void) {
	gc_init();
	VIDEO_Init(); rm = VIDEO_GetPreferredMode(NULL); xfb = MEM_K0_TO_K1(SYS_AllocateFramebuffer(rm)); VIDEO_Configure(rm); VIDEO_SetNextFramebuffer(xfb); VIDEO_SetBlack(FALSE); VIDEO_Flush(); VIDEO_WaitVSync();
	big = memalign(32, BIG); big2 = memalign(32, BIG); texmem = memalign(32, 256 << 10); copymem = memalign(32, 640 * 480 * 4); list = memalign(32, 512 << 10); AR_Init(NULL, 0);
	GC_CHECK(big && big2 && texmem && copymem && list, "memory for the tests"); memset(big, 1, BIG); for (int i = 0; i < 1024; i++) va[i] = i;
	for (int i = 0; i < 256 << 10; i++) ((u8 *)texmem)[i] = i * 7; DCFlushRange(texmem, 256 << 10);

	bench("cpu", "read, all in the first cache (16 KB)", 200000, "reads", walk, 16 << 10); bench("cpu", "read, second cache (128 KB)", 200000, "reads", walk, 128 << 10); bench("cpu", "read, main memory (4 MB)", 200000, "reads", walk, BIG);
	bench("memory", "read", BIG, "bytes", read_words, BIG); bench("memory", "memcpy", BIG, "bytes", copy, BIG); bench("memory", "clear with DCZeroRange", BIG, "bytes", zero, BIG); zero(BIG); bench("memory", "flush clean lines", BIG, "bytes", flush, BIG);
	bench("maths", "multiply-add, plain floats", 1024 * 100, "results", floats, 100);
	memset(vb, 0, sizeof vb); paired(1); GC_CHECK(vb[10] == 15 && vb[1023] == 1023 * 1.5f, "paired singles give %.1f and %.1f", vb[10], vb[1023]);
	bench("maths", "multiply-add, paired singles", 1024 * 100, "results", paired, 100);
	bench("audio memory", "main to audio memory", 1 << 20, "bytes", aram, 1); bench("audio memory", "audio to main memory", 1 << 20, "bytes", aram, 0);

	void *fifo = memalign(32, 256 << 10); memset(fifo, 0, 256 << 10); GX_Init(fifo, 256 << 10);
	GX_SetViewport(0, 0, rm->fbWidth, rm->efbHeight, 0, 1); GX_SetScissor(0, 0, rm->fbWidth, rm->efbHeight); GX_SetDispCopyYScale(1); GX_SetDispCopySrc(0, 0, rm->fbWidth, rm->efbHeight); GX_SetDispCopyDst(rm->fbWidth, rm->xfbHeight);
	GX_ClearVtxDesc(); GX_SetVtxDesc(GX_VA_POS, GX_DIRECT); GX_SetVtxDesc(GX_VA_CLR0, GX_DIRECT); GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
	GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XYZ, GX_F32, 0); GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_CLR0, GX_CLR_RGBA, GX_RGBA8, 0); GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
	GX_SetVtxAttrFmt(GX_VTXFMT1, GX_VA_POS, GX_POS_XYZ, GX_F32, 0); GX_SetVtxAttrFmt(GX_VTXFMT1, GX_VA_NRM, GX_NRM_XYZ, GX_F32, 0);
	GX_SetNumChans(1); GX_SetCullMode(GX_CULL_NONE); GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE); GX_SetTexCoordGen(GX_TEXCOORD0, GX_TG_MTX2x4, GX_TG_TEX0, GX_IDENTITY); GX_SetChanCtrl(GX_COLOR0A0, GX_FALSE, GX_SRC_REG, GX_SRC_VTX, 0, GX_DF_NONE, GX_AF_NONE);
	Mtx44 p; guOrtho(p, 0, 480, 0, 640, 0, 10); GX_LoadProjectionMtx(p, GX_ORTHOGRAPHIC); Mtx m; guMtxIdentity(m); GX_LoadPosMtxImm(m, GX_PNMTX0); GX_LoadNrmMtxImm(m, GX_PNMTX0);

	const int all = SCREEN * LAYERS; char n[40];
	for (int s = 1; s <= 16; s *= 2) { modulate(s, 0); sprintf(n, "%d colour stage%s", s, s > 1 ? "s" : ""); fill(n, all); }
	modulate(1, 0); GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR); fill("1 stage, blended", all); GX_SetBlendMode(GX_BM_NONE, GX_BL_ONE, GX_BL_ZERO, GX_LO_CLEAR);
	GX_SetZMode(GX_TRUE, GX_LEQUAL, GX_TRUE); fill("1 stage, depth test and write", all); GX_SetZMode(GX_TRUE, GX_NEVER, GX_FALSE); fill("hidden by depth", 0); GX_SetZMode(GX_FALSE, GX_ALWAYS, GX_FALSE);
	static const struct { int f; const char *n; } tex[] = { { GX_TF_CMPR, "textured, CMPR" }, { GX_TF_I8, "textured, I8" }, { GX_TF_RGB565, "textured, RGB565" }, { GX_TF_RGBA8, "textured, RGBA8" } };
	modulate(1, 1); for (int i = 0; i < 4; i++) { texture(tex[i].f); fill(tex[i].n, all); }

	GX_ClearVtxDesc(); GX_SetVtxDesc(GX_VA_POS, GX_DIRECT); GX_SetVtxDesc(GX_VA_NRM, GX_DIRECT); modulate(1, 0); build_list(); GC_CHECK(list_size > TRIS * 72, "display list is %u bytes", (unsigned)list_size);
	for (int l = 0; l <= 8; l = l ? l * 2 : 1) { lights(l); sprintf(n, "tiny triangles, %d light%s", l, l == 1 ? "" : "s"); bench("geometry", n, TRIS, "triangles", draw_list, 0); }
	bench("copy", "to the display buffer", SCREEN, "pixels", copy_display, 0); DCInvalidateRange(copymem, 640 * 480 * 4); bench("copy", "to an RGB565 texture", SCREEN, "pixels", copy_texture, GX_TF_RGB565); bench("copy", "to an RGBA8 texture", SCREEN, "pixels", copy_texture, GX_TF_RGBA8);
	gc_done(); for (;;) VIDEO_WaitVSync();
}
