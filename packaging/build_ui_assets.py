"""Regenerate the startup PNG catalog from the source SVG, logo and themes."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
from xml.etree import ElementTree

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from premium import DARK, LIGHT


def encode(image):
    output = BytesIO()
    image.save(output, format='PNG')
    return base64.b64encode(output.getvalue()).decode('ascii')


def build():
    folder = ROOT / 'assets'
    svg = '{http://www.w3.org/2000/svg}'
    catalog = ElementTree.parse(folder / 'tools.svg').getroot()
    assets = {}
    colors = {palette[tone] for palette in (DARK, LIGHT)
              for tone in ('accent', 'muted', 'on_accent', 'ink')}
    for symbol in catalog.findall(svg + 'symbol'):
        for color in sorted(colors):
            art = Image.new('RGBA', (96, 96))
            pen = ImageDraw.Draw(art)
            for line in symbol.findall(svg + 'polyline'):
                points = [tuple(int(value)*4 for value in pair.split(','))
                          for pair in line.get('points').split()]
                pen.line(points, fill=color, width=7, joint='curve')
                for x, y in (points[0], points[-1]):
                    pen.ellipse((x-3, y-3, x+3, y+3), fill=color)
            assets[f'icon:{symbol.get("id")}:{color}'] = encode(
                art.resize((22,22), Image.Resampling.LANCZOS))

    for p in (DARK, LIGHT):
        pairs = {(p[fill], p[outline]) for fill, outline in [
            ('panel','edge'), ('hover','accent'), ('panel','accent'), ('art','accent'),
            ('accent','accent'), ('primary_hover','accent'), ('rail','rail'),
            ('rail','accent'), ('hero','art'), ('hero','accent'),
        ]}
        for fill, outline in sorted(pairs):
            shape = Image.new('RGBA', (48, 48))
            ImageDraw.Draw(shape).rounded_rectangle((1,1,46,46), radius=19, fill=fill,
                                                    outline=outline, width=2)
            assets[f'tile:{fill}:{outline}'] = encode(shape.resize((24,24), Image.Resampling.LANCZOS))
    with Image.open(folder / 'wolf.png') as original:
        original.resize((110,110), Image.Resampling.LANCZOS).save(folder / 'wolf-hero.png')
        original = original.convert('RGBA')
        for name, stride in [('icon',13), ('splash',6)]:
            sample = Image.new('RGBA', ((original.width+stride-1)//stride,
                                        (original.height+stride-1)//stride))
            sample.putdata([original.getpixel((x,y)) for y in range(0,original.height,stride)
                            for x in range(0,original.width,stride)])
            sample.save(folder / f'wolf-{name}.png')
    (folder / 'ui-images.json').write_text(json.dumps(assets, sort_keys=True, separators=(',', ':'))+'\n',
                                           encoding='ascii')


if __name__ == '__main__':
    build()
