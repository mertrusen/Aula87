"""Kayıp sınırını hassas ölçer ve mekanizmayı ayırır.

A) iki sorgu art arda (aralık S): ilki ikinci tarafından eziliyor mu? (tek kutulu alıcı tamponu)
B) sürekli akış (kareler arası boşluksuz) içinde sorgu, aralık S
python tools/loss_probe2.py [tekrar]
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

N = int(sys.argv[1]) if len(sys.argv) > 1 else 150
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


def count_replies(d, wait=0.0):
    n = 0
    for r in d.drain():
        n += r.cmd == P.CMD_MODEL
    if wait:
        end = time.monotonic() + wait
        while time.monotonic() < end:
            r = d.read(20)
            if r and r.cmd == P.CMD_MODEL:
                n += 1
    return n


def pair_test(d, spacing_ms, n):
    got = 0
    for _ in range(n):
        t = time.perf_counter()
        d.write(Q)
        spin_until(t + spacing_ms / 1000)
        d.write(Q)
        spin_until(time.perf_counter() + 0.025)
        got += count_replies(d)
    got += count_replies(d, 0.4)
    return 2 * n, got


def stream_test(d, eng, scene, spacing_ms, n):
    """Kesintisiz akış: kare paketleri aralıksız (S ms) sürer, her karede rastgele yerde bir sorgu."""
    sent = got = 0
    tf = 0.0
    t = time.perf_counter()
    for _ in range(n):
        pkts, _ = eng.frame(tf, scene)
        tf += 1 / 24
        seq = list(pkts)
        seq.insert(random.randint(0, len(pkts) - 1), Q)   # her zaman arkasından paket gelsin
        for p in seq:
            spin_until(t)
            w0 = time.perf_counter()
            d.write(p)
            t = max(time.perf_counter(), w0 + spacing_ms / 1000)
        sent += 1
        got += count_replies(d)
    got += count_replies(d, 0.5)
    return sent, got


eng = Engine(Layout.load(), FakeWorker(), EventBus(), fps=24)
scene = demo_scene("wave")
eng.set_scene(scene)
with Device() as d:
    d.drain()
    print("A) iki sorgu art arda", flush=True)
    for sp in (0, 2, 3, 4, 5, 6, 8):
        s, g = pair_test(d, sp, N // 2)
        print(f"   aralık {sp:2d} ms: {s} sorgu, {g} cevap, kayıp %{100 * (1 - g / s):5.1f}", flush=True)
    print("B) kesintisiz akış içinde sorgu", flush=True)
    for sp in (5, 5.5, 6, 6.5, 7, 8, 10):
        s, g = stream_test(d, eng, scene, sp, N)
        print(f"   aralık {sp:4.1f} ms ({1000 / sp:4.0f} paket/sn): {s} sorgu, {g} cevap, kayıp %{100 * (1 - g / s):5.1f}",
              flush=True)
print("bitti")
