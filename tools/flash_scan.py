"""Bütün klavye flaşı arayıcı (donanımsız): motoru gerçek zaman çizelgesiyle çalıştırır, paketleri klavye gibi
çözer ve aynı karede çok sayıda tuşun birden zıpladığı kareleri listeler.
python tools/flash_scan.py [sahne] [saniye]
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


def decode(pkts, n_leds=128):
    stream = [b for p in pkts for b in p[5:5 + (p[4] & 0x0F)]]
    out = np.zeros((n_leds, 3), np.uint8)
    i = 0
    while i + 4 <= len(stream):
        rgb, n = stream[i:i + 3], stream[i + 3]
        if n == 0:
            break
        for led in stream[i + 4:i + 4 + n]:
            out[led] = rgb
        i += 4 + n
    return out


FPS = 24
L = Layout.load()
leds = np.array([k.led for k in L.keys])
names = sys.argv[1:2] or ["wave", "twinkle"]
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 60

for name in names:
    e = Engine(L, FakeWorker(), EventBus(), fps=FPS)
    s = demo_scene(name)
    e.set_scene(s)
    raw, shown, ks, mism = [], [], [], 0
    for i in range(int(FPS * secs)):
        t = i / FPS
        r = e.render(t, s)
        pkts, q = e.frame(t, s)
        d = decode(pkts)[leds]
        if not (d == q).all():
            mism += 1
        raw.append(srgb_to_oklab(r / 255.0))
        shown.append(srgb_to_oklab(d / 255.0))
        ks.append(e._k)
    raw, shown, ks = np.array(raw), np.array(shown), np.array(ks)
    dr = np.linalg.norm(np.diff(raw, axis=0), axis=2)
    ds = np.linalg.norm(np.diff(shown, axis=0), axis=2)
    extra = ds - dr
    jumpers = (extra > 0.06).sum(axis=1)       # karede gereksiz zıplayan tuş sayısı
    big = np.flatnonzero(jumpers >= 15)
    kchg = np.flatnonzero(np.diff(ks)) + 1
    print(f"{name}: kod çözme uyuşmazlığı {mism} kare | k değişimi {len(kchg)} kez | "
          f"15+ tuşun birden zıpladığı kare {len(big)} ({len(big) / secs * 60:.0f}/dk)")
    print(f"   zıplayan tuş/kare: ort {jumpers.mean():.1f}  p99 {np.percentile(jumpers, 99):.0f}  max {jumpers.max()}")
    for f in big[:12]:
        near_k = any(abs(f + 1 - c) <= 1 for c in kchg)
        print(f"   kare {f + 1:5d} (t={(f + 1) / FPS:6.2f} sn): {jumpers[f]} tuş, k {ks[f]}->{ks[f + 1]}"
              f"{'  <- k değişti' if near_k else ''}")
