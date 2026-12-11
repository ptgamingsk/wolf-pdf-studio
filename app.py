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

import updates
import premium
from startup import splash_screen, present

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

class Deferred:
    def __init__(self, load):
        self.load = load
        self.module = None

    def __getattr__(self, name):
        if self.module is None:
            self.module = self.load()
        return getattr(self.module, name)


def load_pdf():
    import engine
    return engine


def load_print():
    import winprint
    return winprint


def load_permissions():
    from pypdf.constants import UserAccessPermissions
    return UserAccessPermissions


pdf = Deferred(load_pdf)
winprint = Deferred(load_print)
Permissions = Deferred(load_permissions)


@dataclass
class Tab:
    name: str
    snapshots: list
    password: str = field(default='', repr=False)
    cursor: int = 0
    index: int = 0
    zoom: float = 1.0
    view_mode: str = 'page'
    navigation: int = 2
    last_rail: int = 0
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
        self.logo = tk.PhotoImage(file=ASSETS / 'wolf-icon.png')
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
        self.rail_mode = 0
        self.home_rail_mode = 0
        workspace = self.settings.get('workspace')
        if not isinstance(workspace, dict):
            workspace = {}
        width = workspace.get('navigation_width', 186)
        self.rail_width = min(250, max(160, width)) if type(width) is int else 186
        rail = workspace.get('last_navigation', 0)
        self.last_navigation = rail if type(rail) is int and rail in (0, 1) else 0
        self.show_thumbnails = workspace.get('thumbnails', True) is not False
        self.show_tools = workspace.get('tools', True) is not False
        self.shown_tab = None
        self.busy = False
        self.home_key = None
        self.home_content = None
        self.resize_callback = None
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

    def t(self, sk, cs, en):
        return (sk, cs, en)[self.lang]

    def persist(self):
        temporary = CONFIG.with_suffix('.tmp')
        temporary.write_text(json.dumps({'language': self.lang, 'light': self.light,
                                         'recent': self.recent, 'workspace': {
                                             'navigation_width': self.rail_width,
                                             'last_navigation': self.last_navigation,
                                             'thumbnails': self.show_thumbnails,
                                             'tools': self.show_tools,
                                         }}, ensure_ascii=False),
                             encoding='utf-8')
        os.replace(temporary, CONFIG)

    def safe(self, action):
        if self.busy:
            return None
        try:
            return action()
        except Exception as error:
            logging.exception('Operation failed')
            premium.error_dialog(self, self.t('Operácia zlyhala', 'Operace selhala',
                                               'Operation failed'), str(error))
            return None

    def parts(self):
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.premium = premium.Theme(self)
        frame = ttk.Frame(self.root)
        frame.pack(fill='both', expand=True)
        self.rail = ttk.Frame(frame, style='Rail.TFrame', width=self.rail_width, padding=(9, 16))
        self.rail.pack(side='left', fill='y')
        self.rail.pack_propagate(False)
        self.grip = tk.Frame(frame, width=4, cursor='sb_h_double_arrow')
        self.grip.pack(side='left', fill='y')
        self.grip.bind('<B1-Motion>', self.resize_navigation)
        self.grip.bind('<ButtonRelease-1>', lambda _: self.safe(self.persist) if self.active else None)
        self.workspace = workspace = ttk.Frame(frame)
        workspace.pack(side='left', fill='both', expand=True)
        self.tools = ttk.Frame(workspace, style='Header.TFrame', padding=(0, 10, 0, 8))
        self.tools.pack(fill='x', padx=17)
        self.tabs_ui = ttk.Notebook(workspace)
        self.tabs_ui.pack(fill='x', padx=17)
        self.tabs_ui.bind('<<NotebookTabChanged>>', self.tab_changed)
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
        self.grip.configure(bg=p['edge'])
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
        if self.rail_mode == 2:
            return
        compact = self.rail_mode == 1
        brand = ttk.Frame(self.rail, style='Rail.TFrame')
        brand.pack(fill='x', pady=(3, 21))
        ttk.Label(brand, image=self.logo, style='Logo.TLabel').pack(side='left', padx=(0, 6))
        title = ttk.Frame(brand, style='Rail.TFrame')
        if not compact:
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
            if compact:
                button.configure(compound='image')
            button.pack(fill='x', pady=2)
        if not compact:
            ttk.Label(self.rail, text=f'WOLF EDITION · {updates.VERSION}', style='RailMeta.TLabel',
                      padding=(5, 6)).pack(side='bottom', anchor='w')
        mode = self.premium.action(self.rail, 'theme', '  '+t('Prepnúť motív','Přepnout motiv','Switch theme'),
                                    self.theme, 'Rail.TButton', 'muted')
        if compact:
            mode.configure(compound='image')
        mode.pack(side='bottom', fill='x', pady=6)

    def toggle_navigation(self):
        if self.active:
            tab = self.active
            tab.navigation = tab.last_rail if tab.navigation == 2 else (tab.navigation + 1) % 3
            if tab.navigation != 2:
                tab.last_rail = tab.navigation
                self.last_navigation = tab.navigation
                self.persist()
            self.rail_mode = tab.navigation
        else:
            self.home_rail_mode = (self.rail_mode + 1) % 3
            self.rail_mode = self.home_rail_mode
        self.apply_navigation()
        self.sidebar()

    def apply_navigation(self):
        if self.rail_mode == 2:
            self.rail.pack_forget()
            self.grip.pack_forget()
        else:
            self.rail.configure(width=self.rail_width if self.rail_mode == 0 else 62)
            if not self.rail.winfo_manager():
                self.rail.pack(side='left', fill='y', before=self.workspace)
            if self.rail_mode == 0:
                self.grip.pack(side='left', fill='y', before=self.workspace)
            else:
                self.grip.pack_forget()

    def resize_navigation(self, event):
        if self.rail_mode == 0:
            self.rail_width = min(250, max(160, event.x_root - self.rail.winfo_rootx()))
            self.rail.configure(width=self.rail_width)

    def settings_menu(self):
        t = self.t
        self.dropdown(t('Nastavenia','Nastavení','Settings'), [
            ('Slovenčina', lambda: self.set_lang(0)), ('Čeština', lambda: self.set_lang(1)),
            ('English', lambda: self.set_lang(2)),
            (t('Prepnúť motív','Přepnout motiv','Switch theme'), self.theme),
            (t('Celá obrazovka','Celá obrazovka','Full screen'), self.fullscreen),
            (t('WOLF Update · Skontrolovať','WOLF Update · Zkontrolovat','WOLF Update · Check now'),
             lambda: self.check_updates(True)),
            (t('WOLF Update · História','WOLF Update · Historie','WOLF Update · History'), self.update_history),
            ('PTGamingSK – WOLF EDITION', lambda: webbrowser.open('https://ptgamingsk.github.io/'))])

    def button(self, parent, label, action, **pack):
        widget = ttk.Button(parent, text=label, width=0, command=lambda: self.safe(action))
        widget.pack(**pack)
        return widget

    def dropdown(self, label, actions, parent=None, icon=None):
        button = self.premium.action(parent or self.tools, icon or 'next', '  '+label,
                                     lambda: premium.menu(self, button, actions), 'Icon.TButton')
        button.configure(compound='left' if icon else 'right')
        if parent is None:
            button.pack(side='left', padx=2)
        else:
            button.pack(fill='x', pady=3)
        return button

    def icon_button(self, parent, icon, label, action, **pack):
        button = self.premium.action(parent, icon, label, action, 'Icon.TButton')
        button.configure(compound='image')
        for event in ('<Enter>', '<FocusIn>'):
            button.bind(event, lambda _, message=label: self.status.set(message))
        button.pack(**pack)
        return button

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
        self.settings_menu()
        if self.active:
            self.icon_button(self.tools, 'home', t('Domov','Domů','Home'),
                             lambda: self.tabs_ui.select(self.home), side='left', padx=(4, 0))
        self.icon_button(self.tools, 'menu', t('Navigačný panel','Navigační panel','Navigation panel'),
                         self.toggle_navigation, side='right', padx=(4, 0))
        if self.active:
            for icon, label, action in [
                ('save', t('Uložiť kópiu','Uložit kopii','Save copy'), self.save_copy),
                ('print', t('Tlačiť','Tisknout','Print'), self.print_pdf),
                ('search', t('Hľadať','Hledat','Find'), self.search),
                ('panel', t('Náhľady strán','Náhledy stránek','Page thumbnails'), self.toggle_thumbnails),
                ('tools', t('PDF nástroje','PDF nástroje','PDF tools'), self.toggle_tools),
                ('remove', t('Zavrieť kartu','Zavřít kartu','Close tab'), self.close_tab),
            ]:
                self.icon_button(self.tools, icon, label, action, side='left', padx=(4, 0))

    def document_tools(self, panel):
        t = self.t
        ttk.Label(panel, text=t('PDF nástroje','PDF nástroje','PDF tools'),
                  style='Track.TLabel').pack(anchor='w', pady=(3, 9))
        self.dropdown(t('Upraviť PDF','Upravit PDF','Edit PDF'), [
                (name, lambda tool=kind: self.select_mark(tool)) for kind, name in self.mark_names()
            ] + [(t('Späť','Zpět','Undo'), lambda: self.history(-1)),
                 (t('Znova','Znovu','Redo'), lambda: self.history(1))], parent=panel, icon='edit')
        self.dropdown(t('Správa strán','Správa stránek','Organize pages'), [
                (t('Otočiť doprava','Otočit doprava','Rotate right'), lambda: self.change(lambda w: w.pages[self.active.index].rotate(90))),
                (t('Odstrániť stranu','Odstranit stránku','Delete page'), self.remove_page),
                (t('Presunúť stranu','Přesunout stránku','Move page'), self.move_page),
                (t('Export vybraných strán','Export vybraných stránek','Export selected pages'), self.extract),
                (t('Rozdeliť po stranách','Rozdělit po stránkách','Split into individual pages'), self.split),
                (t('Kompresia bez úpravy obrázkov','Komprese bez úpravy obrázků','Compress without resampling'), lambda: self.change(pdf.compress))], parent=panel, icon='layers')
        self.dropdown(t('Exportovať','Exportovat','Export'), [
                (t('Aktuálna strana ako PNG','Aktuální stránka jako PNG','Current page as PNG'), self.png),
                (t('Kopírovať text strany','Kopírovat text stránky','Copy page text'), self.copy),
                (t('Text dokumentu','Text dokumentu','Document text'), lambda: self.text_export(False)),
                (t('Word (text)','Word (text)','Word (text)'), lambda: self.text_export(True)),
                (t('Tlačiť PDF','Tisknout PDF','Print PDF'), self.print_pdf)], parent=panel, icon='export')
        self.dropdown(t('Chrániť PDF','Chránit PDF','Protect PDF'), [
                (t('Šifrovať kópiu','Šifrovat kopii','Encrypt copy'), self.protect),
                (t('Odomknúť kópiu','Odemknout kopii','Unlock copy'), self.unlock)], parent=panel, icon='lock')
        self.premium.action(panel, 'scan', '  '+t('Rozpoznať text', 'Rozpoznat text', 'Recognize text'),
                            lambda: self.ocr(False)).pack(fill='x', pady=(9,3))
        self.premium.action(panel, 'bookmark', '  '+t('Záložky','Záložky','Bookmarks'),
                            self.bookmarks).pack(fill='x', pady=3)

    def tab_changed(self, event):
        if self.busy:
            if self.tabs_ui.select() != self.shown_tab:
                self.tabs_ui.select(self.shown_tab)
            return
        if self.tabs_ui.select() != self.shown_tab:
            self.safe(self.screen)

    def screen(self):
        selected = self.shown_tab = self.tabs_ui.select()
        self.active = self.tabs.get(selected)
        self.rail_mode = self.active.navigation if self.active else self.home_rail_mode
        self.apply_navigation()
        self.tabs_ui.tab(self.home, text=self.t('Domov','Domů','Home'))
        self.mark = None
        if self.resize_callback is not None:
            self.root.after_cancel(self.resize_callback)
            self.resize_callback = None
        for child in self.body.winfo_children():
            if child is self.home_content:
                child.pack_forget()
            else:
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
        key = self.lang, self.light, tuple(self.recent)
        if self.home_key != key:
            if self.home_content is not None:
                self.home_content.destroy()
            self.home_content = ttk.Frame(self.body)
            premium.home(self, self.home_content)
            self.home_key = key
        self.home_content.pack(fill='both', expand=True)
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
        controls.pack(side='bottom', fill='x', pady=(8, 0))
        self.icon_button(controls, 'previous', t('Predošlá strana','Předchozí stránka','Previous page'),
                         lambda: self.go(self.active.index - 1), side='left')
        self.icon_button(controls, 'next', t('Ďalšia strana','Další stránka','Next page'),
                         lambda: self.go(self.active.index + 1), side='left', padx=3)
        self.page_prompt = tk.StringVar()
        page_entry = ttk.Entry(controls, width=5, textvariable=self.page_prompt)
        page_entry.pack(side='left', padx=4)
        page_entry.bind('<Return>', lambda _: self.safe(lambda: self.go(int(self.page_prompt.get()) - 1)))
        ttk.Label(controls, text=f'/ {len(self.document)}', style='Muted.TLabel').pack(side='left', padx=(0, 10))
        self.zoom_label = tk.StringVar()
        self.icon_button(controls, 'zoom-out', t('Oddialiť','Oddálit','Zoom out'),
                         lambda: self.zoom(1/1.2), side='left')
        ttk.Label(controls, textvariable=self.zoom_label, width=6, anchor='center').pack(side='left')
        self.icon_button(controls, 'zoom-in', t('Priblížiť','Přiblížit','Zoom in'),
                         lambda: self.zoom(1.2), side='left')
        for label, mode in [
            (t('Celá strana','Celá stránka','Full page'), 'page'),
            (t('Prispôsobiť šírke','Přizpůsobit šířce','Fit width'), 'width'),
            (t('Skutočná veľkosť','Skutečná velikost','Actual size'), 'actual'),
        ]:
            button = ttk.Button(controls, text=label, width=0, style='Icon.TButton',
                                command=lambda selected=mode: self.safe(lambda: self.set_view_mode(selected)))
            button.pack(side='left', padx=(5, 0))

        self.docks = ttk.Frame(self.body)
        self.docks.pack(fill='both', expand=True)
        self.thumbnail_panel = ttk.Frame(self.docks, style='Rail.TFrame', width=117, padding=7)
        self.thumbnail_panel.pack_propagate(False)
        self.tool_panel = ttk.Frame(self.docks, style='Rail.TFrame', width=188, padding=10)
        self.tool_panel.pack_propagate(False)
        self.document_tools(self.tool_panel)
        self.build_thumbnails()
        area = self.page_area = ttk.Frame(self.docks)
        if self.show_thumbnails:
            self.thumbnail_panel.pack(side='left', fill='y', padx=(0, 8))
        if self.show_tools:
            self.tool_panel.pack(side='right', fill='y', padx=(8, 0))
        area.pack(side='left', fill='both', expand=True)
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
        self.canvas.bind('<Control-MouseWheel>', self.control_wheel)
        self.canvas.bind('<Control-Button-4>', lambda _: self.control_wheel(None, 1))
        self.canvas.bind('<Control-Button-5>', lambda _: self.control_wheel(None, -1))
        self.canvas.bind('<Button-4>', lambda _: self.canvas.yview_scroll(-3, 'units'))
        self.canvas.bind('<Button-5>', lambda _: self.canvas.yview_scroll(3, 'units'))
        self.page_sizes = {}
        self.render_key = None
        self.body.update_idletasks()
        self.go(self.active.index)
        self.canvas.bind('<Configure>', self.queue_viewport)

    def queue_viewport(self, event):
        if self.busy:
            return
        if self.resize_callback is not None:
            self.root.after_cancel(self.resize_callback)
        self.resize_callback = self.root.after(80, lambda: self.safe(self.reflow_viewport))

    def reflow_viewport(self):
        self.resize_callback = None
        if self.busy or not self.active or not self.document or self.mark:
            return
        if self.active.view_mode in ('page', 'width'):
            self.go(self.active.index, keep_scroll=True)
        else:
            self.place_page()

    def toggle_thumbnails(self):
        self.show_thumbnails = not self.show_thumbnails
        if self.show_thumbnails:
            self.thumbnail_panel.pack(side='left', fill='y', before=self.page_area, padx=(0, 8))
            self.refresh_thumbnails()
        else:
            self.thumbnail_panel.pack_forget()
        self.persist()

    def toggle_tools(self):
        self.show_tools = not self.show_tools
        if self.show_tools:
            self.tool_panel.pack(side='right', fill='y', before=self.page_area, padx=(8, 0))
        else:
            self.tool_panel.pack_forget()
        self.persist()

    def go(self, index, keep_scroll=False):
        if not self.document or not len(self.document):
            return
        tab = self.active
        tab.index = min(max(index, 0), len(self.document)-1)
        self.page_prompt.set(str(tab.index + 1))
        scroll = self.canvas.yview()[0] if keep_scroll else 0
        if tab.index not in self.page_sizes:
            self.page_sizes[tab.index] = winprint.page_size(self.document, tab.index)
        page_width, page_height = self.page_sizes[tab.index]
        baseline = page_width * 96 / 72
        if tab.view_mode in ('page', 'width'):
            ratios = [(self.canvas.winfo_width() - 36) / page_width]
            if tab.view_mode == 'page':
                ratios.append((self.canvas.winfo_height() - 36) / page_height)
            tab.zoom = max(1 / baseline, min(ratios) * 72 / 96)
        elif tab.view_mode == 'actual':
            tab.zoom = 1.0
        # PDFium already caps the longest rendered edge to 4000 pixels.
        # Key the displayed frame by the effective raster width, so viewport
        # changes that leave the raster unchanged only reposition the image.
        requested = min(baseline * tab.zoom, 4000 * page_width / max(page_width, page_height))
        key = tab.index, max(1, int(requested))
        if key != self.render_key:
            with pdf.render(self.document, tab.index, key[1]) as image:
                self.size = image.size
                from PIL import ImageTk
                self.preview = ImageTk.PhotoImage(image, master=self.root)
            self.render_key = key
        self.zoom_label.set(f'{round(100 * self.size[0] / baseline)}%')
        self.place_page()
        self.canvas.yview_moveto(scroll)
        if not keep_scroll:
            self.canvas.xview_moveto(0)
        if self.show_thumbnails:
            self.refresh_thumbnails()
        prefix = '●  ' if tab.dirty else ''
        self.status.set(f'{prefix}{tab.name}   ·   {tab.index+1} / {len(self.document)}')

    def place_page(self):
        self.canvas.delete('page')
        self.offset = max(16, (self.canvas.winfo_width() - self.size[0]) // 2), 16
        self.canvas.create_image(*self.offset, image=self.preview, anchor='nw', tags='page')
        self.canvas.tag_lower('page')
        self.canvas.configure(scrollregion=(0, 0, self.offset[0] + self.size[0]+16, self.size[1]+32))

    def scroll(self, event):
        self.canvas.yview_scroll(-3 if event.delta > 0 else 3, 'units')

    def control_wheel(self, event, direction=None):
        if self.busy:
            return 'break'
        step = direction if direction is not None else event.delta
        if step and not self.mark:
            self.safe(lambda: self.zoom(1.12 if step > 0 else 1 / 1.12))
        return 'break'

    def fit(self):
        self.set_view_mode('page')

    def set_view_mode(self, mode):
        self.active.view_mode = mode
        self.go(self.active.index)

    def zoom(self, scale):
        if self.mark:
            return
        self.active.view_mode = 'manual'
        self.active.zoom = min(4, max(.03, self.active.zoom * scale))
        self.go(self.active.index, keep_scroll=True)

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
        def validate(password):
            with pdf.pdfium.PdfDocument(source, password=password or None) as document:
                if not len(document):
                    raise ValueError('Empty PDF.')
            return True

        password = ''
        # Test encryption without decrypting, so protected PDFs can prompt on Tk.
        def probe():
            from pypdf import PdfReader
            try:
                return validate('')
            except Exception as error:
                if isinstance(error, pdf.pdfium.PdfiumError) and PdfReader(source).is_encrypted:
                    return False
                raise
        if not self.background(probe):
            password = sd.askstring(TITLE, self.t('Heslo PDF','Heslo PDF','PDF password'), show='•')
            if password is None:
                return
            self.background(lambda: validate(password))
        self.add_tab(source.name, source, password=password)
        path = str(source.resolve())
        self.recent = [path] + [p for p in self.recent if p != path][:11]
        self.persist()

    def add_tab(self, name, source=None, password=''):
        local = self.temp()
        if source is None:
            pdf.empty(local)
        else:
            try:
                self.background(lambda: shutil.copyfile(source, local))
            except Exception:
                local.unlink(missing_ok=True)
                raise
        frame = ttk.Frame(self.tabs_ui, height=1)
        self.tabs[str(frame)] = Tab(name, [local], password=password, dirty=source is None, last_rail=self.last_navigation)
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
        if self.busy:
            return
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
            self.background(lambda: pdf.edit(tab.path, out, operation))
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
        if self.busy:
            return
        self.mark = None
        if self.full:
            self.fullscreen()
        if self.active:
            self.canvas.configure(cursor='')
            self.go(self.active.index)

    def fullscreen(self):
        if self.busy:
            return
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

    def background(self, action):
        from desktop_tasks import run
        return run(self, action)

    def staged(self, dest, action):
        def save():
            with tempfile.TemporaryDirectory(dir=Path(dest).parent, prefix='.wolf-') as folder:
                temp = Path(folder) / Path(dest).name
                action(temp)
                # Create a new destination exclusively.
                with open(dest, 'xb') as output, temp.open('rb') as source:
                    try:
                        shutil.copyfileobj(source, output)
                    except Exception:
                        output.close()
                        Path(dest).unlink(missing_ok=True)
                        raise
        self.background(save)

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
        def run_split():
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
            return out
        mb.showinfo(TITLE, str(self.background(run_split)))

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

    def build_thumbnails(self):
        panel = self.thumbnail_panel
        t = self.t
        ttk.Label(panel, text=t('Strany','Stránky','Pages'), style='Track.TLabel').pack(anchor='w')
        nav = ttk.Frame(panel, style='Rail.TFrame')
        nav.pack(side='bottom', fill='x')
        self.icon_button(nav, 'previous', t('Predošlé náhľady','Předchozí náhledy','Previous thumbnails'),
                         lambda: self.go(self.thumbnail_start-1), side='left')
        self.icon_button(nav, 'next', t('Ďalšie náhľady','Další náhledy','Next thumbnails'),
                         lambda: self.go(self.thumbnail_stop), side='right')
        canvas = tk.Canvas(panel, bg=self.premium.palette['rail'], highlightthickness=0)
        scroll = ttk.Scrollbar(panel, orient='vertical', style='Vertical.Wolf.TScrollbar', command=canvas.yview)
        scroll.pack(side='right', fill='y')
        canvas.pack(fill='both', expand=True, pady=5)
        canvas.configure(yscrollcommand=scroll.set)
        self.thumbnail_rows = rows = ttk.Frame(canvas, style='Rail.TFrame')
        frame = canvas.create_window(0, 0, window=rows, anchor='nw')
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(frame, width=e.width))
        rows.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
        self.thumbnail_canvas = canvas
        self.thumbnail_start = -1
        self.thumbnail_stop = 0
        self.thumbnail_items = {}

    def refresh_thumbnails(self):
        from PIL import ImageTk
        index = self.active.index
        start = index // 6 * 6
        if start != self.thumbnail_start:
            self.thumbnail_start = start
            self.thumbnail_stop = min(start + 6, len(self.document))
            for item in self.thumbnail_items.values():
                item.destroy()
            self.thumbnail_items.clear()
            for page_index in range(start, self.thumbnail_stop):
                with pdf.render(self.document, page_index, wanted=73) as picture:
                    picture.thumbnail((73, 92))
                    photo = ImageTk.PhotoImage(picture, master=self.root)
                button = ttk.Button(self.thumbnail_rows, text=str(page_index+1), image=photo, compound='top',
                                    command=lambda page=page_index: self.safe(lambda: self.go(page)),
                                    width=0)
                button.image = photo
                button.pack(fill='x', pady=(0, 4))
                self.thumbnail_items[page_index] = button
            self.thumbnail_canvas.yview_moveto(0)
        for page_index, button in self.thumbnail_items.items():
            button.configure(style='SelectedThumb.TButton' if page_index == index else 'Thumb.TButton')
        self.thumbnail_rows.update_idletasks()
        current = self.thumbnail_items[index]
        view = self.thumbnail_canvas
        if current.winfo_y() < view.canvasy(0) or current.winfo_y() + current.winfo_height() > view.canvasy(view.winfo_height()):
            view.yview_moveto(current.winfo_y() / max(1, self.thumbnail_rows.winfo_height()))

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
        def find():
            matches = []
            for index in range(len(self.document)):
                text = pdf.page_text(self.document, index).replace('\r', '').replace('\n', ' ')
                position = text.casefold().find(query.casefold())
                if position >= 0:
                    matches.append((f'{index+1}   ·   {text[max(0, position-28):position+70]}', index))
            return matches
        matches = self.background(find)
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
        from printpreview import preview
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


def capture_window(window, name, minimum=(400, 300)):
    import ctypes as c
    from ctypes import wintypes as w
    from PIL import ImageGrab

    window.update()
    ancestor = c.windll.user32.GetAncestor
    ancestor.argtypes = (w.HWND, w.UINT)
    ancestor.restype = w.HWND
    handle = ancestor(window.winfo_id(), 2)
    with ImageGrab.grab(window=handle) as picture:
        if picture.width < minimum[0] or picture.height < minimum[1] or all(
                low == high for low, high in picture.getextrema()):
            raise RuntimeError(f'Invalid screenshot: {name}')
        picture.save(Path(os.environ['WOLF_UI_CAPTURES']) / name)


def capture_home(root, studio):
    folder = Path(studio.work.name) / 'verify-ui'
    folder.mkdir()
    files = [folder / name for name in ('Príručka WOLF PDF Studio.pdf', 'Poznámky k vydaniu.pdf')]
    for file in files:
        pdf.empty(file)
    studio.recent = [str(file) for file in files]
    studio.persist()
    studio.screen()
    capture_window(root, 'WOLF-PDF-Studio-1.1.5-Domov.png')
    studio.theme()
    capture_window(root, 'WOLF-PDF-Studio-1.1.5-Svetly.png')
    studio.theme()
    studio.toggle_navigation()
    assert studio.rail_mode == 1
    studio.toggle_navigation()
    assert studio.rail_mode == 2 and not studio.rail.winfo_manager()
    studio.toggle_navigation()
    assert studio.rail_mode == 0 and studio.rail.winfo_manager()
    studio.forget_recent(str(files[1]))
    assert files[1].is_file()
    assert json.loads(CONFIG.read_text(encoding='utf-8'))['recent'] == [str(files[0])]
    studio.recent.clear()
    studio.persist()


def full_hd_workspace(root, studio):
    from PIL import ImageGrab

    with ImageGrab.grab() as display:
        assert display.size == (1920, 1080), display.size
    fixture = Path(studio.work.name) / 'Kontrola pracovného priestoru.pdf'
    writer = pdf.PdfWriter()
    writer.add_blank_page(595, 842)
    writer.add_blank_page(842, 595)
    pdf.add_mark(writer, 0, 'text', [(.19, .2)], 'WOLF PDF Studio 1.1.5')
    pdf.add_mark(writer, 1, 'text', [(.19, .2)], 'Landscape')
    pdf.write(writer, fixture)
    studio.fullscreen()
    root.update()
    studio.open_one(fixture)
    root.update()
    assert (root.winfo_width(), root.winfo_height()) == (1920, 1080)
    assert studio.active.view_mode == 'page' and not studio.rail.winfo_manager()
    assert studio.thumbnail_panel.winfo_manager()
    for page in (0, 1, 0):
        studio.go(page)
        assert studio.size[0] + 32 <= studio.canvas.winfo_width()
        assert studio.size[1] + 32 <= studio.canvas.winfo_height()
    studio.set_view_mode('width')
    assert abs(studio.size[0] - (studio.canvas.winfo_width()-36)) <= 2
    studio.set_view_mode('actual')
    assert studio.zoom_label.get() == '100%'
    root.update()
    studio.canvas.event_generate('<MouseWheel>', state=0x4, delta=120, x=100, y=120)
    assert studio.active.view_mode == 'manual' and studio.active.zoom > 1
    studio.toggle_navigation()
    assert studio.rail.winfo_manager()
    studio.toggle_navigation()
    if studio.rail.winfo_manager():
        studio.toggle_navigation()
    studio.toggle_tools()
    assert not json.loads(CONFIG.read_text(encoding='utf-8'))['workspace']['tools']
    studio.toggle_tools()
    root.update()
    studio.fit()
    capture_window(root, 'WOLF-PDF-Studio-1.1.5-Pracovny-priestor-1920x1080.png', minimum=(1920,1080))
    studio.close_tab()
    studio.fullscreen()
    root.update()


def desktop_smoke(root, studio):
    if sys.platform == 'win32' and not hasattr(root, 'drop_target_register'):
        raise RuntimeError('Frozen drag-and-drop component unavailable.')
    root.update()
    if os.environ.get('WOLF_UI_CAPTURES'):
        capture_home(root, studio)
        full_hd_workspace(root, studio)
    # Verify the worker uses a different thread while Tk dispatches callbacks.
    from time import sleep
    ready = []
    root.after(12, lambda: ready.append(True))
    worker = studio.background(lambda: (sleep(.06), threading.get_ident())[1])
    assert worker != threading.get_ident() and ready == [True]
    if sys.platform == 'win32':
        from unittest.mock import patch
        network_started = threading.Event()
        network_release = threading.Event()
        finished = tk.BooleanVar(root)
        responsive = []

        def slow_check():
            network_started.set()
            if not network_release.wait(4):
                raise TimeoutError('Update test did not get a Tk event while network I/O was pending.')
            return None

        def release_network():
            responsive.append(network_started.is_set() and studio.updating)
            network_release.set()

        def wait_for_update():
            if studio.updating:
                root.after(20, wait_for_update)
            else:
                finished.set(True)

        with patch.object(updates, 'releases', side_effect=slow_check):
            studio.check_updates(False)
            root.after(80, release_network)
            root.after(20, wait_for_update)
            root.wait_variable(finished)
        assert responsive == [True]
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
        capture_window(root, 'WOLF-PDF-Studio-1.1.5-Dokument.png')
        settings = next(child for child in studio.tools.winfo_children()
                        if isinstance(child, ttk.Button) and 'Nastavenia' in child.cget('text'))
        settings.invoke()
        menu_window = next(child for child in root.winfo_children()
                           if isinstance(child, tk.Toplevel) and child.winfo_viewable())
        try:
            assert menu_window.grab_current() == menu_window
            capture_window(menu_window, 'WOLF-PDF-Studio-1.1.5-Menu.png', minimum=(150, 100))
        finally:
            menu_window.destroy()
        assert studio.zoom_label.get().endswith('%') and 0 in studio.thumbnail_items
        studio.toggle_tools()
        assert not studio.tool_panel.winfo_manager()
        studio.toggle_tools()
        studio.toggle_thumbnails()
        assert not studio.thumbnail_panel.winfo_manager()
        studio.toggle_thumbnails()
        studio.history(-1)
    if sys.platform == 'win32':
        from contextlib import nullcontext
        from unittest.mock import patch
        paper = winprint.Paper(2480, 3508, 40, 50, 2400, 3408, 300, 300)
        opened = []

        def close_preview():
            title = studio.t('Náhľad pred tlačou', 'Náhled před tiskem', 'Print preview')
            for child in root.winfo_children():
                if isinstance(child, tk.Toplevel) and child.title() == title:
                    opened.append(child.title())
                    if os.environ.get('WOLF_UI_CAPTURES'):
                        # The preview has entered its modal loop after rendering.
                        capture_window(child, 'WOLF-PDF-Studio-1.1.5-Tlac.png')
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
    probe = os.environ.get('WOLF_STARTUP_PROBE')
    if smoke or probe:
        BASE = Path(tempfile.mkdtemp(prefix='wolf-smoke-'))
        CONFIG = BASE / 'settings.json'
    BASE.mkdir(parents=True, exist_ok=True)
    from logging.handlers import RotatingFileHandler
    logging.basicConfig(level=logging.WARNING, handlers=[RotatingFileHandler(
        BASE / 'wolf.log', maxBytes=750_000, backupCount=2, encoding='utf-8')],
        format='%(asctime)s %(levelname)s %(message)s')
    root = Root()
    root.withdraw()
    splash = splash_screen(root, ASSETS / 'wolf-splash.png')
    if smoke and os.environ.get('WOLF_UI_CAPTURES'):
        capture_window(splash, 'WOLF-PDF-Studio-1.1.5-Splash.png', minimum=(400, 200))
    studio = Studio(root)
    present(root, splash)
    if probe:
        def record_ready():
            from time import perf_counter
            Path(probe).write_text(str(perf_counter()), encoding='ascii')
            root.destroy()
        root.after_idle(record_ready)
        root.mainloop()
        return
    if smoke:
        try:
            desktop_smoke(root, studio)
        except Exception:
            import traceback
            target = Path(os.environ.get('RUNNER_TEMP', tempfile.gettempdir())) / 'wolf-pdf-smoke.txt'
            target.write_text(traceback.format_exc(), encoding='utf-8')
            root.destroy()
            raise SystemExit(1)
        return
    root.after(1400, lambda: studio.check_updates(False))
    if sys.argv[1:]:
        root.after_idle(lambda: studio.open_paths(sys.argv[1:]))
    root.mainloop()


if __name__ == '__main__':
    main()
