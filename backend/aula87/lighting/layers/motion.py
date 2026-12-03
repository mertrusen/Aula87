"""Hareket: dalga, renk akışı, tarayıcı, girdap, halkalar, fener, kayan yıldızlar, yılan, renk perdesi."""
from __future__ import annotations

import math

import numpy as np

from ..color import Ramp, rgbf
from ..params import LOOP, Param, angle, center, color, colors, fraction, seconds, size, speed
from .base import Layer
from .fx import TAU, decay, mirror, polar, proj, segment_dist, smooth


class Wave(Layer):
    TYPE = "wave"
    NAME = "Dalga"
    CATEGORY = "hareket"
    DESCRIPTION = "Renkler arasında gidip gelen yumuşak dalga; seçilen yönde ilerler."
    PARAMS = (
        colors(["#0072B2", "#E69F00"], min_len=2),
        angle(0.0),
        size("size", "Dalga boyu", 0.6, 0.1, 3.0),
        speed(1.0, hint="1×: saniyede yarım dalga boyu"),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"])
        self._p = proj(ctx, self.p["angle"], normalize=False)

    def render(self, t, ctx):
        ph = self.advance(0.5 * self.p["speed"])
        u = 0.5 + 0.5 * np.sin(TAU * (self._p / self.p["size"] - ph))
        return self._ramp(u), self._alpha(ctx)


class Flow(Layer):
    TYPE = "flow"
    NAME = "Renk akışı"
    CATEGORY = "hareket"
    DESCRIPTION = "Renkler sırayla, kesintisiz bir şerit gibi akar. Tam renk çarkı paletiyle gökkuşağı dalgası olur."
    PARAMS = (
        colors(LOOP, min_len=2),
        angle(0.0),
        size("size", "Şerit boyu", 1.0, 0.2, 4.0, hint="bütün renklerin kapladığı uzunluk, klavye genişliği cinsinden"),
        speed(1.0, hint="1×: 4 sn'de bir tur"),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"], cyclic=True)
        self._p = proj(ctx, self.p["angle"], normalize=False)

    def render(self, t, ctx):
        ph = self.advance(0.25 * self.p["speed"])
        return self._ramp(self._p / self.p["size"] - ph), self._alpha(ctx)


class Scanner(Layer):
    TYPE = "scanner"
    NAME = "Tarayıcı"
    CATEGORY = "hareket"
    DESCRIPTION = "Bir ışık çizgisi klavyenin bir ucundan öbürüne gider, arkasında sönen bir iz bırakır."
    PARAMS = (
        color("#E69F00"),
        angle(0.0),
        size("width", "Genişlik", 0.06, 0.01, 0.4),
        speed(1.0, hint="1×: 2 sn'de bir geçiş"),
        seconds("tail", "İz", 0.35, 0.0, 2.0, hint="izin sönme süresi"),
        Param("bounce", "Gidip gelsin", "bool", True),
    )

    def setup(self, ctx):
        self._u = proj(ctx, self.p["angle"])
        self._rgb = np.broadcast_to(rgbf(self.p["color"]), (ctx.n, 3))

    def reset(self, ctx):
        self._glow = np.zeros(ctx.n, dtype=np.float32)
        self._prev: float | None = None

    def _pos(self, ph: float) -> float:
        w = self.p["width"]
        s = mirror(ph) if self.p["bounce"] else (2.0 * ph) % 1.0
        return -w + float(s) * (1.0 + 2.0 * w)

    def render(self, t, ctx):
        ph = self.advance(0.25 * self.p["speed"])
        pos = self._pos(ph)
        prev = pos if self._prev is None or abs(pos - self._prev) > 0.5 else self._prev
        self._prev = pos
        head = smooth(1.0 - segment_dist(self._u, prev, pos) / self.p["width"])
        self._glow = np.maximum(self._glow * decay(self.dt, self.p["tail"]), head).astype(np.float32)
        return self._rgb, self._alpha(ctx, self._glow)


class Swirl(Layer):
    TYPE = "swirl"
    NAME = "Girdap"
    CATEGORY = "hareket"
    DESCRIPTION = "Renkler bir merkezin etrafında sarmal çizerek döner. Kıvrım 0 iken dönen pasta dilimleri olur."
    PARAMS = (
        colors(LOOP, min_len=2),
        center(),
        Param("arms", "Kol", "int", 2, 1, 6, 1),
        Param("twist", "Kıvrım", "number", 1.5, -6.0, 6.0, 0.1, hint="eksi değer ters yöne kıvırır"),
        speed(1.0, hint="1×: 5 sn'de bir tur"),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"], cyclic=True)
        self._r, self._th = polar(ctx, self.p["center"])

    def render(self, t, ctx):
        ph = self.advance(0.2 * self.p["speed"])
        u = (self._th / TAU - ph) * self.p["arms"] + self._r * self.p["twist"]
        return self._ramp(u), self._alpha(ctx)


class Rings(Layer):
    TYPE = "rings"
    NAME = "Halkalar"
    CATEGORY = "hareket"
    DESCRIPTION = "Merkezden dışa (ya da içe) yayılan renk halkaları."
    PARAMS = (
        colors(["#0072B2", "#56B4E9", "#E8F1F8", "#E69F00", "#CC79A7"], min_len=2),
        center(),
        size("size", "Halka aralığı", 0.35, 0.05, 2.0, hint="bütün renklerin kapladığı mesafe"),
        speed(1.0, hint="1×: saniyede yarım aralık"),
        Param("inward", "İçe doğru", "bool", False),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"], cyclic=True)
        self._r, _ = polar(ctx, self.p["center"])

    def render(self, t, ctx):
        ph = self.advance(0.5 * self.p["speed"])
        return self._ramp(self._r / self.p["size"] + (ph if self.p["inward"] else -ph)), self._alpha(ctx)


class Beam(Layer):
    TYPE = "beam"
    NAME = "Fener"
    CATEGORY = "hareket"
    DESCRIPTION = "Bir merkezin etrafında dönen ışık huzmesi; arkasında sönen bir iz kalır."
    PARAMS = (
        color("#F0E442"),
        center((0.5, 0.55)),
        Param("count", "Huzme", "int", 1, 1, 4, 1),
        Param("width", "Genişlik", "number", 25.0, 5.0, 120.0, 1.0, "°"),
        speed(1.0, hint="1×: 3 sn'de bir tur"),
        seconds("tail", "İz", 0.6, 0.0, 3.0),
    )

    def setup(self, ctx):
        _, self._th = polar(ctx, self.p["center"])
        self._rgb = np.broadcast_to(rgbf(self.p["color"]), (ctx.n, 3))

    def reset(self, ctx):
        self._glow = np.zeros(ctx.n, dtype=np.float32)
        self._prev: float | None = None

    def render(self, t, ctx):
        ph = self.advance(self.p["speed"] / 3.0)
        a1 = TAU * ph
        a0 = a1 if self._prev is None else self._prev
        self._prev = a1
        sweep = min(a1 - a0, TAU)
        w = math.radians(self.p["width"]) / 2.0
        head = np.zeros(ctx.n, dtype=np.float32)
        n = self.p["count"]
        for k in range(n):
            off = TAU * k / n
            delta = np.mod(self._th - (a0 + off), TAU)            # huzmenin bu kare taradığı yay içinde mi?
            d = np.where(delta <= sweep, 0.0, np.minimum(delta - sweep, TAU - delta))
            head = np.maximum(head, smooth(1.0 - d / w))
        self._glow = np.maximum(self._glow * decay(self.dt, self.p["tail"]), head).astype(np.float32)
        return self._rgb, self._alpha(ctx, self._glow)


class Meteors(Layer):
    TYPE = "meteors"
    NAME = "Kayan yıldızlar"
    CATEGORY = "hareket"
    DESCRIPTION = "Rastgele sıralarda soldan ya da sağdan kayıp giden, kuyruklu ışıklar."
    PARAMS = (
        colors(["#FFFFFF", "#56B4E9", "#F0E442"]),
        Param("density", "Sıklık", "number", 1.5, 0.1, 8.0, 0.1, "/sn"),
        speed(1.0, hint="1×: klavyeyi yaklaşık 1 sn'de geçer"),
        seconds("tail", "Kuyruk", 0.45, 0.05, 2.0),
    )
    MAX = 32

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])
        self._reach = 0.6 * ctx.unit

    def reset(self, ctx):
        self._m: list[list] = []          # [satır, x, yön, hız, renk]
        self._glow = np.zeros(ctx.n, dtype=np.float32)
        self._col = np.zeros((ctx.n, 3), dtype=np.float32)

    def render(self, t, ctx):
        dt = min(self.dt, 0.25)
        sp = self.p["speed"]
        if sp > 0 and len(self._m) < self.MAX:
            for _ in range(int(self.rng.poisson(self.p["density"] * dt))):
                d = 1 if self.rng.random() < 0.5 else -1
                self._m.append([int(self.rng.integers(ctx.rows)), -0.05 if d > 0 else 1.05, d,
                                float(self.rng.uniform(0.7, 1.3)), int(self.rng.integers(len(self._pal)))])
        head = np.zeros(ctx.n, dtype=np.float32)
        hc = np.zeros((ctx.n, 3), dtype=np.float32)
        alive = []
        for m in self._m:
            row, x0, d, v, ci = m
            x1 = x0 + d * v * sp * dt
            inten = np.clip(1.0 - segment_dist(ctx.x, x0, x1) / self._reach, 0.0, 1.0) * (ctx.row == row)
            upd = inten > head
            head[upd] = inten[upd]
            hc[upd] = self._pal[ci % len(self._pal)]
            m[1] = x1
            if -0.1 <= x1 <= 1.1:
                alive.append(m)
        self._m = alive
        self._glow *= decay(dt, self.p["tail"])
        upd = head >= self._glow
        upd &= head > 0
        self._col[upd] = hc[upd]
        self._glow = np.maximum(self._glow, head)
        return self._col, self._alpha(ctx, self._glow)


class Snake(Layer):
    TYPE = "snake"
    NAME = "Yılan"
    CATEGORY = "hareket"
    DESCRIPTION = "Bütün tuşları sıra sıra, zikzak çizerek dolaşan bir ışık yılanı."
    PARAMS = (
        colors(["#F0E442", "#E69F00", "#0072B2"], label="Renkler (baştan kuyruğa)"),
        Param("length", "Uzunluk", "int", 10, 1, 40, 1, "tuş"),
        speed(1.0, hint="1×: saniyede 12 tuş"),
    )

    def setup(self, ctx):
        order = []
        for r in range(ctx.rows):
            idx = np.flatnonzero(ctx.row == r)
            idx = idx[np.argsort(ctx.x[idx], kind="stable")]
            order.extend(idx if r % 2 == 0 else idx[::-1])
        self._pos = np.empty(ctx.n, dtype=np.float32)
        self._pos[np.array(order)] = np.arange(ctx.n)
        self._ramp = Ramp(self.p["colors"])

    def render(self, t, ctx):
        n = ctx.n
        head = self.advance(12.0 * self.p["speed"]) % n
        length = float(self.p["length"])
        behind = np.mod(head - self._pos, n)                 # baştan geriye kaç tuş
        a = np.where(behind > n - 1, behind - (n - 1),      # başın hemen önündeki tuş yavaşça yanar
                     np.clip(1.0 - behind / length, 0.0, 1.0))
        return self._ramp(np.clip(behind / length, 0.0, 1.0)), self._alpha(ctx, a.astype(np.float32))


class Curtain(Layer):
    TYPE = "curtain"
    NAME = "Renk perdesi"
    CATEGORY = "hareket"
    DESCRIPTION = "Her geçişte klavyeyi bir sonraki renge boyayan perde."
    PARAMS = (
        colors(["#0072B2", "#E69F00", "#CC79A7", "#F0E442"], min_len=2),
        angle(0.0),
        speed(1.0, hint="1×: 2.5 sn'de bir renk"),
        fraction("soft", "Kenar yumuşaklığı", 0.25),
    )

    def setup(self, ctx):
        c = self.p["colors"]
        self._pairs = [Ramp([c[i], c[(i + 1) % len(c)]]) for i in range(len(c))]
        self._u = proj(ctx, self.p["angle"])

    def render(self, t, ctx):
        ph = self.advance(0.4 * self.p["speed"])
        i = int(math.floor(ph)) % len(self._pairs)
        f = ph - math.floor(ph)
        s = self.p["soft"] * 0.5 + 1e-3
        front = -s + f * (1.0 + 2.0 * s)
        m = 1.0 - smooth((self._u - (front - s)) / (2.0 * s))   # perdenin geçtiği yer 1
        return self._pairs[i](m), self._alpha(ctx)
