"""Gerçek akışın zamanlaması: worker + motor gerçek klavyeye akarken her yazmanın anını kaydeder.
Paket aralığı (klavye ~6 ms'den sık gelen paketi kaçırıyor), kare aralığı düzeni ve hat bekçisinin sonucu.
Klavye uykudaysa uyanmasını bekler.
python tools/pacing_probe.py [sahne] [saniye]
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.device.worker import DeviceWorker  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else "wave"
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 8

log = []
orig = Device.write


def write(self, pkt):
    orig(self, pkt)
    log.append((self._last_write, pkt[1], pkt[3], pkt[2]))


Device.write = write
bus = EventBus()
bus.subscribe("device.link", lambda t, d: print(f"  [hat] {d}", flush=True))
w = DeviceWorker(bus)
e = Engine(Layout.load(), w, bus)
w.start()
t = time.monotonic()
while not w.connected and time.monotonic() - t < 5:
    time.sleep(0.05)
e.set_scene(demo_scene(name))
if not w.awake:
    print("klavye cevap vermiyor (uykuda): bir tuşa basınca ölçüm başlayacak…", flush=True)
    while not w.awake:
        time.sleep(0.1)
    time.sleep(0.5)
log.clear()
p0, l0 = w.probes, w.probes_lost
time.sleep(secs)
e.set_scene(None)
time.sleep(0.2)
w.stop()
w.join(2)

ts = np.array([x[0] for x in log])
gaps = np.diff(ts) * 1000
starts = np.array([x[0] for x in log if x[1] == P.CMD_LIVE and x[2] == 0])
fi = np.diff(starts) * 1000
npk = [x[3] for x in log if x[1] == P.CMD_LIVE and x[2] == 0]
print(f"sahne {name}: {len(log)} yazma, {len(starts)} kare, {len(starts) / secs:.1f} kare/sn, "
      f"{len(log) / secs:.0f} paket/sn")
print(f"paket aralığı (ms): min {gaps.min():.2f}  p1 {np.percentile(gaps, 1):.2f}  medyan {np.median(gaps):.2f}"
      f"  p99 {np.percentile(gaps, 99):.2f}")
print(f"kare aralığı (ms): medyan {np.median(fi):.1f}  p5 {np.percentile(fi, 5):.1f}  p95 {np.percentile(fi, 95):.1f}"
      f"  max {fi.max():.1f}")
print(f"paket/kare: ort {np.mean(npk):.1f}  min {min(npk)}  max {max(npk)}   renk: {e.stats['colors']}")
print(f"hat bekçisi: {w.probes - p0} sorgu, {w.probes_lost - l0} kayıp, klavye uyanık: {w.awake}, "
      f"aralık {w.spacing * 1000:.2f} ms, ölçülen paket süresi {w.packet_time * 1000:.2f} ms")

# zaman serisi: "arada yavaşlıyor" gibi şikâyetler için kare/sn saniye saniye ve uzun aralıkların yeri
rel = starts - starts[0]
per_sec = np.bincount(rel.astype(int))[: int(secs)]
print("saniye saniye kare/sn:", " ".join(str(x) for x in per_sec))
med = np.median(fi)
print("medyandan uzun kare aralığı:", "  ".join(f"%{(k - 1) * 100:.0f}+ {int((fi > med * k).sum())}" for k in (1.1, 1.25, 1.5, 2.0)),
      f"(toplam {len(fi)})")
worst = np.argsort(fi)[-6:][::-1]
print("en uzun aralıklar:", ", ".join(f"{fi[i]:.0f} ms @{rel[i + 1]:.1f} sn ({npk[i]} pk)" for i in worst))
