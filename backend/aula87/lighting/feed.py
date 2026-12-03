"""Tuş olayları halkası: klavye dinleyicisi (input/rawinput.py) yazar, tepki katmanları okur.

Tek yazar, çok okur; kilit yok: yazar önce kaydı koyar, sonra sırayı artırır (GIL altında okuyucu yarım kayıt görmez).
Okuyucu kendi sıra numarasını tutar; halka taşarsa en eski olaylar kaybolur (512 olay, saniyelerce yazmaya yeter).
"""
from __future__ import annotations

import time

import numpy as np

SIZE = 512
STALE_HOLD = 20.0     # bu kadar sn hiç olay gelmeyen basılı tuş bırakılmış sayılır (bırakma olayı kaçtıysa)


class KeyFeed:
    def __init__(self, n: int):
        self._buf: list[tuple[float, int, bool] | None] = [None] * SIZE
        self.seq = 0
        self.held = np.zeros(n, dtype=bool)
        self._last = np.zeros(n)

    def push(self, index: int, down: bool, stamp: float | None = None) -> None:
        """Tuş basıldı/bırakıldı. Basılı tutunca gelen tekrarlar (otomatik tekrar) yeni olay sayılmaz."""
        stamp = time.perf_counter() if stamp is None else stamp
        self._last[index] = stamp
        if down and self.held[index]:
            return
        if not down and not self.held[index]:
            return
        self.held[index] = down
        self._buf[self.seq % SIZE] = (stamp, index, down)
        self.seq += 1

    def since(self, seq: int) -> tuple[int, list[tuple[float, int, bool]]]:
        end = self.seq
        start = max(seq, end - SIZE)
        return end, [self._buf[j % SIZE] for j in range(start, end)]

    def release_stale(self, now: float | None = None, timeout: float = STALE_HOLD) -> None:
        """Bırakma olayı kaçan (ekran kilidi, UAC ekranı) basılı tuşları bırak; dinleyici saniyede bir çağırır."""
        now = time.perf_counter() if now is None else now
        for i in np.flatnonzero(self.held & (now - self._last > timeout)):
            self.push(int(i), False, now)

    def release_all(self) -> None:
        for i in np.flatnonzero(self.held):
            self.push(int(i), False)
