"""Paket kaybı ölçümü (gözle bakmadan): akışın içine model sorgusu (0x05) serpiştirir, cevapları sayar.

0x88 karelerine klavye cevap vermiyor, bu yüzden kayıp doğrudan görülemiyor. 0x05 sorgusu ise her zaman tek bir
cevap üretiyor. Akışın arasına (kare içinde rastgele bir yere) bir sorgu koyup kaç tanesine cevap geldiğine bakınca,
o koşullarda klavyenin paket kaçırıp kaçırmadığı ölçülmüş olur.

python tools/loss_probe.py [kare_sayısı]
"""
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 120
QUERY = P.query(P.CMD_MODEL)


class FakeWorker:
    def set_frame(self, p):
        pass


def spin_until(t):
    while True:
        d = t - time.perf_counter()
        if d <= 0:
            return
        if d > 0.002:
            time.sleep(d - 0.0015)


def run(d, eng, scene, spacing_ms, idle_ms, n, mode="mid"):
    """mode: mid = kare içinde rastgele yer, end = karenin hemen sonrası, alone = 0x88 yok."""
    sent = got = 0
    by_pos = defaultdict(lambda: [0, 0])
    writes = []
    t_frame = 0.0
    pending = []
    for i in range(n):
        if mode == "alone":
            pkts = []
        else:
            pkts, _ = eng.frame(t_frame, scene)
            t_frame += 1 / 24
        pos = len(pkts) if mode in ("end", "alone") else random.randint(0, len(pkts))
        seq = list(pkts)
        seq.insert(pos, QUERY)
        t = time.perf_counter()
        for p in seq:
            spin_until(t)
            w0 = time.perf_counter()
            d.write(p)
            writes.append(time.perf_counter() - w0)
            t = max(time.perf_counter(), w0 + spacing_ms / 1000)
        sent += 1
        pending.append(pos)
        spin_until(time.perf_counter() + idle_ms / 1000)
        for r in d.drain():
            if r.cmd == P.CMD_MODEL:
                got += 1
        by_pos[pos][0] += 1
    end = time.monotonic() + 0.5
    while time.monotonic() < end:
        r = d.read(20)
        if r and r.cmd == P.CMD_MODEL:
            got += 1
    w = sorted(writes)
    return sent, got, 1000 * w[len(w) // 2], 1000 * w[int(len(w) * 0.99)]


L = Layout.load()
eng = Engine(L, FakeWorker(), EventBus(), fps=24)
scene = demo_scene("wave")
eng.set_scene(scene)

configs = [
    ("yalnız sorgu, 12 ms", 12, 10, "alone"),
    ("kare + sorgu sonda, arka arkaya", 0, 10, "end"),
    ("kare içinde, arka arkaya (şimdiki)", 0, 10, "mid"),
    ("kare içinde, 4 ms aralık", 4, 10, "mid"),
    ("kare içinde, 6 ms aralık", 6, 10, "mid"),
    ("kare içinde, 8 ms aralık", 8, 10, "mid"),
    ("kare içinde, 12 ms aralık (resmi)", 12, 10, "mid"),
]
with Device() as d:
    d.drain()
    for name, sp, idle, mode in configs:
        sent, got, wmed, w99 = run(d, eng, scene, sp, idle, N, mode)
        loss = 100 * (1 - got / sent)
        print(f"{name:38s} sorgu {sent:4d}  cevap {got:4d}  kayıp %{loss:5.1f}   "
              f"yazma medyan {wmed:4.1f} ms  p99 {w99:4.1f} ms", flush=True)
print("bitti")
