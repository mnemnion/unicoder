# Z3-generated WTF-8 shift DFA

Z3 5.4.1 found a 32-bit packing in **79.241 seconds**, seed 0: 11 valid
states, 21 sticky error states, 11 byte classes, a 1 KiB byte table,
and a 32-bit partial-codepoint mask. Based on [orlp's automaton and generator](https://orlp.net/blog/utf8-dfa/),
with the ED restriction removed and the partial mask constrained alongside
transition packing. A second seed was stopped after the first succeeded.

The resulting validator uses the same two-stream, four-byte-overlap loop as
UTF-8. Both encodings share a comptime-specialized implementation. WTF-8
validation now reports the start of the malformed/truncated codepoint, matching
our UTF-8 path. Adjacent surrogate halves remain accepted, matching Zig's
codepoint-level WTF-8 contract.

## ReleaseFast benchmark

Native Apple M1 Max, Zig 0.17.1, hyperfine 2.0.0. Each process validates at least
256 MiB from an in-memory corpus; 3 warmups and 12 measured runs, no shell.
Numbers are wall-clock **mean ± sample standard deviation**, in milliseconds.
The five Wikipedia samples are unchanged from corpus-manifest.json.
The synthetic sample repeats mixed-width text plus separated high/low surrogate
codepoints (see ../run_wtf8.py). All 276 measured commands exited successfully.

| Sample | Old WTF-8 | Shift WTF-8 | std WTF-8 | Old / shift |
|---|---:|---:|---:|---:|
| en | 115.77 ± 10.34 | 68.02 ± 2.03 | 105.80 ± 3.81 | 1.70× |
| el | 323.05 ± 10.22 | 72.10 ± 6.52 | 775.17 ± 23.89 | 4.48× |
| ko | 259.86 ± 12.90 | 66.48 ± 2.39 | 300.05 ± 54.48 | 3.91× |
| zh-hant | 159.72 ± 8.76 | 67.53 ± 1.91 | 162.35 ± 9.19 | 2.37× |
| ja | 146.91 ± 3.82 | 67.21 ± 2.91 | 158.32 ± 8.83 | 2.19× |
| surrogates | 152.33 ± 3.63 | 68.94 ± 4.11 | 197.21 ± 5.45 | 2.21× |

Arithmetic mean of the five Wikipedia per-language speedups: **2.93×**.
The surrogate fixture is excluded from that average. UTF-8 shift validation
was also timed on the five ordinary text samples; throughput was similar.
Raw samples, commands, hashes, and corpus workloads are in the adjacent JSON
files. These are informal cache-resident benchmarks, not a broad performance
study; process startup and initial corpus validation are included.

The saved baseline is the pre-integration WTF-8 implementation from commit
79bb926b32629f6ae05c8b6b577a0b2667fbef6a, built with restored UTF-8 constants
and the added WTF-8 benchmark modes. Its hash is in manifest.json. The ignored
binary at bench/data/wtf8-old-bench must be retained or rebuilt to repeat the
old-versus-new comparison.

```sh
ZIG_GLOBAL_CACHE_DIR=/tmp/unicoder-zig-cache zig build bench -Doptimize=ReleaseFast
/Users/atman/deck/m/skills/.venv/bin/python bench/run_wtf8.py --baseline bench/data/wtf8-old-bench
```

## Correctness and synthesis

- Exhaustively checked all 352 encoded state/class transitions, including
  error closure, partial-byte counts, and synchronization after four bytes.
- Checked every actual Zig table entry and configuration constant against the
  saved, verified solver model.
- Tested every Unicode codepoint, all surrogate values at offsets 0–63,
  every one/two-byte input, every four-class combination at chunk boundaries,
  byte mutations, truncations, arbitrary cursor starts, and empty suffixes.
- Debug, ReleaseSafe, and ReleaseFast test suites pass; formatting, AST checks,
  and git diff whitespace checks pass.

The old WTF-8 byte table incorrectly relaxed E0 as well as ED, allowing overlong
three-byte sequences. Zig 0.17.1's wtf8ValidateSlice has the same mistake. The
std decoder rejects those sequences correctly, so the WTF-8 tests use a decoder
walk as the oracle. The shared decoding table now retains the E0 restriction;
this corrects decoding/counting as well as validation. A focused regression
was observed failing before that one-line fix and passing afterward.

The UTF-8 source in the starting commit was missing its opening constants and
helpers; these were restored from the credited article before the work above.

The generator and model are in ../../tools/synthesize_wtf8.py and
../../tools/wtf8-shift-dfa.json. Z3 is needed only to synthesize a new packing;
normal builds and saved-model verification do not need it.

```sh
PYTHONPATH=/opt/homebrew/opt/z3/lib/python3.15/site-packages /Users/atman/deck/m/skills/.venv/bin/python tools/synthesize_wtf8.py
/Users/atman/deck/m/skills/.venv/bin/python tools/synthesize_wtf8.py --verify tools/wtf8-shift-dfa.json
```
