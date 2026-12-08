"""Put the app's browser window and the Deckhand window side by side (Windows only).

Windows' own snap layouts cannot be triggered from code, so this does the same by hand: find the two Edge windows by
title, restore them if maximised, and size each to half of the work area of the monitor the app is on. Only windows
whose title names Microsoft Edge are touched. Nothing here reads page content.
"""

from __future__ import annotations

import sys
import threading
import time
from dataclasses import dataclass

APP_TITLE = "Map Coverage"
DECKHAND_TITLE = "Deckhand"


@dataclass(frozen=True)
class Rect:
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


def halves(work: Rect, app_side: str = "left") -> tuple[Rect, Rect]:
    """(app, deckhand) halves of the work area."""
    mid = work.left + work.width // 2
    left, right = Rect(work.left, work.top, mid, work.bottom), Rect(mid, work.top, work.right, work.bottom)
    return (left, right) if app_side == "left" else (right, left)


def with_frame(target: Rect, window: Rect, visible: Rect) -> Rect:
    """Grow the target by the window's invisible border (Windows 10/11 shadows), so the visible edges meet."""
    return Rect(
        target.left - (visible.left - window.left),
        target.top - (visible.top - window.top),
        target.right + (window.right - visible.right),
        target.bottom + (window.bottom - visible.bottom),
    )


def is_edge_title(title: str) -> bool:
    return "Microsoft" in title and "Edge" in title


# ---- Win32 --------------------------------------------------------------------------------------------------------


def _win32():
    import ctypes
    from ctypes import wintypes

    user32, dwmapi = ctypes.windll.user32, ctypes.windll.dwmapi
    return ctypes, wintypes, user32, dwmapi


def _edge_windows() -> list[tuple[int, str]]:
    ctypes, wintypes, user32, _ = _win32()
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                if is_edge_title(buffer.value):
                    found.append((hwnd, buffer.value))
        return True

    user32.EnumWindows(callback, 0)
    return found


def _rect(hwnd) -> tuple[Rect, Rect]:
    ctypes, wintypes, user32, dwmapi = _win32()
    window, visible = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(window))
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(visible), ctypes.sizeof(visible)) != 0:  # extended frame
        visible = window
    to_rect = lambda r: Rect(r.left, r.top, r.right, r.bottom)  # noqa: E731
    return to_rect(window), to_rect(visible)


def _work_area(hwnd) -> Rect:
    ctypes, wintypes, user32, _ = _win32()

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD)]  # fmt: skip

    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    w = info.rcWork
    return Rect(w.left, w.top, w.right, w.bottom)


def _dpi_aware() -> None:
    """Work in real pixels on every monitor. Without this, a screen scaled differently from the main one (a laptop
    at 150%, say) gets virtualised coordinates and the windows land in the wrong place."""
    ctypes, _, user32, _ = _win32()
    try:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # PER_MONITOR_AWARE_V2
    except AttributeError:  # older Windows
        pass


def _place(hwnd, target: Rect) -> None:
    _, _, user32, _ = _win32()
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE: un-maximise first
    # Twice: moving a window to a monitor with different scaling makes Edge resize it; the second pass sets the
    # exact size once it is on the target monitor.
    for attempt in range(2):
        window, visible = _rect(hwnd)
        r = with_frame(target, window, visible)
        user32.SetWindowPos(hwnd, 0, r.left, r.top, r.width, r.height, 0x0004 | 0x0040)  # NOZORDER | SHOWWINDOW
        if attempt == 0:
            time.sleep(0.3)


def arrange(app_side: str = "left", timeout: float = 12.0, poll: float = 0.4) -> bool:
    """Wait for both windows, then place them. Returns False if either never appeared."""
    if sys.platform != "win32":
        return False
    _dpi_aware()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        windows = _edge_windows()
        app = next((h for h, t in windows if APP_TITLE in t and DECKHAND_TITLE not in t), None)
        deckhand = next((h for h, t in windows if DECKHAND_TITLE in t and APP_TITLE not in t), None)
        if app and deckhand:
            time.sleep(0.5)  # let Edge finish opening the new window before moving it
            app_half, deckhand_half = halves(_work_area(app), app_side)
            _place(app, app_half)
            _place(deckhand, deckhand_half)
            return True
        time.sleep(poll)
    return False


def arrange_in_background(app_side: str = "left") -> None:
    threading.Thread(target=arrange, args=(app_side,), daemon=True).start()


def windows_to_close(windows: list[tuple[int, str]]) -> list[int]:
    """The Edge windows Close shuts: those showing the app or Deckhand. Other Edge windows are left alone."""
    return [h for h, t in windows if APP_TITLE in t or DECKHAND_TITLE in t]


def close_app_and_deckhand() -> int:
    """Ask the app's and Deckhand's Edge windows to close (as if their X was clicked). Returns how many."""
    if sys.platform != "win32":
        return 0
    _, _, user32, _ = _win32()
    targets = windows_to_close(_edge_windows())
    for hwnd in targets:
        user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
    return len(targets)
