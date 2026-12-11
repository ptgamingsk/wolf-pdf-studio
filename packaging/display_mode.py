"""Set a temporary display mode for the Windows workspace integration test."""
import ctypes as c
from ctypes import wintypes as w
import sys


class DisplayMode(c.Structure):
    _fields_ = [
        ('device', w.WCHAR * 32), ('spec', w.WORD), ('driver', w.WORD),
        ('size', w.WORD), ('extra', w.WORD), ('fields', w.DWORD),
        ('position_and_orientation', c.c_byte * 16),
        ('printer_fields', w.SHORT * 5), ('form', w.WCHAR * 32), ('log_pixels', w.WORD),
        ('bits', w.DWORD), ('width', w.DWORD), ('height', w.DWORD),
        ('flags', w.DWORD), ('frequency', w.DWORD), ('trailing', w.DWORD * 8),
    ]


def main():
    user = c.WinDLL('user32', use_last_error=True)
    enumerate_mode = user.EnumDisplaySettingsW
    enumerate_mode.argtypes = [w.LPCWSTR, w.DWORD, c.POINTER(DisplayMode)]
    enumerate_mode.restype = w.BOOL
    change = user.ChangeDisplaySettingsW
    change.argtypes = [c.POINTER(DisplayMode), w.DWORD]
    change.restype = w.LONG
    if sys.argv[1:] == ['reset']:
        if change(None, 0):
            raise RuntimeError('Could not restore the default display mode.')
        return
    width, height = map(int, sys.argv[1:])
    current = DisplayMode(size=c.sizeof(DisplayMode))
    if not enumerate_mode(None, 0xffffffff, c.byref(current)):
        raise RuntimeError('The Windows runner has no display mode.')
    if (current.width, current.height) != (width, height):
        index = 0
        mode = DisplayMode(size=c.sizeof(DisplayMode))
        while enumerate_mode(None, index, c.byref(mode)):
            if (mode.width, mode.height, mode.bits) == (width, height, 32) and change(c.byref(mode), 0) == 0:
                break
            index += 1
        else:
            current.width, current.height = width, height
            current.fields = 0x80000 | 0x100000
            result = change(c.byref(current), 0)
            if result:
                raise RuntimeError(f'Display driver refused {width} × {height} with code {result}.')
    if not enumerate_mode(None, 0xffffffff, c.byref(current)) or (current.width, current.height) != (width, height):
        raise RuntimeError('Requested display resolution was not applied.')
    print(f'Windows display: {current.width} × {current.height}')


if __name__ == '__main__':
    main()
