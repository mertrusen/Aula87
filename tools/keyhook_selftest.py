"""Tuş atama kancasının uçtan uca öz-testi: gerçek Windows kancası + SendInput, kimse tuşa basmadan.

İki kanca kurulur. Önce bir kaydedici, sonra Aula87'nin KeyHook'u (son kurulan önce çağrılır):
  test olayı (TEST etiketli) -> KeyHook (gerçek tuş gibi işler, hedefi TAG etiketiyle gönderir) -> kaydedici
Kaydedici TEST ve TAG etiketli her olayı kaydeder ve YUTAR: hiçbir şey öndeki pencereye yazılmaz, Başlat menüsü
açılmaz, Gezgin açılmaz. Kullanıcının gerçek tuşlarına (etiketsiz) dokunulmaz.

Kullanım (proje kökünden): .\\.venv\\Scripts\\python.exe tools\\keyhook_selftest.py
Aula87'nin kendi kancası açıkken de çalışır (o, enjekte edilen olaylara bakmaz).

Num Lock: Win+End'in gönderdiği Num Lock da kaydedicide yutulur, Windows'un Num Lock'u değişmez. Kanca onu yine de görür
ve kendi durumunu değiştirir: katman testleri bu durumla yapılır (başta kapalı sayılır).
"""
from __future__ import annotations

import ctypes
import sys
import threading
import time
from ctypes import wintypes as W
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from aula87.input import hook as H                       # noqa: E402
from aula87.input.keycodes import SCAN                   # noqa: E402
from aula87.input.keymap import NUMPAD_LAYER, Remapper   # noqa: E402
from aula87.input.macros import MacroPlayer, clean_steps  # noqa: E402

TEST = 0x54455354          # "TEST": kancaya gerçek tuş gibi giden olaylar
VK_NAMES = {0x1B: "Esc", 0x5B: "LWin", 0x45: "E", 0x41: "A", 0x42: "B", 0x63: "Num3", 0x0D: "Enter", 0x67: "Num7",
            0x14: "Caps", 0x22: "PgDn", 0x13: "Pause", 0x6B: "Num+", 0x60: "Num0", 0xE7: "Harf", 0x90: "NumLock",
            0x27: "Sağ"}
# makrolar (Num Lock açıkken): Ins bir kez (A, sonra "ğ" harfi), Home basılı tuttukça (B tekrar)
MACROS = {
    "t1": {"mode": "once", "repeat": 1, "steps": clean_steps(
        [{"t": "tap", "key": "KeyA"}, {"t": "wait", "ms": 20}, {"t": "text", "text": "ğ"}])},
    "t2": {"mode": "hold", "repeat": 1, "steps": clean_steps([{"t": "tap", "key": "KeyB"}, {"t": "wait", "ms": 30}])},
}
LAYER = {**NUMPAD_LAYER, "Insert": "macro:t1", "Home": "macro:t2"}


class Recorder:
    def __init__(self):
        self.events: list[tuple[str, str, str]] = []
        self.ok = False
        self._tid = 0
        self._ready = threading.Event()
        self._proc = H.HOOKPROC(self._cb)
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> bool:
        self._thread.start()
        self._ready.wait(2)
        return self.ok

    def stop(self) -> None:
        if self._tid:
            H.user32.PostThreadMessageW(self._tid, H.WM_QUIT, 0, 0)
        self._thread.join(2)

    def _run(self) -> None:
        self._tid = H.kernel32.GetCurrentThreadId()
        hk = H.user32.SetWindowsHookExW(H.WH_KEYBOARD_LL, self._proc, H.kernel32.GetModuleHandleW(None), 0)
        self.ok = bool(hk)
        self._ready.set()
        if not hk:
            return
        msg = W.MSG()
        while H.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        H.user32.UnhookWindowsHookEx(hk)

    def _cb(self, ncode, wparam, lparam):
        if ncode == 0:
            kb = ctypes.cast(lparam, ctypes.POINTER(H.KBDLLHOOKSTRUCT)).contents
            if kb.dwExtraInfo in (TEST, H.TAG):
                src = "geçti" if kb.dwExtraInfo == TEST else "gönderildi"
                name = VK_NAMES.get(kb.vkCode, hex(kb.vkCode))
                self.events.append((src, name, "↑" if kb.flags & H.LLKHF_UP else "↓"))
                return 1                     # yut: öndeki programa hiçbir şey gitmesin
        return H.user32.CallNextHookEx(None, ncode, wparam, lparam)


def test_input(code: str, down: bool) -> H.INPUT:
    """Fiziksel tuş gibi (tarama koduyla) TEST etiketli olay."""
    i = H.INPUT()
    i.type = H.INPUT_KEYBOARD
    up = 0 if down else H.KEYEVENTF_KEYUP
    if code == "Pause":
        i.u.ki = H.KEYBDINPUT(0x13, 0x45, up, 0, TEST)
    else:
        scan, e0 = SCAN[code]
        i.u.ki = H.KEYBDINPUT(0, scan, up | H.KEYEVENTF_SCANCODE | (H.KEYEVENTF_EXTENDEDKEY if e0 else 0), 0, TEST)
    return i


def play(seq: list[tuple[str, bool | float]]) -> None:
    for code, down in seq:
        if code == "@sleep":                 # tuşu basılı tut
            time.sleep(float(down))
            continue
        arr = (H.INPUT * 1)(test_input(code, bool(down)))
        H.user32.SendInput(1, arr, ctypes.sizeof(H.INPUT))
        time.sleep(0.03)
    time.sleep(0.15)


def held_repeats(got: list[tuple[str, str, str]]) -> bool:
    """Basılı tutma makrosu: yalnızca B, en az 3 kez, her basış bırakılmış."""
    downs = [e for e in got if e == ("gönderildi", "B", "↓")]
    ups = [e for e in got if e == ("gönderildi", "B", "↑")]
    return len(downs) >= 3 and len(downs) == len(ups) and len(got) == len(downs) * 2 and got[-1][2] == "↑"


WIN_END = [("MetaLeft", True), ("End", True), ("End", False), ("MetaLeft", False)]
NUMLOCK_TAP = [("gönderildi", "NumLock", "↓"), ("gönderildi", "NumLock", "↑")]

CASES = [
    ("CapsLock -> Esc", [("CapsLock", True), ("CapsLock", False)],
     [("gönderildi", "Esc", "↓"), ("gönderildi", "Esc", "↑")]),
    ("Num Lock kapalıyken PgDn olduğu gibi geçer", [("PageDown", True), ("PageDown", False)],
     [("geçti", "PgDn", "↓"), ("geçti", "PgDn", "↑")]),
    ("Win + End = Num Lock (Win görünmez)", WIN_END, NUMLOCK_TAP),
    ("Num Lock açıkken PgDn = Num3", [("PageDown", True), ("PageDown", False)],
     [("gönderildi", "Num3", "↓"), ("gönderildi", "Num3", "↑")]),
    ("Num Lock açıkken Pause = Num9", [("Pause", True), ("Pause", False)],
     [("gönderildi", "0x69", "↓"), ("gönderildi", "0x69", "↑")]),
    ("Num Lock açıkken → = Num Enter", [("ArrowRight", True), ("ArrowRight", False)],
     [("gönderildi", "Enter", "↓"), ("gönderildi", "Enter", "↑")]),
    ("Num Lock açıkken Win + → = pencere yaslama (asıl ok)",
     [("MetaLeft", True), ("ArrowRight", True), ("ArrowRight", False), ("MetaLeft", False)],
     [("gönderildi", "LWin", "↓"), ("gönderildi", "Sağ", "↓"), ("gönderildi", "Sağ", "↑"), ("gönderildi", "LWin", "↑")]),
    ("Win tek başına = Başlat", [("MetaLeft", True), ("MetaLeft", False)],
     [("gönderildi", "LWin", "↓"), ("gönderildi", "LWin", "↑")]),
    ("Win + E = Gezgin (sıra korunur)", [("MetaLeft", True), ("KeyE", True), ("KeyE", False), ("MetaLeft", False)],
     [("gönderildi", "LWin", "↓"), ("gönderildi", "E", "↓"), ("gönderildi", "E", "↑"), ("gönderildi", "LWin", "↑")]),
    ("Atanmamış tuş olduğu gibi geçer", [("KeyA", True), ("KeyA", False)],
     [("geçti", "A", "↓"), ("geçti", "A", "↑")]),
    ("Num Lock açıkken Ins = makro (A, bekle, ğ harfi)", [("Insert", True), ("Insert", False)],
     [("gönderildi", "A", "↓"), ("gönderildi", "A", "↑"), ("gönderildi", "Harf", "↓"), ("gönderildi", "Harf", "↑")]),
    ("Num Lock açıkken Home basılı = makro tekrarlar, bırakınca durur",
     [("Home", True), ("@sleep", 0.25), ("Home", False)], held_repeats),
    ("Win + End tekrar = Num Lock kapanır", WIN_END, NUMLOCK_TAP),
    ("Num Lock kapalıyken → olduğu gibi geçer", [("ArrowRight", True), ("ArrowRight", False)],
     [("geçti", "Sağ", "↓"), ("geçti", "Sağ", "↑")]),
]


def main() -> int:
    rec = Recorder()
    if not rec.start():
        print("kaydedici kanca kurulamadı: test yapılmadı (hiçbir olay gönderilmedi)")
        return 1
    player = MacroPlayer(H.send, H.send_text)
    player.update(MACROS)
    player.start()
    system_numlock = H.numlock_on()
    kh = H.KeyHook(Remapper({"CapsLock": "Escape"}, LAYER), accept_tag=TEST, on_macro=player.trigger)
    if not kh.start():
        player.stop()
        rec.stop()
        print("Aula87 kancası kurulamadı:", kh.error)
        return 1
    kh.set_numlock(False)                    # testler Num Lock kapalıyken başlar (Windows'unkine dokunulmaz)
    failed = 0
    try:
        for name, seq, want in CASES:
            rec.events.clear()
            play(seq)
            got = list(rec.events)
            ok = want(got) if callable(want) else got == want
            failed += not ok
            print(f"{'TAMAM' if ok else 'HATA '}  {name}")
            if not ok:
                print("        beklenen:", want.__doc__ if callable(want) else want)
                print("        gelen:   ", got)
    finally:
        kh.stop()
        player.stop()
        time.sleep(0.1)
        rec.stop()
    print(f"\n{len(CASES) - failed}/{len(CASES)} geçti · kanca: {kh.seen} olay, {kh.mapped} atama, "
          f"en uzun geri çağırma {kh.max_ms:.2f} ms, {kh.slow} yavaş, {kh.blocked} gönderilemeyen")
    if H.numlock_on() != system_numlock:
        print("UYARI: Windows'un Num Lock'u değişti (kaydedici yutmalıydı)")
        failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
