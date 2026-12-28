# Profiling

`gcdev perf` records 240 frames and reports zones, GPU passes, counts, the hottest functions, and the budget. It also writes `timeline.json` (open it at ui.perfetto.dev) and `flame.svg`. Add `--console` for real times.

```sh
gcdev perf boss --console --save     # scene=boss, kept as the baseline
gcdev perf boss --console            # later: shows what moved by 2% or more
gcdev perf --flow controls           # play a flow while recording
```

`scene` is passed to the program as a setting, so the program decides what each scene shows.

## Budgets

```toml
[budget.boss]
frame_ms_p99 = 16.7
long_frames = 0
"cpu.logic" = 4.0         # a GC_ZONE, in ms
"gpu.shadows" = 2.5       # a gc_gpu pass, in ms
overdraw = 3.0            # screens' worth of pixels
draws = 300
vertices = 40000
```

In Dolphin only the counts are judged, and the times are listed as "needs a console". On the console everything is judged that can be measured there.

## Models in display lists

`vertices` counts what `GX_Begin` announces. A display list goes to the graphics chip without passing through it, so a scene made of display lists seems to have almost no vertices. `display_list_bytes` shows how much list data was sent. To budget the model itself, let the program add up what it draws and report it once a frame:

```c
gc_count("triangles", triangles);     /* then `triangles = 40000` under [budget.boss] */
```

Budget it for every view a person can reach, not only the first one. `console-explorer` looked fine at 19,500 triangles until someone zoomed in: that view needed 136,000, and no budget covered it. A small program on your own computer that walks round the scene and counts, such as `make count` there, finds the worst view. Count corners too, because the chip transforms and lights corners, not triangles.

## Reading the numbers

- **GPU passes that finish together share one line**, such as "cube + copy". The graphics chip reports them with a single interrupt, so they cannot be told apart.
- **The profiler looks at the program about 1,000 times a second.** A function with 20 samples is noise; record more frames.
- **Cost**: 0.2% in Dolphin. Not yet measured on the console.
- Zones work on one thread only.

## Limits

`gcdev limits --console` measures fill rate, triangles, copies, caches, memory, paired singles and audio memory transfers. It writes a table in `limits/.gcdev/limits-console.md`. Compare a pass with it to see how close to the hardware you are.
