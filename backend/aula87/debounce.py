"""Gecikmeli tek çağrı: art arda gelen isteklerden sonuncusundan `delay` sn sonra bir kez çalışır."""
from __future__ import annotations

import threading
from typing import Callable


class Debounce:
    """Son çağrıdan `delay` sn sonra bir kez çalıştırır (ayar/sahne kaydı, küçük resim, klavyeye kalıcı yazma)."""

    def __init__(self, delay: float, fn: Callable[[], None]):
        self.delay = delay
        self.fn = fn
        self._timer: threading.Timer | None = None
        self._lock = threading.Lock()

    def poke(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
            self._timer = threading.Timer(self.delay, self._fire)
            self._timer.daemon = True
            self._timer.start()

    def _fire(self) -> None:
        with self._lock:
            self._timer = None
        self.fn()

    def flush(self) -> None:
        """Bekleyen varsa hemen çalıştır."""
        with self._lock:
            pending = self._timer is not None
            if pending:
                self._timer.cancel()
                self._timer = None
        if pending:
            self.fn()

    def cancel(self) -> None:
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
