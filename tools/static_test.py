"""Sabit kare testi: tüm klavye aynı mavi, hiç hareket yok. Farklı gönderim hızlarında; her yanıp sönme bir kayıp.
Bölümler arasında 3 sn duraklama (klavye kendi donanım rengine döner).

python tools/static_test.py [saniye]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.layout import Layout  # noqa: E402

SEG = float(sys.argv[1]) if len(sys.argv) > 1 else 15
L = Layout.load()
frame = P.frame_packets(P.frame_groups({k.led: (0, 0x72, 0xB2) for k in L.keys}))
SEGMENTS = [("1: saniyede 24 kare", 24), ("2: saniyede 10 kare", 10), ("3: saniyede 4 kare", 4)]

print(f"kare = {len(frame)} paket", flush=True)
t0 = time.monotonic()
with Device() as d:
    for name, fps in SEGMENTS:
        print(f"[{time.monotonic() - t0:5.1f} sn] {name}  ({len(frame) * fps} paket/sn)", flush=True)
        end = time.monotonic() + SEG
        nxt = time.monotonic()
        while time.monotonic() < end:
            d.send_frame(frame)
            d.drain()
            nxt += 1 / fps
            time.sleep(max(0.0, nxt - time.monotonic()))
        time.sleep(3)
print("bitti", flush=True)
