"""The live voice columns inside the voice bar's tube.

WoW doesn't let add-ons hear the microphone, so the helper draws these itself:
a small see-through window over the tube. It ignores clicks, never takes
focus and sends nothing to the game. The add-on saves where the tube is
(as fractions of the game window) whenever WoW writes its settings.
"""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes
from typing import Callable

from PIL import Image, ImageDraw

COLUMN, GAP = 3, 3  # at a 26-pixel tall tube; grows with it
FPS = 30
RED, BRIGHT = (225, 52, 36), (255, 150, 110)


def draw(levels: list[float], width: int, height: int) -> Image.Image:
    """Columns growing out of a straight line; the newest is on the left, next
    to the shouting mascot, and they travel down the tube."""
    k = max(1.0, height / 26)
    col, step = max(2, round(COLUMN * k)), max(3, round((COLUMN + GAP) * k))
    img = Image.new("RGBA", (max(1, width), max(1, height)), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    line = max(1, round(k))
    mid = height / 2
    d.rectangle((0, round(mid - line / 2), width, round(mid - line / 2) + line - 1), fill=RED + (150,))
    n = width // step
    for i, level in enumerate(reversed(levels[-n:])):
        level = min(1.0, max(0.0, level))
        half = level * (height / 2 - 1)
        if half < line:
            continue
        x = i * step
        color = tuple(round(a + (b - a) * level) for a, b in zip(RED, BRIGHT))
        d.rounded_rectangle((x, mid - half, x + col - 1, mid + half), radius=col / 2, fill=color + (255,))
    return img


# ----------------------------------------------------------------------------
# The window
# ----------------------------------------------------------------------------

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

WS_POPUP = 0x80000000
# layered, click-through, always on top, not in Alt+Tab, never takes focus
EX_STYLE = 0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
ULW_ALPHA = 2


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


H = wintypes.HANDLE
user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, H, H, H, ctypes.c_void_p)
user32.CreateWindowExW.restype = wintypes.HWND
user32.GetDC.argtypes, user32.GetDC.restype = (wintypes.HWND,), H
user32.ReleaseDC.argtypes = (wintypes.HWND, H)
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
user32.ClientToScreen.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.POINT))
user32.PeekMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT, wintypes.UINT)
user32.DispatchMessageW.argtypes = (ctypes.POINTER(wintypes.MSG),)
user32.UpdateLayeredWindow.argtypes = (
    wintypes.HWND, H, ctypes.POINTER(wintypes.POINT), ctypes.POINTER(wintypes.SIZE), H,
    ctypes.POINTER(wintypes.POINT), wintypes.DWORD, ctypes.POINTER(BLENDFUNCTION), wintypes.DWORD)
gdi32.CreateCompatibleDC.argtypes, gdi32.CreateCompatibleDC.restype = (H,), H
gdi32.CreateDIBSection.argtypes = (H, ctypes.c_void_p, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p), H, wintypes.DWORD)
gdi32.CreateDIBSection.restype = H
gdi32.SelectObject.argtypes, gdi32.SelectObject.restype = (H, H), H
gdi32.DeleteObject.argtypes = gdi32.DeleteDC.argtypes = (H,)


class VoiceWave:
    """Shows the columns while levels() returns a list; hides when it returns None.

    where: (left, bottom, width, height) of the tube's inside, as fractions of
    the game window measured from its bottom left. None: don't draw.
    """

    def __init__(self, levels: Callable[[], list[float] | None], on_error: Callable[[str], None]):
        self.levels = levels
        self.on_error = on_error
        self.where: tuple[float, float, float, float] | None = None
        self.wake = threading.Event()
        self.shown = False
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        try:
            self._loop()
        except Exception as e:  # talking works fine without the columns
            self.on_error(f"Voice columns are off: {e}")

    def _loop(self) -> None:
        try:  # real pixels, whatever the display scaling
            user32.SetThreadDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except AttributeError:
            pass
        hwnd = user32.CreateWindowExW(EX_STYLE, "STATIC", "Comunimate voice", WS_POPUP, 0, 0, 1, 1, None, None, None, None)
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        msg = wintypes.MSG()
        while True:
            # Asleep until you talk (waking now and then to answer Windows).
            if not self.shown:
                self.wake.wait(0.25)
                self.wake.clear()
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                user32.DispatchMessageW(ctypes.byref(msg))
            levels = self.levels() if self.where else None
            box = self._box() if levels is not None else None
            if box:
                self._paint(hwnd, draw(levels, box[2], box[3]), box[0], box[1])
                if not self.shown:
                    user32.ShowWindow(hwnd, SW_SHOWNOACTIVATE)
                    self.shown = True
                time.sleep(1 / FPS)
            elif self.shown:
                user32.ShowWindow(hwnd, SW_HIDE)
                self.shown = False

    def _box(self) -> tuple[int, int, int, int] | None:
        """The tube's inside on screen, in pixels (WoW is the window in front)."""
        game = user32.GetForegroundWindow()
        r, p = wintypes.RECT(), wintypes.POINT(0, 0)
        if not game or not user32.GetClientRect(game, ctypes.byref(r)) or not user32.ClientToScreen(game, ctypes.byref(p)):
            return None
        left, bottom, width, height = self.where
        w, h = round(width * r.right), round(height * r.bottom)
        if w < 20 or h < 4:
            return None
        return p.x + round(left * r.right), p.y + round((1 - bottom - height) * r.bottom), w, h

    @staticmethod
    def _paint(hwnd, img: Image.Image, x: int, y: int) -> None:
        w, h = img.size
        red, green, blue, alpha = img.convert("RGBa").split()  # Windows wants premultiplied BGRA
        data = Image.merge("RGBA", (blue, green, red, alpha)).tobytes()
        screen = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(screen)
        info = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        bmp = gdi32.CreateDIBSection(dc, ctypes.byref(info), 0, ctypes.byref(bits), None, 0)
        try:
            if not bmp:
                raise ctypes.WinError(ctypes.get_last_error())
            ctypes.memmove(bits, data, len(data))
            old = gdi32.SelectObject(dc, bmp)
            blend = BLENDFUNCTION(0, 0, 255, 1)
            ok = user32.UpdateLayeredWindow(
                hwnd, screen, ctypes.byref(wintypes.POINT(x, y)), ctypes.byref(wintypes.SIZE(w, h)), dc,
                ctypes.byref(wintypes.POINT(0, 0)), 0, ctypes.byref(blend), ULW_ALPHA)
            gdi32.SelectObject(dc, old)
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
        finally:
            if bmp:
                gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(dc)
            user32.ReleaseDC(None, screen)
