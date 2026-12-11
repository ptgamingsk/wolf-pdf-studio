"""Profile and benchmark first and repeat starts of frozen Windows executables."""
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent.parent
BASELINE = 'cb5b446a4f417d972c35400729c95a8ad99d6b54'


def insert(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError(f'Could not place startup probe at {old!r}')
    return source.replace(old, new, 1)


def instrument(worktree):
    app = worktree / 'app.py'
    source = app.read_text(encoding='utf-8')
    source = insert(source, 'import json\n', '''from time import perf_counter as _startup_clock
_process_entry = _startup_clock()
import startup_trace
if startup_trace.TARGET:
    startup_trace.POINTS.insert(0, ('Python entry', _process_entry))
import json
''')
    source = insert(source, 'import tkinter as tk\n', "startup_trace.mark('standard library imported')\nimport tkinter as tk\n")
    marker = 'from PIL import ImageTk\n' if 'from PIL import ImageTk\n' in source.split('TITLE = ')[0] else 'import updates\n'
    source = insert(source, marker, "startup_trace.mark('Tkinter and Python support imports')\n" + marker)
    source = insert(source, 'TITLE = ', "startup_trace.mark('Pillow/theme and TkDND Python imports')\n\nTITLE = ")
    for line, label in [
        ('    root = Root()\n', 'profile filesystem and logging ready'),
        ('    splash = splash_screen(root, ASSETS / ', 'Tk and native TkDND initialized'),
        ('    studio = Studio(root)\n', 'splash submitted'),
        ('        self.parts()\n', 'profile read, base geometry and app icon'),
        ('        self.paint()\n        self.screen()\n        root.protocol', 'widget shells and theme catalog'),
        ('        self.screen()\n        root.protocol', 'theme styles and image tiles'),
        ("        root.protocol('WM_DELETE_WINDOW', self.exit)\n", 'home widgets and icons'),
        ('    present(root, splash)\n', 'bindings and native drop registration'),
    ]:
        indentation = ' ' * (len(line)-len(line.lstrip()))
        source = insert(source, line, indentation+f'startup_trace.mark({label!r})\n'+line)
    old = "        from time import perf_counter\n        Path(probe).write_text(str(perf_counter()), encoding='ascii')"
    if old in source:
        source = insert(source, old, "        startup_trace.mark('main frame presented')\n        startup_trace.finish(root, studio)")
    else:
        old = "            from time import perf_counter\n            Path(probe).write_text(str(perf_counter()), encoding='ascii')\n            root.destroy()"
        source = insert(source, old, "            startup_trace.mark('main frame presented')\n            startup_trace.finish(root, studio, asynchronous=True)")
    source = insert(source, '    root = Root()\n', '''    root = Root()
    if probe:
        def startup_callback_error(kind, error, trace):
            import traceback
            Path(probe).write_text(json.dumps({
                'error': ''.join(traceback.format_exception(kind, error, trace)),
                'points': startup_trace.POINTS,
            }), encoding='utf-8')
            root.destroy()
        root.report_callback_exception = startup_callback_error
''')
    app.write_text(source, encoding='utf-8')
    splash = worktree / 'startup.py'
    routine = splash.read_text(encoding='utf-8')
    routine = insert(routine, 'import tkinter as tk\n', 'import tkinter as tk\nimport startup_trace\n')
    if "    root.attributes('-alpha', 0.0)" in routine:
        routine = insert(routine, "    root.attributes('-alpha', 0.0)", "    startup_trace.mark('hidden layout settled')\n    root.attributes('-alpha', 0.0)")
        routine = insert(routine, "    root.attributes('-alpha', 1.0)", "    startup_trace.mark('transparent window mapped')\n    root.attributes('-alpha', 1.0)")
    else:
        routine = insert(routine, '    root.deiconify()\n', "    startup_trace.mark('hidden layout settled')\n    root.deiconify()\n")
        routine = insert(routine, '    root.after_idle(hide_splash)\n', "    startup_trace.mark('main window map requested')\n    root.after_idle(hide_splash)\n")
    splash.write_text(routine, encoding='utf-8')
    (worktree / 'startup_trace.py').write_bytes((ROOT / 'packaging/startup_trace.py').read_bytes())


def freeze(worktree):
    instrument(worktree)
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
    subprocess.run([str(executable)], check=True, timeout=35, env=env)
    data = json.loads(marker.read_text(encoding='utf-8'))
    if 'error' in data:
        raise RuntimeError(f'{executable}: {data}')
    stages = {}
    previous = start
    for name, value in data.pop('points'):
        stages[name] = round((value-previous)*1000, 1)
        previous = value
    assert 0 < previous-start < 30 and all(ms >= 0 for ms in stages.values())
    return {'usable_ms': round((previous-start)*1000, 1), 'stages_ms': stages, **data}


def main():
    output = Path(sys.argv[1]).resolve()
    baseline_only = '--baseline-only' in sys.argv
    with tempfile.TemporaryDirectory(prefix='wolf-profile-') as location:
        targets = {'1.1.4': BASELINE}
        if not baseline_only:
            targets['1.1.5'] = 'HEAD'
        worktrees = []
        try:
            executables = {}
            for version, revision in targets.items():
                worktree = Path(location) / version
                subprocess.run(['git', 'worktree', 'add', '--detach', str(worktree), revision], check=True, cwd=ROOT)
                worktrees.append(worktree)
                executables[version] = freeze(worktree)
            samples = {version: [] for version in targets}
            for repetition in range(6):
                order = list(executables)
                if repetition % 2:
                    order.reverse()
                for version in order:
                    samples[version].append(measure(executables[version], Path(location) / 'timing.json'))
            summary = {}
            for version, items in samples.items():
                repeats = items[1:]
                summary[version] = {
                    'first_exe_launch_ms': items[0]['usable_ms'],
                    'repeat_median_ms': round(statistics.median(r['usable_ms'] for r in repeats), 1),
                    'repeat_stage_medians_ms': {
                        name: round(statistics.median(r['stages_ms'][name] for r in repeats), 1)
                        for name in items[0]['stages_ms']
                    },
                    'samples': items,
                }
            result = {
                'measurement': 'Frozen EXE launch to visible home screen accepting its first queued UI command',
                'environment': 'Same Windows x64 runner, empty profile; first executable launch, Windows disk cache not purged',
                'baseline': BASELINE,
                'versions': summary,
            }
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
            print(json.dumps({version:{k:v for k,v in data.items() if k!='samples'}
                              for version,data in summary.items()}))
        finally:
            for worktree in reversed(worktrees):
                subprocess.run(['git', 'worktree', 'remove', '--force', str(worktree)], check=True, cwd=ROOT)


if __name__ == '__main__':
    main()
