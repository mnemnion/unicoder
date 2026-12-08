# UTF-8 shift DFA experiment

Implementation: [orlp's A Better UTF-8 Automaton](https://orlp.net/blog/utf8-dfa/),
ported to `src/shift_dfa.zig`. This retains the 1 KiB shift table, two overlapping
streams (18 transitions each, advancing 32 bytes), rejected-chunk replay, and
valid-prefix error position. No ASCII fast path was added. These measurements
compare the previous unicoder validator with the shift DFA, before integration.
UTF-8 validation now uses the shift DFA, including its natural error position:
the start of the first malformed or truncated codepoint. The `shift_dfa` build
module is also available directly.

## Results

The shift DFA wins on all five corpora. The table uses the **median of 12 runs**,
with 3 warmups and approximately **512 MiB validated per process**. This second
pass reversed both language and implementation order and doubled the work of the
initial pass. Timings include process overhead; throughput uses decimal GB/s.

| Language | Corpus bytes | ASCII bytes | Shift GB/s | Faster than unicoder | Faster than std | Faster than minimal Höhrmann |
|---|---:|---:|---:|---:|---:|---:|
| English | 106,820 | 99.6% | 4.51 | 1.55× | 1.52× | 7.17× |
| Greek | 126,113 | 11.2% | 4.46 | 4.68× | 11.52× | 7.11× |
| Korean | 51,338 | 12.6% | 3.87 | 3.41× | 3.48× | 6.34× |
| Traditional Chinese | 95,765 | 3.9% | 4.18 | 2.35× | 2.48× | 7.11× |
| Japanese | 116,250 | 2.1% | 4.01 | 2.11× | 2.31× | 6.96× |

Mean ± sample standard deviation, milliseconds, from the same second pass:

| Language | Shift | unicoder | std | Minimal Höhrmann | Overhead |
|---|---:|---:|---:|---:|---:|
| English | 119.0 ± 1.1 | 184.3 ± 1.3 | 181.9 ± 2.3 | 853.9 ± 6.0 | 2.8 ± 0.7 |
| Greek | 120.4 ± 1.0 | 564.6 ± 6.5 | 1386.9 ± 5.7 | 859.9 ± 12.4 | 2.8 ± 0.3 |
| Korean | 156.3 ± 51.8 | 472.1 ± 5.3 | 490.7 ± 22.0 | 876.5 ± 12.9 | 3.9 ± 1.3 |
| Traditional Chinese | 129.0 ± 3.4 | 303.3 ± 4.6 | 320.3 ± 13.1 | 915.7 ± 16.0 | 4.0 ± 0.9 |
| Japanese | 133.2 ± 4.9 | 286.0 ± 12.5 | 314.9 ± 14.5 | 934.3 ± 21.0 | 4.7 ± 2.6 |

The initial 256 MiB pass is preserved in `results/`; the longer reverse pass
is in `results-reverse/`. Both include every sample, and each `workload.json`
records repetitions and the executable hash. Korean shift timings had substantial
outliers in both passes (first-pass mean 144.3 ± 65.1 ms; second-pass mean
156.3 ± 51.8 ms for twice the work). Medians are used consistently across all
rows to reduce the impact of these outliers, not to claim a noise-free machine.
Using second-pass means instead still gives a Korean win of about 3.0× versus
unicoder. First-pass mean speedups versus unicoder were 1.51× English, 4.65×
Greek, 1.64× Korean, 2.37× Chinese, and 2.22× Japanese.

English is 99.6% ASCII by byte, but its first non-ASCII byte occurs at offset
1565. Zig std only vector-skips an initial ASCII prefix, so this is not an
ASCII-only fast-path benchmark. The result supports trying this DFA for bulk
UTF-8 validation here; it does not establish a universal replacement for tiny
strings, ASCII-only input, cursor semantics, or other architectures. simdutf
was not measured. The blog's minimal-DFA comparison is much closer to the
6.3–7.2× column than to the gains over unicoder's already optimized validator.

## Method

- Apple M1 Max, arm64, 10 CPU cores; macOS 27.0.1 (26A434).
- Zig 0.17.1, native target, ReleaseFast; hyperfine 2.0.0, `--shell=none`.
- English, Greek, Korean, Traditional Chinese, Japanese Wikipedia editions of
  **Earth** and **Cat**, one revision each. The skill's DYK picker failed, so these
  broadly translated topics were selected explicitly. A third topic (Computer)
  was rate-limited and excluded from every language.
- The wikipedia-corpus-fetch skill downloaded revisions and generated `.wiki`
  fixtures. MediaWiki rendered each pinned revision; paragraph text was extracted,
  superscript contents (including references) removed, and whitespace normalized.
  Chinese was rendered with `variant=zh-hant`, with `lang="zh-Hant"` verified.
- `corpus-manifest.json` records revision IDs, source URLs, content SHA-256 hashes,
  byte counts and character widths. Downloaded material is in ignored `bench/data/`.
  Raw wiki bundles, fixtures and rendered HTML are retained there.
- Each process reads its corpus once, checks validity, then repeatedly validates
  the same buffer. The dispatch is outside the loop. Volatile slice loads and
  out-of-line calls prevent loop hoisting; the generated ARM64 assembly was checked.
- All implementations scan the same number of bytes for a given language. The
  `overhead` command includes startup, file reading, one std validation, and the
  repeat loop, without repeated validation. Timings are not overhead-subtracted.
- These are cache-resident, valid-text throughput measurements, not streaming I/O,
  tiny-string latency, or invalid-input performance. Corpus byte sizes differ, so
  repetitions are chosen to give each language approximately the same work.
- `hoehrmann` is a minimal byte-at-a-time implementation using this repository's
  existing UTF-8 DFA tables, not a separate C implementation or simdutf comparison.

## Reproduce

The commands below benchmark the current implementation. After integration,
`unicoder` and `shift` both use the shift DFA; the archived results above retain
the pre-integration comparison and executable hashes.

```sh
ZIG_GLOBAL_CACHE_DIR=/tmp/unicoder-zig-cache zig build bench -Doptimize=ReleaseFast
~/deck/m/skills/.venv/bin/python bench/fetch_corpus.py
~/deck/m/skills/.venv/bin/python bench/run.py
~/deck/m/skills/.venv/bin/python bench/run.py --mib 512 --runs 12 --warmup 3 --reverse --output-dir bench/results-reverse
```

Fetching from scratch selects the latest revision at fetch time; keep the cached
`bench/data/raw/` files to reproduce the exact archived sample. Corpus hashes
are verified before benchmarking. Wikipedia text remains subject to its
[attribution and share-alike terms](https://en.wikipedia.org/wiki/Wikipedia:Copyrights).

## Correctness

The new tests compare prefix positions with a std-based decoder oracle and boolean
results with `std.unicode.utf8ValidateSlice`: every Unicode scalar and its truncated
prefixes; every one- and two-byte input; all four-byte transition-class combinations
at six positions spanning synchronization/chunk boundaries; every one-byte mutation
and truncation of repeated mixed-width text. Existing tests are included.

`validUpTo` and UTF-8 `validateCursor` now both report the start of a malformed
or truncated codepoint. This intentionally changes the previous UTF-8 validation
cursor behavior, which reported the rejected byte for non-truncated sequences.
WTF-8 validation and decoding retain their existing cursor behavior.

Validation completed: all 93 tests pass in Debug, ReleaseSafe, and ReleaseFast
(including cached unchanged test suites). Formatting checks, `zig ast-check` on
changed Zig files, and `git diff --check` pass. The ReleaseFast benchmark completed
both passes with zero validator disagreements.
