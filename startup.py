"""Prepare the branded splash and present the finished main window."""
import tkinter as tk


def splash_screen(root, logo):
    splash = tk.Toplevel(root, bg='#101211')
    splash.withdraw()
    splash.overrideredirect(True)
    width, height = 420, 224
    left = (root.winfo_screenwidth() - width) // 2
    top = (root.winfo_screenheight() - height) // 2
    splash.geometry(f'{width}x{height}+{left}+{top}')
    canvas = tk.Canvas(splash, bg='#101211', highlightthickness=1, highlightbackground='#343e36')
    canvas.pack(fill='both', expand=True)
    splash.brand = tk.PhotoImage(master=splash, file=logo).subsample(6, 6)
    canvas.create_image(width//2, 65, image=splash.brand)
    canvas.create_text(width//2, 133, text='WOLF PDF Studio', fill='#f0f5f1',
                       font=('Segoe UI', 22, 'bold'))
    canvas.create_text(width//2, 174, text='WOLF EDITION', fill='#53FC18',
                       font=('Segoe UI', 10, 'bold'))
    canvas.create_line(50, height-23, width-50, height-23, width=2, fill='#53FC18', capstyle='round')
    splash.deiconify()
    root.update()
    return splash


def present(root, splash):
    # Windows must map the widgets to produce the first frame. Keep the main
    # window transparent through that mapping, then present it in one step.
    root.update_idletasks()
    root.attributes('-alpha', 0.0)
    root.deiconify()
    root.update()
    root.attributes('-alpha', 1.0)
    if splash:
        splash.destroy()
    root.update()
