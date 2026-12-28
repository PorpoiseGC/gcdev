/* gcdev runtime for libogc2. See gcdev.h for the interface and docs/console.md for the lines it prints. */
#ifdef GCDEV
#include "gcdev.h"
#include <ogc/context.h>
#include <ogc/lwp_watchdog.h>
#include <errno.h>
#include <network.h>
#include <malloc.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/iosupport.h>
#include <unistd.h>

/* The gcdev command writes its settings into a copy of the ELF, so they arrive the same way in Dolphin and on a console: "key=value;key=value" */
char gcdev_args[256] __attribute__((section(".data"), used)) = "GCDEV_ARGS";

const char *gc_arg(const char *key) {
	static char out[4][64]; static int slot; size_t n = strlen(key);
	for (const char *p = gcdev_args; p && *p; p = strchr(p, ';'), p = p ? p + 1 : NULL)
		if (!strncmp(p, key, n) && p[n] == '=') { char *o = out[slot++ & 3]; size_t l = strcspn(p + n + 1, ";"); if (l > 63) l = 63; memcpy(o, p + n + 1, l); o[l] = 0; return o; }
	return NULL;
}
int gc_arg_int(const char *key, int fallback) { const char *v = gc_arg(key); return v ? atoi(v) : fallback; }

extern void __exception_setreload(int seconds);

/* ---- output: Dolphin's log, or a TCP connection to the Mac ---- */
static int sock = -1; static mutex_t tx = LWP_MUTEX_NULL; static volatile int want_quit;

/* The library's read and write share one reply mailbox and one error slot per connection, so every call on the socket happens under `tx`, and reads never block. */
static int temporary(int r) { return r == -EWOULDBLOCK || r == -EAGAIN || r == -ENOMEM || r == -ENOBUFS; }
static int send_all(const void *p, int n) {
	const char *c = p; int tries = 0; LWP_MutexLock(tx);
	while (n > 0 && sock >= 0) { int r = net_send(sock, c, n > 1460 ? 1460 : n, 0);                       /* one segment goes out whole or not at all, so it is safe to try again */
		if (temporary(r) && tries++ < 2000) { usleep(1000); continue; }                          /* an out-of-memory error can stick to the connection for good */
		tries = 0;
		if (r <= 0) { SYS_Report("gcdev: sending failed, %d\n", r); sock = -1; break; }
		 c += r; n -= r; }
	LWP_MutexUnlock(tx); return n == 0;
}
static ssize_t net_out(struct _reent *r, void *fd, const char *p, size_t n) { if (sock >= 0) send_all(p, n); return n; }
static const devoptab_t dev_net = { .name = "stdnet", .write_r = net_out };

/* ---- controller input from the Mac, merged with the real pad on port 1 ---- */
static volatile u16 fake_held; static volatile s8 fake_x, fake_y, fake_cx, fake_cy; static volatile u8 fake_l, fake_r; static u16 now_held, prev_held;
static u16 held_queue[64]; static volatile u32 held_in, held_out;                                /* one change per read, so a press and release that arrive together are both seen */
u32 __real_PAD_ScanPads(void); u16 __real_PAD_ButtonsHeld(int); u16 __real_PAD_ButtonsDown(int); u16 __real_PAD_ButtonsUp(int);
s8 __real_PAD_StickX(int); s8 __real_PAD_StickY(int); s8 __real_PAD_SubStickX(int); s8 __real_PAD_SubStickY(int); u8 __real_PAD_TriggerL(int); u8 __real_PAD_TriggerR(int);
u32 __wrap_PAD_ScanPads(void) {
	static u8 told; u32 r = __real_PAD_ScanPads(); if (!told && ((r & 1) || sock >= 0)) { told = 1; printf("@gc pad\n"); }   /* detection takes some frames, and presses before it are lost */
	if (held_out != held_in) { fake_held = held_queue[held_out % 64]; held_out++; }
	prev_held = now_held; now_held = __real_PAD_ButtonsHeld(0) | fake_held; return r | (sock >= 0); }
u16 __wrap_PAD_ButtonsHeld(int c) { return c ? __real_PAD_ButtonsHeld(c) : now_held; }
u16 __wrap_PAD_ButtonsDown(int c) { return c ? __real_PAD_ButtonsDown(c) : now_held & ~prev_held; }
u16 __wrap_PAD_ButtonsUp(int c)   { return c ? __real_PAD_ButtonsUp(c)   : prev_held & ~now_held; }
s8 __wrap_PAD_StickX(int c)    { return !c && fake_x  ? fake_x  : __real_PAD_StickX(c); }
s8 __wrap_PAD_StickY(int c)    { return !c && fake_y  ? fake_y  : __real_PAD_StickY(c); }
s8 __wrap_PAD_SubStickX(int c) { return !c && fake_cx ? fake_cx : __real_PAD_SubStickX(c); }
s8 __wrap_PAD_SubStickY(int c) { return !c && fake_cy ? fake_cy : __real_PAD_SubStickY(c); }
u8 __wrap_PAD_TriggerL(int c)  { return !c && fake_l  ? fake_l  : __real_PAD_TriggerL(c); }
u8 __wrap_PAD_TriggerR(int c)  { return !c && fake_r  ? fake_r  : __real_PAD_TriggerR(c); }

vu32 gcdev_pc;                                                                                  /* where the last timer interrupt found the program, for telling a hang from a slow step */

/* ---- commands from the Mac ---- */
static u32 watch[16]; static int watching;
static void send_shot(void) {
	GXRModeObj *m = VIDEO_GetPreferredMode(NULL); u8 *fb = VIDEO_GetCurrentFramebuffer(); if (!fb) { printf("@gc shot 0 0\n"); return; }
	int w = m->fbWidth, h = m->xfbHeight, n = w * h * 2; u8 *copy = memalign(32, n); if (!copy) { printf("@gc shot 0 0\n"); return; }
	memcpy(copy, MEM_PHYSICAL_TO_K1(MEM_VIRTUAL_TO_PHYSICAL(fb)), n);                            /* one quick copy, so the picture does not tear while it is sent */
	char head[48]; int l = sprintf(head, "@gc shot %d %d\n", w, h);
	LWP_MutexLock(tx); send_all(head, l); send_all(copy, n); LWP_MutexUnlock(tx); free(copy);
}
static void command(char *s) {
	unsigned a, v; int x, y;
	if (sscanf(s, "held %x", &a) == 1) { held_queue[held_in % 64] = a; held_in++; }
	else if (sscanf(s, "stick %d %d", &x, &y) == 2) { fake_x = x; fake_y = y; }
	else if (sscanf(s, "cstick %d %d", &x, &y) == 2) { fake_cx = x; fake_cy = y; }
	else if (sscanf(s, "triggers %d %d", &x, &y) == 2) { fake_l = x; fake_r = y; }
	else if (sscanf(s, "watch %x", &a) == 1) { if (watching < 16) watch[watching++] = a & ~3; }
	else if (sscanf(s, "poke %x %x", &a, &v) == 2) *(vu32 *)(a & ~3) = v;
	else if (!strcmp(s, "shot")) send_shot();
	else if (!strcmp(s, "where")) printf("@gc where %x\n", (unsigned)gcdev_pc);
	else if (!strcmp(s, "quit")) want_quit = 1;
}
static void *rx_thread(void *arg) {
	static char line[128], in[256]; int n = 0, tries = 0;
	while (sock >= 0) {
		LWP_MutexLock(tx); int r = net_recv(sock, in, sizeof in, MSG_DONTWAIT); LWP_MutexUnlock(tx);
		if (r == -EWOULDBLOCK || (temporary(r) && tries++ < 1000)) { usleep(2000); continue; }
		tries = 0;
		if (r <= 0) { SYS_Report("gcdev: the Mac hung up, %d\n", r); break; }
		for (int i = 0; i < r; i++) if (in[i] == '\n') { line[n] = 0; n = 0; command(line); } else if (n < 127) line[n++] = in[i];
	}
	want_quit = 1; return NULL;                                                              /* the Mac went away: go back to the loader and wait for the next build */
}
static volatile int capturing;
static void *watch_thread(void *arg) {
	static u32 last[16]; static u8 sent[16];
	for (;;) { usleep(16000); if (want_quit && !capturing) exit(0); if (capturing) continue; for (int i = 0; i < watching; i++) { u32 v = *(vu32 *)watch[i]; if (!sent[i] || v != last[i]) { printf("@gc v %x %x\n", (unsigned)watch[i], (unsigned)v); last[i] = v; sent[i] = 1; } } }
}

/* ---- tests ---- */
static int checks, failures;
void gc_check_(int ok, const char *file, int line, const char *fmt, ...) {
	char b[160]; va_list a; va_start(a, fmt); vsnprintf(b, sizeof b, fmt, a); va_end(a);
	checks++; failures += !ok; printf("@gc check %s %s:%d %s\n", ok ? "ok" : "FAIL", file, line, b);
}
void gc_done(void) { printf("@gc done %d %d\n", checks, failures); }
void gc_mark(const char *name) { printf("@gc mark %s\n", name); }

/* ---- profiler ---- */
#define EVENTS 16384
#define STACKS 4096
#define DEPTH 10
typedef struct { u32 t; char type; u8 id; u16 pad; u32 v; } ev_t;
static ev_t *ev; static vu32 nev; static u32 (*stk)[DEPTH]; static vu32 nstk;
static const char *names[256]; static u8 nnames = 1; static int left, lost, hz; static u32 draws, verts, lists, list_bytes; static syswd_t sampler;

u8 gc_zone_id(const char *n) {
	for (int i = 1; i < nnames; i++) if (names[i] == n || !strcmp(names[i], n)) return i;
	if (nnames == 255) return 255;
	names[nnames] = n; return nnames++;
}
static void push(char type, u8 id, u32 v) {
	if (!capturing) return;
	u32 l = IRQ_Disable(); if (nev < EVENTS) ev[nev++] = (ev_t){ (u32)gettime(), type, id, 0, v }; else lost++; IRQ_Restore(l);
}
void gc_event(char type, u8 id) { push(type, id, 0); }
void gc_count(const char *n, int v) { push('C', gc_zone_id(n), v); }
static void on_token(u16 t) { if ((t & 0xFF00) == 0x6C00) push('G', t & 0xFF, 0); }
void gc_gpu(const char *pass) { u8 id = gc_zone_id(pass); push('S', id, 0); if (capturing) GX_SetDrawSync(0x6C00 | id); }

void __real_GX_Begin(u8, u8, u16); void __real_GX_CallDispList(const void *, u32);
void __wrap_GX_Begin(u8 p, u8 f, u16 n) { draws++; verts += n; __real_GX_Begin(p, f, n); }
void __wrap_GX_CallDispList(const void *l, u32 n) { lists++; list_bytes += n; __real_GX_CallDispList(l, n); }

/* Every timer interrupt notes where the program was and who called it */
#define RAM(a) ((a) >= 0x80003000 && (a) < 0x81800000 && !((a) & 3))
void __real_c_decrementer_handler(frame_context *);
void __wrap_c_decrementer_handler(frame_context *c) {
	gcdev_pc = c->srr0;
	static u64 due; u64 now = gettime();                                                     /* other timers fire this too, so keep to our own rate */
	if (capturing && hz && nstk < STACKS && now >= due) {
		due = now + TB_TIMER_CLOCK * 900 / hz;
		u32 *s = stk[nstk++]; int d = 0; s[d++] = c->srr0; s[d++] = c->lr;
		for (u32 sp = c->gpr[1]; d < DEPTH && RAM(sp); ) { u32 up = *(u32 *)sp; if (!RAM(up) || up <= sp) break; u32 ra = *(u32 *)(up + 4); if (!RAM(ra)) break; s[d++] = ra; sp = up; }
		while (d < DEPTH) s[d++] = 0;
	}
	__real_c_decrementer_handler(c);
}
static void tick(syswd_t a, void *p) {}

static void dump(void) {
	static const char hex[] = "0123456789abcdef"; char b[200]; int n;
	printf("@gc perf begin %u %u %d\n", (unsigned)TB_TIMER_CLOCK, (unsigned)nev, lost);
	for (int i = 1; i < nnames; i++) printf("@gc name %d %s\n", i, names[i]);
	for (u32 i = 0; i < nev; ) { n = sprintf(b, "@gc e "); for (int k = 0; k < 8 && i < nev; k++, i++) n += sprintf(b + n, "%x%c%x,%x ", (unsigned)ev[i].t, ev[i].type, ev[i].id, (unsigned)ev[i].v); b[n++] = '\n'; b[n] = 0; fputs(b, stdout); }
	for (u32 i = 0; i < nstk; i++) { n = sprintf(b, "@gc s"); for (int k = 0; k < DEPTH && (k < 2 || stk[i][k]); k++) { b[n++] = ' '; for (int q = 28; q >= 0; q -= 4) b[n++] = hex[(stk[i][k] >> q) & 15]; } b[n++] = '\n'; b[n] = 0; fputs(b, stdout); }
	printf("@gc perf end\n"); fflush(stdout);
}
static int warm; static u8 ready;
void gc_frame(void) {
	if (!ready) { ready = 1; warm = gc_arg_int("warmup", 30); left = gc_arg_int("perf", 0); hz = gc_arg_int("hz", 1009); }
	if (left <= 0) return;
	if (warm > 0) { warm--; return; }
	if (!ev) {
		ev = malloc(EVENTS * sizeof *ev); stk = malloc(STACKS * sizeof *stk); if (!ev || !stk) { printf("@gc perf nomem\n"); left = 0; return; }
		GX_SetDrawSyncCallback(on_token); GX_SetGPMetric(GX_PERF0_XF_WAIT_OUT, GX_PERF1_CLOCKS); GX_ClearGPMetric(); GX_ClearPixMetric();
		if (hz) { struct timespec ts = { 0, 1000000000 / hz }; SYS_CreateAlarm(&sampler); SYS_SetPeriodicAlarm(sampler, &ts, &ts, tick, NULL); }
		capturing = 1; push('F', 0, 0); draws = verts = lists = list_bytes = 0; return;
	}
	u32 a, b, ti, to, bi, bo, ci, cc; GX_ReadGPMetric(&a, &b); GX_ReadPixMetric(&ti, &to, &bi, &bo, &ci, &cc); GX_ClearGPMetric(); GX_ClearPixMetric();
	gc_count("draws", draws); gc_count("vertices", verts); gc_count("display_lists", lists); gc_count("display_list_bytes", list_bytes); gc_count("pixels", ci); gc_count("copy_clocks", cc); gc_count("gp_clocks", b); gc_count("gp_xf_wait_out", a);
	draws = verts = lists = list_bytes = 0; push('F', 0, 0);
	if (--left == 0) { usleep(20000); capturing = 0; if (hz) SYS_CancelAlarm(sampler); dump(); }
}

/* ---- crashes: printing is not safe inside an exception, so leave the facts in memory, where the Mac can read them through Dolphin ---- */
vu32 gcdev_crash[16];                                                                           /* set, exception, pc, lr, address, then return addresses */
static void report_crash(void) {
	printf("@gc crash"); for (u32 i = 1; i < gcdev_crash[0]; i++) printf(" %x", (unsigned)gcdev_crash[i]);
	printf("\n"); fflush(stdout); send_shot(); usleep(500000); exit(0);
}
void __real_c_default_exceptionhandler(frame_context *, u32, u32);
void __wrap_c_default_exceptionhandler(frame_context *c, u32 dsisr, u32 dar) {
	int n = 1; gcdev_crash[n++] = c->nExcept; gcdev_crash[n++] = c->srr0; gcdev_crash[n++] = c->lr; gcdev_crash[n++] = dar;
	for (u32 sp = c->gpr[1]; n < 16 && RAM(sp); ) { u32 up = *(u32 *)sp; if (!RAM(up) || up <= sp) break; gcdev_crash[n++] = *(u32 *)(up + 4); sp = up; }
	gcdev_crash[0] = n;
	if (sock >= 0 && (c->srr1 & 0x8000)) {                                                      /* on the console link: resume the broken thread in a safe function that reports and leaves */
		static u8 stack[16384] __attribute__((aligned(32)));
		c->srr0 = (u32)report_crash; c->gpr[1] = (u32)(stack + sizeof stack - 64); *(vu32 *)c->gpr[1] = 0; return;
	}
	__exception_setreload(4);                                                                /* then back to the loader by itself. Not set earlier: gcdev watches this countdown to notice a crash */
	__real_c_default_exceptionhandler(c, dsisr, dar);
}

static void heartbeat(void) { static syswd_t a; struct timespec ts = { 0, 10000000 }; SYS_CreateAlarm(&a); SYS_SetPeriodicAlarm(a, &ts, &ts, tick, NULL); }

void gc_init(void) {
	const char *host = gc_arg("host");
	heartbeat();
	if (!host) { SYS_STDIO_Report(true); setvbuf(stdout, NULL, _IOLBF, 1024); printf("@gc hello dolphin\n"); return; }
	const char *own = gc_arg("ip"); char ip[16] = "", mask[16] = "255.255.255.0", gw[16] = ""; u64 t = gettime();
	if (own) { strcpy(ip, own); strcpy(gw, own); strcpy(strrchr(gw, '.'), ".1"); }                 /* the address Swiss just answered on, which saves asking the router again */
	if (if_config(ip, mask, gw, !own) < 0) return;                                           /* no network: run normally rather than hang */
	char h[64]; strcpy(h, host); char *port = strchr(h, ':'); if (port) *port++ = 0;
	struct sockaddr_in sa = { .sin_family = AF_INET, .sin_port = htons(port ? atoi(port) : 4300), .sin_addr.s_addr = inet_addr(h) };
	int s = net_socket(AF_INET, SOCK_STREAM, IPPROTO_IP); if (s < 0 || net_connect(s, (struct sockaddr *)&sa, sizeof sa) < 0) return;
	int on = 1; net_setsockopt(s, IPPROTO_TCP, TCP_NODELAY, &on, sizeof on);
	LWP_MutexInit(&tx, true); sock = s; devoptab_list[STD_OUT] = devoptab_list[STD_ERR] = &dev_net; setvbuf(stdout, NULL, _IOLBF, 1024);
	printf("@gc hello console %s %u\n", ip, (unsigned)ticks_to_millisecs(gettime() - t));
	static lwp_t a, b; LWP_CreateThread(&a, rx_thread, NULL, NULL, 16384, 70); LWP_CreateThread(&b, watch_thread, NULL, NULL, 16384, 69);
}
#endif
