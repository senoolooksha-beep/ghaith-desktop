"""التحكم في الكمبيوتر: ماوس، كيبورد، صورة للشاشة.

كله عن طريق ويندوز نفسه (ctypes) من غير أي مكتبة خارجية.
على غير ويندوز الدوال بترجع خطأ مفهوم بدل ما تتكسر.
"""
from __future__ import annotations

import ctypes
import os
import struct
import time
import zlib
from ctypes import wintypes

IS_WINDOWS = os.name == "nt"

if IS_WINDOWS:
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
else:  # pragma: no cover - للتطوير على لينكس بس
    _user32 = None
    _gdi32 = None


class PcError(Exception):
    pass


def _need_windows():
    if not IS_WINDOWS or _user32 is None:
        raise PcError("التحكم في الكمبيوتر بيشتغل على ويندوز بس.")


# ------------------------------------------------------------------ الماوس
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010


def screen_size():
    _need_windows()
    return _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)


def cursor_pos():
    _need_windows()
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move(x: int, y: int):
    _need_windows()
    w, h = screen_size()
    x = max(0, min(int(x), w - 1))
    y = max(0, min(int(y), h - 1))
    if not _user32.SetCursorPos(x, y):
        raise PcError("ويندوز رفض تحريك الماوس.")
    return cursor_pos()


def click(button: str = "left", double: bool = False):
    _need_windows()
    down, up = ((MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP) if button != "right"
                else (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP))
    times = 2 if double else 1
    for _ in range(times):
        _user32.mouse_event(down, 0, 0, 0, 0)
        time.sleep(0.02)
        _user32.mouse_event(up, 0, 0, 0, 0)
        if times == 2:
            time.sleep(0.08)


# ---------------------------------------------------------------- الكيبورد
INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004

VK = {
    "ctrl": 0x11, "control": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "backspace": 0x08, "delete": 0x2E, "del": 0x2E,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79, "f11": 0x7A, "f12": 0x7B,
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]


class _INPUTunion(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


def _send_unicode_char(ch: str):
    code = ord(ch)
    down = _INPUT(type=INPUT_KEYBOARD,
                  u=_INPUTunion(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, None)))
    up = _INPUT(type=INPUT_KEYBOARD,
                u=_INPUTunion(ki=_KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None)))
    _user32.SendInput(2, ctypes.byref((_INPUT * 2)(down, up)), ctypes.sizeof(_INPUT))


def type_text(text: str, delay: float = 0.008):
    _need_windows()
    if not text:
        raise PcError("مفيش نص يتكتب.")
    for ch in text:
        if ch == "\n":
            _send_key_code(0x0D)
        elif ch == "\t":
            _send_key_code(0x09)
        else:
            _send_unicode_char(ch)
        time.sleep(delay)
    return len(text)


def _send_key_code(vk: int):
    _user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.02)
    _user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


def parse_combo(combo: str):
    """"ctrl+alt+q" -> [17, 18, 81]"""
    parts = [p.strip().lower() for p in (combo or "").split("+") if p.strip()]
    if not parts:
        raise PcError("اكتب الزراير، مثلاً ctrl+s.")
    codes = []
    for p in parts:
        if p in VK:
            codes.append(VK[p])
        elif len(p) == 1:
            codes.append(ord(p.upper()))
        else:
            raise PcError("مش عارف الزرار: %s" % p)
    return codes


def press_keys(combo: str):
    _need_windows()
    codes = parse_combo(combo)
    for c in codes:
        _user32.keybd_event(c, 0, 0, 0)
        time.sleep(0.03)
    for c in reversed(codes):
        _user32.keybd_event(c, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.03)
    return combo


# ----------------------------------------------------------------- الشاشة
class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def grab_screen(path: str) -> dict:
    """بياخد صورة للشاشة كلها ويحفظها PNG، ويرجّع المقاس."""
    _need_windows()
    w, h = screen_size()
    hdc = _user32.GetDC(0)
    if not hdc:
        raise PcError("مقدرتش أوصل للشاشة.")
    mem = _gdi32.CreateCompatibleDC(hdc)
    bmp = _gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = _gdi32.SelectObject(mem, bmp)
    try:
        if not _gdi32.BitBlt(mem, 0, 0, w, h, hdc, 0, 0, 0x00CC0020):
            raise PcError("فشل نسخ الشاشة.")
        bi = _BITMAPINFO()
        bi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bi.bmiHeader.biWidth = w
        bi.bmiHeader.biHeight = -h
        bi.bmiHeader.biPlanes = 1
        bi.bmiHeader.biBitCount = 32
        bi.bmiHeader.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        got = _gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bi), 0)
        if not got:
            raise PcError("فشل قراءة بكسلات الشاشة.")
        raw = buf.raw
    finally:
        _gdi32.SelectObject(mem, old)
        _gdi32.DeleteObject(bmp)
        _gdi32.DeleteDC(mem)
        _user32.ReleaseDC(0, hdc)

    # BGRA -> RGB
    rgb = bytearray(w * h * 3)
    for i in range(w * h):
        b, g, r = raw[i * 4], raw[i * 4 + 1], raw[i * 4 + 2]
        j = i * 3
        rgb[j] = r
        rgb[j + 1] = g
        rgb[j + 2] = b
    _write_png(path, w, h, bytes(rgb))
    return {"path": path, "width": w, "height": h,
            "bytes": os.path.getsize(path) if os.path.exists(path) else 0}


def _write_png(path: str, width: int, height: int, rgb: bytes):
    stride = width * 3
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    out = b"\x89PNG\r\n\x1a\n"
    out += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
    out += chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    out += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(out)


# ------------------------------------------------------------ اختصارات عامة
def hotkey_down(combo_codes) -> bool:
    """هل الزراير مضغوطة دلوقتي؟ (Ctrl+Alt+Q مثلاً)."""
    if not IS_WINDOWS:
        return False
    return all(_user32.GetAsyncKeyState(c) & 0x8000 for c in combo_codes)


def open_path(path: str):
    """يفتح ملف أو برنامج بالبرنامج الافتراضي."""
    if not IS_WINDOWS:
        raise PcError("فتح الملفات بالشكل ده على ويندوز بس.")
    if not os.path.exists(path):
        raise PcError("المسار مش موجود: %s" % path)
    os.startfile(path)  # type: ignore[attr-defined]
    return path
