"""Parıltı: yıldızlar, konfeti, ateş böcekleri. Hepsi saydam: alttaki katmanın üstünde parlar."""
from __future__ import annotations

import math

import numpy as np

from ..color import rgbf
from ..params import Param, colors, seconds, size, speed
from .base import Layer
from .fx import TAU


def _budget(ctx) -> int:
    """Motorun kare başına paket bütçesi (Ayarlar > Akıcılık ile değişir)."""
    from ..engine import PACKET_BUDGET
    return ctx.budget or PACKET_BUDGET


class Twinkle(Layer):
    """Yıldızlar dalgalar halinde doğar: eşit aralıklarla bir dalga, boştaki tuşlardan rastgele (dağınık) birkaç
    tanesini yakar. Bir dalganın bütün yıldızları aynı renk ve aynı parlaklıktadır.

    Neden: klavye bir karede ancak ~8-10 renk gösterebiliyor (paket bütçesi). Eskiden her yıldız kendi zamanında
    doğuyordu, 13-33 farklı renk çıkıyordu ve renk sınırlayıcı onları birleştiriyordu: parlaklık ileri geri zıplıyor,
    yıldızların %16-33'ü yanlış renkte görünüyordu, sıklık ya da süre artınca daha da kötüleşiyordu (saniyede 58
    sıçrama). Dalga sayısı bütçeye göre seçildiği için kare renk sınırına hiç takılmaz, her kare birebir gider.

    Süre ve yıldız sayısı canlı değişince yanan yıldızlar zıplamaz: faz birikir, yeni ayar yeni dalgalardan geçerli
    olur. Eskiden "Sıklık" (her tuşun saniyede yanma olasılığı) vardı; kullanıcı anlamadı, yerini "Yıldız sayısı"
    aldı (aynı anda yanan yıldız). Eski kayıtlar `migrate` ile çevrilir.
    """
    TYPE = "twinkle"
    NAME = "Yıldızlar"
    CATEGORY = "parilti"
    DESCRIPTION = "Rastgele tuşlar yumuşakça yanıp söner."
    PARAMS = (
        colors(["#FFFFFF", "#56B4E9", "#F0E442"], hint="her yıldız bu renklerden birini alır"),
        Param("count", "Yıldız sayısı", "int", 15, 1, 80, 1, hint="aynı anda yanan yıldız (ortalama)"),
        seconds("fade", "Parlama süresi", 1.4, 0.1, 5.0, hint="bir yıldızın yanıp sönme süresi"),
    )
    MAX_WAVES = 8         # aynı anda en fazla bu kadar dalga (her biri bir renk)
    OLD_KEYS = 87         # eski "Sıklık" çevrilirken varsayılan tuş sayısı (F87)

    @classmethod
    def migrate(cls, params: dict) -> dict:
        """Eski kayıt: "density" (her tuşun saniyede yanma olasılığı) -> "count" (aynı anda yanan yıldız).
        Her tuş boştayken saniyede density olasılıkla yanıp `fade` boyunca yanık kalır: yanık oranı d / (1 + d)."""
        if "count" in params or "density" not in params:
            return params
        out = {k: v for k, v in params.items() if k != "density"}
        try:
            fade = float(params.get("fade", 1.4))
            d = float(params["density"]) * (fade if math.isfinite(fade) and fade > 0 else 1.4)
            out["count"] = min(80, max(1, round(cls.OLD_KEYS * d / (1.0 + d)))) if math.isfinite(d) else 15
        except (TypeError, ValueError):
            pass
        return out

    def setup(self, ctx):
        self._pal = np.stack([rgbf(c) for c in self.p["colors"]])
        self._waves, self._size = self._plan(ctx)

    def _plan(self, ctx) -> tuple[int, float]:
        """Aynı anda kaç dalga ve her dalgada kaç yıldız. Yıldız sayısı (seçili tuşlardan fazla olamaz) en çok
        dalgaya, zemin + dalgalar paket bütçesine sığacak şekilde bölünür. Dalga boyu sabit (küsurat rastgele
        yuvarlanır), hesap en kötü hali tutar."""
        from ...device import protocol as P
        budget = self._planned = _budget(ctx)
        n = int(self._mask.sum())
        lit = float(min(self.p["count"], n))
        base = list(range(max(0, round(ctx.n - lit))))
        best = 2
        for k in range(2, self.MAX_WAVES + 1):
            size = max(1, math.ceil(lit / k))
            groups = [((1, 1, 1), base)] + [((2 + j, 0, 0), list(range(size))) for j in range(k)]
            if P.aligned_cost(groups) <= budget:
                best = k
        return best, lit / best

    def reset(self, ctx):
        slots = self.MAX_WAVES + 2
        self._ph = np.ones(slots)                         # dalga fazı 0..1 (1 = boş yuva)
        self._wc = np.zeros(slots, dtype=np.int64)        # dalganın renk sırası (paletin boyuna göre mod alınır)
        self._of = np.full(ctx.n, -1, dtype=np.int64)     # tuş hangi dalgada (-1: boşta)
        self._acc = 0.0                                   # son dalgadan bu yana geçen süre

    def render(self, t, ctx):
        if _budget(ctx) != self._planned:                 # Akıcılık ayarı değişti: dalgalar yeni bütçeye
            self._waves, self._size = self._plan(ctx)
        dt = min(self.dt, 0.25)
        fade = self.p["fade"]
        ph = self._ph
        live = ph < 1.0
        ph[live] += dt / fade
        ended = live & (ph >= 1.0 - 1e-9)        # yeni dalgayla aynı karede biter (kayan nokta payı)
        if ended.any():
            ph[ended] = 1.0
            self._of[np.isin(self._of, np.flatnonzero(ended))] = -1
        gap = fade / self._waves
        self._acc += dt
        while self._acc >= gap:
            self._acc -= gap
            self._spawn(self._acc / fade)
        on = self._of >= 0
        w = np.where(on, self._of, 0)
        env = np.where(on, np.sin(np.pi * ph[w]) ** 2, 0.0).astype(np.float32)
        return self._pal[self._wc[w] % len(self._pal)], self._alpha(ctx, env)

    def _spawn(self, phase: float) -> None:
        free = np.flatnonzero(self._ph >= 1.0)
        idle = np.flatnonzero(self._mask & (self._of < 0))
        want = int(self._size) + int(self.rng.random() < self._size % 1.0)
        if not len(free) or not len(idle) or want <= 0:
            return
        count = self._fit(want, len(idle))
        if count <= 0:
            return
        pick = self.rng.choice(idle, count, replace=False)
        j = free[0]
        self._ph[j] = phase
        self._wc[j] = self.rng.integers(0, 1 << 30)
        self._of[pick] = j

    def _fit(self, want: int, most: int) -> int:
        """Yeni dalganın boyu: istenene en yakın, kare paket bütçesini aşmayan (zemin tek renk sayılır).
        Ortalama hesap yetmiyor: dalgalar aşağı yuvarlanınca zemin bir 10'luk sınırı aşıp kareyi 12 pakete
        çıkarıyordu. Bu dalga yaşadığı sürece yanan dalgalar aynı kalır; yalnız en yeni (henüz sönük) ya da en eski
        (sönmek üzere) dalganın rengi zemine yuvarlanıp zemine katılabilir, üç hal de denenir."""
        from ...device import protocol as P
        budget = _budget(self.ctx)

        def cost(rest: int, waves: list[int]) -> int:
            groups = [((1, 1, 1), range(rest))] + [((2 + i, 0, 0), range(s)) for i, s in enumerate(waves) if s]
            return P.aligned_cost(groups)

        sizes = np.bincount(self._of[self._of >= 0], minlength=len(self._ph))
        alive = np.flatnonzero((self._ph < 1.0) & (sizes > 0))
        old = int(sizes[alive[np.argmax(self._ph[alive])]]) if len(alive) else 0
        others = [int(sizes[i]) for i in alive]
        if old:
            others.remove(old)
        free = self.ctx.n - int(sizes.sum())
        for c in sorted(range(1, min(most, want + 6) + 1), key=lambda c: (abs(c - want), -c)):
            rest = free - c
            if (cost(rest, others + [old, c]) <= budget and cost(rest + c, others + [old]) <= budget
                    and cost(rest + old, others + [c]) <= budget):
                return c
        return 0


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
