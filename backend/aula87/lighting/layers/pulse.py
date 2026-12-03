"""Nabız: nefes, renk döngüsü, kalp atışı, dama, mum ışığı.

Bütün klavyeyi tek renkte tutan efektler (nefes, döngü, kalp atışı, dağılımsız mum) motorda tek paketlik "tek renk"
komutuna düşer: kayıptan etkilenmez, 30 kare/sn akar.
"""
from __future__ import annotations

import math

import numpy as np

from ..color import Ramp, rgbf
from ..params import LOOP, Param, color, colors, fraction, seconds, speed
from .base import Layer
from .fx import noise1, smooth


class Breathing(Layer):
    TYPE = "breathing"
    NAME = "Nefes"
    CATEGORY = "nabiz"
    DESCRIPTION = "Yavaşça yanıp sönen ışık. Birden çok renk seçilirse her nefeste sıradaki renge geçer."
    PARAMS = (
        colors(["#56B4E9"]),
        seconds("period", "Nefes süresi", 3.0, 0.5, 12.0, step=0.1),
        fraction("min", "En sönük", 0.05, 0.0, 0.9),
    )

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])

    def render(self, t, ctx):
        ph = self.advance(1.0 / self.p["period"])
        k = int(math.floor(ph))
        s = math.sin(math.pi * (ph - k)) ** 2                 # yumuşak (sinüs kare) nefes eğrisi
        level = self.p["min"] + (1.0 - self.p["min"]) * s
        rgb = np.broadcast_to(self._pal[k % len(self._pal)] * np.float32(level), (ctx.n, 3))
        return rgb, self._alpha(ctx)


class Cycle(Layer):
    TYPE = "cycle"
    NAME = "Renk döngüsü"
    CATEGORY = "nabiz"
    DESCRIPTION = "Bütün klavye renkten renge yumuşakça geçer; her renkte biraz bekler."
    PARAMS = (
        colors(LOOP, min_len=2),
        seconds("period", "Renk başına", 2.5, 0.3, 20.0, step=0.1),
        fraction("hold", "Bekleme", 0.3, 0.0, 0.95, hint="her renkte durma payı"),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"], cyclic=True)
        self._n = len(self.p["colors"])

    def render(self, t, ctx):
        ph = self.advance(1.0 / self.p["period"])
        i = math.floor(ph)
        s = ph - i
        hold = self.p["hold"]
        m = 0.0 if s < hold else float(smooth((s - hold) / max(1.0 - hold, 1e-6)))
        rgb = np.broadcast_to(self._ramp((i + m) / self._n), (ctx.n, 3))
        return rgb, self._alpha(ctx)


class Heartbeat(Layer):
    TYPE = "heartbeat"
    NAME = "Kalp atışı"
    CATEGORY = "nabiz"
    DESCRIPTION = "Çift vuruşlu nabız: güçlü bir atış ve hemen ardından hafif bir yankı."
    PARAMS = (
        color("#CC79A7"),
        Param("bpm", "Nabız", "number", 66.0, 30.0, 180.0, 1.0, "bpm"),
        fraction("min", "En sönük", 0.04, 0.0, 0.8),
    )

    def setup(self, ctx):
        self._rgb = rgbf(self.p["color"])

    def render(self, t, ctx):
        ph = self.advance(self.p["bpm"] / 60.0)
        x = ph - math.floor(ph)
        env = math.exp(-((x - 0.06) / 0.045) ** 2) + 0.6 * math.exp(-((x - 0.27) / 0.055) ** 2)
        level = self.p["min"] + (1.0 - self.p["min"]) * min(env, 1.0)
        return np.broadcast_to(self._rgb * np.float32(level), (ctx.n, 3)), self._alpha(ctx)


class Checker(Layer):
    TYPE = "checker"
    NAME = "Dama"
    CATEGORY = "nabiz"
    DESCRIPTION = "Tuşlar dama tahtası gibi iki renge ayrılır; renkler sırayla yer değiştirir."
    PARAMS = (
        color("#0072B2", "color", "Renk 1"),
        color("#F0E442", "color2", "Renk 2"),
        seconds("period", "Değişim süresi", 1.6, 0.2, 10.0, step=0.1),
        fraction("soft", "Yumuşaklık", 0.5),
    )

    def setup(self, ctx):
        self._ramp = Ramp([self.p["color"], self.p["color2"]])
        self._odd = ctx.parity == 1

    def render(self, t, ctx):
        ph = self.advance(1.0 / self.p["period"])
        w = 0.5 - 0.5 * math.cos(math.pi * ph)                 # 0→1→0: renkler yer değiştirir, geri döner
        e = max(self.p["soft"], 0.02) * 0.5
        w = float(smooth((w - (0.5 - e)) / (2.0 * e)))
        u = np.where(self._odd, 1.0 - w, w)
        return self._ramp(u), self._alpha(ctx)


class Candle(Layer):
    TYPE = "candle"
    NAME = "Mum ışığı"
    CATEGORY = "nabiz"
    DESCRIPTION = "Sıcak, hafifçe titreyen ışık. Dağılım açılırsa her tuş kendi mumu gibi ayrı titrer."
    PARAMS = (
        color("#FFB04A"),
        fraction("flicker", "Titreme", 0.35),
        speed(1.0),
        fraction("spread", "Dağılım", 0.0, hint="0: bütün klavye birlikte"),
    )

    def setup(self, ctx):
        self._rgb = rgbf(self.p["color"])

    def reset(self, ctx):
        self._off = (self.rng.random(ctx.n) * 97.0).astype(np.float32)

    def render(self, t, ctx):
        ph = self.advance(3.0 * self.p["speed"])
        x = ph + self.p["spread"] * self._off
        n = 0.6 * noise1(x) + 0.4 * noise1(x * 2.7 + 11.0)
        level = 1.0 - self.p["flicker"] * n
        return (self._rgb[None, :] * level[:, None]).astype(np.float32), self._alpha(ctx)
