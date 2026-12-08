"""Klavye kancası (WH_KEYBOARD_LL): tuş atamaları için olayı yakalar, gerekirse yutar, hedefi SendInput ile gönderir.

Yalnızca atama varken açılır (atama yoksa sistemde hiçbir kanca yok). Kararı keymap.Remapper verir; burada sadece
Windows tarafı var. Geri çağırma kısa tutulur: sözlük araması + SendInput.

  - Başka programların ve bizim gönderdiğimiz olaylar (LLKHF_INJECTED) olduğu gibi geçer.
  - Yönetici olarak açılmış bir pencere öndeyken Windows kancayı çağırmaz: atamalar orada çalışmaz, tuşlar normal.
  - Acil kapatma: Ctrl+Alt+Shift+Pause. Kanca kendini devre dışı bırakır, basılı hedefleri bırakır.
  - Makro hedefi ("macro:<id>") gönderilmez, on_macro ile oynatıcıya gider (macros.py); metin adımı send_text ile.
  - Num Lock: Windows'un durumu başta GetKeyState'ten okunur, sonra kancadan geçen her Num Lock basışıyla (kimden
    gelirse gelsin, bizim Win+End'imiz dahil) değişir; uygulama 5 sn'de bir GetKeyState ile eşitler (sync_numlock).
  - Windows yavaş kalan kancayı haber vermeden söker; uygulama bunu Raw Input sayacıyla anlayıp yeniden kurar.

Tuş, tarama koduyla tanınır (keycodes.py): klavye düzeni ne olursa olsun aynı fiziksel tuş.
"""
from __future__ import annotations

import ctypes
import logging
import threading
import time
from ctypes import wintypes as W
from typing import Callable

from .keycodes import FROM_SCAN, SCAN, VK_FAKE, VK_PAUSE
from .keymap import LOCK, MACRO, NUMLOCK, VIRTUAL, Remapper

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, W.WPARAM, W.LPARAM)

WH_KEYBOARD_LL = 13
HC_ACTION = 0
WM_QUIT = 0x0012
LLKHF_EXTENDED = 0x01
LLKHF_INJECTED = 0x10
LLKHF_UP = 0x80
INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_SCANCODE = 0x0008
MAPVK_VK_TO_VSC = 0
TAG = 0x41553837          # gönderdiğimiz olayların dwExtraInfo'su ("AU87")
SLOW_MS = 5.0             # bundan uzun süren geri çağırma "yavaş" sayılır

# VK koduyla gönderilenler (tarama koduyla gönderilince bazı programlar yanlış tanıyor)
VK_TARGETS = {"Pause": (VK_PAUSE, False), "PrintScreen": (0x2C, True)}


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", W.DWORD), ("scanCode", W.DWORD), ("flags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", W.WORD), ("wScan", W.WORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class MOUSEINPUT(ctypes.Structure):     # birleşimin boyu için (INPUT'un gerçek boyu fare kaydına göre)
    _fields_ = [("dx", W.LONG), ("dy", W.LONG), ("mouseData", W.DWORD), ("dwFlags", W.DWORD), ("time", W.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", W.DWORD), ("u", _INPUTUNION)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, W.HINSTANCE, W.DWORD]
user32.SetWindowsHookExW.restype = W.HHOOK
user32.CallNextHookEx.argtypes = [W.HHOOK, ctypes.c_int, W.WPARAM, W.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [W.HHOOK]
user32.UnhookWindowsHookEx.restype = W.BOOL
user32.SendInput.argtypes = [W.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = W.UINT
user32.MapVirtualKeyW.argtypes = [W.UINT, W.UINT]
user32.MapVirtualKeyW.restype = W.UINT
user32.LockWorkStation.restype = W.BOOL
user32.GetMessageW.argtypes = [ctypes.POINTER(W.MSG), W.HWND, W.UINT, W.UINT]
user32.GetMessageW.restype = W.BOOL
user32.PostThreadMessageW.argtypes = [W.DWORD, W.UINT, W.WPARAM, W.LPARAM]
user32.PostThreadMessageW.restype = W.BOOL
kernel32.GetModuleHandleW.argtypes = [W.LPCWSTR]
kernel32.GetModuleHandleW.restype = W.HMODULE
kernel32.GetCurrentThreadId.restype = W.DWORD
kernel32.GetTickCount.restype = W.DWORD
LATE_MS = 200              # olay kancaya bundan geç ulaştıysa "geç" (Windows ~300-1000 ms'de kancayı söker)


def key_from_hook(vk: int, scan: int, extended: bool) -> str | None:
    """Kanca kaydından fiziksel tuş kimliği (bilinmiyorsa None: olduğu gibi geçer)."""
    if vk == VK_PAUSE:
        return "Pause"
    if vk == VK_FAKE:
        return None
    code = FROM_SCAN.get((scan, extended))
    if code is None and scan == 0x36:          # bazı sürücüler sağ Shift'i genişletilmiş bildiriyor
        code = "ShiftRight"
    return code


def key_input(code: str, down: bool) -> KEYBDINPUT:
    """Hedef tuş için SendInput kaydı."""
    up = 0 if down else KEYEVENTF_KEYUP
    if code in VK_TARGETS or code in VIRTUAL:
        vk, ext = VK_TARGETS.get(code) or VIRTUAL[code]
        scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC) & 0xFF
        return KEYBDINPUT(vk, scan, up | (KEYEVENTF_EXTENDEDKEY if ext else 0), 0, TAG)
    scan, e0 = SCAN[code]
    return KEYBDINPUT(0, scan, up | KEYEVENTF_SCANCODE | (KEYEVENTF_EXTENDEDKEY if e0 else 0), 0, TAG)


VK_NUMLOCK = 0x90
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short


def numlock_on() -> bool:
    """Windows'un Num Lock'u açık mı (her iş parçacığından doğru okunuyor, denendi)."""
    return bool(user32.GetKeyState(VK_NUMLOCK) & 1)


def numlock_inputs() -> list[KEYBDINPUT]:
    """Num Lock bas-bırak (F87'de Num Lock tuşu yok: Win+End bunu gönderir)."""
    return [KEYBDINPUT(VK_NUMLOCK, 0x45, up | KEYEVENTF_EXTENDEDKEY, 0, TAG) for up in (0, KEYEVENTF_KEYUP)]


def records(events: list[tuple[str, bool]]) -> list[KEYBDINPUT]:
    """Gönderilecek olaylar -> SendInput kayıtları (kilit ve makro hedefleri hariç; Num Lock yalnız basışta)."""
    out: list[KEYBDINPUT] = []
    for code, down in events:
        if code == LOCK or code.startswith(MACRO):
            continue
        if code == NUMLOCK:
            if down:
                out += numlock_inputs()
            continue
        out.append(key_input(code, down))
    return out


def send(events: list[tuple[str, bool]]) -> int:
    """Olayları tek SendInput çağrısıyla gönderir (araya başka tuş girmez). Gönderilen kayıt sayısı."""
    recs = records(events)
    sent = 0
    if recs:
        arr = (INPUT * len(recs))()
        for i, ki in enumerate(recs):
            arr[i].type = INPUT_KEYBOARD
            arr[i].u.ki = ki
        sent = user32.SendInput(len(recs), arr, ctypes.sizeof(INPUT))
    if (LOCK, True) in events:
        user32.LockWorkStation()
    return sent


def text_inputs(text: str, tag: int = TAG) -> list[KEYBDINPUT]:
    """Metni harf harf (UTF-16 birimleri, KEYEVENTF_UNICODE) bas-bırak kayıtlarına çevirir: klavye düzeni ne olursa
    olsun aynı harf yazılır."""
    data = text.encode("utf-16-le")
    out: list[KEYBDINPUT] = []
    for i in range(0, len(data), 2):
        unit = data[i] | data[i + 1] << 8
        out.append(KEYBDINPUT(0, unit, KEYEVENTF_UNICODE, 0, tag))
        out.append(KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, tag))
    return out


def send_text(text: str) -> int:
    """Metni tek SendInput çağrısıyla yazar (makrolardaki metin adımı). Gönderilen kayıt sayısı."""
    recs = text_inputs(text)
    if not recs:
        return 0
    arr = (INPUT * len(recs))()
    for i, ki in enumerate(recs):
        arr[i].type = INPUT_KEYBOARD
        arr[i].u.ki = ki
    return user32.SendInput(len(recs), arr, ctypes.sizeof(INPUT))


class KeyHook:
    """Arka plan iş parçacığında klavye kancası. `remapper` kararı verir; on_layer(bool) Num Lock katmanı açılıp kapanınca,
    on_panic() acil kapatmada, on_macro(id, basıldı) makroya atanmış tuşta çağrılır (kanca iş parçacığından: kısa
    tutulmalı, beklememeli)."""

    def __init__(self, remapper: Remapper, on_layer: Callable[[bool], None] | None = None,
                 on_panic: Callable[[], None] | None = None, accept_tag: int | None = None,
                 on_macro: Callable[[str, bool], None] | None = None,
                 on_key: Callable[[str, bool], None] | None = None):
        self.remapper = remapper
        self.on_key = on_key       # her gerçek tuş (atamadan önceki fiziksel tuş): Raw Input duraklarken ışık için
        self.on_layer = on_layer
        self.on_panic = on_panic
        self.on_macro = on_macro
        # öz-test (tools/keyhook_selftest.py): yalnız bu etiketle gönderilen olaylar gerçek tuş gibi işlenir, gerçek
        # tuşlar olduğu gibi geçer (test sırasında yazan kullanıcı testi bozmasın, tuşu da yutulmasın)
        self.accept_tag = accept_tag
        self.ok = False
        self.error: str | None = None
        self.seen = 0              # kancaya gelen tanınan tuş olayı
        self.mapped = 0            # atama uygulanan olay
        self.blocked = 0           # gönderilemeyen olay (ör. yönetici penceresine)
        self.slow = 0              # SLOW_MS'den uzun süren geri çağırma
        self.max_ms = 0.0
        self.calls = 0             # bütün geri çağırmalar (gönderilmiş olaylar dahil)
        self.injected = 0          # başka bir programın gönderdiği (LLKHF_INJECTED) olaylar
        self.late = 0              # kancaya LATE_MS'den geç ulaşan olay (iş parçacığı bekletilmiş)
        self.max_lag = 0           # olayın zamanından geri çağırmaya kadar en uzun süre (ms)
        self.paused = False        # acil kapatmadan sonra: her şey geçer
        self._hook = None
        self._tid = 0
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._layer = False
        self._layer_lock = threading.Lock()       # _set_layer kancadan da eşitlemeden de çağrılır
        self._nl_down = False                      # Num Lock tuşu basılı (tekrarlar durumu değiştirmez)
        self.numlock_at = 0.0                      # son Num Lock değişimi (monotonic): eşitleme hemen ardından bakmasın
        self._proc = HOOKPROC(self._callback)     # referans tutulmalı, yoksa çöp toplayıcı siler

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and self.ok

    def start(self, timeout: float = 2.0) -> bool:
        if self.running:
            return True
        self.ok, self.error, self.paused = False, None, False
        self._nl_down = False
        self.remapper.numlock = numlock_on()
        self.numlock_at = time.monotonic()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="keyhook", daemon=True)
        self._thread.start()
        self._ready.wait(timeout)
        if self.ok:
            self.refresh_layer(force=False)
        return self.ok

    def stop(self) -> None:
        t = self._thread
        if t is None:
            return
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        t.join(2)
        self._thread = None

    # ---- iş parçacığı ---------------------------------------------------------------------------
    def _run(self) -> None:
        self._tid = kernel32.GetCurrentThreadId()
        try:
            self._hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
            if not self._hook:
                self.error = str(ctypes.WinError(ctypes.get_last_error()))
                log.error("klavye kancası kurulamadı: %s", self.error)
                return
            self.ok = True
            self._ready.set()
            log.info("klavye kancası açık (tuş atamaları)")
            msg = W.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                pass
        except Exception as e:
            self.error = str(e)
            log.exception("klavye kancası durdu")
        finally:
            if self._hook:
                user32.UnhookWindowsHookEx(self._hook)
                self._hook = None
            # kapanırken basılı kalan hedefleri bırak: hiçbir tuş takılı kalmasın
            rest = self.remapper.release_all()
            if rest:
                self._out(rest)
            self._set_layer(False)
            self.ok = False
            self._tid = 0
            self._ready.set()
            log.info("klavye kancası kapandı")

    def _callback(self, ncode: int, wparam: int, lparam: int) -> int:
        if ncode == HC_ACTION:
            t0 = time.perf_counter()
            try:
                kb = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                self.calls += 1
                lag = (kernel32.GetTickCount() - kb.time) & 0xFFFFFFFF
                if lag < 60_000:
                    if lag > LATE_MS:
                        self.late += 1
                    if lag > self.max_lag:
                        self.max_lag = lag
                if kb.flags & LLKHF_INJECTED and kb.dwExtraInfo != TAG:
                    self.injected += 1
                if kb.vkCode == VK_NUMLOCK:              # kimden gelirse gelsin Windows'un Num Lock'u değişir
                    self._numlock_key(not kb.flags & LLKHF_UP)
                if self.accept_tag is not None:          # öz-test: yalnız test olayları, gerçek tuşlara dokunulmaz
                    real = kb.dwExtraInfo == self.accept_tag
                else:
                    real = not kb.flags & LLKHF_INJECTED
                if real and self._event(kb):
                    return 1
            except Exception:
                log.exception("tuş olayı işlenemedi")
            finally:
                ms = (time.perf_counter() - t0) * 1000
                if ms > SLOW_MS:
                    self.slow += 1
                if ms > self.max_ms:
                    self.max_ms = ms
        return user32.CallNextHookEx(None, ncode, wparam, lparam)

    def _event(self, kb: KBDLLHOOKSTRUCT) -> bool:
        """True: asıl olay yutulsun."""
        code = key_from_hook(kb.vkCode, kb.scanCode, bool(kb.flags & LLKHF_EXTENDED))
        if code is None or self.paused:
            return False
        self.seen += 1
        down = not kb.flags & LLKHF_UP
        if self.on_key is not None:
            try:
                self.on_key(code, down)
            except Exception:
                log.exception("tuş ışığa iletilemedi")
        r = self.remapper
        if code == "Pause" and down and self._panic_mods(r.mods):
            self._panic()
            return True
        swallow, out = r.handle(code, down, kb.vkCode)
        if out:
            self.mapped += 1
            if not self._out(out):
                self.blocked += 1
        elif swallow:
            self.mapped += 1
        self._set_layer(r.layer_active)
        return swallow

    def _out(self, events: list[tuple[str, bool]]) -> bool:
        """Makro hedeflerini oynatıcıya, gerisini SendInput'a. False: bir kısmı gönderilemedi."""
        keys = []
        for e in events:
            if e[0].startswith(MACRO):
                if self.on_macro is not None:
                    self.on_macro(e[0][len(MACRO):], e[1])
            else:
                keys.append(e)
        want = len(records(keys))
        return not keys or send(keys) >= want

    @staticmethod
    def _panic_mods(mods: set[str]) -> bool:
        return (bool(mods & {"ControlLeft", "ControlRight"}) and bool(mods & {"AltLeft", "AltRight"})
                and bool(mods & {"ShiftLeft", "ShiftRight"}))

    def _panic(self) -> None:
        log.warning("acil kapatma (Ctrl+Alt+Shift+Pause): tuş atamaları devre dışı")
        self.paused = True
        rest = self.remapper.release_all()
        if rest:
            self._out(rest)
        self._set_layer(False)
        if self.on_panic is not None:
            # uygulama kancayı durduracak: bu iş parçacığından değil (kendini beklerdi)
            threading.Thread(target=self.on_panic, name="keyhook-panic", daemon=True).start()

    # ---- Num Lock -------------------------------------------------------------------------------
    def _numlock_key(self, down: bool) -> None:
        if down and not self._nl_down:
            self.set_numlock(not self.remapper.numlock)
        self._nl_down = down

    def set_numlock(self, on: bool) -> None:
        self.remapper.numlock = on
        self.numlock_at = time.monotonic()
        self.refresh_layer(force=False)

    def refresh_layer(self, force: bool = True) -> None:
        """Katman ışığını Num Lock'a ve katmana göre yeniden kur (uygulama katmanı değiştirince force=True: hangi
        tuşların yanacağı değişmiş olabilir)."""
        self._set_layer(self.remapper.layer_active and not self.paused and self.ok, force)

    def sync_numlock(self, on: bool) -> bool:
        """Uygulamadan (5 sn'de bir): Windows'un durumu kancanın bildiğinden farklıysa düzelt. Kanca bir Num Lock
        basışını kaçırmış olabilir (kilit ekranı, başka bir kanca yutmuş). Değişimden hemen sonra bakılmaz: Windows
        durumu kancadan sonra değiştiriyor. Düzelttiyse True."""
        if on == self.remapper.numlock or time.monotonic() - self.numlock_at < 1.0:
            return False
        log.info("Num Lock durumu eşitlendi: %s", "açık" if on else "kapalı")
        self.set_numlock(on)
        return True

    def _set_layer(self, active: bool, force: bool = False) -> None:
        with self._layer_lock:
            if active == self._layer and not force:
                return
            self._layer = active
            if self.on_layer is not None:
                try:
                    self.on_layer(active)
                except Exception:
                    log.exception("katman ışığı güncellenemedi")
