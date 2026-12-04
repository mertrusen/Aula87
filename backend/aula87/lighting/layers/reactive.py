"""Tuşa tepki: tuş izi, halka dalgası, artı, yayılma, kıvılcım, ısı haritası.

Basışlar Ctx.events()'ten gelir: canlıda gerçek klavye (Raw Input, input/rawinput.py), önizlemede yazma taklidi.
Her basış tetikler, ışık yalnızca katmanın seçili tuşlarında görünür. Zamanlar sahne saatinde (render'ın t'si).
"""
from __future__ import annotations

import math

import numpy as np

from ..color import Ramp, rgbf
from ..params import Param, choice, colors, fraction, seconds, size, speed
from .base import Layer
from .fx import decay

MODE = choice("mode", "Renk seçimi", "cycle", (("cycle", "Sırayla"), ("random", "Rastgele"), ("first", "Hep ilk renk")))
TAP = ["#56B4E9", "#E69F00", "#F0E442", "#CC79A7"]


def _core(age: float) -> float:
    """Basılan tuşun kendi parlaması: ilk kare tam, sonra hızla söner."""
    return math.exp(-max(age - 0.08, 0.0) / 0.15)


EXIT = 2.5      # koşan ışık en uzak tuşu bu kadar kalınlık geçince biter (o tuşta kalan ışık %1'in altında)


def _reach(d: np.ndarray, mask: np.ndarray, floor: float) -> np.ndarray:
    """Her tuştan katmanın seçili tuşlarının en uzağına mesafe; sonsuz (o yoldan ulaşılamayan) tuşlar sayılmaz."""
    m = np.where(mask[None, :] & np.isfinite(d), d, 0.0)
    return np.maximum(m.max(axis=1), floor).astype(np.float32)


def _runner(d: np.ndarray, r: float, width: float, far: float, edge: float) -> np.ndarray:
    """r mesafesindeki ışık halkası (ya da kolu). Parlaklık en uzak tuşa (far) varana kadar 1'den edge'e iner, sonra
    sabit kalır: ışık klavyenin ucuna gözle görülür halde varır, son tuşu geçince kendiliğinden söner."""
    fade = 1.0 - (1.0 - edge) * min(r / far, 1.0)
    return np.exp(-((d - r) / width) ** 2) * fade


class Reactive(Layer):
    REACTIVE = True
    CATEGORY = "tepki"

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])

    def reset(self, ctx):
        self._seq = ctx.events_start()
        self._count = 0

    def poll(self, t, ctx) -> list[tuple[float, int, bool]]:
        self._seq, evs = ctx.events(self._seq, t)
        return evs

    def pick(self) -> int:
        mode = self.p.get("mode", "cycle")
        if mode == "random":
            return int(self.rng.integers(0, len(self._pal)))
        if mode == "first":
            return 0
        self._count += 1
        return (self._count - 1) % len(self._pal)


class KeyGlow(Reactive):
    TYPE = "keyGlow"
    NAME = "Tuş izi"
    DESCRIPTION = "Basılan tuş yanar, bırakınca yavaşça söner."
    PARAMS = (colors(TAP), MODE, seconds("fade", "Sönme süresi", 0.8, 0.05, 6.0))

    def reset(self, ctx):
        super().reset(ctx)
        self._held = np.zeros(ctx.n, dtype=bool)
        self._rel = np.full(ctx.n, -1e9)
        self._ci = np.zeros(ctx.n, dtype=np.int32)

    def render(self, t, ctx):
        for te, i, down in self.poll(t, ctx):
            if down:
                if not self._held[i]:
                    self._ci[i] = self.pick()
                self._held[i] = True
            else:
                self._held[i] = False
                self._rel[i] = te
        level = np.where(self._held, 1.0, np.exp(-np.maximum(t - self._rel, 0.0) / self.p["fade"]))
        return self._pal[self._ci % len(self._pal)], self._alpha(ctx, level.astype(np.float32))


class _Burst(Reactive):
    """Her basışta zamanla büyüyüp sönen bir şekil; alt sınıf şeklin o anki parlaklığını verir."""
    MAX = 40

    def reset(self, ctx):
        super().reset(ctx)
        self._b: list[tuple[float, int, int]] = []        # (başlangıç, tuş, renk)

    def shape(self, i: int, age: float, ctx) -> np.ndarray:
        raise NotImplementedError

    def duration(self, i: int) -> float:
        """i tuşundan başlayan şeklin ömrü (sn)."""
        return self.p["life"]

    def render(self, t, ctx):
        for te, i, down in self.poll(t, ctx):
            if down:
                self._b.append((te, i, self.pick()))
        self._b = self._b[-self.MAX:]
        a = np.zeros(ctx.n, dtype=np.float32)
        ci = np.zeros(ctx.n, dtype=np.int32)
        alive = []
        for ts, i, c in self._b:
            age = max(t - ts, 0.0)
            if age >= self.duration(i):
                continue
            alive.append((ts, i, c))
            v = self.shape(i, age, ctx)
            upd = v > a
            a[upd] = v[upd]
            ci[upd] = c
        self._b = alive
        return self._pal[ci % len(self._pal)], self._alpha(ctx, a)


class _Runner(_Burst):
    """Basılan tuştan dışa koşan ışık: katmanın seçili tuşlarından en uzağına kadar gider, ömür ondan çıkar.
    (Eskiden sabit ömürdü: köşedeki tuştan çıkan halka klavyenin ortasında sönüyordu.)"""

    def distances(self, ctx) -> np.ndarray:
        """[N,N]: ışığın i tuşundan j tuşuna yol uzunluğu (inf: o tuşa gitmez)."""
        raise NotImplementedError

    def setup(self, ctx):
        super().setup(ctx)
        self._d = self.distances(ctx)
        self._far = _reach(self._d, self._mask, ctx.unit)

    def duration(self, i):
        return (self._far[i] + EXIT * self.p["width"]) / (0.5 * self.p["speed"])

    def shape(self, i, age, ctx):
        r = age * 0.5 * self.p["speed"]
        v = _runner(self._d[i], r, self.p["width"], self._far[i], self.p["edge"])
        v[i] = max(v[i], _core(age))      # basılan tuş hemen parlasın
        return v


EDGE = fraction("edge", "Uçta parlaklık", 0.5, hint="ışık en uzak tuşa vardığında")


class Ripple(_Runner):
    TYPE = "ripple"
    NAME = "Halka dalgası"
    DESCRIPTION = "Basılan tuştan dışa doğru yayılan bir ışık halkası; klavyenin en uzak ucuna kadar gider."
    PARAMS = (
        colors(["#56B4E9", "#F0E442", "#E69F00"]), MODE,
        speed(1.0, lo=0.2, hint="1×: saniyede klavyenin yarısı"),
        size("width", "Kalınlık", 0.05, 0.015, 0.25),
        EDGE,
    )

    def distances(self, ctx):
        return ctx.dist


class Cross(_Runner):
    TYPE = "cross"
    NAME = "Artı"
    DESCRIPTION = "Işık basılan tuşun sırası ve sütunu boyunca dört yöne, sıranın ve sütunun sonuna kadar koşar."
    PARAMS = (
        colors(["#E69F00", "#56B4E9"]), MODE,
        speed(1.0, lo=0.2, hint="1×: saniyede klavyenin yarısı"),
        size("width", "Kalınlık", 0.04, 0.015, 0.25),
        EDGE,
    )

    def distances(self, ctx):
        same_row = ctx.row[:, None] == ctx.row[None, :]
        dx = np.abs(ctx.x[:, None] - ctx.x[None, :])
        dy = np.abs(ctx.y[:, None] - ctx.y[None, :])
        same_col = dx < 0.55 * ctx.unit
        return np.where(same_row, dx, np.where(same_col, dy, np.inf)).astype(np.float32)


class Spread(_Burst):
    TYPE = "spread"
    NAME = "Yayılma"
    DESCRIPTION = "Basılan tuşun çevresi bir an aydınlanır; ışık genişleyerek söner."
    PARAMS = (
        colors(TAP), MODE,
        size("radius", "Yarıçap", 0.22, 0.04, 0.8),
        seconds("life", "Ömür", 0.8, 0.1, 3.0),
    )

    def shape(self, i, age, ctx):
        k = age / self.p["life"]
        r = self.p["radius"] * (0.3 + 0.7 * k ** 0.5)
        return np.clip(1.0 - ctx.dist[i] / r, 0.0, 1.0) ** 0.6 * (1.0 - k) ** 1.5


class Sparks(Reactive):
    TYPE = "sparks"
    NAME = "Kıvılcım"
    DESCRIPTION = "Her basışta tuştan dört bir yana kıvılcımlar saçılır."
    PARAMS = (
        colors(["#F0E442", "#E69F00", "#FFFFFF"]), MODE,
        Param("count", "Kıvılcım", "int", 6, 2, 16, 1),
        speed(1.0),
        seconds("fade", "İz", 0.3, 0.05, 2.0),
    )
    MAX = 128

    def setup(self, ctx):
        super().setup(ctx)
        self._sigma2 = 2.0 * (0.6 * ctx.unit) ** 2

    def reset(self, ctx):
        super().reset(ctx)
        self._s = np.zeros((0, 7), dtype=np.float32)     # x, y, vx, vy, kalan ömür, toplam ömür, renk
        self._glow = np.zeros(ctx.n, dtype=np.float32)
        self._col = np.zeros((ctx.n, 3), dtype=np.float32)

    def render(self, t, ctx):
        dt = min(self.dt, 0.1)
        new = []
        for _, i, down in self.poll(t, ctx):
            if not down:
                continue
            c = self.pick()
            n = self.p["count"]
            ang = self.rng.uniform(0, 2 * np.pi, n)
            v = self.rng.uniform(0.35, 0.9, n) * self.p["speed"]
            life = self.rng.uniform(0.35, 0.8, n)
            new.append(np.stack([np.full(n, ctx.x[i]), np.full(n, ctx.y[i]), np.cos(ang) * v, np.sin(ang) * v,
                                 life, life, np.full(n, c)], axis=1))
        s = np.concatenate([self._s] + new)[-self.MAX:] if new else self._s
        head = np.zeros(ctx.n, dtype=np.float32)
        hc = np.zeros((ctx.n, 3), dtype=np.float32)
        if len(s):
            # yolun ortası da çizilir: hızlı kıvılcım iki kare arasında tuş atlamasın
            mx, my = s[:, 0] + s[:, 2] * dt * 0.5, s[:, 1] + s[:, 3] * dt * 0.5
            s[:, 0] += s[:, 2] * dt
            s[:, 1] += s[:, 3] * dt
            drag = np.exp(-2.5 * dt)
            s[:, 2] *= drag
            s[:, 3] *= drag
            s[:, 4] -= dt
            alive = s[:, 4] > 0
            s, mx, my = s[alive], mx[alive], my[alive]
        if len(s):
            lf = s[:, 4] / s[:, 5]
            g = np.maximum(
                np.exp(-((ctx.x[:, None] - s[None, :, 0]) ** 2 + (ctx.y[:, None] - s[None, :, 1]) ** 2) / self._sigma2),
                np.exp(-((ctx.x[:, None] - mx[None, :]) ** 2 + (ctx.y[:, None] - my[None, :]) ** 2) / self._sigma2),
            ) * lf[None, :]
            k = g.argmax(axis=1)
            head = g.max(axis=1).astype(np.float32)
            hc = self._pal[s[k, 6].astype(np.int32) % len(self._pal)]
        self._s = s
        self._glow *= decay(dt, self.p["fade"])
        upd = (head >= self._glow) & (head > 0.02)
        self._col[upd] = hc[upd]
        self._glow = np.maximum(self._glow, head)
        return self._col, self._alpha(ctx, self._glow)


class Heatmap(Reactive):
    TYPE = "heatmap"
    NAME = "Isı haritası"
    DESCRIPTION = "Sık basılan tuşlar ısınır, kullanılmayanlar soğur: en çok hangi tuşlara bastığın görünür."
    PARAMS = (
        colors(["#0B1026", "#0072B2", "#CC79A7", "#E69F00", "#F0E442"], min_len=2, label="Renkler (soğuktan sıcağa)"),
        fraction("gain", "Basış başına ısı", 0.2, 0.02, 1.0),
        seconds("cool", "Soğuma süresi", 12.0, 1.0, 120.0, step=0.5),
        fraction("spread", "Komşulara yayılma", 0.25),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"])
        k = np.exp(-(ctx.dist / (1.1 * ctx.unit)) ** 2)
        np.fill_diagonal(k, 0.0)
        self._k = k.astype(np.float32)

    def reset(self, ctx):
        super().reset(ctx)
        self._heat = np.zeros(ctx.n, dtype=np.float32)

    def render(self, t, ctx):
        self._heat *= decay(self.dt, self.p["cool"]) if self.dt > 0 else 1.0
        g = self.p["gain"]
        for _, i, down in self.poll(t, ctx):
            if down:
                self._heat[i] += g
                self._heat += self.p["spread"] * g * self._k[i]
        np.clip(self._heat, 0.0, 1.0, out=self._heat)
        return self._ramp(self._heat), self._alpha(ctx)
