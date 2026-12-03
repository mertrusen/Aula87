"""Uzun kayıp ölçümü: kesintisiz akış içinde her karede bir sorgu, birkaç aralık için çok örnek.
python tools/loss_long.py <örnek> <aralık_ms> [<aralık_ms> ...]
"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402

N = int(sys.argv[1])
SPACINGS = [float(x) for x in sys.argv[2:]]
Q = P.query(P.CMD_MODEL)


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


eng = Engine(Layout.load(), FakeWorker(), EventBus(), fps=24)
scene = demo_scene("twinkle")
eng.set_scene(scene)
with Device() as d:
    d.drain()
    for sp in SPACINGS:
        sent = got = 0
        tf = 0.0
        t = time.perf_counter()
        t0 = time.perf_counter()
        npk = 0
        for _ in range(N):
            pkts, _ = eng.frame(tf, scene)
            tf += 1 / 24
            seq = list(pkts)
            seq.insert(random.randint(0, len(pkts) - 1), Q)
            for p in seq:
                spin_until(t)
                w0 = time.perf_counter()
                d.write(p)
                npk += 1
                t = max(time.perf_counter(), w0 + sp / 1000)
            sent += 1
            got += sum(r.cmd == P.CMD_MODEL for r in d.drain())
        end = time.monotonic() + 0.5
        while time.monotonic() < end:
            r = d.read(20)
            if r and r.cmd == P.CMD_MODEL:
                got += 1
        el = time.perf_counter() - t0
        print(f"aralık {sp:4.1f} ms: {sent} sorgu, {got} cevap, kayıp {sent - got} (%{100 * (sent - got) / sent:.2f})  "
              f"gerçek {npk / el:5.1f} paket/sn", flush=True)
