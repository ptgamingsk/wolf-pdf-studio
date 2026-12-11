"""Benchmark time from process creation to a mapped, painted home screen."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time


def baseline(worktree):
    app = worktree / 'app.py'
    source = app.read_text(encoding='utf-8')
    opening = '    if smoke:\n        BASE = Path(tempfile.mkdtemp'
    closing = '    studio = Studio(root)\n    if smoke:'
    if source.count(opening) != 1 or source.count(closing) != 1:
        raise RuntimeError('The 1.1.3 startup probe could not be inserted.')
    source = source.replace(opening, """    probe = os.environ.get('WOLF_STARTUP_PROBE')
    if smoke or probe:
        BASE = Path(tempfile.mkdtemp""")
    source = source.replace(closing, """    studio = Studio(root)
    if probe:
        from time import perf_counter
        root.update()
        Path(probe).write_text(str(perf_counter()), encoding='ascii')
        root.destroy()
        return
    if smoke:""")
    app.write_text(source, encoding='utf-8')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir',
                    '--windowed', '--name', 'WOLF-PDF-Studio', '--icon', 'assets/wolf.ico',
                    '--add-data', 'assets;assets', '--collect-all', 'tkinterdnd2',
                    '--collect-all', 'pypdfium2_raw', 'app.py'], check=True, cwd=worktree)
    return worktree / 'dist/WOLF-PDF-Studio/WOLF-PDF-Studio.exe'


def measure(executable, marker):
    marker.unlink(missing_ok=True)
    env = os.environ.copy()
    env['WOLF_STARTUP_PROBE'] = str(marker)
    start = time.perf_counter()
    subprocess.run([str(executable)], check=True, timeout=30, env=env)
    end = float(marker.read_text(encoding='ascii'))
    elapsed = end-start
    if not 0 < elapsed < 30:
        raise RuntimeError(f'Invalid QPC startup measurement: {elapsed}')
    return round(elapsed*1000, 1)


def main():
    current, output = (Path(path).resolve() for path in sys.argv[1:])
    with tempfile.TemporaryDirectory(prefix='wolf-startup-') as location:
        worktree = Path(location) / 'baseline'
        parent = 'ea9ea38fdc356984469db4c0af6b854c58f35706'
        subprocess.run(['git', 'worktree', 'add', '--detach', str(worktree), parent], check=True)
        try:
            old = baseline(worktree)
            samples = {'1.1.3': [], '1.1.4': []}
            executables = {'1.1.3': old, '1.1.4': current}
            for repetition in range(5):
                order = list(executables)
                if repetition % 2:
                    order.reverse()
                for version in order:
                    samples[version].append(measure(executables[version], Path(location) / 'ready.txt'))
            result = {
                'measurement': 'Windows process launch to mapped and event-queue-flushed home screen',
                'environment': 'Same Windows GitHub Actions runner; frozen x64 onedir builds; empty profile',
                'baseline_git_commit': parent,
                'samples_ms': samples,
                'median_ms': {version: round(statistics.median(times), 1) for version, times in samples.items()},
            }
            output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
            print(json.dumps(result))
        finally:
            subprocess.run(['git', 'worktree', 'remove', '--force', str(worktree)], check=True)


if __name__ == '__main__':
    main()
