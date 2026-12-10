"""Integracao com o Windows: janela HUD sempre-no-topo e atalhos."""
from __future__ import annotations

import ctypes
import os
import subprocess
import time
from ctypes import wintypes

user32 = ctypes.windll.user32

GWL_EXSTYLE = -20
WS_EX_TRANSPARENT = 0x00000020
WS_EX_LAYERED = 0x00080000
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_NOACTIVATE = 0x0010
WM_CLOSE = 0x0010

BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def browser_path():
    for path in BROWSERS:
        if os.path.exists(path):
            return path
    return None


def profile_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    path = os.path.join(base, "BusRouteStudio", "browser")
    os.makedirs(path, exist_ok=True)
    return path


def launch_window(url, width, height, x=None, y=None, title=None):
    exe = browser_path()
    if not exe:
        return None
    args = [
        exe,
        f"--app={url}",
        f"--window-size={width},{height}",
        f"--user-data-dir={profile_dir()}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-features=Translate,MediaRouter",
        "--force-device-scale-factor=1",
    ]
    if x is not None and y is not None:
        args.append(f"--window-position={x},{y}")
    try:
        return subprocess.Popen(args, close_fds=True)
    except Exception:
        return None


def _enum_windows():
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        found.append((hwnd, buf.value))
        return True

    user32.EnumWindows(cb, 0)
    return found


def find_window(title_part):
    for hwnd, title in _enum_windows():
        if title_part.lower() in title.lower():
            return hwnd
    return None


def wait_window(title_part, timeout=15.0):
    end = time.time() + timeout
    while time.time() < end:
        hwnd = find_window(title_part)
        if hwnd:
            return hwnd
        time.sleep(0.25)
    return None


def set_topmost(hwnd, enabled=True):
    try:
        user32.SetWindowPos(
            wintypes.HWND(hwnd),
            wintypes.HWND(HWND_TOPMOST if enabled else HWND_NOTOPMOST),
            0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
        )
        return True
    except Exception:
        return False


def set_click_through(hwnd, enabled=True):
    try:
        style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        if enabled:
            style |= WS_EX_TRANSPARENT
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE, style)
        return True
    except Exception:
        return False


def close_window(hwnd):
    try:
        user32.PostMessageW(wintypes.HWND(hwnd), WM_CLOSE, 0, 0)
        return True
    except Exception:
        return False


def screen_size():
    try:
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    except Exception:
        return 1920, 1080
