"""Local PDF operations shared by the desktop app and integration tests."""
import io
import os
import shutil
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Text
from pypdf.constants import UserAccessPermissions as Permissions
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

FONT = 'WolfSans'
pdfmetrics.registerFont(TTFont(FONT, str(Path(__file__).parent / 'assets/DejaVuSans.ttf')))
CREATE_FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def read(path, password='', owner=False):
    reader = PdfReader(path)
    if reader.is_encrypted:
        result = reader.decrypt(password)
        if not result or (owner and result.value != 2):
            raise PermissionError('PDF password / owner password required.')
    return reader


def write(writer, destination):
    destination = Path(destination)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as temp:
        temporary = Path(temp.name)
    try:
        writer.write(temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def edit(source, destination, operation):
    reader = read(source)
    if reader.is_encrypted:
        raise PermissionError('Export an unlocked copy before editing.')
    writer = PdfWriter(clone_from=reader)
    operation(writer)
    write(writer, destination)


def empty(destination):
    writer = PdfWriter()
    writer.add_blank_page(595, 842)
    write(writer, destination)


def combine(sources, destination):
    writer = PdfWriter()
    for path in sources:
        reader = read(path)
        if reader.is_encrypted:
            raise PermissionError('Export an unlocked copy before merging.')
        writer.append(reader, import_outline=True)
    write(writer, destination)


def extract(source, destination, pages):
    reader = read(source)
    if reader.is_encrypted:
        raise PermissionError('Export an unlocked copy before extracting pages.')
    writer = PdfWriter()
    writer.append(reader, pages=pages, import_outline=False)
    write(writer, destination)


def protect(source, destination, user, owner, allowed):
    if not user or not owner or user == owner:
        raise ValueError('Use different, nonempty user and owner passwords.')
    if any(len(password.encode('utf-8')) > 127 for password in (user, owner)):
        raise ValueError('Passwords must be at most 127 UTF-8 bytes.')
    reader = read(source)
    if reader.is_encrypted:
        raise PermissionError('Export an unlocked copy before encrypting again.')
    writer = PdfWriter(clone_from=reader)
    reserved = Permissions(0xfffff0c0)
    writer.encrypt(user, owner, permissions_flag=reserved | allowed, algorithm='AES-256')
    write(writer, destination)


def unlock(source, destination, password):
    reader = read(source, password, owner=True)
    write(PdfWriter(clone_from=reader), destination)


def render(document, index, wanted=1200):
    with closing(document[index]) as page:
        width, height = page.get_size()
        scale = min(wanted / width, 4000 / max(width, height))
        with closing(page.render(scale=scale)) as bitmap:
            return bitmap.to_pil().convert('RGB')


def page_text(document, index):
    with closing(document[index]) as page, closing(page.get_textpage()) as layer:
        return layer.get_text_range()


def image_pdf(paths, destination):
    drawing = Canvas(str(destination))
    for path in paths:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert('RGBA')
        width, height = image.size
        scale = min(595 / width, 842 / height, 1)
        width, height = width * scale, height * scale
        drawing.setPageSize((width, height))
        drawing.drawImage(ImageReader(image), 0, 0, width, height, mask='auto')
        drawing.showPage()
    drawing.save()


def add_mark(writer, index, kind, points, content=None):
    page = writer.pages[index]
    if page.rotation:
        if page.get('/Annots'):
            raise ValueError('Editing rotated pages with annotations is pending.')
        page.transfer_rotation_to_content()
    media, crop = page.mediabox, page.cropbox
    width, height = float(crop.width), float(crop.height)
    x_offset = float(crop.left)
    y_offset = float(crop.bottom)
    coords = [(x_offset + x * width, y_offset + (1-y) * height) for x, y in points]
    x, y = coords[0]
    if kind == 'note':
        writer.add_annotation(index, Text(rect=(x, y-16, x+16, y), text=content))
        return
    buffer = io.BytesIO()
    layer = Canvas(buffer, pagesize=(float(media.width), float(media.height)))
    layer.setFont(FONT, 14)
    if kind == 'text':
        for offset, line in enumerate(content.splitlines()):
            layer.drawString(x, y - 17 * offset, line)
    elif kind == 'watermark':
        layer.setFillColorRGB(.2, .4, .2, alpha=.24)
        layer.translate(x, y)
        layer.rotate(30)
        layer.setFont(FONT, 35)
        layer.drawCentredString(0, 0, content)
    elif kind in ('image', 'signature'):
        with Image.open(content) as source:
            image = ImageOps.exif_transpose(source).convert('RGBA')
        target_width = min(width * .30, float(crop.right) - x)
        target_height = min(target_width * image.height / image.width, y - y_offset)
        target_width = min(target_width, target_height * image.width / image.height)
        if target_width <= 0:
            raise ValueError('Choose a position within the page.')
        layer.drawImage(ImageReader(image), x, y-target_height,
                        target_width, target_height, mask='auto')
    elif kind == 'highlight':
        ex, ey = coords[-1]
        layer.setFillColorRGB(1, .83, .1, alpha=.38)
        layer.rect(min(x, ex), min(y, ey), abs(ex-x), abs(ey-y), stroke=0, fill=1)
    elif kind == 'ink':
        layer.setStrokeColorRGB(.05, .29, .85)
        layer.setLineWidth(2)
        line = layer.beginPath()
        line.moveTo(x, y)
        for ex, ey in coords[1:]:
            line.lineTo(ex, ey)
        layer.drawPath(line)
    else:
        raise ValueError(kind)
    layer.showPage()
    layer.save()
    overlay = PdfReader(buffer).pages[0]
    for box in (overlay.mediabox, overlay.cropbox):
        box.lower_left = (min(0, float(media.left)), min(0, float(media.bottom)))
        box.upper_right = (max(float(media.right), float(media.width)),
                           max(float(media.top), float(media.height)))
    page.merge_page(overlay)


def compress(writer):
    for page in writer.pages:
        page.compress_content_streams()
    writer.compress_identical_objects(remove_duplicates=True, remove_unreferenced=True)


def office_pdf(source, destination, executable=None):
    executable = executable or shutil.which('soffice')
    if not executable:
        executable = next((str(p) for p in [
            Path(os.environ.get('ProgramFiles', 'C:/Program Files'))
            / 'LibreOffice/program/soffice.exe'
        ] if p.is_file()), None)
    if not executable:
        raise FileNotFoundError('LibreOffice (soffice) is required.')
    source = Path(source).resolve()
    with tempfile.TemporaryDirectory(prefix='wolf-office-') as folder:
        work = Path(folder)
        subprocess.run([executable, '-env:UserInstallation=' + (work / 'profile').as_uri(),
                        '--headless', '--convert-to', 'pdf', '--outdir', folder, str(source)],
                       check=True, capture_output=True, timeout=300, creationflags=CREATE_FLAGS)
        generated = work / (source.stem + '.pdf')
        if not generated.is_file():
            raise ValueError('LibreOffice did not produce a PDF.')
        shutil.copyfile(generated, destination)


def searchable_pdf(source, destination, language, image_source=False):
    executable = shutil.which('tesseract')
    if not executable:
        raise FileNotFoundError('Tesseract OCR must be installed and available on PATH.')
    with tempfile.TemporaryDirectory(prefix='wolf-ocr-') as folder:
        work = Path(folder)
        if image_source:
            input_pdf = work / 'image.pdf'
            image_pdf([source], input_pdf)
        else:
            input_pdf = Path(source)
            if read(input_pdf).is_encrypted:
                raise PermissionError('Export an unlocked copy before OCR.')
        writer = PdfWriter()
        with pdfium.PdfDocument(input_pdf) as document:
            for index in range(len(document)):
                scan = work / 'scan.png'
                with closing(document[index]) as source_page:
                    width, height = source_page.get_size()
                with render(document, index, wanted=2600) as bitmap:
                    bitmap.save(scan, dpi=(300, 300))
                result = subprocess.run([executable, str(scan), 'stdout', '--dpi', '300',
                                         '-l', language, 'pdf'], check=True, capture_output=True,
                                        timeout=180, creationflags=CREATE_FLAGS)
                reader = PdfReader(io.BytesIO(result.stdout))
                searchable = writer.add_page(reader.pages[0])
                searchable.scale_to(width, height)
        write(writer, destination)


def to_word(document, destination):
    from docx import Document
    result = Document()
    for index in range(len(document)):
        if index:
            result.add_page_break()
        for line in page_text(document, index).splitlines():
            result.add_paragraph(line)
    result.save(destination)


def move_page(writer, old, new):
    from pypdf.generic import ArrayObject, NameObject
    tree = writer.root_object['/Pages']
    order = list(writer.pages)
    order.insert(new, order.pop(old))
    for page in order:
        page[NameObject('/Parent')] = tree.indirect_reference
    tree[NameObject('/Kids')] = ArrayObject(page.indirect_reference for page in order)
    writer.flattened_pages[:] = order
