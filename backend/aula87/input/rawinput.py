"""Raw Input klavye dinleyicisi: tuşa tepki efektleri için basış/bırakma olayları.

Neden kanca (WH_KEYBOARD_LL) değil: kanca her tuşu Python'dan geçirir, sistem o sırada girişi bekletir. Raw Input
olayları bize sonradan, eşzamansız gelir: yazmaya hiç gecikme eklemez, uygulama donsa bile klavye etkilenmez.
RIDEV_INPUTSINK: pencere gizliyken/arka plandayken de gelir. Yalnızca AULA klavyeden gelen tuşlar sayılır (alıcı
3554:FA09 ya da USB kablosu 258A:010C); dizüstünün kendi klavyesi ya da program içi SendInput efekti tetiklemez.

Tuş, tarama koduyla tanınır (keycodes.py): klavye düzeni (Türkçe Q/F) değişse de doğru tuş yanar.

Windows tuzağı (2026-12-04, ölçüldü): süreç klavye için Raw Input'a kayıtlıyken ve öndeki pencere bu sürecinse, aynı
sürecin WH_KEYBOARD_LL kancası hiç çağrılmaz (Aula87 penceresi öndeyken Win katmanı ve atamalar çalışmıyordu).
`yield_to_hook` açıkken (kanca kurulu) kendi penceremiz öne gelince kayıt kaldırılır, başka pencere öne gelince geri
konur (EVENT_SYSTEM_FOREGROUND, bu iş parçacığında). Bu sırada tuşlar kancadan gelir (`paused`).
"""
from __future__ import annotations

import ctypes
import logging
import os
import threading
from ctypes import wintypes as W
from typing import Callable

from .keycodes import key_from_raw

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
WINEVENTPROC = ctypes.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_APP_SYNC = 0x8000 + 1        # kayıt durumunu yeniden değerlendir (başka iş parçacığından)
EVENT_SYSTEM_FOREGROUND = 0x0003
WINEVENT_OUTOFCONTEXT = 0x0000
WM_INPUT = 0x00FF
WM_TIMER = 0x0113
RID_INPUT = 0x10000003
RIM_TYPEKEYBOARD = 1
RIDI_DEVICENAME = 0x20000007
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
RI_KEY_BREAK = 1
# tuşları sayılan klavyeler (cihaz adında geçen kimlik): 2.4 GHz alıcı ve USB kablosu
KEYBOARDS = ("VID_3554&PID_FA09", "VID_258A&PID_010C")
RI_KEY_E0 = 2
RI_KEY_E1 = 4
HWND_MESSAGE = W.HWND(-3)
ERROR_ALL = 0xFFFFFFFF


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", W.USHORT), ("usUsage", W.USHORT), ("dwFlags", W.DWORD), ("hwndTarget", W.HWND)]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [("dwType", W.DWORD), ("dwSize", W.DWORD), ("hDevice", W.HANDLE), ("wParam", W.WPARAM)]


class RAWKEYBOARD(ctypes.Structure):
    _fields_ = [("MakeCode", W.USHORT), ("Flags", W.USHORT), ("Reserved", W.USHORT), ("VKey", W.USHORT),
                ("Message", W.UINT), ("ExtraInformation", W.ULONG)]


class RAWINPUT(ctypes.Structure):
    # gerçek yapıda fare/klavye/HID birleşimi; klavye kısmı yeterli (okuma tamponu daha büyük ayrılıyor)
    _fields_ = [("header", RAWINPUTHEADER), ("keyboard", RAWKEYBOARD)]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", W.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", W.HINSTANCE), ("hIcon", W.HICON),
                ("hCursor", W.HANDLE), ("hbrBackground", W.HBRUSH), ("lpszMenuName", W.LPCWSTR),
                ("lpszClassName", W.LPCWSTR)]


user32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.RegisterClassW.restype = W.ATOM
user32.UnregisterClassW.argtypes = [W.LPCWSTR, W.HINSTANCE]
user32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
user32.CreateWindowExW.restype = W.HWND
user32.DestroyWindow.argtypes = [W.HWND]
user32.RegisterRawInputDevices.argtypes = [ctypes.POINTER(RAWINPUTDEVICE), W.UINT, W.UINT]
user32.RegisterRawInputDevices.restype = W.BOOL
user32.GetRawInputData.argtypes = [W.HANDLE, W.UINT, W.LPVOID, ctypes.POINTER(W.UINT), W.UINT]
user32.GetRawInputData.restype = W.UINT
user32.GetRawInputDeviceInfoW.argtypes = [W.HANDLE, W.UINT, W.LPVOID, ctypes.POINTER(W.UINT)]
user32.GetRawInputDeviceInfoW.restype = W.UINT
user32.GetMessageW.argtypes = [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
user32.GetMessageW.restype = W.BOOL
user32.DispatchMessageW.argtypes = [ctypes.POINTER(W.MSG)]
user32.PostMessageW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]
user32.SetTimer.argtypes = [W.HWND, ctypes.c_size_t, W.UINT, W.LPVOID]
user32.SetTimer.restype = ctypes.c_size_t
user32.SetWinEventHook.argtypes = [W.DWORD, W.DWORD, W.HMODULE, WINEVENTPROC, W.DWORD, W.DWORD, W.DWORD]
user32.SetWinEventHook.restype = W.HANDLE
user32.UnhookWinEvent.argtypes = [W.HANDLE]
user32.GetForegroundWindow.restype = W.HWND
user32.GetWindowThreadProcessId.argtypes = [W.HWND, ctypes.POINTER(W.DWORD)]
user32.GetWindowThreadProcessId.restype = W.DWORD
kernel32.GetModuleHandleW.argtypes = [W.LPCWSTR]
kernel32.GetModuleHandleW.restype = W.HMODULE


class RawKeyboard:
    """Arka plan iş parçacığında klavye dinler. on_key(tuş kimliği, basıldı mı); on_tick saniyede bir."""

    def __init__(self, on_key: Callable[[str, bool], None], vendors: tuple[str, ...] | None = KEYBOARDS,
                 on_tick: Callable[[], None] | None = None):
        self.on_key = on_key
        self.on_tick = on_tick
        self.vendors = tuple(v.upper() for v in vendors) if vendors else None
        self.ok = False
        self.events = 0           # tanınan tuş olayı
        self.foreign = 0          # başka klavyeden gelen, sayılmayan olay
        self._hwnd = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._accept_cache: dict[int, bool] = {}
        self._ticks = 0
        self._buf = (ctypes.c_byte * 128)()
        self._proc = WNDPROC(self._wndproc)      # referans tutulmalı, yoksa çöp toplayıcı siler
        self._fg_proc = WINEVENTPROC(self._on_foreground)
        self.yield_to_hook = False   # kanca kuruluyken kendi penceremiz öndeyse kayıt kalkar (modül notu)
        self.paused = False          # kayıt şu an kaldırılmış: tuşlar kancadan gelmeli
        self._registered = False

    def set_yield(self, on: bool) -> None:
        """Kanca kuruldu/kalktı (herhangi bir iş parçacığından)."""
        self.yield_to_hook = bool(on)
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_APP_SYNC, 0, 0)

    def start(self, timeout: float = 2.0) -> bool:
        self._thread = threading.Thread(target=self._run, name="rawinput", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        return self.ok

    def stop(self) -> None:
        if self._hwnd:
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        if self._thread is not None:
            self._thread.join(2)

    # ---- iş parçacığı ---------------------------------------------------------------------------
    def _run(self) -> None:
        try:
            self._loop()
        except Exception:
            log.exception("klavye dinleyicisi başlatılamadı: tuşa tepki efektleri çalışmayacak")
        finally:
            self.ok = False
            self._ready.set()

    def _loop(self) -> None:
        hinst = kernel32.GetModuleHandleW(None)
        name = f"Aula87RawInput{id(self):x}"
        cls = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName=name)
        if not user32.RegisterClassW(ctypes.byref(cls)):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            hwnd = user32.CreateWindowExW(0, name, "Aula87 klavye", 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
            if not hwnd:
                raise ctypes.WinError(ctypes.get_last_error())
            self._hwnd = hwnd
            if not self._register(True):
                raise ctypes.WinError(ctypes.get_last_error())
            user32.SetTimer(hwnd, 1, 1000, None)
            fg_hook = user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None, self._fg_proc,
                                             0, 0, WINEVENT_OUTOFCONTEXT)
            self.ok = True
            self._ready.set()
            log.info("klavye dinleyicisi açık (%s)", ", ".join(self.vendors) if self.vendors else "bütün klavyeler")
            self._sync()
            msg = W.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.DispatchMessageW(ctypes.byref(msg))
            if fg_hook:
                user32.UnhookWinEvent(fg_hook)
            self._register(False)
        finally:
            self._hwnd = None
            self.paused = False
            user32.UnregisterClassW(name, hinst)

    def _register(self, on: bool) -> bool:
        """Raw Input kaydını koy/kaldır (bu iş parçacığında)."""
        if on:
            dev = RAWINPUTDEVICE(0x01, 0x06, RIDEV_INPUTSINK, self._hwnd)    # genel masaüstü / klavye
        else:
            dev = RAWINPUTDEVICE(0x01, 0x06, RIDEV_REMOVE, None)
        ok = bool(user32.RegisterRawInputDevices(ctypes.byref(dev), 1, ctypes.sizeof(dev)))
        if ok:
            self._registered = on
        return ok

    def _sync(self) -> None:
        """Kanca kuruluyken kendi penceremiz öndeyse kaydı kaldır, değilse geri koy."""
        want_off = self.yield_to_hook and own_foreground()
        if want_off and self._registered:
            if self._register(False):
                self.paused = True
                log.info("Aula87 penceresi önde: Raw Input duraklatıldı (tuşlar kancadan)")
        elif not want_off and not self._registered:
            if self._register(True):
                self.paused = False
                log.info("Raw Input yeniden açık")

    def _on_foreground(self, hook, event, hwnd, obj, child, thread, time_ms) -> None:
        try:
            self._sync()
        except Exception:
            log.exception("öndeki pencere değişimi işlenemedi")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_INPUT:
                self._on_input(lparam)
            elif msg == WM_TIMER:
                self._ticks += 1
                if self._ticks % 30 == 0:
                    self._accept_cache.clear()        # alıcı çıkarılıp takılınca tanıtıcı değişebilir
                if self.on_tick is not None:
                    self.on_tick()
            elif msg == WM_APP_SYNC:
                self._sync()
                return 0
            elif msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            elif msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("klavye olayı işlenemedi")
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _on_input(self, lparam) -> None:
        size = W.UINT(ctypes.sizeof(self._buf))
        n = user32.GetRawInputData(lparam, RID_INPUT, self._buf, ctypes.byref(size), ctypes.sizeof(RAWINPUTHEADER))
        if n == ERROR_ALL or n < ctypes.sizeof(RAWINPUT):
            return
        ri = RAWINPUT.from_buffer(self._buf)
        if ri.header.dwType != RIM_TYPEKEYBOARD:
            return
        if not self._accept(ri.header.hDevice):
            self.foreign += 1
            return
        kb = ri.keyboard
        code = key_from_raw(kb.MakeCode, bool(kb.Flags & RI_KEY_E0), bool(kb.Flags & RI_KEY_E1), kb.VKey)
        if code is not None:
            self.events += 1
            self.on_key(code, not kb.Flags & RI_KEY_BREAK)

    def _accept(self, hdev) -> bool:
        if self.vendors is None:
            return True
        if not hdev:                     # SendInput ile üretilen olaylar: cihazı yok
            return False
        ok = self._accept_cache.get(hdev)
        if ok is None:
            ok = self._accept_cache[hdev] = accepts(device_name(hdev), self.vendors)
        return ok


def own_foreground() -> bool:
    """Öndeki pencere bu sürecin mi (Aula87 penceresi)."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return False
    pid = W.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value == os.getpid()


def accepts(name: str, vendors: tuple[str, ...]) -> bool:
    """Cihaz adı (ör. \\\\?\\HID#VID_3554&PID_FA09&MI_00#...) sayılan klavyelerden birinin mi."""
    name = name.upper()
    return any(v in name for v in vendors)


def device_name(hdev) -> str:
    size = W.UINT(0)
    user32.GetRawInputDeviceInfoW(hdev, RIDI_DEVICENAME, None, ctypes.byref(size))
    if not size.value:
        return ""
    buf = ctypes.create_unicode_buffer(size.value + 1)
    if user32.GetRawInputDeviceInfoW(hdev, RIDI_DEVICENAME, buf, ctypes.byref(size)) == ERROR_ALL:
        return ""
    return buf.value
