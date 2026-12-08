"""Run equal-byte UTF-8 validation workloads through hyperfine."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mib", type=int, default=256)
    parser.add_argument("--runs", type=int, default=12)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--output-dir", type=Path, default=Path("bench/results"))
    parser.add_argument("--reverse", action="store_true")
    args = parser.parse_args()
    if args.mib <= 0 or args.runs <= 0 or args.warmup < 0:
        parser.error("mib/runs must be positive and warmup nonnegative")
    root = Path(__file__).resolve().parent.parent
    binary = root / "zig-out/bin/validate-bench"
    manifest = json.loads((root / "bench/corpus-manifest.json").read_text())
    args.output_dir.mkdir(parents=True, exist_ok=True)
    modes = ["unicoder", "std", "hoehrmann", "shift", "overhead"]
    languages = list(manifest["corpora"])
    if args.reverse:
        modes.reverse()
        languages.reverse()
    workload = {}
    for language in languages:
        corpus = manifest["corpora"][language]
        path = root / "bench/data" / f"{language}.txt"
        content = path.read_bytes()
        assert hashlib.sha256(content).hexdigest() == corpus["sha256"]
        iterations = (args.mib * 1024 * 1024 + len(content) - 1) // len(content)
        workload[language] = dict(iterations=iterations, bytes_per_iteration=len(content),
                                  total_bytes=iterations * len(content))
        command = ["hyperfine", "--shell=none", "--warmup", str(args.warmup),
                   "--runs", str(args.runs), "--export-json", str(args.output_dir / f"{language}.json")]
        for mode in modes:
            command += ["--command-name", mode,
                        shlex.join([str(binary), mode, str(path), str(iterations)])]
        print(f"{language}: {iterations} passes over {len(content)} bytes", flush=True)
        subprocess.run(command, check=True)
    metadata = dict(mib=args.mib, runs=args.runs, warmup=args.warmup,
                    reverse=args.reverse, workload=workload,
                    executable_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                    zig_version=subprocess.check_output(["zig", "version"], text=True).strip(),
                    hyperfine_version=subprocess.check_output(["hyperfine", "--version"], text=True).strip(),
                    build="zig build bench -Doptimize=ReleaseFast (native)")
    (args.output_dir / "workload.json").write_text(json.dumps(metadata, indent=2) + "\n")


if __name__ == "__main__":
    main()
