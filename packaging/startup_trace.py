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


def finish(root, studio):
    # An actual mapped item must accept a queued Tk event and dispatch its
    # command. Substitute a harmless callback for the native file picker.
    from tkinter import ttk

    def descendants(widget):
        for child in widget.winfo_children():
            yield child
            yield from descendants(child)

    source = next(widget for widget in descendants(studio.home_content)
                  if isinstance(widget, ttk.Button) and widget.winfo_viewable()
                  and 'Otvoriť PDF' in widget.cget('text'))
    assert root.state() == 'normal' and float(root.attributes('-alpha')) > .99
    source.configure(command=lambda: mark('input accepted'))
    source.bind('<<StartupProbe>>', lambda _: source.invoke())
    source.event_generate('<<StartupProbe>>', when='tail')
    root.update()
    assert POINTS[-1][0] == 'input accepted'
    Path(TARGET).write_text(json.dumps({
        'points': POINTS,
        'pdf_engine_loaded': 'engine' in sys.modules,
        'crypto_loaded': 'cryptography' in sys.modules,
    }), encoding='utf-8')
