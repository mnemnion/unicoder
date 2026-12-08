# Original runerip text: 10,000 validation passes

Measured on the Apple M1 Max (arm64), macOS 27.0.1, Zig 0.17.1, native
ReleaseFast, hyperfine 2.0.0. All three implementations were freshly compiled
with the same compiler and optimization mode.

The input is the exact 14,643-byte `../runerip/demo/utf-8-demo.txt`:
Markus Kuhn’s UTF-8 sample text (2002-07-25, CC BY, as credited in the file).
Its SHA-256 is `b73f1f43d134fbec136f9d9b273164d26a227b92f544703e3c0eecdda249248b`.
The `src/` copy in runerip has the same hash.

The original runerip and standard validator demo files were built directly,
without editing runerip. The unicoder demo uses the same source with only the
module binding and validator call changed to `unicoder.utf8.validate`.
Each embeds the text with `@embedFile`, performs the original 10,000-iteration
`is_valid = is_valid and validate(demo_txt)` loop, prints `validated: true`,
and exits. No runtime file read, volatile load, or forced non-inlining was added.
Each process nominally validates 146,430,000 bytes.

Hyperfine used `--warmup 5 --shell=none --runs 12`. The README used three
measurements historically; this run keeps the same per-process workload and
warmup settings but takes twelve measurements. No samples were discarded.

| Validator | Mean ± standard deviation | Median | Throughput from mean |
|---|---:|---:|---:|
| Zig std.unicode | 116.82 ± 1.18 ms | 117.20 ms | 1.25 GB/s |
| Original runerip | 75.58 ± 1.27 ms | 75.05 ms | 1.94 GB/s |
| Current unicoder (shift DFA) | 36.40 ± 0.93 ms | 36.45 ms | 4.02 GB/s |

New unicoder is **2.08× faster than runerip** and
**3.21× faster than Zig std**, using mean wall times.

## Loop-work check

A separate 20,000-iteration build changed only the loop bound. Its benchmarks
ran in reverse implementation order. This also guards against accidentally
timing a single validation hoisted out of the loop.

| Validator | 10,000 passes | 20,000 passes | Time ratio |
|---|---:|---:|---:|
| Zig std.unicode | 116.82 ms | 230.55 ms | 1.97× |
| Original runerip | 75.58 ms | 147.27 ms | 1.95× |
| Current unicoder (shift DFA) | 36.40 ms | 69.12 ms | 1.90× |

The generated ARM64 assembly for unicoder also contains the 10,000-count
outer loop (`0x2710`) around the inlined shift-DFA scan. All six binaries
printed `validated: true` in the preflight check; all 72 measured executions
exited successfully. Timings include process startup and printing, and are not
overhead-subtracted.

The historical runerip README reported 73.7 ms for runerip and 111.3 ms for
std on an M1 Max running Sonoma. The current rerun is close, but uses the
current compiler and OS; the head-to-head ratios above compare this run’s
measurements with one another.

## Reproduce

```sh
~/deck/m/skills/.venv/bin/python bench/run_runerip.py
```

Use `--runerip /path/to/runerip` if the checkout is elsewhere. Generated
sources, binaries, the copied corpus, and inspected assembly live in ignored
`bench/data/runerip/`. Raw hyperfine results and build/provenance metadata are
saved here as `10000.json`, `20000.json`, and `manifest.json`.
