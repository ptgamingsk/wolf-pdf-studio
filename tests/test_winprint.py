import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import sys
import tempfile
import time
import unittest

import engine as pdf
import winprint


class PrintSettingsTests(unittest.TestCase):
    def test_page_selection(self):
        self.assertEqual(list(winprint.select_pages('all', 2, 4)), [0, 1, 2, 3])
        self.assertEqual(list(winprint.select_pages('current', 2, 4)), [2])
        self.assertEqual(list(winprint.select_pages('range', 2, 4, '2', '4')), [1, 2, 3])
        for start, end in [('0', '2'), ('3', '2'), ('2', '5'), ('', '2')]:
            with self.assertRaises(ValueError):
                winprint.select_pages('range', 2, 4, start, end)

    def test_print_geometry(self):
        paper = winprint.Paper(2480, 3508, 40, 50, 2400, 3408, 300, 300)
        x, y, width, height = paper.placement(612, 792, True)
        self.assertAlmostEqual(width, 2400)
        self.assertAlmostEqual(x, 0)
        self.assertGreater(y, 0)
        self.assertLess(height, 3408)
        x, _, width, height = paper.placement(612, 792, False)
        self.assertEqual((width, height), (2550, 3300))
        self.assertLess(x, 0)

    @unittest.skipUnless(sys.platform == 'win32', 'Native Windows spooler required')
    def test_virtual_printer_outputs_selected_pages_and_copies(self):
        create = winprint._gdi('CreateDCW', W.HDC, W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_void_p)
        dc = create('WINSPOOL', 'Microsoft Print to PDF', None, None)
        if not dc:
            self.skipTest('Microsoft Print to PDF is unavailable on this runner')
        self.addCleanup(winprint._gdi('DeleteDC', W.BOOL, W.HDC), dc)
        with tempfile.TemporaryDirectory() as storage:
            source = Path(storage, 'source.pdf')
            output = Path(storage, 'printed.pdf')
            from pypdf import PdfWriter
            writer = PdfWriter()
            for index in range(3):
                writer.add_blank_page(612, 792)
                pdf.add_mark(writer, index, 'text', [(.2, .2)], f'Page number {index+1}')
            pdf.write(writer, source)
            with pdf.pdfium.PdfDocument(source) as document:
                winprint.print_pages(dc, winprint.Paper.from_dc(dc), document,
                                     range(1, 3), 2, True, True, 'WOLF print test', output=output)
            for _ in range(50):
                if output.exists():
                    try:
                        with pdf.pdfium.PdfDocument(output) as printed:
                            self.assertEqual(len(printed), 4)
                        break
                    except pdf.pdfium.PdfiumError:
                        pass
                time.sleep(.2)
            else:
                self.fail('The virtual printer did not write a readable PDF.')
