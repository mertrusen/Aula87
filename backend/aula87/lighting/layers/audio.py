"""Sese tepki: bilgisayarın çaldığı ses (müzik, video). Mikrofon kullanılmaz.

Canlı bağlamda gerçek ses (ctx.audio, aula87/audio), önizlemede belirli bir "müzik" (SyntheticMeter): küçük resimler ve
efekt kartları her seferinde aynı görünür, ses yakalama yalnızca bu efektler klavyede oynarken açıktır.
"""
from __future__ import annotations

import math

import numpy as np

from ...audio.meter import BANDS, SyntheticMeter
from ..color import Ramp, rgbf
from ..params import Param, center, colors, fraction
from .base import Layer

SYNTH = SyntheticMeter()


def _meter(ctx):
    return ctx.audio if getattr(ctx, "audio", None) is not None else SYNTH


def _gain(default: float = 1.0) -> Param:
    return Param("gain", "Duyarlılık", "number", default, 0.3, 3.0, 0.05, "×",
                 hint="seviye kendini ayarlar; bu çarpan üstüne eklenir")


class Spectrum(Layer):
    TYPE = "spectrum"
    NAME = "Ekolayzır"
    CATEGORY = "ses"
    DESCRIPTION = ("Çalan sesin spektrumu: soldan sağa bastan tize, sütunlar sesle yükselir. Tepe noktası biraz "
                   "bekleyip düşer.")
    PARAMS = (
        colors(["#0072B2", "#56B4E9", "#F0E442", "#E69F00"], hint="alttan üste"),
        _gain(),
        fraction("fall", "Düşüş hızı", 0.45),
        Param("peaks", "Tepe noktaları", "bool", True),
        Param("mirror", "Ortadan iki yana", "bool", False, hint="bas ortada, tizler iki kenarda"),
    )

    def setup(self, ctx):
        x0, x1 = float(ctx.x.min()), float(ctx.x.max())
        u = (ctx.x - x0) / max(x1 - x0, 1e-6)
        if self.p["mirror"]:
            u = np.abs(u - 0.5) * 2.0
        self._pos = (u * (BANDS - 1)).astype(np.float32)
        self._h = (ctx.rows - 1 - ctx.row).astype(np.float32)      # 0 en alt sıra ... üst sıra
        self._rows = float(ctx.rows)
        ramp = Ramp(self.p["colors"])
        self._rgb = ramp(self._h / max(ctx.rows - 1, 1))
        self._top = ramp(1.0)

    def reset(self, ctx):
        self._lv = np.zeros(ctx.n, dtype=np.float32)
        self._peak = np.zeros(ctx.n, dtype=np.float32)
        self._hold = np.zeros(ctx.n, dtype=np.float32)

    def render(self, t, ctx):
        fr = _meter(ctx).read(t)
        lv = np.interp(self._pos, np.arange(BANDS, dtype=np.float32), fr.levels).astype(np.float32)
        target = np.clip(lv * np.float32(self.p["gain"]), 0.0, 1.0) * np.float32(self._rows)
        dt = np.float32(self.dt)
        fall = np.float32((1.5 + 14.0 * self.p["fall"])) * dt          # sıra/sn
        self._lv = np.maximum(target, self._lv - fall)
        b = np.clip(self._lv - self._h, 0.0, 1.0)
        rgb = self._rgb * b[:, None]
        a = b
        if self.p["peaks"]:
            up = self._lv >= self._peak
            self._hold = np.where(up, np.float32(0.35), np.maximum(self._hold - dt, 0.0))
            self._peak = np.where(up, self._lv, np.where(self._hold > 0, self._peak,
                                                         np.maximum(self._peak - fall * 0.6, 0.0)))
            # tepe: sütunun dolu kısmının üstündeki sıra, ince bir işaret gibi
            pk = ((self._peak > 0.15) & (self._h >= np.floor(self._lv)) & (self._h < self._peak)
                  & (self._h >= self._peak - 1.0)).astype(np.float32) * 0.85
            rgb = np.where(pk[:, None] > b[:, None], self._top[None, :] * pk[:, None], rgb)
            a = np.maximum(a, pk)
        return rgb.astype(np.float32), self._alpha(ctx, a)


class SoundPulse(Layer):
    TYPE = "soundPulse"
    NAME = "Ses nabzı"
    CATEGORY = "ses"
    DESCRIPTION = ("Klavye sesle birlikte parlar. Her bas vuruşunda merkezden bir halka yayılır ve renk sıradakine "
                   "geçer.")
    PARAMS = (
        colors(["#0072B2", "#CC79A7", "#E69F00", "#56B4E9"]),
        _gain(),
        fraction("glow", "Taban ışığı", 0.12, hint="ses yokken bile kalan parlaklık"),
        Param("rings", "Vuruş halkası", "bool", True),
        center((0.5, 0.62)),
    )

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])
        cx, cy = self.p["center"]
        dx = ctx.x - np.float32(cx)
        dy = ctx.y - np.float32(cy * ctx.aspect)
        self._d = np.sqrt(dx * dx + dy * dy).astype(np.float32)
        self._fall_off = (1.0 - 0.55 * self._d / max(float(self._d.max()), 1e-6)).astype(np.float32)

    def reset(self, ctx):
        self._beats: int | None = None
        self._i = 0
        self._mix = 1.0                       # renk geçişi: 0 önceki renk, 1 yeni renk
        self._level = 0.0
        self._rings: list[tuple[float, int]] = []

    def render(self, t, ctx):
        fr = _meter(ctx).read(t)
        dt = self.dt
        if self._beats is None:
            self._beats = fr.beats
        elif fr.beats != self._beats:
            self._beats = fr.beats
            self._i += 1
            self._mix = 0.0
            if self.p["rings"]:
                self._rings = (self._rings + [(t, self._i)])[-6:]
        self._mix = min(1.0, self._mix + dt / 0.35)
        n = len(self._pal)
        col = self._pal[(self._i - 1) % n] * np.float32(1.0 - self._mix) + self._pal[self._i % n] * np.float32(self._mix)
        target = min(1.0, (0.65 * fr.energy + 0.6 * fr.bass) * self.p["gain"])
        # hızlı yükseliş, yumuşak düşüş
        self._level = target if target > self._level else max(target, self._level - 1.8 * dt)
        glow = self.p["glow"]
        lvl = (glow + (1.0 - glow) * self._level) * self._fall_off
        rgb = col[None, :] * lvl[:, None]
        if self._rings:
            keep = []
            for t0, i in self._rings:
                age = t - t0
                if age > 0.9:
                    continue
                keep.append((t0, i))
                r = age * 1.25
                ring = np.exp(-((self._d - r) / 0.055) ** 2) * math.exp(-age * 3.0)
                rgb = rgb + self._pal[i % n][None, :] * ring[:, None].astype(np.float32)
            self._rings = keep
        return np.clip(rgb, 0.0, 1.0).astype(np.float32), self._alpha(ctx)
