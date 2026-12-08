"""Compare a saved pre-shift WTF-8 benchmark binary with the current one."""

import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=Path("bench/wtf8-results"))
    parser.add_argument("--mib", type=int, default=256)
    parser.add_argument("--runs", type=int, default=12)
    args = parser.parse_args()
    if args.mib <= 0 or args.runs <= 0:
        parser.error("mib and runs must be positive")
    root = Path(__file__).resolve().parent.parent
    current = root / "zig-out/bin/validate-bench"
    baseline = args.baseline.resolve()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    corpus_manifest = json.loads((root / "bench/corpus-manifest.json").read_text())
    paths = {language: root / "bench/data" / f"{language}.txt"
             for language in corpus_manifest["corpora"]}
    surrogate_path = root / "bench/data/surrogates.wtf8"
    pattern = "aéΣ한漢字🧌".encode() + bytes.fromhex("ed a0 80 20 ed bf bf 20")
    surrogate_path.write_bytes(pattern * 4096)
    paths["surrogates"] = surrogate_path
    workload = {}
    for language, path in paths.items():
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if language != "surrogates":
            assert digest == corpus_manifest["corpora"][language]["sha256"]
        iterations = (args.mib * 1024 * 1024 + len(content) - 1) // len(content)
        commands = [("old_wtf8", baseline, "wtf8"),
                    ("shift_wtf8", current, "wtf8"),
                    ("std_wtf8", current, "std_wtf8")]
        if language != "surrogates":
            commands.append(("shift_utf8", current, "unicoder"))
        command = ["hyperfine", "--shell=none", "--warmup", "3", "--runs", str(args.runs),
                   "--export-json", str(args.output_dir / f"{language}.json")]
        for name, binary, mode in commands:
            command += ["--command-name", name,
                        shlex.join([str(binary), mode, str(path), str(iterations)])]
        print(f"{language}: {iterations} passes over {len(content)} bytes", flush=True)
        subprocess.run(command, check=True)
        workload[language] = dict(sha256=digest, bytes_per_iteration=len(content),
                                  iterations=iterations, total_bytes=iterations * len(content))
    manifest = dict(mib=args.mib, runs=args.runs, warmup=3, workload=workload,
                    build="zig build bench -Doptimize=ReleaseFast (native)",
                    zig_version=subprocess.check_output(["zig", "version"], text=True).strip(),
                    hyperfine_version=subprocess.check_output(["hyperfine", "--version"], text=True).strip(),
                    baseline=str(baseline),
                    baseline_sha256=hashlib.sha256(baseline.read_bytes()).hexdigest(),
                    current_sha256=hashlib.sha256(current.read_bytes()).hexdigest())
    (args.output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
