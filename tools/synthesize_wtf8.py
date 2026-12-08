"""Pack a WTF-8 shift DFA, adapting https://orlp.net/blog/utf8-dfa/.

Requires the z3-solver Python package (or Homebrew Z3's site-packages on
PYTHONPATH). Run with --output tools/wtf8-shift-dfa.json to synthesize;
--verify tools/wtf8-shift-dfa.json checks a saved model without importing Z3.
"""

import argparse
import json
from pathlib import Path
import time


STATES = "ACC SYNC 1/2 1/3 2/3 1/4 2/4 3/4 E0 F0 F4".split()
CONT = {"SYNC": "SYNC", "1/2": "ACC", "1/3": "2/3", "2/3": "ACC",
        "1/4": "2/4", "2/4": "3/4", "3/4": "ACC"}
CLASSES = {
    "00-7f": {"ACC": "ACC", "SYNC": "ACC"},
    "80-8f": {**CONT, "F4": "2/4"},
    "90-9f": {**CONT, "F0": "2/4"},
    "a0-bf": {**CONT, "E0": "2/3", "F0": "2/4"},
    "c0-c1 f5-ff": {},
    "c2-df": {"ACC": "1/2", "SYNC": "1/2"},
    "e0": {"ACC": "E0", "SYNC": "E0"},
    # WTF-8 allows ED A0..BF: no dedicated ED state or class.
    "e1-ef": {"ACC": "1/3", "SYNC": "1/3"},
    "f0": {"ACC": "F0", "SYNC": "F0"},
    "f1-f3": {"ACC": "1/4", "SYNC": "1/4"},
    "f4": {"ACC": "F4", "SYNC": "F4"},
}
PARTIAL = dict(zip(STATES, [0, 0, 1, 1, 2, 1, 2, 3, 1, 1, 1]))


def verify(result):
    """Exhaustively check finite transitions, masks, and synchronization."""
    offsets = result["offsets"]
    words = result["words"]
    assert set(offsets) == set(STATES)
    assert set(words) == set(CLASSES)
    valid = set(offsets.values())
    assert len(valid) == len(STATES) and all(0 <= s < 32 for s in valid)
    assert all(0 <= w < 2**32 for w in words.values())
    assert result["valid_mask"] == sum(1 << s for s in valid)
    assert 0 <= result["partial_mask"] < 2**32
    assert 0 <= result["partial_offset"] < 32
    for name, state in offsets.items():
        shift = (state + result["partial_offset"]) & 31
        assert (result["partial_mask"] >> shift) & 3 == PARTIAL[name]
    for cls, transitions in CLASSES.items():
        word = words[cls]
        for name, state in offsets.items():
            target = (word >> state) & 31
            if name in transitions:
                assert target == offsets[transitions[name]], (cls, name)
            else:
                assert target not in valid, (cls, name)
        for state in set(range(32)) - valid:
            assert (word >> state) & 31 not in valid, (cls, state)

    # All possible four-class overlaps, from every non-SYNC valid state.
    # Discard paths where the first stream rejects: it catches those errors.
    pairs = {(s, offsets["SYNC"]) for s in valid if s != offsets["SYNC"]}
    for _ in range(4):
        pairs = {((word >> a) & 31, (word >> b) & 31)
                 for a, b in pairs for word in words.values()
                 if (word >> a) & 31 in valid}
    assert all(a == b for a, b in pairs), pairs
    print(f"Verified {32 * len(CLASSES)} transitions, partial mask, "
          "and four-byte synchronization.", flush=True)


def synthesize(timeout, seed):
    from z3 import (BitVec, BitVecVal, Distinct, LShR, Not, Or, Solver,
                    ULT, get_version_string, sat)

    offsets = {s: BitVec(s, 32) for s in STATES}
    words = {c: BitVec(c, 32) for c in CLASSES}
    partial_mask = BitVec("partial_mask", 32)
    partial_offset = BitVec("partial_offset", 32)
    valid = lambda x: Or([x == o for o in offsets.values()])
    solver = Solver()
    solver.set(timeout=timeout * 1000, random_seed=seed)
    solver.add(*[ULT(o, 32) for o in offsets.values()])
    solver.add(Distinct(*offsets.values()))
    solver.add(ULT(partial_offset, 32))
    for name, offset in offsets.items():
        solver.add((LShR(partial_mask, (offset + partial_offset) & 31) & 3)
                   == PARTIAL[name])
    for cls, transitions in CLASSES.items():
        step = lambda o: LShR(words[cls], o) & 31
        for name in STATES:
            if name in transitions:
                solver.add(step(offsets[name]) == offsets[transitions[name]])
            else:
                solver.add(Not(valid(step(offsets[name]))))
        for error in range(32):
            error = BitVecVal(error, 32)
            solver.add(Or(valid(error), Not(valid(step(error)))))

    print(f"Z3 {get_version_string()}: packing {len(STATES)} states and "
          f"{len(CLASSES)} classes into 32-bit words (seed {seed})...", flush=True)
    start = time.monotonic()
    status = solver.check()
    seconds = time.monotonic() - start
    print(f"{status} after {seconds:.3f}s", flush=True)
    if status != sat:
        raise RuntimeError(f"No model: {status}; {solver.reason_unknown()}")
    model = solver.model()
    values = {name: model[offset].as_long() for name, offset in offsets.items()}
    return dict(source="https://orlp.net/blog/utf8-dfa/",
                z3_version=get_version_string(), seed=seed, solve_seconds=seconds,
                offsets=values,
                words={c: model[w].as_long() for c, w in words.items()},
                valid_mask=sum(1 << s for s in values.values()),
                partial_mask=model[partial_mask].as_long(),
                partial_offset=model[partial_offset].as_long())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("tools/wtf8-shift-dfa.json"))
    parser.add_argument("--verify", type=Path)
    parser.add_argument("--timeout", type=int, default=1800, help="Solver timeout in seconds")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.verify:
        verify(json.loads(args.verify.read_text()))
        return
    result = synthesize(args.timeout, args.seed)
    verify(result)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
