"""WOLF EDITION desktop theme, vector icons, and home workspace."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk


DARK = {
    'base': '#101211', 'panel': '#202521', 'rail': '#171a18', 'ink': '#f0f5f1',
    'muted': '#aebbb1', 'edge': '#343e36', 'hover': '#2b3b2e',
    'accent': '#53FC18', 'on_accent': '#101211', 'primary_hover': '#79ff47',
    'hero': '#19291e', 'art': '#294933', 'paper': '#141715',
}
LIGHT = {
    'base': '#edf1ee', 'panel': '#ffffff', 'rail': '#e1e9e3', 'ink': '#15221a',
    'muted': '#465a4b', 'edge': '#c5d2c8', 'hover': '#dcebdd',
    'accent': '#286a13', 'on_accent': '#ffffff', 'primary_hover': '#357e1d',
    'hero': '#dceee0', 'art': '#c4dfc8', 'paper': '#dce4de',
}

# Coordinates describe scalable line artwork on a 24 × 24 grid.
ICONS = {
    'home': [[(3,11),(12,3),(21,11)], [(5,9),(5,21),(10,21),(10,15),(14,15),(14,21),(19,21),(19,9)]],
    'folder': [[(3,19),(3,6),(10,6),(12,9),(21,9),(21,19),(3,19)]],
    'file': [[(6,3),(14,3),(19,8),(19,21),(6,21),(6,3)], [(14,3),(14,8),(19,8)], [(9,14),(16,14)], [(9,17),(16,17)]],
    'merge': [[(3,5),(7,5),(16,18),(21,18)], [(17,14),(21,18),(17,22)], [(3,19),(7,19),(10,15)], [(13,10),(16,6),(21,6)], [(17,2),(21,6),(17,10)]],
    'image': [[(3,4),(21,4),(21,20),(3,20),(3,4)], [(4,18),(9,12),(13,16),(16,12),(20,16)], [(15,8),(17,8)]],
    'scan': [[(3,8),(3,3),(8,3)], [(16,3),(21,3),(21,8)], [(21,16),(21,21),(16,21)], [(8,21),(3,21),(3,16)], [(7,9),(17,9)], [(7,12),(17,12)], [(7,15),(14,15)]],
    'drop': [[(12,3),(12,15)], [(7,10),(12,15),(17,10)], [(4,15),(4,21),(20,21),(20,15)]],
    'remove': [[(6,6),(18,18)], [(18,6),(6,18)]],
    'theme': [[(18,3),(14,3),(9,7),(8,12),(11,17),(16,18),(21,15),(20,19),(16,22),(10,22),(5,19),(2,14),(3,9),(8,4),(13,2),(18,3)]],
}


class Theme:
    def __init__(self, studio):
        self.studio = studio
        self.style = studio.style
        self.tiles = {}
        self.icons = {}
        self.elements = set()

    def icon(self, name, tone='accent', size=22):
        key = (name, self.palette[tone], size)
        if key not in self.icons:
            art = Image.new('RGBA', (96, 96))
            pen = ImageDraw.Draw(art)
            for path in ICONS[name]:
                pen.line([(x*4, y*4) for x, y in path], fill=key[1], width=7, joint='curve')
            self.icons[key] = ImageTk.PhotoImage(art.resize((size, size), Image.Resampling.LANCZOS),
                                                 master=self.studio.root)
        return self.icons[key]

    def rounded(self, color, edge):
        key = (color, edge)
        if key not in self.tiles:
            shape = Image.new('RGBA', (48, 48))
            ImageDraw.Draw(shape).rounded_rectangle((1,1,46,46), radius=19, fill=color,
                                                    outline=edge, width=2)
            self.tiles[key] = ImageTk.PhotoImage(shape.resize((24,24), Image.Resampling.LANCZOS),
                                                 master=self.studio.root)
        return self.tiles[key]

    def button(self, style, color, hover, border, ink, padding, font):
        element = style.replace('.TButton', '') + '.surface.' + ('light' if self.studio.light else 'dark')
        p = self.palette
        if element not in self.elements:
            self.style.element_create(element, 'image', self.rounded(color, border),
                                      ('disabled', self.rounded(color, border)),
                                      ('pressed', self.rounded(p['art'], p['accent'])),
                                      ('active', self.rounded(hover, p['accent'])),
                                      ('focus', self.rounded(color, p['accent'])),
                                      border=10, sticky='nsew')
            self.elements.add(element)
        self.style.layout(style, [(element, {'sticky':'nsew', 'children': [
            ('Button.padding', {'sticky':'nsew', 'children': [('Button.label', {'sticky':'nsew'})]})
        ]})])
        self.style.configure(style, padding=padding, foreground=ink, background=p['base'], font=font,
                             anchor='w' if style in ('Rail.TButton','Card.TButton','Recent.TButton') else 'center')
        self.style.map(style, foreground=[('disabled', p['muted'])],
                       background=[('active', p['base']), ('pressed', p['base'])])

    def apply(self):
        p = self.palette = LIGHT if self.studio.light else DARK
        s = self.style
        font = ('Segoe UI', 10)
        s.configure('.', background=p['base'], foreground=p['ink'], font=font)
        s.configure('Rail.TFrame', background=p['rail'])
        s.configure('Header.TFrame', background=p['base'])
        s.configure('Panel.TFrame', background=p['panel'])
        for name, size, tone, surface, weight in [
            ('Logo', 13, 'ink', 'rail', 'bold'), ('RailMeta', 9, 'muted', 'rail', 'normal'),
            ('Brand', 10, 'accent', 'base', 'bold'), ('Section', 15, 'ink', 'base', 'bold'),
            ('Muted', 10, 'muted', 'base', 'normal'), ('Status', 9, 'muted', 'base', 'normal'),
        ]:
            s.configure(name+'.TLabel', background=p[surface], foreground=p[tone],
                        font=('Segoe UI', size, weight))
        self.button('TButton', p['panel'], p['hover'], p['edge'], p['ink'], (11,7), font)
        self.button('Primary.TButton', p['accent'], p['primary_hover'], p['accent'],
                    p['on_accent'], (17,9), ('Segoe UI', 11, 'bold'))
        self.button('Rail.TButton', p['rail'], p['hover'], p['rail'], p['ink'], (12,9), font)
        self.button('Card.TButton', p['panel'], p['hover'], p['edge'], p['ink'], (12,14),
                    ('Segoe UI', 10, 'bold'))
        self.button('Recent.TButton', p['panel'], p['hover'], p['edge'], p['ink'], (12,8), font)
        self.button('Drop.TButton', p['hero'], p['hover'], p['art'], p['ink'], (13,16), font)
        s.configure('TMenubutton', background=p['panel'], padding=(7,7), borderwidth=0, relief='flat')
        s.map('TMenubutton', background=[('active',p['hover']), ('pressed',p['hover'])])
        s.configure('TNotebook', background=p['base'], borderwidth=0, tabmargins=0,
                    lightcolor=p['base'], darkcolor=p['base'], bordercolor=p['base'])
        s.configure('TNotebook.Tab', lightcolor=p['base'], darkcolor=p['base'],
                    bordercolor=p['base'])
        s.configure('TNotebook.Tab', background=p['rail'], borderwidth=0, padding=(13,7))
        s.map('TNotebook.Tab', background=[('selected',p['panel']), ('active',p['hover'])],
              foreground=[('selected',p['accent'])])
        for name in ('TEntry','TSpinbox','TCombobox'):
            s.configure(name, fieldbackground=p['panel'], foreground=p['ink'], insertcolor=p['ink'],
                        bordercolor=p['edge'], lightcolor=p['edge'], darkcolor=p['edge'],
                        selectbackground=p['hover'], selectforeground=p['ink'])
            s.map(name, fieldbackground=[('disabled',p['rail'])], foreground=[('disabled',p['muted'])])
        for name in ('TRadiobutton','TCheckbutton'):
            s.configure(name, indicatorbackground=p['panel'], indicatorforeground=p['accent'])
            s.map(name, background=[('active',p['base'])], foreground=[('active',p['accent'])])
        for orientation in ('Horizontal', 'Vertical'):
            target = f'{orientation}.Wolf.TScrollbar'
            s.layout(target, s.layout(f'{orientation}.TScrollbar'))
            s.configure(target, background=p['panel'], troughcolor=p['base'],
                        bordercolor=p['base'], arrowcolor=p['muted'],
                        lightcolor=p['panel'], darkcolor=p['panel'], relief='flat')
            s.map(target, background=[('disabled',p['rail']), ('active',p['hover'])],
                  troughcolor=[('disabled',p['base'])], arrowcolor=[('disabled',p['edge'])])
        self.studio.root.configure(bg=p['base'])

    def action(self, parent, name, label, callback, style='TButton', tone='accent'):
        return ttk.Button(parent, text=label, image=self.icon(name, tone),
                          compound='left', width=0, style=style, command=lambda: self.studio.safe(callback))


def home(studio):
    t, theme = studio.t, studio.premium
    p = theme.palette
    parent = studio.body
    hero = tk.Canvas(parent, height=190, bg=p['base'], highlightthickness=0)
    hero.pack(fill='x', pady=(0, 16))
    with Image.open(studio.asset_dir / 'wolf.png') as art:
        wolf = ImageTk.PhotoImage(art.resize((110,110), Image.Resampling.LANCZOS), master=hero)
    hero.logo = wolf
    open_button = theme.action(hero, 'folder', t('  Otvoriť PDF','  Otevřít PDF','  Open PDF'),
                               studio.open_dialog, 'Primary.TButton','on_accent')

    def draw(event):
        width = event.width
        height = event.height
        hero.delete('scene')
        r = 18
        hero.create_polygon(r,1,width-r,1,width-1,1,width-1,r,width-1,height-r,width-1,height-1,
                            width-r,height-1,r,height-1,1,height-1,1,height-r,1,r,1,1,
                            fill=p['hero'], outline=p['art'], smooth=True, splinesteps=24, tags='scene')
        for offset in (0, 24, 48):
            hero.create_line(width-195+offset, 13, width-124+offset, height-14, width-24+offset, height-14,
                             fill=p['art'], width=1, tags='scene')
        hero.create_image(width-101, height//2, image=wolf, tags='scene')
        hero.create_text(25, 23, text='WOLF EDITION', anchor='nw', fill=p['accent'],
                         font=('Segoe UI', 10, 'bold'), tags='scene')
        hero.create_text(24, 44, text='WOLF PDF Studio', anchor='nw', fill=p['ink'],
                         font=('Segoe UI', 28, 'bold'), tags='scene')
        hero.create_text(26, 94, text=t('Prezeraj, upravuj a tlač svoje PDF.',
                                        'Prohlížej, upravuj a tiskni svá PDF.',
                                        'View, edit and print your PDFs.'),
                         anchor='nw', fill=p['muted'], font=('Segoe UI', 11), tags='scene')
        hero.tag_lower('scene')

    def reveal(step=0):
        if not hero.winfo_exists():
            return
        hero.delete('accent-motion')
        hero.create_line(27, 181, 27 + min(6, step) * 8, 181, fill=p['accent'],
                         width=2, capstyle='round', tags='accent-motion')
        if step < 6:
            hero.after(17, reveal, step + 1)

    hero.bind('<Configure>', draw)
    reveal()
    hero.create_window(24, 125, anchor='nw', window=open_button)
    ttk.Label(parent, text=t('Rýchle nástroje','Rychlé nástroje','Quick tools'),
              style='Section.TLabel').pack(anchor='w', pady=(0, 7))
    cards = ttk.Frame(parent)
    cards.pack(fill='x', pady=(0, 16))
    for col, (name, label, action) in enumerate([
        ('file', t('Nové PDF','Nové PDF','New PDF'), studio.new),
        ('merge', t('Zlúčiť PDF','Sloučit PDF','Merge PDF'), studio.merge),
        ('image', t('Obrázky do PDF','Obrázky do PDF','Images to PDF'), studio.from_images),
        ('scan', t('OCR obrázka','OCR obrázku','Image OCR'), lambda: studio.ocr(True)),
    ]):
        cards.columnconfigure(col, weight=1, uniform='tools')
        button = theme.action(cards, name, '  '+label, action, 'Card.TButton')
        button.grid(row=0, column=col, sticky='ew', padx=(0, 7 if col < 3 else 0))

    lower = ttk.Frame(parent)
    lower.pack(fill='both', expand=True)
    lower.columnconfigure(0, weight=3, uniform='panels')
    lower.columnconfigure(1, weight=2, uniform='panels')
    lower.rowconfigure(0, weight=1)
    recent = ttk.Frame(lower)
    recent.grid(row=0, column=0, sticky='nsew', padx=(0, 15))
    ttk.Label(recent, text=t('Posledné dokumenty','Poslední dokumenty','Recent documents'),
              style='Section.TLabel').pack(anchor='w', pady=(0, 7))
    if not studio.recent:
        ttk.Label(recent, text=t('Zatiaľ bez otvorených dokumentov.',
                                  'Zatím bez otevřených dokumentů.',
                                  'No recently opened documents.'), style='Muted.TLabel').pack(anchor='w')
    else:
        history(recent, studio, theme)

    drop = ttk.Frame(lower)
    drop.grid(row=0, column=1, sticky='nsew')
    ttk.Label(drop, text=t('Pridať dokumenty','Přidat dokumenty','Add documents'),
              style='Section.TLabel').pack(anchor='w', pady=(0, 7))
    button = theme.action(drop, 'drop', t('Presuň PDF sem','Přetáhni PDF sem','Drop PDFs here'),
                          studio.open_dialog, 'Drop.TButton')
    button.configure(compound='top')
    button.pack(fill='x')
    if hasattr(button, 'drop_target_register'):
        from tkinterdnd2 import DND_FILES
        button.drop_target_register(DND_FILES)
        button.dnd_bind('<<DropEnter>>', lambda _: button.state(['active']))
        button.dnd_bind('<<DropLeave>>', lambda _: button.state(['!active']))
        button.dnd_bind('<<Drop>>', studio.drop_files)
    ttk.Label(drop, text=t('alebo klikni a vyber súbory','nebo klikni a vyber soubory',
                            'or click to browse'), style='Muted.TLabel').pack(anchor='center', pady=7)


def history(parent, studio, theme):
    p, t = theme.palette, studio.t
    canvas = tk.Canvas(parent, bg=p['base'], highlightthickness=0, height=135)
    bar = ttk.Scrollbar(parent, orient='vertical', command=canvas.yview,
                        style='Vertical.Wolf.TScrollbar')
    canvas.pack(side='left', fill='both', expand=True)

    def scroll_status(first, last):
        bar.set(first, last)
        if float(first) <= 0 and float(last) >= 1:
            bar.pack_forget()
        elif not bar.winfo_manager():
            bar.pack(side='right', fill='y', before=canvas)

    canvas.configure(yscrollcommand=scroll_status)
    rows = ttk.Frame(canvas)
    pane = canvas.create_window((0,0), anchor='nw', window=rows)
    rows.bind('<Configure>', lambda _: canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>', lambda event: canvas.itemconfigure(pane, width=event.width))
    for path in studio.recent:
        line = ttk.Frame(rows)
        line.pack(fill='x', pady=(0, 4))
        name = Path(path).name
        open_doc = theme.action(line, 'file', '  '+(name if len(name) <= 32 else name[:28]+'…'),
                                lambda source=path: studio.open_paths([source]), 'Recent.TButton')
        for event_name in ('<Enter>', '<FocusIn>'):
            open_doc.bind(event_name, lambda _, source=path: studio.status.set(source))
        open_doc.pack(side='left', fill='x', expand=True)
        remove = theme.action(line, 'remove', '',
                              lambda source=path: studio.forget_recent(source), tone='muted')
        remove.configure(takefocus=True, width=1, compound='image')
        remove.bind('<FocusIn>', lambda _, source=path: studio.status.set(
            t('Odstrániť z histórie', 'Odebrat z historie', 'Remove from history') + ' · ' + Path(source).name))
        remove.bind('<Enter>', lambda _, source=path: studio.status.set(
            t('Odstrániť z histórie', 'Odebrat z historie', 'Remove from history') + ' · ' + Path(source).name))
        remove.pack(side='right', padx=(5,1))
        for widget in (line, open_doc, remove):
            widget.bind('<MouseWheel>', lambda event: canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units'))
