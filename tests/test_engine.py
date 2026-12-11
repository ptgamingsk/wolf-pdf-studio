import hashlib
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from cryptography.exceptions import InvalidSignature
from docx import Document
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.constants import UserAccessPermissions as Permissions
from reportlab.pdfgen.canvas import Canvas

import engine as pdf
import updates


class Operations(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.source = self.root / 'document.pdf'
        self.out = self.root / 'output.pdf'
        canvas = Canvas(str(self.source), pagesize=(595, 842))
        canvas.setFont(pdf.FONT, 22)
        canvas.bookmarkPage('intro')
        canvas.addOutlineEntry('Intro', 'intro')
        canvas.drawString(70, 720, 'Slovensko / Příliš žluťoučký kůň')
        canvas.showPage()
        canvas.drawString(70, 720, 'WOLF second page')
        canvas.showPage()
        canvas.save()
        self.image = self.root / 'scan.png'
        with Image.new('RGB', (1300, 420), '#fff') as image:
            from PIL import ImageFont
            font = ImageFont.truetype(str(Path(pdf.__file__).parent / 'assets/DejaVuSans.ttf'), 80)
            ImageDraw.Draw(image).text((65, 100), 'WOLF STUDIO TEST', fill='black', font=font)
            image.save(self.image)

    def test_open_render_extract_and_bookmark(self):
        with pdf.pdfium.PdfDocument(self.source) as document:
            self.assertEqual(len(document), 2)
            with pdf.render(document, 0, 600) as thumbnail:
                self.assertEqual(thumbnail.width, 600)
            self.assertIn('žluťoučký', pdf.page_text(document, 0))
            self.assertEqual(next(document.get_toc()).get_dest().get_index(), 0)

    def test_marks_and_original(self):
        digest = hashlib.sha256(self.source.read_bytes()).digest()
        def marks(writer):
            pdf.add_mark(writer, 0, 'text', [(0.15, .25)], 'Živý vlk')
            pdf.add_mark(writer, 0, 'highlight', [(.15, .18), (.6, .2)])
            pdf.add_mark(writer, 0, 'watermark', [(.45, .62)], 'WOLF')
            pdf.add_mark(writer, 0, 'ink', [(.15,.5), (.32,.54), (.48,.5)])
            pdf.add_mark(writer, 0, 'note', [(.45,.48)], 'Poznámka')
            pdf.add_mark(writer, 0, 'image', [(.25,.65)], self.image)
            pdf.add_mark(writer, 1, 'signature', [(.4,.6)], self.image)
        pdf.edit(self.source, self.out, marks)
        self.assertEqual(digest, hashlib.sha256(self.source.read_bytes()).digest())
        reader = PdfReader(self.out)
        self.assertEqual(reader.pages[0]['/Annots'][0].get_object()['/Contents'], 'Poznámka')
        self.assertEqual(len(reader.pages[1].images), 1)
        with pdf.pdfium.PdfDocument(self.out) as doc:
            self.assertIn('Živý vlk', pdf.page_text(doc, 0))
            self.assertIn('WOLF', pdf.page_text(doc, 0))
            with pdf.render(doc, 0, 650) as photo:
                self.assertTrue(any(r > 180 and 140 < g < 250 and b < 210
                                    for r, g, b in photo.get_flattened_data()))

    def test_page_operations(self):
        blank = self.root / 'blank.pdf'
        pdf.empty(blank)
        pdf.combine([self.source, blank], self.out)
        self.assertEqual(len(PdfReader(self.out).pages), 3)
        reordered = self.root / 'reordered.pdf'
        def rearrange(writer):
            pdf.move_page(writer, 1, 0)
            writer.pages[0].rotate(90)
            writer.remove_page(2)
            pdf.compress(writer)
        pdf.edit(self.out, reordered, rearrange)
        rec = PdfReader(reordered)
        self.assertIn('second', rec.pages[0].extract_text())
        self.assertEqual(rec.pages[0].rotation, 90)
        self.assertEqual(len(rec.pages), 2)
        self.assertEqual(rec.get_destination_page_number(rec.outline[0]), 1)
        pdf.extract(reordered, self.out, [1])
        self.assertEqual(len(PdfReader(self.out).pages), 1)

    def test_protection_permissions_and_unlock(self):
        pdf.protect(self.source, self.out, 'používateľ', 'owner pass', Permissions.PRINT)
        reader = PdfReader(self.out)
        self.assertEqual(reader.trailer['/Encrypt']['/Length'], 256)
        self.assertFalse(reader.decrypt('wrong'))
        self.assertTrue(reader.decrypt('používateľ'))
        self.assertFalse(reader.user_access_permissions & Permissions.EXTRACT)
        self.assertTrue(reader.user_access_permissions & Permissions.PRINT)
        with pdf.pdfium.PdfDocument(self.out, password='používateľ') as doc:
            self.assertEqual(len(doc), 2)
        unlocked = self.root / 'unlocked.pdf'
        with self.assertRaises(PermissionError):
            pdf.unlock(self.out, unlocked, 'používateľ')
        self.assertFalse(unlocked.exists())
        pdf.unlock(self.out, unlocked, 'owner pass')
        self.assertFalse(PdfReader(unlocked).is_encrypted)
        self.assertTrue(PdfReader(self.out).is_encrypted)

    def test_images_and_docx(self):
        jpg = self.root / 'second.jpg'
        with Image.open(self.image) as image:
            image.save(jpg)
        pdf.image_pdf([self.image, jpg], self.out)
        self.assertEqual(len(PdfReader(self.out).pages), 2)
        docx = self.root / 'word.docx'
        with pdf.pdfium.PdfDocument(self.source) as doc:
            pdf.to_word(doc, docx)
        self.assertTrue(any('žluťoučký' in line.text for line in Document(docx).paragraphs))

    @unittest.skipUnless(shutil.which('tesseract'), 'Tesseract unavailable')
    def test_ocr_image_and_pdf(self):
        pdf.searchable_pdf(self.image, self.out, 'eng', True)
        with pdf.pdfium.PdfDocument(self.out) as doc:
            self.assertIn('WOLF STUDIO TEST', pdf.page_text(doc, 0))
        scanned = self.root / 'scan.pdf'
        pdf.image_pdf([self.image], scanned)
        pdf.searchable_pdf(scanned, self.out, 'eng')
        with pdf.pdfium.PdfDocument(self.out) as doc:
            self.assertIn('WOLF STUDIO TEST', pdf.page_text(doc, 0))

    @unittest.skipUnless(os.environ.get('WOLF_TEST_EXTERNAL_PDF'), 'External PDF unavailable')
    def test_external_pdf(self):
        source = Path(os.environ['WOLF_TEST_EXTERNAL_PDF'])
        with pdf.pdfium.PdfDocument(source) as doc:
            self.assertGreater(len(doc), 1)
            last = len(doc)-1
            with pdf.render(doc, last, 400) as image:
                self.assertGreater(image.height, 0)
        pdf.extract(source, self.out, [0, last])
        self.assertEqual(len(PdfReader(self.out).pages), 2)

    def test_large_page_count(self):
        writer = PdfWriter()
        for _ in range(500):
            writer.add_blank_page(595, 842)
        pdf.write(writer, self.out)
        with pdf.pdfium.PdfDocument(self.out) as doc:
            self.assertEqual(len(doc), 500)
            with pdf.render(doc, 499, 500) as image:
                self.assertEqual(image.width, 500)

    def test_signed_manifest(self):
        key = Ed25519PrivateKey.generate()
        trusted = key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)
        data = json.dumps({'version': '1.0.1', 'sha256': 'a' * 64}).encode()
        signature = key.sign(data)
        self.assertEqual(updates.verify_manifest(data, signature, trusted)['version'], '1.0.1')
        with self.assertRaises(InvalidSignature):
            updates.verify_manifest(data + b' ', signature, trusted)


if __name__ == '__main__':
    unittest.main()
