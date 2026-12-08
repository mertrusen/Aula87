"""Katman temel sınıfı ve render bağlamı.

Her katman her karede (rgb[N,3] float 0..1, alpha[N] 0..1) üretir; motor bunları alttan üste karıştırır
(engine.compose). N = haritadaki tuş sayısı, sıra = Layout.keys sırası.

Yeni efekt: Layer'dan türet; TYPE, NAME, CATEGORY, DESCRIPTION, PARAMS ve render() yaz (gerekirse setup(), reset()),
layers/__init__.py'deki listeye ekle. Arayüzün ayar paneli PARAMS'tan kurulur, başka yere dokunmak gerekmez.

Zaman: render(t) motorun sahne saatiyle çağrılır. Hızı olan efektler zamanı doğrudan değil `advance(oran)` ile
kullanır: faz birikir, kullanıcı hızı canlı değiştirince animasyon sıçramaz. Canlı düzenleme `update()` ile olur:
parametre değişir, animasyon durumu (yıldızlar, alevler, parçacıklar) korunur.
"""
from __future__ import annotations

import math
from typing import Any, Iterable

import numpy as np

from ...layout import Layout
from ..params import BLEND_IDS, Param

DEMO_EVERY = 0.38     # önizlemedeki yazma taklidi: basış aralığı (sn)
DEMO_HOLD = 0.12      # ... ve basılı kalma süresi


def _unit(value: Any, default: float) -> float:
    try:
        x = float(value)
    except (TypeError, ValueError):
        return default
    return min(1.0, max(0.0, x)) if math.isfinite(x) else default


class Ctx:
    """Bir klavye haritasının sabit geometrisi ve tuş olayları. Katmanlar setup() içinde bundan önhesap yapar.

    Koordinatlar genişliğe göre: x 0..1, y 0..aspect (açılar ve mesafeler iki eksende aynı ölçekte).
    """

    def __init__(self, layout: Layout, feed=None):
        self.layout = layout
        keys = layout.keys
        self.n = n = len(keys)
        self.aspect = layout.height / layout.width
        self.x = np.array([k.cx for k in keys], dtype=np.float32)
        self.yn = np.array([k.cy for k in keys], dtype=np.float32)              # 0..1 yukarıdan aşağı
        self.y = self.yn * np.float32(self.aspect)
        self.hw = np.array([(k.rect[2] - k.rect[0]) / 2 / layout.width for k in keys], dtype=np.float32)
        self.index = {k.id: i for i, k in enumerate(keys)}
        # 1u (standart tuş aralığı) genişlik cinsinden
        ux = np.array([k.u[0] + k.u[2] / 2 for k in keys])
        span = float(ux.max() - ux.min())
        self.unit = float(self.x.max() - self.x.min()) / span if span > 0 else 0.05
        # satırlar: F sırası 0 ... boşluk sırası en alt; satır içinde soldan sağa sütun sırası
        raw = [int(math.floor(k.u[1] + 0.5)) for k in keys]
        levels = sorted(set(raw))
        self.row = np.array([levels.index(r) for r in raw], dtype=np.int32)
        self.rows = len(levels)
        col = np.zeros(n, dtype=np.int32)
        for r in range(self.rows):
            idx = np.flatnonzero(self.row == r)
            col[idx[np.argsort(self.x[idx], kind="stable")]] = np.arange(len(idx))
        self.col = col
        self.parity = ((self.row + self.col) % 2).astype(np.int32)
        dx = self.x[:, None] - self.x[None, :]
        dy = self.y[:, None] - self.y[None, :]
        self.dist = np.sqrt(dx * dx + dy * dy).astype(np.float32)   # tuşlar arası mesafe [N,N]
        self.feed = feed      # canlı tuş olayları (lighting.feed.KeyFeed); yoksa önizleme için yazma taklidi
        self.audio = None     # canlı ses (audio.AudioMeter); yoksa sese tepki efektleri önizleme "müziği" çalar
        self.budget: int | None = None    # motorun kare başına paket bütçesi (None: varsayılan)
        self.t0 = 0.0         # motorun sahne saatinin başlangıcı (perf_counter): olay zamanını sahne saatine çevirir
        self._demo: tuple[np.ndarray, np.ndarray] | None = None

    @classmethod
    def from_layout(cls, layout: Layout, feed=None) -> "Ctx":
        return cls(layout, feed)

    def mask(self, keys: Iterable[str] | str | None) -> np.ndarray:
        """None/'all' -> hepsi; tuş id'si ya da grup adı -> o tuş(lar); liste -> ikisinin karışımı olabilir."""
        m = np.zeros(self.n, dtype=bool)
        if keys is None or keys == "all":
            m[:] = True
            return m
        for item in ([keys] if isinstance(keys, str) else keys):
            if item in self.index:
                m[self.index[item]] = True
            elif item == "all":
                m[:] = True
            elif item in self.layout.groups:
                for i in self.layout.groups[item]:
                    if i in self.index:
                        m[self.index[i]] = True
        return m

    # ---- tuş olayları ----------------------------------------------------------------------------
    def events_start(self) -> int:
        """Yeni bağlanan tepki katmanı buradan okumaya başlar (eski basışlar bir anda patlamasın)."""
        return self.feed.seq if self.feed is not None else 0

    def events(self, since: int, t: float) -> tuple[int, list[tuple[float, int, bool]]]:
        """`since`ten bu yana tuş olayları: (sahne saatinde zaman, tuş satırı, basıldı mı) ve yeni okuma noktası.
        Canlı bağlamda gerçek klavyeden; önizleme bağlamında (feed yok) belirli aralıkla yazma taklidi."""
        if self.feed is not None:
            seq, raw = self.feed.since(since)
            return seq, [(stamp - self.t0, i, down) for stamp, i, down in raw]
        return self._demo_events(since, t)

    def _demo_events(self, since: int, t: float) -> tuple[int, list[tuple[float, int, bool]]]:
        if self._demo is None:
            rng = np.random.default_rng(87)
            names = list(self.layout.groups.get("letters", [])) + ["Space", "Enter"]
            pool = np.array([self.index[k] for k in names if k in self.index] or range(self.n))
            self._demo = (pool[rng.integers(0, len(pool), 4096)], rng.random(4096) * 0.12)
        keys, jitter = self._demo
        out = []
        j = since
        while j // 2 < len(keys):
            k = j // 2
            down = j % 2 == 0
            when = k * DEMO_EVERY + float(jitter[k]) + (0.0 if down else DEMO_HOLD)
            if when > t:
                break
            out.append((when, int(keys[k]), down))
            j += 1
        return j, out


class Layer:
    TYPE = ""                       # sahne dosyasındaki "type"
    NAME = ""                       # arayüzdeki adı
    CATEGORY = "temel"              # params.CATEGORIES
    DESCRIPTION = ""
    PARAMS: tuple[Param, ...] = ()
    REACTIVE = False                # tuş basışlarına tepki verir

    def __init__(self, *args, keys=None, opacity: float = 1.0, blend: str = "normal", enabled: bool = True,
                 seed: int | None = None, **params):
        if len(args) > len(self.PARAMS):
            raise TypeError(f"{type(self).__name__}: en fazla {len(self.PARAMS)} konumsal argüman")
        for prm, value in zip(self.PARAMS, args):
            params[prm.key] = value
        params = self.migrate(params)
        self.keys = keys
        self.opacity = _unit(opacity, 1.0)
        self.blend = blend if blend in BLEND_IDS else "normal"
        self.enabled = bool(enabled)
        self.rng = np.random.default_rng(seed)
        # bilinmeyen anahtarlar sessizce düşer (eski sürümden kalan kayıt motoru düşürmesin)
        self.p: dict[str, Any] = {prm.key: prm.clean(params.get(prm.key, prm.default)) for prm in self.PARAMS}
        self.ctx: Ctx | None = None
        self.dt = 0.0
        self._mask: np.ndarray | None = None
        self._base_a: np.ndarray | None = None
        self._phase = 0.0
        self._last_t: float | None = None

    # ---- şema ------------------------------------------------------------------------------------
    @classmethod
    def schema(cls) -> dict:
        return {"type": cls.TYPE, "name": cls.NAME, "category": cls.CATEGORY, "description": cls.DESCRIPTION,
                "reactive": cls.REACTIVE, "params": [p.to_json() for p in cls.PARAMS]}

    @classmethod
    def migrate(cls, params: dict) -> dict:
        """Eski sürümün kaydettiği parametreleri bugünkü şemaya çevirir (ör. yeniden adlandırılan bir ayar).
        Kayıt temizlenmeden (library.clean_layer) ve katman kurulmadan önce çağrılır; varsayılan: aynen."""
        return params

    @classmethod
    def param(cls, key: str) -> Param | None:
        return next((p for p in cls.PARAMS if p.key == key), None)

    # ---- bağlama ve canlı düzenleme ---------------------------------------------------------------
    def bind(self, ctx: Ctx) -> None:
        """Harita bağlamına bağlar; animasyon baştan başlar."""
        self.ctx = ctx
        self._phase = 0.0
        self._last_t = None
        self.dt = 0.0
        self._refresh()
        self.reset(ctx)

    def update(self, params: dict | None = None, **fields) -> None:
        """Parametre ya da katman alanlarını (keys, opacity, blend, enabled) değiştirir; animasyon sürer."""
        if "keys" in fields:
            self.keys = fields["keys"]
        if "opacity" in fields:
            self.opacity = _unit(fields["opacity"], self.opacity)
        if fields.get("blend") in BLEND_IDS:
            self.blend = fields["blend"]
        if "enabled" in fields:
            self.enabled = bool(fields["enabled"])
        for prm in self.PARAMS:
            if params and prm.key in params:
                self.p[prm.key] = prm.clean(params[prm.key])
        if self.ctx is not None:
            self._refresh()

    def _refresh(self) -> None:
        ctx = self.ctx
        self._mask = ctx.mask(self.keys)
        self._base_a = self._mask.astype(np.float32) * np.float32(self.opacity)
        self.setup(ctx)

    def setup(self, ctx: Ctx) -> None:
        """Parametrelerden ve haritadan türeyen sabitler (renk tablosu, geometri). bind ve update sonrası çağrılır."""

    def reset(self, ctx: Ctx) -> None:
        """Animasyon durumu (parçacıklar, ısı, rastgele zamanlar). Yalnızca bind'da çağrılır."""

    # ---- kare ------------------------------------------------------------------------------------
    def draw(self, t: float, ctx: Ctx) -> tuple[np.ndarray, np.ndarray]:
        """Motor çağırır: kare aralığını (dt) günceller, render eder."""
        last = self._last_t
        if last is None or t > last:
            self.dt = 0.0 if last is None else t - last
            self._last_t = t
        else:
            self.dt = 0.0
        return self.render(t, ctx)

    def render(self, t: float, ctx: Ctx) -> tuple[np.ndarray, np.ndarray]:
        raise NotImplementedError

    def advance(self, rate: float) -> float:
        """Hızla ölçeklenmiş faz: render içinde bir kez çağrılır (oran = saniyedeki tur ya da adım)."""
        self._phase += self.dt * rate
        return self._phase

    def _alpha(self, ctx: Ctx, a: np.ndarray | float = 1.0) -> np.ndarray:
        if isinstance(a, float) and a == 1.0:
            return self._base_a
        return self._base_a * a
