"""Temporary instrumentation inserted identically into both frozen builds."""
import json
import os
import sys
import time
from pathlib import Path

POINTS = []
TARGET = os.environ.get('WOLF_STARTUP_PROBE')


def mark(label):
    if TARGET:
        POINTS.append((label, time.perf_counter()))


def finish(root, studio, asynchronous=False, attempts=0):
    # Wait for window-manager mapping before dispatching a queued command.
    from tkinter import ttk

    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)

    source = next((widget for widget in descendants(studio.home_content)
                   if isinstance(widget, ttk.Button) and widget.winfo_viewable()
                   and 'Otvoriť PDF' in widget.cget('text')), None)
    visible = root.state() == 'normal' and float(root.attributes('-alpha')) > .99
    if source is None or not visible:
        if asynchronous and attempts < 100:
            root.after(10, lambda: finish(root, studio, True, attempts+1))
            return
        Path(TARGET).write_text(json.dumps({'error': 'Home button not mapped',
            'state': root.state(), 'alpha': root.attributes('-alpha'), 'points': POINTS}), encoding='utf-8')
        root.destroy()
        return

    def accepted():
        mark('input accepted')
        Path(TARGET).write_text(json.dumps({
            'points': POINTS,
            'pdf_engine_loaded': 'engine' in sys.modules,
            'crypto_loaded': 'cryptography' in sys.modules,
        }), encoding='utf-8')
        if asynchronous:
            root.after_idle(root.destroy)

    source.configure(command=accepted)
    root.after(0, source.invoke)
    if not asynchronous:
        root.update()
        assert POINTS[-1][0] == 'input accepted'
