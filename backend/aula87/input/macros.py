"""Yazılım makroları: adım dizisi (tuş bas / bırak, bekle, metin yaz), Tuş Atama'da bir tuşa atanır (hedef
"macro:<id>"). Aula87 açıkken çalışır, tepsideyken de; klavyenin hafızasına yazılmaz (o komut çözülmedi).

Adımlar (arayüzle ortak biçim, frontend/src/bridge/types.ts MacroStep):
  {"t": "tap",  "key": "KeyA"}     bas ve bırak
  {"t": "down", "key": "ControlLeft"} / {"t": "up", ...}   kısayollar için: Ctrl bas, C, Ctrl bırak
  {"t": "wait", "ms": 50}
  {"t": "text", "text": "merhaba"} metni harf harf yazar (klavye düzeninden bağımsız: Türkçe harfler de)

Oynatma kipleri:
  once    bir kez (ya da `repeat` kez) oynar; oynarken tuşa yeniden basmak bir şey yapmaz
  hold    tuş basılı kaldıkça baştan tekrarlar; bırakınca o tur biter ve durur
  toggle  basınca tekrarlamaya başlar, bir daha basınca o tur biter ve durur
Acil durdurma (stop_all) turu beklemez. Makronun basıp bırakmadığı tuşlar her durumda bırakılır: hiçbir tuş
takılı kalmaz.

Kanca geri çağırması yalnızca kuyruğa yazar (trigger); oynatma kendi iş parçacığında, kancayı hiç bekletmez.
Gönderilen olaylar kancaya "enjekte" diye gelir ve atanmaz: makro başka bir makroyu ya da atamayı tetiklemez.
"""
from __future__ import annotations

import logging
import queue
import threading
import time
from typing import Callable

from .keymap import TARGETS

log = logging.getLogger(__name__)

MODES = ("once", "hold", "toggle")
MAX_MACROS = 64
MAX_STEPS = 400
MAX_WAIT_MS = 60_000
MAX_TEXT = 1000
MAX_REPEAT = 99
TAP_S = 0.008          # bas-bırak arası: bazı programlar (oyunlar) sıfır süreli basışı kaçırıyor
MIN_LOOP_S = 0.02      # tur başına en az: beklemesiz makro tekrarlarken saniyede binlerce tuş göndermesin
TEXT_CHUNK = 24        # metin bu kadar harflik parçalarla gider (durdurulabilsin, program yetişsin)
TEXT_GAP_S = 0.003

SendKeys = Callable[[list[tuple[str, bool]]], object]
SendText = Callable[[str], object]


def clean_steps(steps: object) -> list[dict]:
    """Arayüzden ya da dosyadan gelen adımları doğrula ve sadeleştir. Hatalıysa ValueError."""
    if not isinstance(steps, list):
        raise ValueError("geçersiz makro adımları")
    if len(steps) > MAX_STEPS:
        raise ValueError(f"bir makroda en fazla {MAX_STEPS} adım olabilir")
    out: list[dict] = []
    for s in steps:
        if not isinstance(s, dict):
            raise ValueError("geçersiz makro adımı")
        kind = s.get("t")
        if kind in ("tap", "down", "up"):
            key = str(s.get("key", ""))
            if key not in TARGETS:
                raise ValueError(f"makroda bilinmeyen tuş: {key}")
            out.append({"t": kind, "key": key})
        elif kind == "wait":
            try:
                ms = int(s.get("ms", 0))
            except (TypeError, ValueError):
                raise ValueError("geçersiz bekleme süresi") from None
            if not 0 <= ms <= MAX_WAIT_MS:
                raise ValueError(f"bekleme 0 ile {MAX_WAIT_MS} ms arasında olmalı")
            out.append({"t": "wait", "ms": ms})
        elif kind == "text":
            text = str(s.get("text", ""))
            if len(text) > MAX_TEXT:
                raise ValueError(f"metin en fazla {MAX_TEXT} harf olabilir")
            out.append({"t": "text", "text": text})
        else:
            raise ValueError("bilinmeyen makro adımı")
    return out


def stuck_keys(steps: list[dict]) -> list[str]:
    """Makro bitince basılı kalacak tuşlar (bırakılmayan "down"): arayüz uyarır, oynatıcı yine de bırakır."""
    held: list[str] = []
    for s in steps:
        if s["t"] == "down" and s["key"] not in held:
            held.append(s["key"])
        elif s["t"] == "up" and s["key"] in held:
            held.remove(s["key"])
    return held


class _Run:
    """Bir makronun bir oynatması (kendi iş parçacığında)."""

    def __init__(self, player: "MacroPlayer", mid: str, spec: dict, loop: bool, repeat: int):
        self.player = player
        self.mid = mid
        self.steps: list[dict] = spec["steps"]
        self.loop = loop
        self.repeat = repeat
        self.abort = threading.Event()     # hemen dur (acil durdurma, makro silindi)
        self.last = threading.Event()      # bu tur son: bitince dur (tuş bırakıldı / yeniden basıldı)
        self.thread = threading.Thread(target=self._go, name=f"macro-{mid}", daemon=True)

    @property
    def alive(self) -> bool:
        return self.thread.is_alive()

    def _go(self) -> None:
        p = self.player
        held: list[str] = []
        try:
            n = 0
            while not self.abort.is_set():
                t0 = time.monotonic()
                for step in self.steps:
                    if self.abort.is_set():
                        return
                    self._step(step, held)
                n += 1
                if not self.steps or (not self.loop and n >= self.repeat):
                    break
                if self.loop and self.last.is_set():
                    break
                rest = MIN_LOOP_S - (time.monotonic() - t0)
                if rest > 0 and self.abort.wait(rest):
                    return
                if self.loop and self.last.is_set():
                    break
        except Exception:
            log.exception("makro oynatılamadı: %s", self.mid)
        finally:
            if held:
                p.send_keys([(k, False) for k in reversed(held)])
            p._finished(self)

    def _step(self, step: dict, held: list[str]) -> None:
        p = self.player
        kind = step["t"]
        if kind == "tap":
            key = step["key"]
            p.send_keys([(key, True)])
            if key not in held:
                held.append(key)
            self.abort.wait(TAP_S)
            p.send_keys([(key, False)])
            held.remove(key)
        elif kind == "down":
            p.send_keys([(step["key"], True)])
            if step["key"] not in held:
                held.append(step["key"])
        elif kind == "up":
            p.send_keys([(step["key"], False)])
            if step["key"] in held:
                held.remove(step["key"])
        elif kind == "wait":
            self.abort.wait(step["ms"] / 1000)
        elif kind == "text":
            self._text(step["text"])

    def _text(self, text: str) -> None:
        """Satır sonu ve sekme tuşla (Enter / Tab) gider, gerisi harf olarak."""
        p = self.player
        buf = ""
        for ch in text:
            if self.abort.is_set():
                return
            if ch in "\n\t":
                if buf:
                    p.send_text(buf)
                    buf = ""
                key = "Enter" if ch == "\n" else "Tab"
                p.send_keys([(key, True), (key, False)])
            elif ch != "\r":
                buf += ch
                if len(buf) >= TEXT_CHUNK:
                    p.send_text(buf)
                    buf = ""
                    self.abort.wait(TEXT_GAP_S)
        if buf and not self.abort.is_set():
            p.send_text(buf)


class MacroPlayer:
    """Makroları oynatır. `trigger()` kanca iş parçacığından gelir ve yalnızca kuyruğa yazar; kararları ayrı bir
    dağıtıcı iş parçacığı verir. `on_change()` bir makro başlayınca ya da bitince çağrılır (arayüze durum)."""

    def __init__(self, send_keys: SendKeys, send_text: SendText, on_change: Callable[[], None] | None = None):
        self.send_keys = send_keys
        self.send_text = send_text
        self.on_change = on_change
        self._macros: dict[str, dict] = {}          # id -> {"mode", "repeat", "steps"}
        self._runs: dict[str, _Run] = {}
        self._pressed: set[str] = set()              # tetik tuşu basılı makrolar (tuş tekrarını ayırt etmek için)
        self._lock = threading.Lock()
        self._q: queue.SimpleQueue = queue.SimpleQueue()
        self._thread: threading.Thread | None = None
        self.played = 0

    # ---- yaşam döngüsü --------------------------------------------------------------------------
    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, name="macro-dispatch", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self.stop_all()
        if self._thread is not None:
            self._q.put(None)
            self._thread.join(1)
            self._thread = None

    def update(self, macros: dict[str, dict]) -> None:
        """Makro tablosu değişti: oynayanlar durur (değişmiş ya da silinmiş olabilir)."""
        self._macros = {mid: dict(spec) for mid, spec in macros.items()}
        self.stop_all()

    @property
    def running(self) -> list[str]:
        with self._lock:
            return sorted(mid for mid, r in self._runs.items() if r.alive)

    # ---- tetikleme --------------------------------------------------------------------------------
    def trigger(self, mid: str, down: bool) -> None:
        """Kanca iş parçacığından: atanmış tuş basıldı / bırakıldı. Beklemez."""
        self._q.put((mid, down))

    def _loop(self) -> None:
        while True:
            item = self._q.get()
            if item is None:
                return
            try:
                self.handle(*item)
            except Exception:
                log.exception("makro tetiklenemedi")

    def handle(self, mid: str, down: bool) -> None:
        """Tetik kararı (dağıtıcı iş parçacığında; testler doğrudan çağırır)."""
        spec = self._macros.get(mid)
        if spec is None:
            return
        mode = spec.get("mode", "once")
        with self._lock:
            run = self._runs.get(mid)
            alive = run is not None and run.alive
        if not down:
            self._pressed.discard(mid)
            if mode == "hold" and alive:
                run.last.set()
            return
        if mid in self._pressed:                    # basılı tutunca gelen tuş tekrarı
            return
        self._pressed.add(mid)
        if alive:
            if mode == "toggle":
                run.last.set()
            return                                  # once / hold: zaten oynuyor
        self._start(mid, spec, loop=mode in ("hold", "toggle"), repeat=int(spec.get("repeat", 1)))

    def play(self, mid: str) -> bool:
        """Arayüzdeki "Dene": bir tur (bir kez kipinde `repeat` kez). Zaten oynuyorsa False."""
        spec = self._macros.get(mid)
        if spec is None:
            raise ValueError("makro bulunamadı")
        with self._lock:
            run = self._runs.get(mid)
            if run is not None and run.alive:
                return False
        repeat = int(spec.get("repeat", 1)) if spec.get("mode", "once") == "once" else 1
        self._start(mid, spec, loop=False, repeat=repeat)
        return True

    def _start(self, mid: str, spec: dict, loop: bool, repeat: int) -> None:
        run = _Run(self, mid, spec, loop, max(1, repeat))
        with self._lock:
            self._runs[mid] = run
        self.played += 1
        run.thread.start()
        self._changed()

    def stop_all(self, wait: float = 0.5) -> None:
        """Hepsini hemen durdur (acil kapatma, atamalar kapandı); basılı kalan tuşlar bırakılır."""
        with self._lock:
            runs = list(self._runs.values())
        self._pressed.clear()
        for r in runs:
            r.abort.set()
        for r in runs:
            if r.thread.is_alive() and r.thread is not threading.current_thread():
                r.thread.join(wait)

    def _finished(self, run: _Run) -> None:
        with self._lock:
            if self._runs.get(run.mid) is run:
                del self._runs[run.mid]
        self._changed()

    def _changed(self) -> None:
        if self.on_change is not None:
            try:
                self.on_change()
            except Exception:
                log.exception("makro durumu bildirilemedi")
