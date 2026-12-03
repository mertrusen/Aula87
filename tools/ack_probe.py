"""0x88 kare paketlerine klavye cevap (echo/ack) veriyor mu? Paketleri yavaş gönderip gelen her şeyi yazar."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.layout import Layout  # noqa: E402

L = Layout.load()
blue = {k.led: (0, 0x72, 0xB2) for k in L.keys}
for i, k in enumerate(L.keys):
    if i % 3 == 0:
        blue[k.led] = (0xE6, 0x9F, 0x00)
pkts = P.frame_packets(P.frame_groups(blue))
print(f"kare: {len(pkts)} paket")
with Device() as d:
    d.drain()
    for rnd in range(3):
        for p in pkts:
            t = time.perf_counter()
            d.write(p)
            got = []
            end = t + 0.06
            while time.perf_counter() < end:
                r = d.read(5)
                if r:
                    got.append((round((time.perf_counter() - t) * 1000, 1), r.raw.hex(" ")))
            print(f"TX {p[3]:2d}/{p[2]}  ->  {got if got else 'cevap yok'}")
        print("---")
