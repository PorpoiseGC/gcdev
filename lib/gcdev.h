/* gcdev: tests, profiling and remote control for a GameCube program. Everything here compiles to nothing unless GCDEV is defined. */
#ifndef GCDEV_H
#define GCDEV_H
#include <gccore.h>
#ifdef __cplusplus
extern "C" {
#endif
#ifdef GCDEV

void gc_init(void);                             /* call first in main, before anything prints */
const char *gc_arg(const char *key);            /* a setting passed by the gcdev command, or NULL */
int  gc_arg_int(const char *key, int fallback); /* for example gc_arg_int("scene", 0) or gc_arg_int("seed", 1) */
void gc_check_(int ok, const char *file, int line, const char *fmt, ...) __attribute__((format(printf, 4, 5)));
void gc_done(void);                             /* end of a self-test: prints the verdict */
void gc_mark(const char *name);                 /* a named moment a flow can wait for */

void gc_frame(void);                            /* once per frame, after the display copy has been queued and before waiting */
u8   gc_zone_id(const char *name);
void gc_event(char type, u8 id);
void gc_gpu(const char *pass);                  /* everything drawn since the last call is this pass; uses GX draw sync tokens 0x6C00 to 0x6CFF */
void gc_count(const char *name, int value);     /* a number of your own, recorded per frame */

static inline void gc_zone_end_(u8 *id) { gc_event('E', *id); }
#define GC_CAT2(a, b) a##b
#define GC_CAT(a, b) GC_CAT2(a, b)
/* Times the rest of the enclosing block. Zones nest. One thread only. */
#define GC_ZONE(name) static u8 GC_CAT(gc_zid_, __LINE__); if (!GC_CAT(gc_zid_, __LINE__)) GC_CAT(gc_zid_, __LINE__) = gc_zone_id(name); \
	u8 GC_CAT(gc_zone_, __LINE__) __attribute__((cleanup(gc_zone_end_))) = GC_CAT(gc_zid_, __LINE__); gc_event('B', GC_CAT(gc_zone_, __LINE__))
/* Part of a self-test: the condition must be true. The message is written as for printf. */
#define GC_CHECK(cond, ...) gc_check_(!!(cond), __FILE__, __LINE__, __VA_ARGS__)

#else
#define gc_init() ((void)0)
#define gc_arg(k) ((const char *)0)
#define gc_arg_int(k, f) (f)
#define gc_done() ((void)0)
#define gc_mark(n) ((void)0)
#define gc_frame() ((void)0)
#define gc_gpu(p) ((void)0)
#define gc_count(n, v) ((void)0)
#define GC_ZONE(name) ((void)0)
#define GC_CHECK(cond, ...) ((void)0)
#endif
#ifdef __cplusplus
}
#endif
#endif
