"""Tuş atamalarını ve makroları klavyenin hafızasına yazar (Default katman `0x01`, makrolar `0x03`): Aula87
kapalıyken de çalışırlar.

- Klavyeden okuma yok (resmi uygulama da okumuyor). Klavyede olduğu bilinen hal bizde: `written` (Aula87'nin son
  yazdığı atamalar; None = Aula87 hiç yazmadı, klavyede ne olduğu bilinmiyor, dokunulmaz) ve `written_sig` (yazılan
  tablo + makro bloğunun özeti: makronun içi değişince de yeniden yazılsın). İkisi de kaydedilir.
- İstenen hal yazılandan farklıysa bütün tablo (fabrika tablosu + atamalar), makro varsa ardından makro bloğu
  yazılır (resmi uygulamanın sırası). Değişiklikler birikir, son değişiklikten WRITE_DELAY sonra tek seferde.
- Klavye uyurken yazma cevapsız kalır: istek bekler, klavye uyanınca yazılır (hardware.py ile aynı).
- Kablolu bağlantıda bu komut bilinmiyor: yazılmaz, alıcıyla bağlanınca yazılır.
- Klavyesiz önizlemede (worker'ın submit'i yok) yazılmış sayılır.
"""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ..debounce import Debounce
from ..events import EventBus
from .hardware import HardwareError
from .hwmacro import CMD_MACRO_WRITE
from .keytable import KeyTable

log = logging.getLogger(__name__)

CMD_KEYMAP_WRITE = 0x01
WRITE_DELAY = 0.6
RETRY_DELAY = 3.0


@dataclass(frozen=True)
class KeymapPlan:
    """Klavyeye yazılacak hal: atamalar (arayüz için), tablo ve makro bloğu (b"" = makro yok)."""
    mapping: dict[str, str] = field(hash=False, compare=False)
    table: bytes
    macros: bytes = b""

    @property
    def sig(self) -> str:
        return signature(self.table, self.macros)


def signature(table: bytes, macros: bytes = b"") -> str:
    return hashlib.sha1(table + b"|" + macros).hexdigest()[:16]


class KeymapWriter:
    def __init__(self, worker: Any, bus: EventBus, table: KeyTable, written: dict[str, str] | None,
                 on_change: Callable[[], None] | None = None,
                 on_written: Callable[[dict[str, str]], None] | None = None, delay: float = WRITE_DELAY,
                 written_sig: str | None = None):
        self.worker = worker
        self.online = hasattr(worker, "submit")
        self.table = table
        self.written = dict(written) if written is not None else None
        if self.written is not None and written_sig is None:
            # eski kayıt (makrolar yazılmadan önce): özet atamalardan çıkar
            try:
                written_sig = signature(table.build(self.written))
            except ValueError:
                written_sig = ""
        self.written_sig = written_sig
        self.on_change = on_change
        self.on_written = on_written
        self.error: str | None = None
        self.link: str | None = None
        self._want: KeymapPlan | None = None
        self._busy = False
        self._lock = threading.RLock()
        self._writer = Debounce(delay, self._flush)
        self._retry = Debounce(RETRY_DELAY, self._flush)
        bus.subscribe("device.connected", self._on_connected)
        bus.subscribe("device.disconnected", self._on_disconnected)
        bus.subscribe("device.link", self._on_link)

    @property
    def supported(self) -> bool:
        return self.link != "wired"

    def pending(self) -> bool:
        return self._want is not None

    def state(self) -> dict:
        with self._lock:
            return {"pending": self.pending() or self._busy, "error": self.error, "supported": self.supported,
                    "offline": not self.online, "written": dict(self.written) if self.written is not None else None}

    def factory(self) -> KeymapPlan:
        return KeymapPlan({}, bytes(self.table.default()))

    def set(self, plan: KeymapPlan | dict[str, str]) -> None:
        """Klavyede olması istenen hal. Atama sözlüğü de verilebilir (makrosuz; {} = fabrika tablosu)."""
        if not isinstance(plan, KeymapPlan):
            mapping = dict(plan)
            plan = KeymapPlan(mapping, self.table.build(mapping))   # doğrular: yazılamayan atamada ValueError
        with self._lock:
            if plan.sig == self.written_sig and not self._busy:
                changed = self._want is not None
                self._want = None
                if changed:
                    self.error = None
            else:
                changed = self._want is None or plan.sig != self._want.sig
                self._want = plan
        if changed:
            self._writer.poke()
            self._emit()

    def clear(self) -> None:
        """Klavye fabrika tablosuna dönsün. Aula87 klavyeye hiç yazmadıysa dokunulmaz, bekleyen yazma iptal olur."""
        with self._lock:
            untouched = self.written is None and not self._busy
            if untouched:
                changed = self._want is not None
                self._want = None
        if not untouched:
            self.set(self.factory())
        elif changed:
            self._writer.cancel()
            self._emit()

    def flush(self) -> None:
        self._writer.cancel()
        self._flush()

    def wait_idle(self, timeout: float) -> bool:
        end = time.monotonic() + timeout
        while self._busy and time.monotonic() < end:
            time.sleep(0.02)
        return not self._busy

    def _emit(self) -> None:
        if self.on_change is not None:
            self.on_change()

    # ---- klavyeyle konuşma -------------------------------------------------------------------------
    def _on_connected(self, topic: str, d: dict) -> None:
        with self._lock:
            self.link = d.get("link", "dongle")
        if self.pending():
            self._flush()
        if not self.supported:
            self._emit()

    def _on_disconnected(self, topic: str, d: dict) -> None:
        with self._lock:
            was, self.link = self.link, None
        if was == "wired":
            self._emit()

    def _on_link(self, topic: str, d: dict) -> None:
        if d.get("awake") and self.pending() and not self._busy and self.supported:
            self._flush()

    def _flush(self) -> None:
        with self._lock:
            if self._want is None or self._busy:
                return
            if not self.online:
                done, self._want = self._want, None
                self.written, self.written_sig = dict(done.mapping), done.sig
            elif self.link is None or not self.supported:
                return                                   # bağlanınca / alıcıyla bağlanınca yazılır
            else:
                done = None
                self._busy = True
                job = self._want
                self._want = None
        if done is not None:
            if self.on_written is not None:
                self.on_written(dict(done.mapping))
            self._emit()
            return
        fut = self.worker.submit(lambda dev: self._write_job(dev, job), priority=1)
        fut.add_done_callback(lambda f: self._write_done(f, job))

    @staticmethod
    def _write_job(dev, job: KeymapPlan) -> None:
        try:
            dev.write_block(CMD_KEYMAP_WRITE, job.table)          # Default katman (paket modu 0)
            if job.macros:
                dev.write_block(CMD_MACRO_WRITE, job.macros)
        except OSError as e:          # klavye cevap vermedi: bağlantı kopmasın
            raise HardwareError(str(e)) from None

    def _write_done(self, fut, job: KeymapPlan) -> None:
        with self._lock:
            self._busy = False
            try:
                fut.result()
            except Exception as e:
                log.info("tuş haritası yazılamadı: %s", e)
                if self._want is None:
                    self._want = job                     # bu arada daha yenisi gelmediyse tekrar dene
                self.error = "Klavye cevap vermedi: uyuyorsa bir tuşa bas, uyanınca yazılır."
                retry = getattr(self.worker, "awake", None) is not False
                ok = False
            else:
                self.written, self.written_sig = dict(job.mapping), job.sig
                self.error = None
                if self._want is not None and self._want.sig == job.sig:
                    self._want = None
                retry = False
                ok = True
                log.info("tuş haritası klavyeye yazıldı: %d atama, makro bloğu %d byte", len(job.mapping),
                         len(job.macros))
            again = self._want is not None and ok
        if ok and self.on_written is not None:
            self.on_written(dict(job.mapping))
        self._emit()
        if retry:
            self._retry.poke()
        elif again:
            self._writer.poke()
