"""Print preview using the dimensions of the printer selected in Windows."""
import tkinter as tk
from tkinter import messagebox as mb, ttk

from PIL import ImageOps, ImageTk

import engine as pdf
import winprint


def preview(studio, dc):
    t = studio.t
    title = t('Náhľad pred tlačou', 'Náhled před tiskem', 'Print preview')
    root = studio.root
    document = studio.document
    current = studio.active.index
    name = studio.active.name
    paper = winprint.Paper.from_dc(dc)
    window = tk.Toplevel(root)
    studio.window_chrome(window)
    window.title(title)
    window.transient(root)
    window.resizable(False, False)

    container = ttk.Frame(window, padding=16)
    container.pack(fill='both', expand=True)
    settings = ttk.Frame(container, padding=(0, 0, 18, 0))
    settings.grid(row=0, column=0, sticky='ns')
    view = ttk.Frame(container)
    view.grid(row=0, column=1, sticky='nsew')

    scope = tk.StringVar(window, 'all')
    first = tk.StringVar(window, str(current + 1))
    last = tk.StringVar(window, str(current + 1))
    copies = tk.StringVar(window, '1')
    fit = tk.BooleanVar(window, True)
    monochrome = tk.BooleanVar(window, False)
    position = 0
    picture = None
    page_label = tk.StringVar(window)
    clipping = tk.StringVar(window)
    progress = tk.StringVar(window)
    ttk.Label(settings, text=t('Strany', 'Stránky', 'Pages'), style='Brand.TLabel').pack(anchor='w')
    for label, value in [
        (t('Všetky strany', 'Všechny stránky', 'All pages'), 'all'),
        (t('Aktuálna strana', 'Aktuální stránka', 'Current page'), 'current'),
        (t('Rozsah strán', 'Rozsah stránek', 'Page range'), 'range'),
    ]:
        ttk.Radiobutton(settings, text=label, variable=scope, value=value).pack(anchor='w', pady=3)
    ranges = ttk.Frame(settings)
    ranges.pack(anchor='w', pady=(0, 12))
    start = ttk.Entry(ranges, textvariable=first, width=6)
    stop = ttk.Entry(ranges, textvariable=last, width=6)
    start.pack(side='left')
    ttk.Label(ranges, text=' – ').pack(side='left')
    stop.pack(side='left')
    ttk.Label(settings, text=t('Počet kópií', 'Počet kopií', 'Copies')).pack(anchor='w')
    ttk.Spinbox(settings, from_=1, to=999, textvariable=copies, width=7).pack(anchor='w', pady=(3, 12))
    for label, value in [
        (t('Prispôsobiť strane', 'Přizpůsobit stránce', 'Fit to page'), True),
        (t('Skutočná veľkosť', 'Skutečná velikost', 'Actual size'), False),
    ]:
        ttk.Radiobutton(settings, text=label, variable=fit, value=value).pack(anchor='w', pady=3)
    ttk.Checkbutton(settings, text=t('Čiernobielo', 'Černobíle', 'Black and white'),
                    variable=monochrome).pack(anchor='w', pady=(9, 0))

    canvas = tk.Canvas(view, width=380, height=390, background=studio.colors[0], highlightthickness=0)
    canvas.pack()
    navigation = ttk.Frame(view)
    navigation.pack(pady=(8, 0))
    ttk.Label(view, textvariable=clipping).pack()
    buttons = ttk.Frame(container)
    buttons.grid(row=1, column=0, columnspan=2, sticky='ew', pady=(10, 0))
    ttk.Label(buttons, textvariable=progress).pack(side='left')
    ttk.Button(buttons, text=t('Zrušiť', 'Zrušit', 'Cancel'), width=0, command=window.destroy).pack(side='right')

    def selected():
        return winprint.select_pages(scope.get(), current, len(document), first.get(), last.get())

    def draw(reset=False):
        nonlocal position, picture
        start.configure(state='normal' if scope.get() == 'range' else 'disabled')
        stop.configure(state='normal' if scope.get() == 'range' else 'disabled')
        canvas.delete('all')
        clipping.set('')
        try:
            pages = selected()
        except ValueError:
            page_label.set(t('Neplatný rozsah', 'Neplatný rozsah', 'Invalid range'))
            return
        position = min(position, len(pages) - 1)
        if reset:
            position = pages.index(current) if current in pages else 0
        index = pages[position]
        pw, ph = paper.width / paper.dpi_x, paper.height / paper.dpi_y
        px_per_inch = min(356 / pw, 368 / ph)
        sx, sy = px_per_inch / paper.dpi_x, px_per_inch / paper.dpi_y
        left, top = (380 - paper.width * sx) / 2, (390 - paper.height * sy) / 2
        canvas.create_rectangle(left, top, left + paper.width*sx, top + paper.height*sy,
                                fill='#e8eae8', outline='#9aa39d')
        mx, my = left + paper.left*sx, top + paper.top*sy
        mw, mh = max(1, round(paper.usable_width*sx)), max(1, round(paper.usable_height*sy))
        w, h = winprint.page_size(document, index)
        x, y, dw, dh = paper.placement(w, h, fit.get())
        dest = (x*sx, y*sy, (x+dw)*sx, (y+dh)*sy)
        # Render only the visible portion of an oversized page in actual-size mode.
        from PIL import Image
        with pdf.render(document, index, wanted=600) as image, Image.new('RGB', (mw, mh), 'white') as sheet:
            if monochrome.get():
                with ImageOps.grayscale(image) as gray:
                    image.paste(gray)
            x1, y1, x2, y2 = dest
            a, b, c, d = max(0, x1), max(0, y1), min(mw, x2), min(mh, y2)
            if a < c and b < d:
                crop = ((a-x1)*image.width/(x2-x1), (b-y1)*image.height/(y2-y1),
                        (c-x1)*image.width/(x2-x1), (d-y1)*image.height/(y2-y1))
                with image.resize((max(1, round(c-a)), max(1, round(d-b))),
                                  Image.Resampling.LANCZOS, box=crop) as resized:
                    sheet.paste(resized, (round(a), round(b)))
            picture = ImageTk.PhotoImage(sheet, master=window)
        canvas.create_image(mx, my, anchor='nw', image=picture)
        mm = f'{pw * 25.4:.0f} × {ph * 25.4:.0f} mm'
        page_label.set(f'{index+1} / {len(document)}   ·   {mm}')
        if x < -1 or y < -1:
            clipping.set(t('Obsah mimo tlačovej oblasti sa oreže.',
                           'Obsah mimo tiskovou oblast se ořízne.',
                           'Content outside the printable area will be clipped.'))

    def navigate(step):
        nonlocal position
        try:
            pages = selected()
        except ValueError:
            return
        position = min(max(0, position + step), len(pages)-1)
        draw()

    def print_now():
        try:
            pages = selected()
            quantity = int(copies.get())
            if not 1 <= quantity <= 999:
                raise ValueError
        except ValueError:
            mb.showerror(title, t('Zadaj platný rozsah a 1 až 999 kópií.',
                                  'Zadej platný rozsah a 1 až 999 kopií.',
                                  'Enter a valid range and 1 to 999 copies.'), parent=window)
            return
        def report(done, total):
            progress.set(f'{done} / {total}')
            window.update_idletasks()
        report(0, len(pages) * quantity)
        try:
            winprint.print_pages(dc, paper, document, pages, quantity, fit.get(), monochrome.get(),
                                 name, progress=report)
        except OSError as error:
            mb.showerror(title, t('Tlač zlyhala.', 'Tisk selhal.', 'Printing failed.')
                         + '\n\n' + str(error), parent=window)
        else:
            window.destroy()

    ttk.Button(buttons, text=t('Tlačiť', 'Tisknout', 'Print'), style='Primary.TButton', width=0,
               command=lambda: studio.safe(print_now)).pack(side='right', padx=8)
    ttk.Button(navigation, text='‹', width=3,
               command=lambda: studio.safe(lambda: navigate(-1))).pack(side='left')
    ttk.Label(navigation, textvariable=page_label, padding=(8, 0)).pack(side='left')
    ttk.Button(navigation, text='›', width=3,
               command=lambda: studio.safe(lambda: navigate(1))).pack(side='left')
    for variable in (scope, first, last):
        variable.trace_add('write', lambda *_: studio.safe(lambda: draw(reset=True)))
    for variable in (fit, monochrome):
        variable.trace_add('write', lambda *_: studio.safe(draw))
    window.bind('<Escape>', lambda _: window.destroy())
    window.grab_set()
    try:
        draw(reset=True)
        root.wait_window(window)
    finally:
        if window.winfo_exists():
            window.destroy()
