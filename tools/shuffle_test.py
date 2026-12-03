"""Gizli titreme testi: klavye gözle sabit mavi görünür, ama her karede tuşlar paketlere farklı sırayla dağıtılır.

1. bölüm: eski kodlama (paket sonlarında boşluk, paket sayısı kareden kareye değişir) -> yan-sön görülüyordu
2. bölüm: yeni kodlama (her kare aynı sayıda, ağzına kadar dolu paket)
python tools/shuffle_test.py [saniye]
"""
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.layout import Layout  # noqa: E402

SEG = float(sys.argv[1]) if len(sys.argv) > 1 else 15
FPS = 24
BUDGET = int(333 * 0.85 / FPS)
L = Layout.load()
leds = [k.led for k in L.keys]
# 3 çok yakın mavi ton: gözle aynı, ama 3 ayrı grup -> tuşların hangi pakette olduğu her karede değişir
tones = [(0, 0x72, 0xB2), (0, 0x72, 0xB3), (0, 0x73, 0xB2)]


def old(groups):
    return P.frame_packets(groups, self_contained=True)


def new(groups):
    return P.frame_packets(groups, fixed_packets=BUDGET)


t0 = time.monotonic()
with Device() as d:
    for label, enc in (("1: ESKİ yöntem", old), ("2: YENİ yöntem", new)):
        print(f"[{time.monotonic() - t0:5.1f} sn] {label}", flush=True)
        end = time.monotonic() + SEG
        nxt = time.monotonic()
        n = 0
        while time.monotonic() < end:
            random.shuffle(leds)
            colors = {led: tones[i % 3] for i, led in enumerate(leds)}
            pkts = enc(P.frame_groups(colors))
            d.send_frame(pkts)
            d.drain()
            n += len(pkts)
            nxt += 1 / FPS
            time.sleep(max(0.0, nxt - time.monotonic()))
        print(f"   {n / SEG:.0f} paket/sn", flush=True)
        if enc is old:
            time.sleep(3)
print("bitti", flush=True)
