"""Keep Tk responsive while a single, exclusive document operation runs."""
import threading
import tkinter as tk
from concurrent.futures import Future
from tkinter import ttk


def run(studio, action):
    if studio.busy:
        raise RuntimeError('A document operation is already running.')
    root = studio.root
    studio.busy = True
    if studio.resize_callback is not None:
        root.after_cancel(studio.resize_callback)
        studio.resize_callback = None
    result = Future()
    completed = tk.BooleanVar(root, False)
    panel = None
    previous_grab = root.grab_current()

    def worker():
        try:
            value = action()
        except BaseException as error:
            result.set_exception(error)
        else:
            result.set_result(value)

    def poll():
        if result.done():
            completed.set(True)
        else:
            root.after(18, poll)

    def show_progress():
        nonlocal panel
        if result.done():
            return
        t = studio.t
        panel = tk.Toplevel(root)
        panel.withdraw()
        panel.title('WOLF PDF Studio')
        panel.transient(root)
        panel.protocol('WM_DELETE_WINDOW', lambda: None)
        panel.resizable(False, False)
        studio.window_chrome(panel)
        content = ttk.Frame(panel, padding=(22, 17))
        content.pack(fill='both', expand=True)
        ttk.Label(content, text=t('Spracúvam dokument…','Zpracovávám dokument…','Processing document…'),
                  style='Section.TLabel').pack(anchor='w')
        bar = ttk.Progressbar(content, mode='indeterminate', length=280)
        bar.pack(fill='x', pady=(14, 2))
        root.update_idletasks()
        x = root.winfo_rootx() + (root.winfo_width() - panel.winfo_reqwidth()) // 2
        y = root.winfo_rooty() + (root.winfo_height() - panel.winfo_reqheight()) // 2
        panel.geometry(f'+{max(x,0)}+{max(y,0)}')
        panel.deiconify()
        panel.grab_set()
        bar.start(16)

    root.configure(cursor='watch')
    starter = root.after(140, show_progress)
    try:
        threading.Thread(target=worker, name='wolf-document', daemon=True).start()
        poll()
        if not completed.get():
            root.wait_variable(completed)
        return result.result()
    finally:
        root.after_cancel(starter)
        if panel is not None:
            panel.destroy()
            if previous_grab and previous_grab.winfo_exists():
                previous_grab.grab_set()
        root.configure(cursor='')
        studio.busy = False
