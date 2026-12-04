"""Tek örnek kuralı: aynı anda iki Aula87 açılırsa ikisi de klavyeye kare yollar, ışık bozulur.

İkinci açılış, çalışan örneğe komut verip kapanır (adlı mutex + komut başına adlı olay, oturuma özel):
- "show": pencereni göster (normal ikinci açılış)
- "hide": pencereyi tepsiye gizle (bellek ölçümü gibi araçlar için)
- "quit": kapan (`python -m aula87 --quit`; paketleme ve güncelleme betikleri dosyaları değiştirmeden önce)
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes
from typing import Callable

log = logging.getLogger(__name__)

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)

kernel32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenEventW.restype = wintypes.HANDLE
kernel32.SetEvent.argtypes = [wintypes.HANDLE]
kernel32.WaitForMultipleObjects.argtypes = [wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL,
                                            wintypes.DWORD]
kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]

ERROR_ALREADY_EXISTS = 183
EVENT_MODIFY_STATE = 0x0002
SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF
WAIT_OBJECT_0 = 0
ASFW_ANY = 0xFFFFFFFF
COMMANDS = ("show", "hide", "quit")


class SingleInstance:
    def __init__(self, name: str = "Aula87"):
        self.mutex_name = f"Local\\{name}.Instance"
        self.event_names = {c: f"Local\\{name}.{c.capitalize()}" for c in COMMANDS}
        self._mutex = None
        self._events: dict[str, int] = {}

    def acquire(self) -> bool:
        """True: ilk örnek biziz. False: zaten çalışan bir örnek var."""
        self._mutex = kernel32.CreateMutexW(None, False, self.mutex_name)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(self._mutex)
            self._mutex = None
            return False
        self._events = {c: kernel32.CreateEventW(None, False, False, n) for c, n in self.event_names.items()}
        return True

    def signal_existing(self, command: str = "show") -> bool:
        """Çalışan örneğe komut ver. False: çalışan örnek yok."""
        if command == "show":
            # kullanıcı bizi az önce açtı; öne geçme hakkını çalışan örneğe devrediyoruz
            user32.AllowSetForegroundWindow(ASFW_ANY)
        ev = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, self.event_names[command])
        if not ev:
            return False
        kernel32.SetEvent(ev)
        kernel32.CloseHandle(ev)
        return True

    def running(self) -> bool:
        h = kernel32.OpenMutexW(SYNCHRONIZE, False, self.mutex_name)
        if not h:
            return False
        kernel32.CloseHandle(h)
        return True

    def wait_gone(self, timeout: float) -> bool:
        """Çalışan örnek kapanana (mutex adı kaybolana) kadar bekler."""
        end = time.monotonic() + timeout
        while self.running():
            if time.monotonic() >= end:
                return False
            time.sleep(0.1)
        return True

    def listen(self, handlers: dict[str, Callable[[], None]]) -> None:
        """Komutları arka planda dinler; işleyici dinleyici thread'inde çalışır."""
        names = [c for c in handlers if c in self._events]
        handles = (wintypes.HANDLE * len(names))(*(self._events[c] for c in names))

        def loop():
            while True:
                r = kernel32.WaitForMultipleObjects(len(names), handles, False, INFINITE)
                if not WAIT_OBJECT_0 <= r < WAIT_OBJECT_0 + len(names):
                    return                                  # tutamaklar kapandı (çıkış)
                try:
                    handlers[names[r - WAIT_OBJECT_0]]()
                except Exception:
                    log.exception("komut işlenemedi: %s", names[r - WAIT_OBJECT_0])

        threading.Thread(target=loop, daemon=True, name="single-instance").start()

    def release(self) -> None:
        for h in (*self._events.values(), self._mutex):
            if h:
                kernel32.CloseHandle(h)
        self._events, self._mutex = {}, None
