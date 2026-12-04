"""Öne gelen program: profiller (program -> sahne) için.

Yarım saniyede bir öndeki pencerenin programına bakar (GetForegroundWindow -> işlem -> exe adı). Kanca yok, mesaj
döngüsü yok; maliyeti ihmal edilebilir. Program değişince on_change(exe) çağrılır (küçük harf, ör. "afterfx.exe";
masaüstü ya da okunamayan pencere için "").
"""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
from ctypes import wintypes as W
from typing import Callable

log = logging.getLogger(__name__)

POLL = 0.5
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def foreground_exe() -> str:
    """Öndeki pencerenin programı (küçük harf exe adı) ya da ""."""
    if sys.platform != "win32":
        return ""
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return ""
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        size = W.DWORD(len(buf))
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return os.path.basename(buf.value).lower()
    finally:
        k32.CloseHandle(h)


def running_programs() -> list[str]:
    """Görünür pencereleri olan programlar (profil eklerken listeden seçmek için), küçük harf exe adları."""
    if sys.platform != "win32":
        return []
    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    found: set[str] = set()
    PROC = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            pid = W.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
            if h:
                try:
                    buf = ctypes.create_unicode_buffer(520)
                    size = W.DWORD(len(buf))
                    if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                        found.add(os.path.basename(buf.value).lower())
                finally:
                    k32.CloseHandle(h)
        return True

    user32.EnumWindows(PROC(each), 0)
    found.discard("explorer.exe")
    return sorted(found)


class ForegroundWatcher(threading.Thread):
    def __init__(self, on_change: Callable[[str], None], poll: float = POLL):
        super().__init__(name="foreground", daemon=True)
        self.on_change = on_change
        self.poll = poll
        self.current = ""
        self._halt = threading.Event()

    def stop(self) -> None:
        self._halt.set()

    def run(self) -> None:
        while not self._halt.wait(self.poll):
            try:
                exe = foreground_exe()
            except Exception:
                log.debug("öndeki program okunamadı", exc_info=True)
                continue
            # kendi penceremiz öne gelince profil değişmesin (ayar yaparken sahne kaçmasın)
            if exe in ("python.exe", "pythonw.exe", "aula87.exe", "msedgewebview2.exe"):
                continue
            if exe != self.current:
                self.current = exe
                try:
                    self.on_change(exe)
                except Exception:
                    log.exception("profil değişimi başarısız")
