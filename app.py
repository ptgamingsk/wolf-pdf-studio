"""WOLF PDF Studio desktop entry point."""
import json
import logging
import os
import shutil
import sys
import tempfile
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog as fd, messagebox as mb, simpledialog as sd, ttk

from PIL import ImageTk
from pypdf.constants import UserAccessPermissions as Permissions
import engine as pdf
import updates
import winprint
from printpreview import preview
import premium

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    Root = TkinterDnD.Tk
except ImportError:
    Root = tk.Tk

TITLE = 'WOLF PDF Studio'
ASSETS = Path(__file__).parent / 'assets'
PORTABLE = Path(sys.executable).parent / 'portable.flag'
BASE = (PORTABLE.parent / 'data' if PORTABLE.is_file() else
        Path(os.environ.get('LOCALAPPDATA', Path.home() / '.local/share')) / 'WOLF PDF Studio')
CONFIG = BASE / 'settings.json'
PDF = [('PDF', '*.pdf')]
IMAGES = [('JPG / PNG', '*.jpg *.jpeg *.png')]


@dataclass
class Tab:
    name: str
    snapshots: list
    password: str = field(default='', repr=False)
    cursor: int = 0
    index: int = 0
    zoom: float = 1.0
    dirty: bool = False

    @property
    def path(self):
        return self.snapshots[self.cursor]


class Studio:
    def __init__(self, root):
        self.root = root
        root.title(f'{TITLE} {updates.VERSION}  ·  WOLF EDITION')
        width = min(1200, max(980, root.winfo_screenwidth() - 36))
        height = min(780, max(650, root.winfo_screenheight() - 90))
        root.geometry(f'{width}x{height}+12+12')
        root.minsize(980, 650)
        self.asset_dir = ASSETS
        self.logo = tk.PhotoImage(file=ASSETS / 'wolf.png').subsample(13, 13)
        root.iconphoto(True, self.logo)
        self.work = tempfile.TemporaryDirectory(prefix='wolf-pdf-')
        self.settings = {}
        if CONFIG.exists():
            try:
                self.settings = json.loads(CONFIG.read_text(encoding='utf-8'))
                if not isinstance(self.settings, dict):
                    self.settings = {}
            except (ValueError, OSError):
                logging.exception('Could not load settings')
        self.lang = self.settings.get('language', 0)
        if self.lang not in (0, 1, 2):
            self.lang = 0
        self.light = self.settings.get('light', False)
        self.recent = [p for p in self.settings.get('recent', []) if isinstance(p, str)][:12]
        self.tabs = {}
        self.active = None
        self.document = None
        self.configuring = False
        self.mark = None
        self.full = False
        self.updating = False
        self.update_status = None
        self.parts()
        self.paint()
        self.screen()
        root.protocol('WM_DELETE_WINDOW', self.exit)
        root.bind('<Control-o>', lambda _: self.safe(self.open_dialog))
        root.bind('<Control-s>', lambda _: self.safe(self.save_copy))
        root.bind('<Control-p>', lambda _: self.safe(self.print_pdf))
        root.bind('<Control-z>', lambda _: self.safe(lambda: self.history(-1)))
        root.bind('<Control-y>', lambda _: self.safe(lambda: self.history(1)))
        root.bind('<F11>', lambda _: self.fullscreen())
        root.bind('<Escape>', lambda _: self.escape())
        if hasattr(root, 'drop_target_register'):
            root.drop_target_register(DND_FILES)
            root.dnd_bind('<<Drop>>', self.drop_files)
        root.after(1400, lambda: self.check_updates(False))

    def t(self, sk, cs, en):
        return (sk, cs, en)[self.lang]

    def persist(self):
        temporary = CONFIG.with_suffix('.tmp')
        temporary.write_text(json.dumps({'language': self.lang, 'light': self.light,
                                         'recent': self.recent}, ensure_ascii=False),
                             encoding='utf-8')
        os.replace(temporary, CONFIG)

    def safe(self, action):
        try:
            return action()
        except Exception as error:
            logging.exception('Operation failed')
            mb.showerror(TITLE, self.t('Operácia zlyhala.', 'Operace selhala.',
                                        'Operation failed.') + '\n\n' + str(error))
            return None

    def parts(self):
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.premium = premium.Theme(self)
        frame = ttk.Frame(self.root)
        frame.pack(fill='both', expand=True)
        self.rail = ttk.Frame(frame, style='Rail.TFrame', width=186, padding=(11, 16))
        self.rail.pack(side='left', fill='y')
        self.rail.pack_propagate(False)
        workspace = ttk.Frame(frame)
        workspace.pack(side='left', fill='both', expand=True)
        self.tools = ttk.Frame(workspace, style='Header.TFrame', padding=(0, 10, 0, 8))
        self.tools.pack(fill='x', padx=17)
        self.tabs_ui = ttk.Notebook(workspace)
        self.tabs_ui.pack(fill='x', padx=17)
        self.tabs_ui.bind('<<NotebookTabChanged>>', lambda _: self.safe(self.screen))
        self.home = ttk.Frame(self.tabs_ui, height=1)
        self.tabs_ui.add(self.home, text='')
        self.status = tk.StringVar()
        ttk.Label(workspace, textvariable=self.status, style='Status.TLabel',
                  padding=(17, 7)).pack(side='bottom', fill='x')
        self.body = ttk.Frame(workspace)
        self.body.pack(fill='both', expand=True, padx=17, pady=(13, 0))

    def paint(self):
        self.premium.apply()
        p = self.premium.palette
        self.colors = (p['base'], p['panel'], p['ink'], p['accent'])
        self.window_chrome(self.root)

    def window_chrome(self, window):
        window.configure(bg=self.colors[0])
        if sys.platform == 'win32':
            import ctypes as c
            from ctypes import wintypes as w
            ancestor = c.windll.user32.GetAncestor
            ancestor.argtypes = (w.HWND, w.UINT)
            ancestor.restype = w.HWND
            hwnd = ancestor(window.winfo_id(), 2)
            if hwnd:
                value = w.BOOL(not self.light)
                c.windll.dwmapi.DwmSetWindowAttribute(c.c_void_p(hwnd), 20, c.byref(value), c.sizeof(value))

    def sidebar(self):
        t = self.t
        for child in self.rail.winfo_children():
            child.destroy()
        brand = ttk.Frame(self.rail, style='Rail.TFrame')
        brand.pack(fill='x', pady=(3, 21))
        ttk.Label(brand, image=self.logo, style='Logo.TLabel').pack(side='left', padx=(0, 6))
        title = ttk.Frame(brand, style='Rail.TFrame')
        title.pack(side='left')
        ttk.Label(title, text='WOLF PDF', style='Logo.TLabel').pack(anchor='w')
        ttk.Label(title, text='PTGamingSK', style='RailMeta.TLabel').pack(anchor='w')
        for name, label, action, selected in [
            ('home', t('Domov','Domů','Home'), lambda: self.tabs_ui.select(self.home), not self.active),
            ('folder', t('Otvoriť PDF','Otevřít PDF','Open PDF'), self.open_dialog, False),
            ('file', t('Nové PDF','Nové PDF','New PDF'), self.new, False),
        ]:
            button = self.premium.action(self.rail, name, '  '+label, action,
                                         'Primary.TButton' if selected else 'Rail.TButton',
                                         'on_accent' if selected else 'muted')
            button.pack(fill='x', pady=2)
        ttk.Label(self.rail, text=f'WOLF EDITION · {updates.VERSION}', style='RailMeta.TLabel',
                  padding=(7,6)).pack(side='bottom', anchor='w')
        self.premium.action(self.rail, 'theme', '  '+t('Prepnúť motív','Přepnout motiv','Switch theme'),
                            self.theme, 'Rail.TButton', 'muted').pack(side='bottom', fill='x', pady=6)

        self.dropdown(t('Nastavenia','Nastavení','Settings'), [
            ('Slovenčina', lambda: self.set_lang(0)), ('Čeština', lambda: self.set_lang(1)),
            ('English', lambda: self.set_lang(2)),
            (t('Prepnúť motív','Přepnout motiv','Switch theme'), self.theme),
            (t('Celá obrazovka','Celá obrazovka','Full screen'), self.fullscreen),
            (t('WOLF Update · Skontrolovať','WOLF Update · Zkontrolovat','WOLF Update · Check now'),
             lambda: self.check_updates(True)),
            (t('WOLF Update · História','WOLF Update · Historie','WOLF Update · History'), self.update_history),
            ('PTGamingSK – WOLF EDITION', lambda: webbrowser.open('https://ptgamingsk.github.io/'))], parent=self.rail)

    def button(self, parent, label, action, **pack):
        widget = ttk.Button(parent, text=label, width=0, command=lambda: self.safe(action))
        widget.pack(**pack)
        return widget

    def dropdown(self, label, actions, parent=None):
        button = ttk.Menubutton(parent or self.tools, text=label, width=0)
        p = self.premium.palette
        menu = tk.Menu(button, tearoff=False, bg=p['panel'], fg=p['ink'],
                       activebackground=p['hover'], activeforeground=p['ink'],
                       borderwidth=1, font=('Segoe UI', 10))
        for name, action in actions:
            menu.add_command(label=name, command=lambda run=action: self.safe(run))
        button['menu'] = menu
        if parent is None:
            button.pack(side='left', padx=2)
        else:
            button.pack(side='bottom', fill='x', padx=3, pady=3)

    def toolbar(self):
        t = self.t
        for child in self.tools.winfo_children():
            child.destroy()
        print_actions = [(t('Tlačiť · Ctrl+P', 'Tisknout · Ctrl+P', 'Print · Ctrl+P'), self.print_pdf)]
        self.dropdown(t('Súbor','Soubor','File'), [
            (t('Prázdne PDF','Prázdné PDF','Blank PDF'), self.new),
            (t('Zlúčiť PDF v zadanom poradí','Sloučit PDF v zadaném pořadí','Merge PDFs in specified order'), self.merge),
            (t('JPG / PNG na PDF','JPG / PNG do PDF','JPG / PNG to PDF'), self.from_images),
            (t('Office na PDF','Office do PDF','Office to PDF'), self.from_office),
            (t('OCR obrázka','OCR obrázku','Image OCR'), lambda: self.ocr(True))] +
                      (print_actions if self.active else []))
        if self.active:
            self.button(self.tools, t('Uložiť kópiu','Uložit kopii','Save copy'),
                        self.save_copy, side='left', padx=3)
            self.button(self.tools, t('Tlačiť', 'Tisknout', 'Print'),
                        self.print_pdf, side='left', padx=3)
            self.dropdown(t('Úpravy','Úpravy','Edit'), [
                (name, lambda tool=kind: self.select_mark(tool)) for kind, name in self.mark_names()
            ] + [(t('Späť','Zpět','Undo'), lambda: self.history(-1)),
                 (t('Znova','Znovu','Redo'), lambda: self.history(1))])
            self.dropdown(t('Strany','Stránky','Pages'), [
                (t('Otočiť doprava','Otočit doprava','Rotate right'), lambda: self.change(lambda w: w.pages[self.active.index].rotate(90))),
                (t('Odstrániť stranu','Odstranit stránku','Delete page'), self.remove_page),
                (t('Presunúť stranu','Přesunout stránku','Move page'), self.move_page),
                (t('Export vybraných strán','Export vybraných stránek','Export selected pages'), self.extract),
                (t('Rozdeliť po stranách','Rozdělit po stránkách','Split into individual pages'), self.split),
                (t('Kompresia bez úpravy obrázkov','Komprese bez úpravy obrázků','Compress without resampling'), lambda: self.change(pdf.compress))])
            self.dropdown(t('Export','Export','Export'), [
                (t('Aktuálna strana ako PNG','Aktuální stránka jako PNG','Current page as PNG'), self.png),
                (t('Kopírovať text strany','Kopírovat text stránky','Copy page text'), self.copy),
                (t('Text dokumentu','Text dokumentu','Document text'), lambda: self.text_export(False)),
                (t('Word (text)','Word (text)','Word (text)'), lambda: self.text_export(True)),
                (t('Tlačiť PDF','Tisknout PDF','Print PDF'), self.print_pdf)])
            self.dropdown(t('Ochrana','Ochrana','Security'), [
                (t('Šifrovať kópiu','Šifrovat kopii','Encrypt copy'), self.protect),
                (t('Odomknúť kópiu','Odemknout kopii','Unlock copy'), self.unlock)])
            self.button(self.tools, 'OCR', lambda: self.ocr(False), side='left', padx=3)
            self.button(self.tools, '×', self.close_tab, side='left', padx=3)

    def screen(self):
        selected = self.tabs_ui.select()
        self.active = self.tabs.get(selected)
        self.tabs_ui.tab(self.home, text=self.t('Domov','Domů','Home'))
        self.mark = None
        for child in self.body.winfo_children():
            child.destroy()
        if self.document:
            self.document.close()
            self.document = None
        self.sidebar()
        self.toolbar()
        if self.active:
            self.viewer()
        else:
            self.home_screen()

    def home_screen(self):
        premium.home(self)
        self.status.set('PTGamingSK – WOLF EDITION   ·   ' + updates.VERSION)

    def forget_recent(self, path):
        if path in self.recent:
            self.recent.remove(path)
            self.persist()
            self.screen()

    def drop_files(self, event):
        self.open_paths(self.root.tk.splitlist(event.data))
        return getattr(event, 'action', 'copy')

    def viewer(self):
        t = self.t
        self.document = pdf.pdfium.PdfDocument(self.active.path, password=self.active.password or None)
        controls = ttk.Frame(self.body)
        controls.pack(fill='x', pady=(0, 8))
        self.button(controls, '‹', lambda: self.go(self.active.index - 1), side='left')
        self.button(controls, '›', lambda: self.go(self.active.index + 1), side='left')
        self.page_prompt = tk.StringVar()
        page_entry = ttk.Entry(controls, width=6, textvariable=self.page_prompt)
        page_entry.pack(side='left', padx=5)
        page_entry.bind('<Return>', lambda _: self.safe(lambda: self.go(int(self.page_prompt.get()) - 1)))
        ttk.Label(controls, text=f'/ {len(self.document)}').pack(side='left', padx=5)
        self.button(controls, '−', lambda: self.zoom(1/1.2), side='left')
        self.button(controls, '+', lambda: self.zoom(1.2), side='left')
        self.button(controls, t('Prispôsobiť','Přizpůsobit','Fit width'), self.fit, side='left', padx=5)
        self.button(controls, t('Záložky','Záložky','Bookmarks'), self.bookmarks, side='left', padx=3)
        self.button(controls, t('Náhľady','Náhledy','Thumbnails'), self.thumbnails, side='left', padx=3)
        self.button(controls, t('Hľadať','Hledat','Find'), self.search, side='right')
        area = ttk.Frame(self.body)
        area.pack(fill='both', expand=True)
        vertical = ttk.Scrollbar(area, style='Vertical.Wolf.TScrollbar')
        vertical.pack(side='right', fill='y')
        horizontal = ttk.Scrollbar(area, orient='horizontal', style='Horizontal.Wolf.TScrollbar')
        horizontal.pack(side='bottom', fill='x')
        self.canvas = tk.Canvas(area, bg=self.premium.palette['paper'], highlightthickness=0,
                                yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.canvas.pack(fill='both', expand=True)
        vertical['command'] = self.canvas.yview
        horizontal['command'] = self.canvas.xview
        self.canvas.bind('<ButtonPress-1>', lambda e: self.safe(lambda: self.start_mark(e)))
        self.canvas.bind('<B1-Motion>', self.drag_mark)
        self.canvas.bind('<ButtonRelease-1>', lambda e: self.safe(lambda: self.finish_mark(e)))
        self.canvas.bind('<MouseWheel>', self.scroll)
        self.canvas.bind('<Button-4>', lambda _: self.canvas.yview_scroll(-3, 'units'))
        self.canvas.bind('<Button-5>', lambda _: self.canvas.yview_scroll(3, 'units'))
        self.body.update_idletasks()
        self.go(self.active.index)

    def go(self, index):
        if not self.document or not len(self.document):
            return
        tab = self.active
        tab.index = min(max(index, 0), len(self.document)-1)
        self.page_prompt.set(str(tab.index + 1))
        self.canvas.delete('all')
        with pdf.render(self.document, tab.index, int(850 * tab.zoom)) as image:
            self.size = image.size
            self.preview = ImageTk.PhotoImage(image)
        self.offset = max(16, (self.canvas.winfo_width() - self.size[0]) // 2), 16
        self.canvas.create_image(*self.offset, image=self.preview, anchor='nw')
        self.canvas.configure(scrollregion=(0, 0, self.offset[0] + self.size[0]+16, self.size[1]+32))
        self.canvas.yview_moveto(0)
        self.canvas.xview_moveto(0)
        prefix = '●  ' if tab.dirty else ''
        self.status.set(f'{prefix}{tab.name}   ·   {tab.index+1} / {len(self.document)}')

    def scroll(self, event):
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, 'units')

    def fit(self):
        self.active.zoom = max(.25, min(4, (self.canvas.winfo_width() - 32) / 850))
        self.go(self.active.index)

    def zoom(self, scale):
        self.active.zoom = min(4, max(.25, self.active.zoom * scale))
        self.go(self.active.index)

    def temp(self):
        descriptor, path = tempfile.mkstemp(suffix='.pdf', dir=self.work.name)
        os.close(descriptor)
        return Path(path)

    def open_dialog(self):
        self.open_paths(fd.askopenfilenames(filetypes=PDF))

    def open_paths(self, paths):
        for path in paths:
            self.safe(lambda source=Path(path): self.open_one(source))

    def open_one(self, source):
        password = ''
        try:
            with pdf.pdfium.PdfDocument(source) as document:
                if not len(document):
                    raise ValueError('Empty PDF.')
        except pdf.pdfium.PdfiumError as error:
            from pypdf import PdfReader
            if not PdfReader(source).is_encrypted:
                raise error
            password = sd.askstring(TITLE, self.t('Heslo PDF','Heslo PDF','PDF password'), show='•')
            if password is None:
                return
            with pdf.pdfium.PdfDocument(source, password=password):
                pass
        self.add_tab(source.name, source, password=password)
        path = str(source.resolve())
        self.recent = [path] + [p for p in self.recent if p != path][:11]
        self.persist()

    def add_tab(self, name, source=None, password=''):
        local = self.temp()
        if source is None:
            pdf.empty(local)
        else:
            shutil.copyfile(source, local)
        frame = ttk.Frame(self.tabs_ui, height=1)
        self.tabs[str(frame)] = Tab(name, [local], password=password, dirty=source is None)
        self.tabs_ui.add(frame, text=name[:32])
        self.tabs_ui.select(frame)
        self.screen()

    def new(self):
        self.add_tab(self.t('Nový.pdf','Nový.pdf','Untitled.pdf'))

    def confirm_close(self, tab):
        return not tab.dirty or mb.askyesno(TITLE, self.t(
            'Zahodiť neuložené zmeny?', 'Zahodit neuložené změny?', 'Discard unsaved changes?'))

    def close_tab(self):
        if self.active and self.confirm_close(self.active):
            selected = self.tabs_ui.select()
            tab = self.tabs.pop(selected)
            self.tabs_ui.forget(selected)
            self.root.nametowidget(selected).destroy()
            self.screen()
            for file in tab.snapshots:
                file.unlink(missing_ok=True)

    def exit(self):
        if not all(self.confirm_close(tab) for tab in self.tabs.values()):
            return
        if self.document:
            self.document.close()
        self.work.cleanup()
        self.root.destroy()

    def output(self, extension='.pdf', types=PDF, name=''):
        path = fd.asksaveasfilename(defaultextension=extension, filetypes=types, initialfile=name)
        if path and Path(path).exists():
            # Keep every source and existing export intact.
            mb.showinfo(TITLE, self.t('Použi nový názov súboru.', 'Použij nový název souboru.',
                                     'Choose a new file name.'))
            return ''
        return path

    def save_copy(self):
        if not self.active:
            return
        dest = self.output(name=Path(self.active.name).stem + '-wolf.pdf')
        if dest:
            self.staged(dest, lambda temp: shutil.copyfile(self.active.path, temp))
            self.active.dirty = False
            self.go(self.active.index)

    def change(self, operation):
        tab = self.active
        out = self.temp()
        try:
            pdf.edit(tab.path, out, operation)
        except Exception:
            out.unlink(missing_ok=True)
            raise
        for abandoned in tab.snapshots[tab.cursor+1:]:
            abandoned.unlink(missing_ok=True)
        tab.snapshots = tab.snapshots[:tab.cursor+1] + [out]
        if len(tab.snapshots) > 12:
            tab.snapshots.pop(0).unlink(missing_ok=True)
        tab.cursor = len(tab.snapshots)-1
        tab.dirty = True
        self.screen()

    def history(self, step):
        if self.active and 0 <= self.active.cursor + step < len(self.active.snapshots):
            self.active.cursor += step
            self.active.dirty = True
            self.screen()

    def mark_names(self):
        t = self.t
        return [('text', t('Vložiť text','Vložit text','Insert text')),
                ('image', t('Vložiť obrázok','Vložit obrázek','Insert image')),
                ('highlight', t('Zvýrazniť oblasť','Zvýraznit oblast','Highlight area')),
                ('note', t('Pridať poznámku','Přidat poznámku','Add note')),
                ('ink', t('Kresliť','Kreslit','Draw')),
                ('watermark', t('Vodoznak strany','Vodoznak stránky','Page watermark')),
                ('signature', t('Podpis z obrázka','Podpis z obrázku','Image signature'))]

    def select_mark(self, kind):
        self.mark = kind
        self.points = []
        self.canvas.configure(cursor='crosshair')
        self.status.set(dict(self.mark_names())[kind] + '   ·   ' +
                        self.t('Klikni alebo ťahaj na strane. Esc zruší.',
                               'Klikni nebo táhni na stránce. Esc zruší.',
                               'Click or drag on the page. Esc cancels.'))

    def point(self, event):
        return ((self.canvas.canvasx(event.x) - self.offset[0]) / self.size[0],
                (self.canvas.canvasy(event.y) - self.offset[1]) / self.size[1])

    def start_mark(self, event):
        if not self.mark:
            return
        point = self.point(event)
        self.points = [point] if all(0 <= value <= 1 for value in point) else []
        self.canvas.delete('draft')

    def drag_mark(self, event):
        if not self.mark or not self.points:
            return
        point = tuple(min(max(value, 0), 1) for value in self.point(event))
        if self.mark == 'ink':
            x, y = self.points[-1]
            ex, ey = point
            ox, oy = self.offset
            width, height = self.size
            self.canvas.create_line(ox+x*width, oy+y*height, ox+ex*width, oy+ey*height,
                                    fill='#2466ef', width=2, tags='draft')
            self.points.append(point)
        elif self.mark == 'highlight':
            self.canvas.delete('draft')
            x, y = self.points[0]
            ex, ey = point
            ox, oy = self.offset
            width, height = self.size
            self.canvas.create_rectangle(ox+x*width, oy+y*height, ox+ex*width, oy+ey*height,
                                         outline='#ba8800', width=2, tags='draft')

    def finish_mark(self, event):
        if not self.mark or not self.points:
            return
        kind = self.mark
        self.mark = None
        self.canvas.configure(cursor='')
        self.canvas.delete('draft')
        points = self.points + [tuple(min(max(value, 0), 1) for value in self.point(event))]
        if kind in ('image', 'signature'):
            content = fd.askopenfilename(filetypes=IMAGES)
        elif kind in ('text', 'note', 'watermark'):
            content = sd.askstring(TITLE, dict(self.mark_names())[kind])
        else:
            content = True
        if content:
            self.change(lambda w: pdf.add_mark(w, self.active.index, kind, points, content))

    def escape(self):
        self.mark = None
        if self.full:
            self.fullscreen()
        if self.active:
            self.canvas.configure(cursor='')
            self.go(self.active.index)

    def fullscreen(self):
        self.full = not self.full
        self.root.attributes('-fullscreen', self.full)

    def set_lang(self, language):
        self.lang = language
        self.persist()
        self.screen()

    def theme(self):
        self.light = not self.light
        self.persist()
        self.paint()
        self.screen()

    def merge(self):
        sources = []
        while path := fd.askopenfilename(filetypes=PDF, title=self.t(
                f'Vyber PDF č. {len(sources)+1} · Zrušiť ukončí výber',
                f'Vyber PDF č. {len(sources)+1} · Zrušit dokončí výběr',
                f'Select PDF {len(sources)+1} · Cancel finishes selection')):
            sources.append(path)
        if len(sources) >= 2 and (dest := self.output(name='merged.pdf')):
            self.staged(dest, lambda temp: pdf.combine(sources, temp))
            self.open_paths([dest])

    def from_images(self):
        paths = fd.askopenfilenames(filetypes=IMAGES)
        if paths and (dest := self.output(name='images.pdf')):
            self.staged(dest, lambda temp: pdf.image_pdf(paths, temp))
            self.open_paths([dest])

    def from_office(self):
        path = fd.askopenfilename(filetypes=[('Word / Excel / PowerPoint',
                                              '*.doc *.docx *.xls *.xlsx *.ppt *.pptx *.odt *.ods *.odp')])
        if path and (dest := self.output(name=Path(path).stem + '.pdf')):
            self.staged(dest, lambda temp: pdf.office_pdf(path, temp))
            self.open_paths([dest])

    def staged(self, dest, action):
        with tempfile.TemporaryDirectory(dir=Path(dest).parent, prefix='.wolf-') as folder:
            temp = Path(folder) / Path(dest).name
            self.root.configure(cursor='watch')
            self.root.update_idletasks()
            try:
                action(temp)
                # Create a new destination exclusively.
                with open(dest, 'xb') as output, temp.open('rb') as source:
                    try:
                        shutil.copyfileobj(source, output)
                    except Exception:
                        output.close()
                        Path(dest).unlink(missing_ok=True)
                        raise
            finally:
                self.root.configure(cursor='')

    def remove_page(self):
        if len(self.document) < 2:
            raise ValueError(self.t('Dokument musí mať aspoň jednu stranu.',
                                    'Dokument musí mít alespoň jednu stránku.',
                                    'The document must keep at least one page.'))
        if mb.askyesno(TITLE, self.t('Odstrániť aktuálnu stranu?',
                                     'Odstranit aktuální stránku?', 'Delete the current page?')):
            self.change(lambda w: w.remove_page(self.active.index))

    def move_page(self):
        old = self.active.index
        new = sd.askinteger(TITLE, self.t('Nová pozícia strany','Nová pozice stránky','New page position'),
                            minvalue=1, maxvalue=len(self.document), initialvalue=old+1)
        if new is not None and new-1 != old:
            self.change(lambda w: pdf.move_page(w, old, new-1))
            self.go(new-1)

    def extract(self):
        answer = sd.askstring(TITLE, self.t('Čísla strán alebo rozsahy (1, 3-5)',
                                            'Čísla stránek nebo rozsahy (1, 3-5)',
                                            'Page numbers or ranges (1, 3-5)'))
        if not answer:
            return
        pages = []
        for part in answer.split(','):
            ends = [int(number) for number in part.split('-')]
            if len(ends) not in (1, 2) or not 1 <= ends[0] <= ends[-1] <= len(self.document):
                raise ValueError(self.t('Neplatné čísla strán.','Neplatná čísla stránek.',
                                        'Invalid page numbers.'))
            pages.extend(range(ends[0]-1, ends[-1]))
        if dest := self.output(name='selected-pages.pdf'):
            self.staged(dest, lambda temp: pdf.extract(self.active.path, temp, pages))

    def split(self):
        if not (folder := fd.askdirectory()):
            return
        with tempfile.TemporaryDirectory(dir=folder, prefix='.wolf-') as staging:
            files = []
            for index in range(len(self.document)):
                target = Path(staging) / f'page-{index+1:04d}.pdf'
                pdf.extract(self.active.path, target, [index])
                files.append(target)
            out = Path(tempfile.mkdtemp(dir=folder, prefix='WOLF-pages-'))
            try:
                for file in files:
                    file.rename(out / file.name)
            except OSError:
                shutil.rmtree(out)
                raise
        mb.showinfo(TITLE, str(out))

    def details(self, title, items):
        window = tk.Toplevel(self.root)
        self.window_chrome(window)
        window.title(title)
        window.geometry('520x570')
        window.transient(self.root)
        listing = tk.Listbox(window, bg=self.colors[1], fg=self.colors[2], font=('Segoe UI',10))
        listing.pack(fill='both', expand=True, padx=10, pady=10)
        for label, _ in items:
            listing.insert('end', label)

        def select(_=None):
            selection = listing.curselection()
            if selection:
                _, page = items[selection[0]]
                window.destroy()
                if page is not None:
                    self.go(page)
        listing.bind('<Double-Button-1>', select)
        listing.bind('<Return>', select)
        window.grab_set()
        listing.focus_set()

    def bookmarks(self):
        items = []
        for bookmark in self.document.get_toc():
            dest = bookmark.get_dest()
            if dest:
                items.append(('  ' * bookmark.level + bookmark.get_title(), dest.get_index()))
        if items:
            self.details(self.t('Záložky','Záložky','Bookmarks'), items)
        else:
            mb.showinfo(TITLE, self.t('PDF nemá záložky.','PDF nemá záložky.','No PDF bookmarks.'))

    def thumbnails(self):
        window = tk.Toplevel(self.root)
        self.window_chrome(window)
        window.title(self.t('Náhľady','Náhledy','Thumbnails'))
        window.transient(self.root)
        window.grab_set()
        container = ttk.Frame(window, padding=14)
        container.pack()
        previews = ttk.Frame(container)
        previews.pack()
        row = ttk.Frame(container)
        row.pack(pady=(12, 0))
        photos = []

        def batch(start):
            photos.clear()
            for child in previews.winfo_children():
                child.destroy()
            for index in range(start, min(start + 6, len(self.document))):
                with pdf.render(self.document, index, wanted=120) as page:
                    page.thumbnail((120, 150))
                    photos.append(ImageTk.PhotoImage(page))

                def go(target=index):
                    window.destroy()
                    self.go(target)

                ttk.Button(previews, image=photos[-1], text=str(index+1), compound='top',
                           command=lambda run=go: self.safe(run)).grid(
                               row=(index-start)//3, column=(index-start)%3, padx=4, pady=4)
            previous['command'] = lambda: self.safe(lambda: batch(max(0, start-6)))
            following['command'] = lambda: self.safe(lambda: batch(
                start+6 if start+6 < len(self.document) else start))

        previous = self.button(row, '‹', lambda: None, side='left')
        following = self.button(row, '›', lambda: None, side='left')
        batch(self.active.index // 6 * 6)

    def permission(self, permission):
        reader = pdf.read(self.active.path, self.active.password)
        if reader.is_encrypted and reader.decrypt(self.active.password).value != 2:
            if not reader.user_access_permissions & permission:
                raise PermissionError(self.t('Vlastník PDF túto operáciu nepovolil.',
                                             'Vlastník PDF tuto operaci nepovolil.',
                                             'The PDF owner did not allow this operation.'))

    def search(self):
        self.permission(Permissions.EXTRACT)
        query = sd.askstring(TITLE, self.t('Hľadaný text','Hledaný text','Search text'))
        if not query:
            return
        matches = []
        for index in range(len(self.document)):
            text = pdf.page_text(self.document, index).replace('\r', '').replace('\n', ' ')
            position = text.casefold().find(query.casefold())
            if position >= 0:
                matches.append((f'{index+1}   ·   {text[max(0, position-28):position+70]}', index))
        if matches:
            self.details(query, matches)
        else:
            mb.showinfo(TITLE, self.t('Bez výsledkov.','Bez výsledků.','No matches.'))

    def copy(self):
        self.permission(Permissions.EXTRACT)
        text = pdf.page_text(self.document, self.active.index)
        self.root.clipboard_clear()
        self.root.clipboard_append(text)

    def text_export(self, word):
        self.permission(Permissions.EXTRACT)
        ext = '.docx' if word else '.txt'
        if dest := self.output(ext, [(ext.upper(), '*' + ext)], Path(self.active.name).stem + ext):
            def save(temp):
                if word:
                    pdf.to_word(self.document, temp)
                else:
                    with temp.open('w', encoding='utf-8') as file:
                        for index in range(len(self.document)):
                            file.write(pdf.page_text(self.document, index) + '\n\f\n')
            self.staged(dest, save)

    def png(self):
        self.permission(Permissions.EXTRACT)
        if dest := self.output('.png', [('PNG', '*.png')], f'page-{self.active.index+1}.png'):
            def save(temp):
                with pdf.render(self.document, self.active.index, 2200) as page:
                    page.save(temp)
            self.staged(dest, save)

    def print_pdf(self):
        if not self.active or not self.document:
            return
        self.permission(Permissions.PRINT)
        try:
            with winprint.choose_printer(self.root.winfo_id()) as dc:
                if dc:
                    preview(self, dc)
        except winprint.NoPrinterError:
            mb.showerror(TITLE, self.t('Windows nemá dostupnú tlačiareň.',
                                       'Windows nemá dostupnou tiskárnu.',
                                       'Windows has no available printer.'), parent=self.root)

    def secret(self, sk, cs, en):
        return sd.askstring(TITLE, self.t(sk, cs, en), show='•')

    def protect(self):
        user = self.secret('Heslo na otvorenie','Heslo pro otevření','Open password')
        if not user:
            return
        owner = self.secret('Odlišné heslo vlastníka','Odlišné heslo vlastníka',
                            'Different owner password')
        if not owner:
            return
        allowed = Permissions(0)
        for permission, labels in [
                (Permissions.PRINT | Permissions.PRINT_TO_REPRESENTATION,
                 ('Povoliť tlač?', 'Povolit tisk?', 'Allow printing?')),
                (Permissions.EXTRACT, ('Povoliť kopírovanie?', 'Povolit kopírování?', 'Allow copying?')),
                (Permissions.MODIFY | Permissions.ASSEMBLE_DOC | Permissions.ADD_OR_MODIFY,
                 ('Povoliť úpravy?', 'Povolit úpravy?', 'Allow edits?'))]:
            if mb.askyesno(TITLE, self.t(*labels)):
                allowed |= permission
        if dest := self.output(name='protected.pdf'):
            self.staged(dest, lambda temp: pdf.protect(self.active.path, temp, user, owner, allowed))

    def unlock(self):
        password = self.secret('Heslo vlastníka','Heslo vlastníka','Owner password')
        if password and (dest := self.output(name='unlocked.pdf')):
            self.staged(dest, lambda temp: pdf.unlock(self.active.path, temp, password))

    def ocr(self, image):
        source = fd.askopenfilename(filetypes=IMAGES) if image else self.active.path
        if not source:
            return
        language = sd.askstring('WOLF OCR', self.t(
            'Jazyk (slk, ces, eng). Výstup je prehľadávateľný sken.',
            'Jazyk (slk, ces, eng). Výstup je prohledávatelný sken.',
            'Language (slk, ces, eng). The output is a searchable scan.'),
            initialvalue=['slk','ces','eng'][self.lang])
        if language is None:
            return
        if language not in ('slk','ces','eng'):
            raise ValueError('slk / ces / eng')
        if dest := self.output(name='searchable.pdf'):
            self.staged(dest, lambda temp: pdf.searchable_pdf(source, temp, language, image))
            self.open_paths([dest])

    def update_history(self):
        history = self.update_status[0].get('history', '') if self.update_status else ''
        mb.showinfo('WOLF Update', f'{updates.VERSION}\n\n' + self.t(
            'Prvé vydanie · PDF čítačka, úpravy a lokálne nástroje.',
            'První vydání · PDF čtečka, úpravy a místní nástroje.',
            'Initial release · PDF viewer, editing and local tools.') + '\n\n' + str(history))

    def check_updates(self, manual):
        if self.updating:
            return
        self.updating = True
        outcome = []

        def fetch():
            try:
                outcome.append((updates.releases(), None))
            except Exception as error:
                logging.exception('Update check failed')
                outcome.append((None, error))

        threading.Thread(target=fetch, daemon=True).start()

        def poll():
            if not outcome:
                self.root.after(100, poll)
                return
            self.updating = False
            self.update_status, error = outcome[0]
            if self.update_status and updates.version(self.update_status[0]['version']) > updates.version(updates.VERSION):
                manifest, url = self.update_status
                question = self.t('Stiahnuť overenú aktualizáciu?', 'Stáhnout ověřenou aktualizaci?',
                                  'Download the verified update?')
                if mb.askyesno('WOLF Update', manifest['version'] + ' · ' + question):
                    dest = self.output('.exe', [('Setup', '*.exe')], updates.SETUP)
                    if dest:
                        self.safe(lambda: self.staged(dest, lambda temp: updates.download(manifest, url, temp)))
            elif manual:
                note = self.t('Máš aktuálnu verziu.', 'Máš aktuální verzi.', 'You have the current version.')
                if not self.update_status:
                    note = self.t('Kanál vydaní zatiaľ nie je pripojený.',
                                  'Kanál vydání ještě není připojen.',
                                  'The release channel has not been configured.')
                mb.showinfo('WOLF Update', updates.VERSION + '\n' + (str(error) if error else note))

        self.root.after(100, poll)


def capture_window(window, name):
    import ctypes as c
    from ctypes import wintypes as w
    from PIL import ImageGrab

    window.update()
    ancestor = c.windll.user32.GetAncestor
    ancestor.argtypes = (w.HWND, w.UINT)
    ancestor.restype = w.HWND
    handle = ancestor(window.winfo_id(), 2)
    with ImageGrab.grab(window=handle) as picture:
        if picture.width < 400 or picture.height < 300 or all(
                low == high for low, high in picture.getextrema()):
            raise RuntimeError(f'Invalid screenshot: {name}')
        picture.save(Path(os.environ['WOLF_UI_CAPTURES']) / name)


def capture_workspace(root, studio):
    folder = Path(studio.work.name) / 'verify-ui'
    folder.mkdir()
    files = [folder / name for name in ('Príručka WOLF PDF Studio.pdf', 'Poznámky k vydaniu.pdf')]
    for file in files:
        pdf.empty(file)
    studio.recent = [str(file) for file in files]
    studio.persist()
    studio.screen()
    capture_window(root, 'WOLF-PDF-Studio-1.1.1-Domov.png')
    studio.forget_recent(str(files[1]))
    assert files[1].is_file()
    assert json.loads(CONFIG.read_text(encoding='utf-8'))['recent'] == [str(files[0])]
    studio.recent.clear()
    studio.persist()


def desktop_smoke(root, studio):
    if sys.platform == 'win32' and not hasattr(root, 'drop_target_register'):
        raise RuntimeError('Frozen drag-and-drop component unavailable.')
    root.update()
    if os.environ.get('WOLF_UI_CAPTURES'):
        capture_workspace(root, studio)
    studio.new()
    studio.change(lambda w: pdf.add_mark(w, 0, 'text', [(.2, .2)], 'WOLF PDF'))
    assert 'WOLF PDF' in pdf.page_text(studio.document, 0)
    print_label = studio.t('Tlačiť', 'Tisknout', 'Print')
    assert any(isinstance(child, ttk.Button) and child.cget('text') == print_label
               for child in studio.tools.winfo_children())
    assert root.bind('<Control-p>')
    if os.environ.get('WOLF_UI_CAPTURES'):
        studio.change(lambda w: pdf.add_mark(w, 0, 'text', [(.2, .26)], 'Náhľad pracovného priestoru'))
        studio.fit()
        capture_window(root, 'WOLF-PDF-Studio-1.1.1-Dokument.png')
        studio.history(-1)
    if sys.platform == 'win32':
        from contextlib import nullcontext
        from unittest.mock import patch
        paper = winprint.Paper(2480, 3508, 40, 50, 2400, 3408, 300, 300)
        opened = []

        def close_preview():
            for child in root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    opened.append(child.title())
                    if os.environ.get('WOLF_UI_CAPTURES'):
                        # The preview has entered its modal loop after rendering.
                        capture_window(child, 'WOLF-PDF-Studio-1.1.1-Tlac.png')
                    child.destroy()

        with patch.object(winprint, 'choose_printer', return_value=nullcontext(1)), \
                patch.object(winprint.Paper, 'from_dc', return_value=paper):
            root.after_idle(close_preview)
            studio.print_pdf()
        assert opened == [studio.t('Náhľad pred tlačou', 'Náhled před tiskem', 'Print preview')]
    studio.history(-1)
    assert not pdf.page_text(studio.document, 0)
    studio.history(1)
    studio.set_lang(1)
    studio.theme()
    root.update()
    studio.active.dirty = False
    studio.exit()
    result = Path(os.environ.get('RUNNER_TEMP', tempfile.gettempdir())) / 'wolf-pdf-smoke.txt'
    result.write_text('OK', encoding='ascii')


def main():
    global BASE, CONFIG
    smoke = sys.argv[1:] == ['--smoke-ui']
    if smoke:
        BASE = Path(tempfile.mkdtemp(prefix='wolf-smoke-'))
        CONFIG = BASE / 'settings.json'
    BASE.mkdir(parents=True, exist_ok=True)
    from logging.handlers import RotatingFileHandler
    logging.basicConfig(level=logging.WARNING, handlers=[RotatingFileHandler(
        BASE / 'wolf.log', maxBytes=750_000, backupCount=2, encoding='utf-8')],
        format='%(asctime)s %(levelname)s %(message)s')
    root = Root()
    studio = Studio(root)
    if smoke:
        desktop_smoke(root, studio)
        return
    for path in sys.argv[1:]:
        studio.open_paths([path])
    root.mainloop()


if __name__ == '__main__':
    main()
