"""Parıltı: yıldızlar, konfeti, ateş böcekleri. Hepsi saydam: alttaki katmanın üstünde parlar."""
from __future__ import annotations

import numpy as np

from ..color import rgbf
from ..params import Param, colors, seconds, size, speed
from .base import Layer
from .fx import TAU


class Twinkle(Layer):
    TYPE = "twinkle"
    NAME = "Yıldızlar"
    CATEGORY = "parilti"
    DESCRIPTION = "Rastgele tuşlar yumuşakça yanıp söner."
    PARAMS = (
        colors(["#FFFFFF", "#56B4E9", "#F0E442"]),
        Param("density", "Sıklık", "number", 0.15, 0.01, 2.0, 0.01, "/sn", hint="her tuşun saniyede yanma olasılığı"),
        seconds("fade", "Parlama süresi", 1.4, 0.1, 5.0),
    )

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])

    def reset(self, ctx):
        self._start = np.full(ctx.n, -1e9)
        self._ci = self.rng.integers(0, 8, ctx.n)

    def render(self, t, ctx):
        now = self.advance(1.0)
        dt = min(self.dt, 0.25)
        fade = self.p["fade"]
        idle = (now - self._start) > fade
        fire = idle & self._mask & (self.rng.random(ctx.n) < self.p["density"] * dt)
        if fire.any():
            self._start[fire] = now
            self._ci[fire] = self.rng.integers(0, len(self._pal), int(fire.sum()))
        phase = np.clip((now - self._start) / fade, 0.0, 1.0)
        env = np.where(phase < 1.0, np.sin(np.pi * phase) ** 2, 0.0).astype(np.float32)
        return self._pal[self._ci % len(self._pal)], self._alpha(ctx, env)


class Confetti(Layer):
    TYPE = "confetti"
    NAME = "Konfeti"
    CATEGORY = "parilti"
    DESCRIPTION = "Tuşlarda rengârenk, hızlı parlamalar: anında yanar, çabucak söner."
    PARAMS = (
        colors(["#0072B2", "#56B4E9", "#CC79A7", "#E69F00", "#F0E442"]),
        Param("density", "Sıklık", "number", 0.5, 0.02, 4.0, 0.01, "/sn", hint="her tuşun saniyede yanma olasılığı"),
        seconds("decay", "Sönme süresi", 0.45, 0.05, 3.0),
    )

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])

    def reset(self, ctx):
        self._start = np.full(ctx.n, -1e9)
        self._ci = self.rng.integers(0, 8, ctx.n)

    def render(self, t, ctx):
        now = self.advance(1.0)
        dt = min(self.dt, 0.25)
        env = np.exp(-np.maximum(now - self._start, 0.0) / self.p["decay"])
        fire = (env < 0.25) & self._mask & (self.rng.random(ctx.n) < self.p["density"] * dt)
        if fire.any():
            self._start[fire] = now
            self._ci[fire] = self.rng.integers(0, len(self._pal), int(fire.sum()))
            env[fire] = 1.0
        return self._pal[self._ci % len(self._pal)], self._alpha(ctx, env.astype(np.float32))


class Fireflies(Layer):
    TYPE = "fireflies"
    NAME = "Ateş böcekleri"
    CATEGORY = "parilti"
    DESCRIPTION = "Klavyenin üzerinde süzülen, yavaşça yanıp sönen küçük ışıklar."
    PARAMS = (
        colors(["#FFD27A", "#F2A93B", "#FFFFFF"]),
        Param("count", "Sayı", "int", 5, 1, 12, 1),
        size("size", "Işık boyu", 0.07, 0.02, 0.3),
        speed(1.0),
    )
    MAX = 12

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])

    def reset(self, ctx):
        r = self.rng
        self._f = r.uniform(0.04, 0.12, (self.MAX, 3))
        self._p = r.random((self.MAX, 4))
        self._blink = r.uniform(0.15, 0.4, self.MAX)

    def render(self, t, ctx):
        ph = self.advance(self.p["speed"])
        n = self.p["count"]
        f, p = self._f[:n], self._p[:n]
        # iki sinüsün karışımıyla düzensiz ama yumuşak dolaşma
        fx = 0.5 + 0.3 * np.sin(TAU * (f[:, 0] * ph + p[:, 0])) + 0.18 * np.sin(TAU * (f[:, 2] * 2.3 * ph + p[:, 2]))
        fy = ctx.aspect * (0.5 + 0.42 * np.sin(TAU * (f[:, 1] * ph + p[:, 1])))
        blink = (0.5 + 0.5 * np.sin(TAU * (self._blink[:n] * ph + p[:, 3]))) ** 2
        d2 = (ctx.x[:, None] - fx[None, :]) ** 2 + (ctx.y[:, None] - fy[None, :]) ** 2
        g = np.exp(-d2 / (2.0 * self.p["size"] ** 2)) * blink[None, :]
        k = g.argmax(axis=1)
        a = np.clip(g.max(axis=1) * 1.2, 0.0, 1.0).astype(np.float32)
        return self._pal[k % len(self._pal)], self._alpha(ctx, a)
