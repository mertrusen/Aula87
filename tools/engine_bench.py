"""Efekt motorunun kare başına süresini ölçer (donanımsız): her efekt türü (varsayılan ayarlar) ve her hazır sahne.

python tools/engine_bench.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting import scenes  # noqa: E402
from aula87.lighting.engine import Engine, Scene  # noqa: E402
from aula87.lighting.layers import ALL, Solid  # noqa: E402


class FakeWorker:
    def set_frame(self, p):
        pass


e = Engine(Layout.load(), FakeWorker(), EventBus(), fps=24)


def bench(name: str, s: Scene, n: int = 120) -> None:
    e.set_scene(s)
    t0 = time.perf_counter()
    render = 0.0
    for i in range(n):
        r0 = time.perf_counter()
        e.render(i / 24, s)
        render += time.perf_counter() - r0
        pkts, _ = e.frame(i / 24, s)
    dt = (time.perf_counter() - t0) / n * 1000
    print(f"{name:18s} {dt:6.2f} ms/kare (efekt {render / n * 1000:5.2f} ms)  {e.stats['colors']:3d} renk  "
          f"{len(pkts):2d} paket (bütçe {e.packet_budget})")


print("== efektler (koyu zemin üstünde, varsayılan ayarlar)")
for cls in ALL:
    bench(cls.TYPE, Scene((Solid("#14161C"), cls(seed=1))))
print("== hazır sahneler")
for spec in scenes.load():
    bench(spec["id"], scenes.build(spec, seed=1))
