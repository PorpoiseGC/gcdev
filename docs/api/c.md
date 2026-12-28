<!-- Made by tools/api_docs.py from the code. Change the comments there, and not this file. -->

# Functions for C

What your program can call after `#include "gcdev.h"`. In a release build all of it disappears. [The runtime](../projects.md#the-runtime) shows it in use.

From [`lib/gcdev.h`](../../lib/gcdev.h).

## Start

### `gc_init`

Call first in main, before anything prints.

```c
void gc_init(void);
```

### `gc_arg`

A setting passed by the gcdev command, or NULL.

```c
const char *gc_arg(const char *key);
```

### `gc_arg_int`

For example gc_arg_int("scene", 0) or gc_arg_int("seed", 1).

```c
int gc_arg_int(const char *key, int fallback);
```

## Tell a flow

### `gc_mark`

A named moment a flow can wait for.

```c
void gc_mark(const char *name);
```

## Check

### `GC_CHECK`

Part of a self-test: the condition must be true. The message is written as for printf.

```c
GC_CHECK(cond, ...)
```

### `gc_done`

End of a self-test: prints the verdict.

```c
void gc_done(void);
```

## Measure

### `gc_frame`

Once per frame, after the display copy has been queued and before waiting.

```c
void gc_frame(void);
```

### `GC_ZONE`

Times the rest of the enclosing block. Zones nest. One thread only.

```c
GC_ZONE(name)
```

### `gc_gpu`

Everything drawn since the last call is this pass; uses GX draw sync tokens 0x6C00 to 0x6CFF.

```c
void gc_gpu(const char *pass);
```

### `gc_count`

A number of your own, recorded per frame.

```c
void gc_count(const char *name, int value);
```
