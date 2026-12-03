"""Titreme ölçümü (donanımsız): renk sınırlamanın gerçek animasyona göre eklediği ani sıçramaları sayar.

flaş   = bir tuşun renginin bir karede, gerçek (sınırlanmamış) değişimden belirgin şekilde fazla zıplaması
gidip gelme = bir tuşun renk değiştirip 3 kare içinde eski rengine dönmesi (titreme)
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.color import srgb_to_oklab  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402


class FakeWorker:
    def set_frame(self, p):
        pass


FPS, SECONDS = 24, 20
JUMP = 0.10  # OKLab; ~ gözle fark edilen sıçrama


def measure(scene_name: str, stable: bool):
    e = Engine(Layout.load(), FakeWorker(), EventBus(), fps=FPS)
    e.stable = stable
    s = demo_scene(scene_name)
    e.set_scene(s)
    raw, out = [], []
    for i in range(FPS * SECONDS):
        t = i / FPS
        r = e.render(t, s)
        _, q = e.frame(t, s)
        raw.append(srgb_to_oklab(r / 255.0))
        out.append(srgb_to_oklab(q / 255.0))
    raw, out = np.array(raw), np.array(out)
    dr = np.linalg.norm(np.diff(raw, axis=0), axis=2)
    dq = np.linalg.norm(np.diff(out, axis=0), axis=2)
    flashes = int(((dq - dr) > JUMP).sum())
    back = 0
    for lag in (2, 3):
        changed = dq[:-(lag - 1)] > JUMP if lag > 1 else dq > JUMP
        ret = np.linalg.norm(out[lag:] - out[:-lag], axis=2) < 0.02
        back += int((changed[:len(ret)] & ret).sum())
    return flashes / SECONDS, back / SECONDS, e.stats["colors"], e.stats["packets"]


print(f"{'sahne':10s} {'yöntem':8s} {'flaş/sn':>8s} {'gidip-gelme/sn':>15s} {'renk':>5s} {'paket':>6s}")
for name in ("wave", "gradient", "twinkle", "breathing"):
    for stable in (False, True):
        f, b, c, p = measure(name, stable)
        print(f"{name:10s} {'YENİ' if stable else 'eski':8s} {f:8.1f} {b:15.1f} {c:5d} {p:6d}")
