"""Temel katmanlar: düz renk, gradyan, dairesel gradyan, tuş grupları."""
from __future__ import annotations

import numpy as np

from ..color import Ramp, rgbf
from ..params import Param, angle, center, color, colors, size, speed
from .base import Layer
from .fx import mirror, polar, proj


class Solid(Layer):
    TYPE = "solid"
    NAME = "Düz renk"
    CATEGORY = "temel"
    DESCRIPTION = "Seçili tuşlar tek renk. Başka efektlerin altına zemin olarak da iyi gider."
    PARAMS = (color("#FFFFFF"),)

    def setup(self, ctx):
        self._rgb = np.broadcast_to(rgbf(self.p["color"]), (ctx.n, 3))

    def render(self, t, ctx):
        return self._rgb, self._alpha(ctx)


class Gradient(Layer):
    TYPE = "gradient"
    NAME = "Gradyan"
    CATEGORY = "temel"
    DESCRIPTION = "Renkler arasında açılı geçiş. Kayma açılırsa renkler yavaşça akar."
    PARAMS = (
        colors(["#0072B2", "#CC79A7", "#E69F00"], min_len=2),
        angle(0.0),
        speed(0.0, label="Kayma", hint="0: sabit; 1×: 10 sn'de bir gidiş-dönüş"),
    )

    def setup(self, ctx):
        self._ramp = Ramp(self.p["colors"])
        self._u = proj(ctx, self.p["angle"])

    def render(self, t, ctx):
        ph = self.advance(0.1 * self.p["speed"])
        # u/2 + faz: durağanken düz gradyan, kayarken ucu yansıyarak döner (ek yeri görünmez)
        return self._ramp(mirror(self._u / 2 + ph)), self._alpha(ctx)


class Radial(Layer):
    TYPE = "radial"
    NAME = "Dairesel gradyan"
    CATEGORY = "temel"
    DESCRIPTION = ("Merkezden dışa renk geçişi. Çarpma karışımıyla üstteki katmanlara kenarları karartan bir "
                   "maske olarak da kullanılır.")
    PARAMS = (
        colors(["#F0E442", "#E69F00", "#2B1055"], min_len=2, label="Renkler (içten dışa)"),
        center(),
        size("size", "Yarıçap", 0.6, 0.05, 1.5),
    )

    def setup(self, ctx):
        r, _ = polar(ctx, self.p["center"])
        self._rgb = Ramp(self.p["colors"])(np.clip(r / self.p["size"], 0.0, 1.0))

    def render(self, t, ctx):
        return self._rgb, self._alpha(ctx)


class GroupColors(Layer):
    TYPE = "groupColors"
    NAME = "Tuş grupları"
    CATEGORY = "temel"
    DESCRIPTION = "Tuş gruplarına ayrı renkler: kısayol haritası gibi. Gruba girmeyen tuşlar alttaki katmanı gösterir."
    PARAMS = (Param("groups", "Gruplar", "groups",
                    [{"keys": ["KeyW", "KeyA", "KeyS", "KeyD"], "color": "#E69F00"}]),)

    def setup(self, ctx):
        rgb = np.zeros((ctx.n, 3), dtype=np.float32)
        member = np.zeros(ctx.n, dtype=bool)
        for g in self.p["groups"]:
            m = ctx.mask(g["keys"])
            rgb[m] = rgbf(g["color"])
            member |= m
        self._rgb = rgb
        self._member = member.astype(np.float32)

    def render(self, t, ctx):
        return self._rgb, self._alpha(ctx, self._member)
