/* The small program a GameCube disc starts with. The console loads it to 0x81200000, asks it where the three functions below are, and calls `next` until it returns 0. Each call names a piece of the disc and where it goes in memory. Written for gcdev from the documented interface. */
typedef unsigned int u32;
typedef unsigned char u8;
#define ALIGN32 __attribute__((aligned(32)))

static u32 disc[0x440 / 4] ALIGN32;   /* the disc's header */
static u32 dol[0x100 / 4] ALIGN32;    /* the program's header: 18 file offsets, 18 addresses, 18 sizes, then BSS and the entry point */
static int step;
#define FILE_AT(i) dol[i]
#define ADDRESS(i) dol[18 + (i)]
#define SIZE(i)    dol[36 + (i)]
#define ENTRY      dol[0xE0 / 4]
#define UP32(x)    (((x) + 31) & ~31u)
#define LOW(a)     (*(volatile u32 *)(0x80000000 + (a)))

static void init(void (*report)(const char *, ...)) { step = 0; }

static int next(void **to, int *size, int *from) {
	if (step == 0) { *to = disc; *size = sizeof disc; *from = 0; step = 1; return 1; }
	if (step == 1) { *to = dol; *size = sizeof dol; *from = (int)disc[0x420 / 4]; step = 2; return 1; }
	while (step - 2 < 18) {
		int i = step++ - 2;
		if (!SIZE(i)) continue;
		*to = (void *)ADDRESS(i); *size = (int)UP32(SIZE(i)); *from = (int)(disc[0x420 / 4] + FILE_AT(i)); return 1;
	}
	if (step == 20) {                    /* the list of files goes to the top of memory, where programs expect it */
		u32 most = UP32(disc[0x42C / 4]), at = 0x81800000 - most;
		LOW(0x34) = at; LOW(0x38) = at; LOW(0x3C) = most; step = 21;
		*to = (void *)at; *size = (int)UP32(disc[0x428 / 4]); *from = (int)disc[0x424 / 4]; return 1;
	}
	return 0;
}

static void *finish(void) {
	for (int i = 0; i < 7; i++) if (SIZE(i)) for (u32 a = ADDRESS(i) & ~31u; a < ADDRESS(i) + SIZE(i); a += 32) asm volatile("icbi 0,%0" :: "r"(a));   /* the CPU must not run old instructions it still has in its cache */
	asm volatile("sync; isync");
	return (void *)ENTRY;
}

__attribute__((section(".text.first"))) void start(void **a, void **b, void **c) { *a = init; *b = next; *c = finish; }
