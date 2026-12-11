"""Windows common print dialog, printer geometry and page-at-a-time GDI output."""
import ctypes as C
from ctypes import wintypes as W
from contextlib import contextmanager
from dataclasses import dataclass
import os
import sys

import engine as pdf


class NoPrinterError(OSError):
    pass


class PrintDialog(C.Structure):
    _fields_ = [
        ('size', W.DWORD), ('owner', W.HWND), ('mode', W.HGLOBAL),
        ('names', W.HGLOBAL), ('dc', W.HDC), ('flags', W.DWORD),
        ('first', W.WORD), ('last', W.WORD), ('minimum', W.WORD),
        ('maximum', W.WORD), ('copies', W.WORD), ('instance', W.HINSTANCE),
        ('custom', C.c_ssize_t), ('print_hook', C.c_void_p), ('setup_hook', C.c_void_p),
        ('print_template', W.LPCWSTR), ('setup_template', W.LPCWSTR),
        ('print_handle', W.HGLOBAL), ('setup_handle', W.HGLOBAL),
    ]


class DocInfo(C.Structure):
    _fields_ = [('size', C.c_int), ('name', W.LPCWSTR), ('output', W.LPCWSTR),
                ('datatype', W.LPCWSTR), ('flags', W.DWORD)]


class BitmapInfo(C.Structure):
    _fields_ = [
        ('size', W.DWORD), ('width', W.LONG), ('height', W.LONG),
        ('planes', W.WORD), ('bits', W.WORD), ('compression', W.DWORD),
        ('image_size', W.DWORD), ('x_pixels_per_metre', W.LONG),
        ('y_pixels_per_metre', W.LONG), ('colors_used', W.DWORD),
        ('colors_important', W.DWORD),
    ]


def _api(library, function, result, *args):
    method = getattr(C.WinDLL(library, use_last_error=True), function)
    method.restype = result
    method.argtypes = args
    return method


def _gdi(function, result, *args):
    return _api('gdi32', function, result, *args)


@contextmanager
def choose_printer(owner):
    """Show the Windows printer setup dialog, keeping its selected HDC alive."""
    if sys.platform != 'win32':
        raise OSError('Windows is required for native printing.')
    get_ancestor = _api('user32', 'GetAncestor', W.HWND, W.HWND, W.UINT)
    # PD_PRINTSETUP uses the system's printer, paper and orientation controls.
    # Copies and page ranges are handled in the preview for all printers.
    return_dc, print_setup, no_print_to_file = 0x100, 0x40, 0x80000
    dialog = PrintDialog(size=C.sizeof(PrintDialog), owner=get_ancestor(owner, 2) or owner,
                         flags=return_dc | print_setup | no_print_to_file, copies=1)
    show = _api('comdlg32', 'PrintDlgW', W.BOOL, C.POINTER(PrintDialog))
    error_code = _api('comdlg32', 'CommDlgExtendedError', W.DWORD)
    free = _api('kernel32', 'GlobalFree', W.HGLOBAL, W.HGLOBAL)
    delete = _gdi('DeleteDC', W.BOOL, W.HDC)
    try:
        if not show(C.byref(dialog)):
            code = error_code()
            if code in (0x1007, 0x1008):
                raise NoPrinterError()
            if code:
                raise OSError(f'PrintDlgW: 0x{code:04X}')
            yield None
        elif not dialog.dc:
            raise OSError('Windows did not return a printer device context.')
        else:
            yield dialog.dc
    finally:
        if dialog.dc:
            delete(dialog.dc)
        if dialog.mode:
            free(dialog.mode)
        if dialog.names:
            free(dialog.names)


@dataclass(frozen=True)
class Paper:
    width: int
    height: int
    left: int
    top: int
    usable_width: int
    usable_height: int
    dpi_x: int
    dpi_y: int

    @classmethod
    def from_dc(cls, dc):
        cap = _gdi('GetDeviceCaps', C.c_int, W.HDC, C.c_int)
        values = [cap(dc, index) for index in (110, 111, 112, 113, 8, 10, 88, 90)]
        if any(values[index] <= 0 for index in (0, 1, 4, 5, 6, 7)):
            raise OSError('Windows returned invalid printer dimensions.')
        return cls(*values)

    def placement(self, width_points, height_points, fit):
        width = width_points * self.dpi_x / 72
        height = height_points * self.dpi_y / 72
        if fit:
            scale = min(self.usable_width / width, self.usable_height / height)
            width *= scale
            height *= scale
        return ((self.usable_width - width) / 2, (self.usable_height - height) / 2, width, height)


def select_pages(scope, current, total, first='', last=''):
    if scope == 'all':
        return range(total)
    if scope == 'current' and 0 <= current < total:
        return range(current, current + 1)
    if scope == 'range':
        start, end = int(first), int(last)
        if 1 <= start <= end <= total:
            return range(start - 1, end)
    raise ValueError('Invalid page range.')


def page_size(document, index):
    page = document[index]
    try:
        return page.get_size()
    finally:
        page.close()


def _draw(dc, picture, x, y, width, height):
    # A top-down 32-bit DIB has naturally aligned rows. BGRX ignores alpha.
    pixels = picture.tobytes('raw', 'BGRX')
    header = BitmapInfo(size=C.sizeof(BitmapInfo), width=picture.width,
                        height=-picture.height, planes=1, bits=32)
    stretch = _gdi('StretchDIBits', C.c_int, W.HDC, *([C.c_int] * 8),
                   C.c_char_p, C.POINTER(BitmapInfo), W.UINT, W.DWORD)
    if stretch(dc, x, y, width, height, 0, 0, picture.width, picture.height,
               pixels, C.byref(header), 0, 0x00CC0020) in (0, -1):
        raise OSError('Windows could not draw the PDF page to the printer.')


def print_pages(dc, paper, document, pages, copies, fit, monochrome, name,
                progress=lambda done, total: None, output=None):
    info = DocInfo(size=C.sizeof(DocInfo), name=name, output=os.fspath(output) if output else None)
    start_doc = _gdi('StartDocW', C.c_int, W.HDC, C.POINTER(DocInfo))
    start_page = _gdi('StartPage', C.c_int, W.HDC)
    end_page = _gdi('EndPage', C.c_int, W.HDC)
    end_doc = _gdi('EndDoc', C.c_int, W.HDC)
    abort = _gdi('AbortDoc', C.c_int, W.HDC)
    # StartDoc/EndPage may block while the driver spools or asks for a filename.
    if start_doc(dc, C.byref(info)) <= 0:
        raise OSError('Windows could not start the print job.')
    done = 0
    try:
        for _ in range(copies):
            for index in pages:
                w, h = page_size(document, index)
                x, y, width, height = paper.placement(w, h, fit)
                # Rasterize at up to 300 DPI on the target paper. The existing
                # renderer also caps the longest side to 4000 pixels.
                wanted = max(1, round(width * min(300, paper.dpi_x) / paper.dpi_x))
                with pdf.render(document, index, wanted=wanted) as image:
                    if start_page(dc) <= 0:
                        raise OSError('Windows could not start the print page.')
                    if monochrome:
                        from PIL import ImageOps
                        with ImageOps.grayscale(image).convert('RGB') as gray:
                            _draw(dc, gray, round(x), round(y), max(1, round(width)), max(1, round(height)))
                    else:
                        _draw(dc, image, round(x), round(y), max(1, round(width)), max(1, round(height)))
                    if end_page(dc) <= 0:
                        raise OSError('Windows could not finish the print page.')
                done += 1
                progress(done, len(pages) * copies)
        if end_doc(dc) <= 0:
            raise OSError('Windows could not finish the print job.')
    except BaseException:
        abort(dc)
        raise
