<!-- Made by tools/api_docs.py from the code. Change the comments there, and not this file. -->

# Flow functions

What a [flow](../flows.md) can do with `gc`.

From [`gcdev/session.py`](../../gcdev/session.py).

## Say what happens

### `step`

Starts a step. Its title is in the report, and is the caption in the video.

```python
gc.step(title)
```

### `expect`

Fails the flow with this message, unless `ok` is true.

```python
gc.expect(ok, message)
```

## The controller

### `press`

Presses a button for `hold` seconds, and lets go.

```python
gc.press(button, hold=0.1)
```

### `hold`

Presses a button and keeps it down: A B X Y Z START L R D_UP D_DOWN D_LEFT D_RIGHT.

```python
gc.hold(button)
```

### `release`

Lets go of a button.

```python
gc.release(button)
```

### `stick`

Moves the stick, from -1 to 1 each way; up is positive. `which='C'` is the C-stick.

```python
gc.stick(x, y, which='MAIN')
```

### `trigger`

Pulls the trigger 'L' or 'R', from 0 to 1. A real one also clicks at the end, so `hold('L')` too if that matters.

```python
gc.trigger(which, amount)
```

## Wait

### `wait_mark`

Waits until the program calls `gc_mark(name)`.

```python
gc.wait_mark(name, timeout=20)
```

### `wait_log`

Waits for program output after the last match, so an old line never satisfies a new wait.

```python
gc.wait_log(pattern, timeout=15)
```

### `wait_value`

Waits until a watched variable has this value, or until `test(value)` is true. Returns the value.

```python
gc.wait_value(name, test, kind='u32', timeout=10)
```

### `until`

Waits until `test()` gives something true, and returns it. `what` says in the error what was missing.

```python
gc.until(what, test, timeout=15)
```

### `wait`

Lets time pass. Prefer to wait for a mark, a line or a value.

```python
gc.wait(seconds)
```

## Look

### `value`

The live value of a global or static 32-bit variable: u32, s32 or f32.

```python
gc.value(name, kind='u32')
```

### `shot`

Takes a picture.

```python
gc.shot(name, force=False)
```

### `match`

The screen must look like the approved picture. `tolerance` is the share of pixels that may differ; `ignore` lists (x, y, width, height) areas such as a clock. The flow goes on either way, so one run collects every difference.

```python
gc.match(name, tolerance=0.0005, ignore=(), timeout=4)
```

### `colors`

How many colours the last picture has. One means a blank screen.

```python
gc.colors()
```

## Tests of the program itself

### `self_test`

For a program that checks itself with GC_CHECK and ends with gc_done().

```python
gc.self_test(timeout=60)
```

### `expect_crash`

For testing crash reports: waits for a crash in this function, then carries on as a pass.

```python
gc.expect_crash(function, timeout=10)
```
