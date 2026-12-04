"""Doğa: ateş, okyanus, kutup ışığı, lav lambası, plazma, bulutlar."""
from __future__ import annotations

import math

import numpy as np

from ..color import Ramp, rgbf
from ..params import PALETTES, Param, angle, colors, fraction, size, speed
from .base import Layer
from .fx import TAU, fbm, proj, smooth

_PAL = {k: v for k, _, v in PALETTES}
AURORA = ["#040814", "#0B2A5B", "#1F6FB2", "#7B3FA0", "#CC79A7"]


class Fire(Layer):
    TYPE = "fire"
    NAME = "Ateş"
    CATEGORY = "doga"
    DESCRIPTION = "Alt sıradan yükselen, titreyen alevler."
    PARAMS = (
        colors(_PAL["ember"], min_len=2, label="Renkler (soğuktan sıcağa)"),
        fraction("intensity", "Alev gücü", 0.8, 0.1, 1.0),
        fraction("height", "Yükseklik", 0.7, 0.1, 1.0),
        speed(1.0),
    )
    # 1× hızda saniyedeki benzetim adımı. ~11 kare/sn akışta karede 1 ya da 2 adım düşüyor ama fark görünmüyor: tek
    # adımlı kare iki adımlının %94'ü kadar değişiyor (alev her adımda büyük ölçüde yenileniyor). Bu yüzden göze gelen
    # hız kare hızı. Adımlar arası ara değer denendi (2026-12-04): düzensizliği azaltmadı, alevi %15 sakinleştirdi.
    RATE = 18.0

    def setup(self, ctx):
        u = ctx.unit
        dx = np.abs(ctx.x[None, :] - ctx.x[:, None]) - ctx.hw[None, :]   # geniş tuş (boşluk) altındaki her tuşu ısıtır
        dx = np.maximum(dx, 0.0)
        dy = ctx.y[None, :] - ctx.y[:, None]                                # j, i'nin altındaysa artı
        w = np.exp(-(dx / (0.55 * u)) ** 2) * np.exp(-((dy - u) / (0.5 * u)) ** 2) * (dy > 0.3 * u)
        # zayıf bağlı tuşlar (altı boş olanlar) daha az ısı alır
        self._W = (w / np.maximum(w.sum(axis=1), 0.8)[:, None]).astype(np.float32)
        self._src = ctx.row == ctx.row.max()
        self._ramp = Ramp(self.p["colors"])

    def reset(self, ctx):
        self._heat = np.zeros(ctx.n, dtype=np.float32)
        self._acc = 0.0

    def render(self, t, ctx):
        self._acc += min(self.dt, 0.25) * self.RATE * self.p["speed"]
        steps = min(int(self._acc), 6)
        self._acc -= int(self._acc)
        cool = 0.04 + (1.0 - self.p["height"]) * 0.28
        nsrc = int(self._src.sum())
        for _ in range(steps):
            h = self._W @ self._heat - cool * (0.5 + self.rng.random(ctx.n).astype(np.float32))
            fuel = np.minimum(self.p["intensity"] * (0.75 + 0.45 * self.rng.random(nsrc)), 1.0)
            h[self._src] = 0.5 * self._heat[self._src] + 0.5 * fuel
            self._heat = np.clip(h, 0.0, 1.0).astype(np.float32)
        return self._ramp(self._heat), self._alpha(ctx)


class Ocean(Layer):
    TYPE = "ocean"
    NAME = "Okyanus"
    CATEGORY = "doga"
    DESCRIPTION = "Üst üste binen dalgalarla ışıldayan su yüzeyi."
    PARAMS = (
        colors(_PAL["ocean"], min_len=2, label="Renkler (derinden köpüğe)"),
        angle(20.0, label="Akıntı yönü"),
        size("size", "Ölçek", 1.0, 0.3, 3.0),
        speed(1.0),
    )

    def setup(self, ctx):
        a = self.p["angle"]
        self._ps = [proj(ctx, a + d, normalize=False) for d in (0.0, 75.0, -55.0, 140.0)]
        self._ramp = Ramp(self.p["colors"])

    def render(self, t, ctx):
        ph = self.advance(self.p["speed"])
        s = self.p["size"]
        p1, p2, p3, p4 = self._ps
        v = (0.45 * np.sin(TAU * (p1 / (0.55 * s) - 0.20 * ph))
             + 0.30 * np.sin(TAU * (p2 / (0.33 * s) + 0.13 * ph))
             + 0.25 * np.sin(TAU * (p3 / (0.21 * s) - 0.29 * ph) + 1.3 * np.sin(TAU * (p4 / (0.8 * s) + 0.05 * ph))))
        u = np.clip(0.5 + 0.5 * v, 0.0, 1.0) ** 1.3          # çoğu yer derin su, tepeler parlak
        return self._ramp(u), self._alpha(ctx)


class Aurora(Layer):
    TYPE = "aurora"
    NAME = "Kutup ışığı"
    CATEGORY = "doga"
    DESCRIPTION = "Yukarıdan sarkan, yavaşça kıvrılıp dalgalanan ışık perdeleri."
    PARAMS = (
        colors(AURORA, min_len=2, label="Renkler (gökyüzünden ışığa)"),
        size("size", "Perde genişliği", 0.5, 0.15, 2.0),
        fraction("height", "Uzunluk", 0.75, 0.2, 1.0),
        speed(1.0),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"])

    def render(self, t, ctx):
        ph = self.advance(0.5 * self.p["speed"])
        x = ctx.x / self.p["size"]
        bend = 0.35 * np.sin(TAU * (0.6 * x + 0.07 * ph)) + 0.2 * np.sin(TAU * (1.7 * x - 0.11 * ph + 0.3))
        b1 = 0.5 + 0.5 * np.sin(TAU * (1.1 * x + bend - 0.09 * ph))
        b2 = 0.5 + 0.5 * np.sin(TAU * (2.3 * x - 0.6 * bend + 0.13 * ph + 0.7))
        curtain = (0.65 * b1 + 0.35 * b2) ** 1.6
        drop = np.clip(1.15 - ctx.yn / self.p["height"] + 0.25 * bend, 0.0, 1.0)   # üstte parlak, aşağı söner
        v = np.clip(curtain * drop * 1.6, 0.0, 1.0)
        return self._ramp(v), self._alpha(ctx)


class Lava(Layer):
    TYPE = "lava"
    NAME = "Lav lambası"
    CATEGORY = "doga"
    DESCRIPTION = "Yavaşça süzülen, birleşip ayrılan renk damlaları."
    PARAMS = (
        colors(["#1A0B2E", "#E69F00", "#CC79A7", "#F0E442"], min_len=2, label="Renkler (ilki zemin)"),
        Param("count", "Damla", "int", 4, 1, 8, 1),
        size("size", "Damla boyu", 0.14, 0.05, 0.5),
        speed(1.0),
    )
    MAX = 8

    def setup(self, ctx):
        pal = np.stack([rgbf(c) for c in self.p["colors"]])
        self._bg = pal[0]
        self._blob = pal[1:]

    def reset(self, ctx):
        self._f = self.rng.uniform(0.6, 1.4, (self.MAX, 2))
        self._p = self.rng.random((self.MAX, 2))

    def render(self, t, ctx):
        ph = self.advance(0.12 * self.p["speed"])
        n = self.p["count"]
        bx = 0.5 + 0.45 * np.sin(TAU * (self._f[:n, 0] * ph + self._p[:n, 0]))
        by = ctx.aspect * (0.5 + 0.45 * np.sin(TAU * (self._f[:n, 1] * ph * 0.8 + self._p[:n, 1])))
        d2 = (ctx.x[:, None] - bx[None, :]) ** 2 + (ctx.y[:, None] - by[None, :]) ** 2
        field = self.p["size"] ** 2 / (d2 + 1e-4)                         # [N, damla]
        total = field.sum(axis=1)
        # kenar yaklaşık iki tuş genişliğinde yumuşak: dar kenarda damla bir tuşu tek karede açıp kapatıyordu
        # (klavyenin ~11 kare/sn'sinde tuş tuş atlama gibi görünür)
        inside = smooth((total - 0.45) / 1.1)
        cols = self._blob[np.arange(n) % len(self._blob)]                 # [damla, 3]
        blob = (field @ cols) / np.maximum(total, 1e-6)[:, None]
        rgb = self._bg[None, :] * (1.0 - inside)[:, None] + blob * inside[:, None]
        return rgb.astype(np.float32), self._alpha(ctx)


class Plasma(Layer):
    TYPE = "plasma"
    NAME = "Plazma"
    CATEGORY = "doga"
    DESCRIPTION = "İç içe geçen sinüslerden doğan, durmadan akan desen."
    PARAMS = (
        colors(["#0072B2", "#CC79A7", "#E69F00", "#F0E442", "#E8F1F8", "#56B4E9"], min_len=2),
        size("size", "Ölçek", 1.0, 0.3, 3.0),
        speed(1.0),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"], cyclic=True)

    def render(self, t, ctx):
        ph = self.advance(0.6 * self.p["speed"])
        k = 6.0 / self.p["size"]
        x, y = ctx.x * k, ctx.y * k
        cx = 0.5 * k * (1.0 + math.sin(ph * 0.7))
        cy = 0.5 * k * ctx.aspect * (1.0 + math.cos(ph * 0.5))
        v = (np.sin(x + ph) + np.sin(0.5 * (2.0 * y + 1.3 * ph)) + np.sin(0.5 * (x + y) + 0.8 * ph)
             + np.sin(np.sqrt((x - cx) ** 2 + (y - cy) ** 2 + 1.0) - ph))
        return self._ramp(v / 6.0 + 0.5 + 0.03 * ph), self._alpha(ctx)


class Clouds(Layer):
    TYPE = "clouds"
    NAME = "Bulutlar"
    CATEGORY = "doga"
    DESCRIPTION = "Rüzgârla sürüklenen yumuşak bulut deseni."
    PARAMS = (
        colors(["#0A1424", "#2F5D8C", "#9CC9F0", "#FFFFFF"], min_len=2),
        size("size", "Ölçek", 0.5, 0.15, 2.0),
        angle(0.0, label="Rüzgâr yönü"),
        speed(1.0),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"])
        a = math.radians(self.p["angle"])
        self._dir = (math.cos(a), math.sin(a))

    def render(self, t, ctx):
        ph = self.advance(0.15 * self.p["speed"])
        k = 1.0 / self.p["size"]
        x = (ctx.x - self._dir[0] * ph) * k * 4.0
        y = (ctx.y - self._dir[1] * ph) * k * 4.0
        v = 0.65 * fbm(x, y) + 0.35 * fbm(x * 1.7 + 13.0, y * 1.7 - 0.5 * ph * k * 4.0)
        return self._ramp(smooth((v - 0.25) / 0.55)), self._alpha(ctx)
