"""Basit, thread-safe olay yolu. Konu adı -> abone fonksiyonlar. Aboneler yayan thread'de çağrılır,
o yüzden kısa olmalı (UI tarafı M2'de kendi kuyruğuna toplar)."""
from __future__ import annotations

import logging
import threading
from collections import defaultdict
from typing import Any, Callable

log = logging.getLogger(__name__)
Handler = Callable[[str, Any], None]


class EventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, topic: str, fn: Handler) -> None:
        """topic '*' her şeyi alır."""
        with self._lock:
            self._subs[topic].append(fn)

    def emit(self, topic: str, data: Any = None) -> None:
        with self._lock:
            handlers = list(self._subs.get(topic, ())) + list(self._subs.get("*", ()))
        for fn in handlers:
            try:
                fn(topic, data)
            except Exception:
                log.exception("olay işleyicisi hata verdi: %s", topic)
