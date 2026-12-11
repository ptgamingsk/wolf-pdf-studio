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
    splash.brand = tk.PhotoImage(master=splash, file=logo)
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
    # Leave input dispatch to mainloop instead of synchronously draining
    # layout, paint and window-manager events with a nested update().
    root.update_idletasks()

    def hide_splash():
        if splash:
            splash.withdraw()
            root.after(250, splash.destroy)

    root.deiconify()
    root.after_idle(hide_splash)
