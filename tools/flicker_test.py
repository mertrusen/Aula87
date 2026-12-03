"""Titreme testi: aynı dalga farklı gönderim ayarlarıyla, aralarda 3 sn duraklama (klavye donanım rengine döner).

python tools/flicker_test.py [saniye]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.device.worker import DeviceWorker  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine, Scene  # noqa: E402
from aula87.lighting.layers import Wave  # noqa: E402

SEG = float(sys.argv[1]) if len(sys.argv) > 1 else 20
# (ad, fps, link_pps, paket arası boşluk ms, kendi başına eksiksiz paket)
SEGMENTS = [
    ("1: ESKİ - gruplar paketlere bölünüyor", 24, 333, 0, False),
    ("2: YENİ - her paket kendi başına eksiksiz", 24, 333, 0, True),
]

bus = EventBus()
worker = DeviceWorker(bus)
worker.start()
t_start = time.monotonic()
for name, fps, pps, gap, contained in SEGMENTS:
    engine = Engine(Layout.load(), worker, bus, fps=fps, link_pps=pps)
    engine.self_contained = contained
    worker.packet_gap = gap / 1000
    engine.start()
    engine.set_scene(Scene((Wave(["#0072B2", "#E69F00"], speed=0.8, size=0.7),)))
    t = time.monotonic() - t_start
    print(f"[{t:5.1f} sn] {name}  (bütçe {engine.packet_budget} paket/kare)", flush=True)
    time.sleep(SEG)
    s = dict(engine.stats)
    engine.set_scene(None)
    engine.stop()
    print(f"          {s['fps']} kare/sn, {s['colors']} renk, {s['packets']} paket/kare, "
          f"usb {worker.pps:.0f} paket/sn", flush=True)
    time.sleep(3)
worker.stop()
worker.join(2)
