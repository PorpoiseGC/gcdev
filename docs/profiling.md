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

## Reading the numbers

- **GPU passes that finish together share one line**, such as "cube + copy". The graphics chip reports them with a single interrupt, so they cannot be told apart.
- **The profiler looks at the program about 1,000 times a second.** A function with 20 samples is noise; record more frames.
- **Cost**: 0.2% in Dolphin. Not yet measured on the console.
- Zones work on one thread only.

## Limits

`gcdev limits --console` measures fill rate, triangles, copies, caches, memory, paired singles and audio memory transfers. It writes a table in `limits/.gcdev/limits-console.md`. Compare a pass with it to see how close to the hardware you are.
