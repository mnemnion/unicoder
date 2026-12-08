"""Reproduce runerip's embedded-text validation benchmark with current unicoder.

Run from any directory with the skills Python interpreter. Builds and temporary
source files stay in bench/data; ../runerip is read without modification.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=int, default=12)
    parser.add_argument('--runerip', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    runerip = (args.runerip or root.parent / 'runerip').resolve()
    data = root / 'bench/data/runerip'
    results = root / 'bench/runerip-results'
    data.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    corpus = (runerip / 'demo/utf-8-demo.txt').read_bytes()
    (data / 'utf-8-demo.txt').write_bytes(corpus)
    original = (runerip / 'demo/runerip_validate.zig').read_text()
    current = original.replace('@import("runerip")', '@import("unicoder")').replace(
        'const runerip =', 'const unicoder =').replace('runerip.validateRuneSlice', 'unicoder.utf8.validate')
    (data / 'unicoder_validate.zig').write_text(current)
    sources = {
        'runerip': runerip / 'demo/runerip_validate.zig',
        'std': runerip / 'demo/standard_validate.zig',
        'unicoder': data / 'unicoder_validate.zig',
    }
    modules = {'runerip': runerip / 'src/runerip.zig', 'unicoder': root / 'src/unicoder.zig'}
    env = dict(os.environ, ZIG_GLOBAL_CACHE_DIR='/tmp/unicoder-zig-cache')
    binaries = {}
    build_commands = []
    for count in (10000, 20000):
        for name, source in sources.items():
            if count == 20000:
                content = source.read_text()
                assert '0..10000' in content
                source = data / f'{name}_validate_20000.zig'
                source.write_text(content.replace('0..10000', '0..20000'))
            binary = data / f'{name}-{count}'
            command = ['zig', 'build-exe', '-OReleaseFast']
            if name in modules:
                command += ['--dep', name]
            command += [f'-Mroot={source}']
            if name in modules:
                command += ['-OReleaseFast', f'-M{name}={modules[name]}']
            command += ['--cache-dir', str(root / '.zig-cache'), f'-femit-bin={binary}']
            print(f'Building {name}, {count} passes', flush=True)
            subprocess.run(command, env=env, check=True)
            output = subprocess.run([str(binary)], capture_output=True, text=True, check=True)
            assert output.stderr == 'validated: true\n', output
            binaries[name, count] = binary
            build_commands.append(command)
    for count in (10000, 20000):
        command = ['hyperfine', '--warmup', '5', '--shell=none', '--runs', str(args.runs),
                   '--export-json', str(results / f'{count}.json')]
        names = ('runerip', 'std', 'unicoder') if count == 10000 else ('unicoder', 'std', 'runerip')
        for name in names:
            command += ['--command-name', name, shlex.join([str(binaries[name, count])])]
        print(f'Benchmarking {count} passes', flush=True)
        subprocess.run(command, check=True)
    manifest = dict(corpus_path=str(runerip / 'demo/utf-8-demo.txt'),
                    corpus_bytes=len(corpus), corpus_sha256=hashlib.sha256(corpus).hexdigest(),
                    runerip_commit=subprocess.check_output(['git', '-C', str(runerip), 'rev-parse', 'HEAD'], text=True).strip(),
                    zig_version=subprocess.check_output(['zig', 'version'], text=True).strip(),
                    hyperfine_version=subprocess.check_output(['hyperfine', '--version'], text=True).strip(),
                    optimization='ReleaseFast', target='native', warmup=5, runs=args.runs,
                    build_commands=build_commands,
                    binary_sha256={f'{name}-{count}': hashlib.sha256(path.read_bytes()).hexdigest()
                                   for (name, count), path in binaries.items()})
    (results / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
