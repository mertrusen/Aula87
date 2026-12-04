"""Efekt motoru: katmanları birleştirir, renk sayısını paket bütçesine sığdırır, kareyi paketlere çevirir.

Motor kendi başına zamanlama yapmaz: DeviceWorker hat boşaldığı anda `next_frame(now)` ile sıradaki kareyi ister.
Böylece kare tam gönderileceği an üretilir ve klavyenin kaldırabildiği hızda, eşit aralıklarla akar.

Kareler kayba dayanıklı biçimde paketlenir (protocol.aligned_packets): kablosuz hatta ara sıra paket kayboluyor ve
düz akışta tek kayıp bütün klavyeyi yanlış renge "flaş" ettiriyordu. Hız sınırı klavyede (paket aralığı, worker
kayba göre ayarlıyor); kare süresi = paket sayısı × aralık. Bütçe (paket/kare) sabit, renk sayısı ona göre ayarlanır.
Az tuşlu ya da az renkli kareler daha kısa olduğu için daha hızlı akar (en fazla max_fps).

Kablolu bağlantıda (worker.kind == "wired") kare tek bir rapordur: renk sınırı ve paket bütçesi yok, renkler olduğu
gibi gider, kare hızı max_fps.

Sahne (Scene) değişmez bir nesnedir; set_scene() tek bir referans atamasıyla değiştirir, kilit gerekmez.
"""
from __future__ import annotations

import dataclasses
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from ..device import protocol as P
from ..device.transport import MIN_GAP
from ..device.wired import ReportBuilder
from ..events import EventBus
from ..layout import Layout
from .layers import Ctx, Layer
from .quantize import StableQuantizer, quantize

log = logging.getLogger(__name__)

MAX_FPS = 30          # az paketli karelerde üst sınır
# kare başına paket bütçesi: tam klavye hizalı karede ~8-9 renk (resmi uygulamanın en uzun karesi de 11 paket).
# 7 ms aralıkta ~12 kare/sn, kayıp artıp aralık büyüdükçe kare/sn düşer, renk sayısı aynı kalır.
PACKET_BUDGET = 11
BLACK_CUTOFF = 3      # bu değerin altındaki kanallar sönük sayılır
# bütün tuşlar bu kadar kare üst üste aynı renkteyse tek paketlik "tek renk" komutu (0x88 mod 0x20) kullanılır:
# nefes gibi efektler 30 kare/sn akar, kayıptan etkilenmez. Ara sıra tek renge düşen sahnelerde (yıldızsız an)
# komut gidip gelmesin diye hemen değil, bir süre sonra geçilir.
UNIFORM_FRAMES = 8


@dataclass(frozen=True)
class Scene:
    layers: tuple[Layer, ...]
    brightness: float = 1.0


def compose(ctx: Ctx, scene: Scene, t: float) -> np.ndarray:
    """Katmanları alttan üste karıştırır: uint8 [N,3] (renk sınırlamadan önce)."""
    out = np.zeros((ctx.n, 3), dtype=np.float32)
    for layer in scene.layers:
        if not layer.enabled or layer.opacity <= 0.0:
            continue
        rgb, a = layer.draw(t, ctx)
        a = a[:, None]
        if layer.blend == "normal":
            out = out * (1 - a) + rgb * a
        elif layer.blend == "add":
            out = out + rgb * a
        elif layer.blend == "max":
            out = np.maximum(out, rgb * a)
        else:  # multiply: alttakini bu katmanın rengiyle karartır (maske, vinyet)
            out = out * (1 - a + rgb * a)
    out = np.clip(out * scene.brightness, 0, 1)
    u8 = np.round(out * 255).astype(np.uint8)
    u8[u8.max(axis=1) < BLACK_CUTOFF] = 0
    return u8


class Engine:
    def __init__(self, layout: Layout, worker, bus: EventBus, fps: float = MAX_FPS, budget: int = PACKET_BUDGET,
                 feed=None):
        self.layout = layout
        self.worker = worker
        self.bus = bus
        self.max_fps = fps
        self.budget = budget
        # True: hafızalı renk sınırlayıcı. Ölçümde (tools/flicker_metric.py) fayda görülmedi; deney için duruyor.
        self.stable = False
        self._quant = StableQuantizer()
        self._k: int | None = None
        self._slack = 0
        self.ctx = Ctx(layout, feed)
        self.leds = [k.led for k in layout.keys]
        self._report = ReportBuilder(self.leds)     # kablolu bağlantının karesi
        self._scene: Scene | None = None
        self._prime = True        # akışın ilk karesi bütçe kadar pakete tamamlanır (bkz. aligned_packets)
        self._uniform_run = 0
        self._t0 = time.perf_counter()
        self._palette: np.ndarray | None = None
        self._frames = 0
        self._last_stat = time.perf_counter()
        self.stats = {"fps": 0.0, "colors": 0, "packets": 0, "budget": 0}
        # arayüz için: klavyeye giden son kare (tuş sırası, uint8 [N,3]) ve zamanı (perf_counter)
        self.last_colors: np.ndarray | None = None
        self.last_frame_at = 0.0
        self.frame_seq = 0
        # motoru iki thread çağırabilir: worker (akış) ve arayüz (klavye yokken önizleme)
        self._lock = threading.Lock()
        if hasattr(worker, "source"):
            worker.source = self

    # ---- sahne -----------------------------------------------------------------------------------
    @property
    def active(self) -> bool:
        return self._scene is not None

    def set_scene(self, scene: Scene | None) -> None:
        if scene is not None:
            for layer in scene.layers:
                layer.bind(self.ctx)
        with self._lock:
            self._palette = None
            self._quant.reset()
            self._k = None
            self._slack = 0
            self._uniform_run = 0
            self._t0 = time.perf_counter()
            self.ctx.t0 = self._t0
            if self._scene is None:
                self._prime = True
            self._scene = scene
        if scene is None and hasattr(self.worker, "set_frame"):
            self.worker.set_frame(None)
        if hasattr(self.worker, "reset_pacing"):
            self.worker.reset_pacing()
        if hasattr(self.worker, "wake"):
            self.worker.wake()

    def replace_scene(self, scene: Scene) -> None:
        """Canlı düzenleme: katman eklendi/çıkarıldı/sırası değişti. Sahne saati sürer; daha önce bağlanmış
        katmanlar kaldığı yerden devam eder (dalga baştan başlamaz, yıldızlar sönmez)."""
        if self._scene is None:
            self.set_scene(scene)
            return
        with self._lock:
            for layer in scene.layers:
                if layer.ctx is not self.ctx:
                    layer.bind(self.ctx)
            self._scene = scene

    def edit(self, fn):
        """Katman ayarını kare üretimiyle çakışmadan değiştirir (worker o sırada render ediyor olabilir)."""
        with self._lock:
            return fn()

    def set_brightness(self, brightness: float) -> None:
        """Sahneyi aynı katmanlarla yeni parlaklıkla değiştirir: animasyon kesilmez, baştan başlamaz."""
        scene = self._scene
        if scene is not None:
            self._scene = dataclasses.replace(scene, brightness=brightness)

    # eski arayüzle uyum (motor artık kendi thread'ini çalıştırmıyor)
    def start(self) -> None:
        pass

    def stop(self) -> None:
        self.set_scene(None)

    # ---- bütçe -----------------------------------------------------------------------------------
    @property
    def spacing(self) -> float:
        return getattr(self.worker, "spacing", MIN_GAP)

    @property
    def packet_budget(self) -> int:
        return self.budget

    # ---- kare ------------------------------------------------------------------------------------
    def render(self, t: float, scene: Scene) -> np.ndarray:
        """Bir kare: uint8 [N,3] (renk sınırlamadan önce)."""
        return compose(self.ctx, scene, t)

    def frame(self, t: float, scene: Scene) -> tuple[list[list[int]], np.ndarray]:
        u8 = self.render(t, scene)
        lit = int(u8.any(axis=1).sum())
        budget = self.packet_budget
        # renk sayısı (k) kareden kareye sabit kalır, ani değişim palet sıçratır:
        # sığmazsa hemen azalt, uzun süre boşluk kalırsa yavaşça artır
        cap = P.max_colors(budget, lit)
        k = min(self._k, cap) if self._k else cap
        while True:
            if self.stable:
                q, palette = self._quant(u8, k)
            else:
                q, palette = quantize(u8, k, self._palette)
            colors = {self.leds[i]: tuple(int(c) for c in q[i]) for i in range(len(q))}
            groups = P.frame_groups(colors)
            need = P.aligned_cost(groups)
            if need <= budget or k <= 1:
                break
            k -= 1
        uniform = len(groups) == 1 and len(groups[0][1]) == len(self.leds)
        self._uniform_run = self._uniform_run + 1 if uniform else 0
        if uniform and self._uniform_run >= UNIFORM_FRAMES:
            pkts = [P.solid_packet(groups[0][0])]
        else:
            # kayba dayanıklı: her paket tam ve kendi içinde bütün; yanan tuş yoksa tek siyah paket (resmi uygulama gibi)
            pkts = P.aligned_packets(groups, min_packets=budget if self._prime and groups else 0)
            if groups:
                self._prime = False
        if need < budget:
            self._slack += 1
            if self._slack >= 24 and k < cap:
                k += 1
                self._slack = 0
        else:
            self._slack = 0
        self._k = k
        self._palette = palette
        self.stats.update(colors=len(palette), packets=len(pkts), budget=budget)
        return pkts, q

    def wired_frame(self, t: float, scene: Scene) -> tuple[list[bytes], np.ndarray]:
        """Kablolu bağlantının karesi: tek rapor, renkler olduğu gibi (renk sınırı yok)."""
        u8 = self.render(t, scene)
        lit = u8[u8.any(axis=1)].astype(np.uint32)
        colors = len(np.unique(lit[:, 0] << 16 | lit[:, 1] << 8 | lit[:, 2])) if len(lit) else 0
        self.stats.update(colors=colors, packets=1, budget=1)
        return [self._report(u8)], u8

    def next_frame(self, now: float) -> list | None:
        """DeviceWorker çağırır (worker thread'inde): `now` anındaki kareyi üretir (alıcı paketleri ya da kablolu
        bağlantıda tek rapor)."""
        scene = self._scene
        if scene is None:
            return None
        wired = getattr(self.worker, "kind", None) == "wired"
        with self._lock:
            pkts, q = (self.wired_frame if wired else self.frame)(now - self._t0, scene)
        self.last_colors, self.last_frame_at = q, now
        self.frame_seq += 1
        self._frames += 1
        if now - self._last_stat >= 1.0:
            self.stats["fps"] = round(self._frames / (now - self._last_stat), 1)
            self._frames, self._last_stat = 0, now
            self.bus.emit("engine.stats", dict(self.stats, spacing_ms=round(self.spacing * 1000, 2)))
        return pkts

    def preview(self, now: float) -> np.ndarray | None:
        """Akış yokken (alıcı takılı değil) arayüz için kare: aynı sahne, renk sınırlaması yok."""
        scene = self._scene
        if scene is None:
            return None
        with self._lock:
            return compose(self.ctx, scene, now - self._t0)
