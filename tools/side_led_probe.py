"""Yan barlar ve ok tuşlarının üstündeki bar hangi LED numarasında? Klavyeye bakarak çalıştırılır.

    .\\.venv\\Scripts\\python.exe tools\\side_led_probe.py            # boş numaraları sırayla dener
    .\\.venv\\Scripts\\python.exe tools\\side_led_probe.py --only 105  # tek numara

Tuş tuş renk komutu (0x88, mod 0x10, PROTOCOL.md) zaten kullanılıyor; burada yalnızca haritada tuşu olmayan LED
numaraları (0..125 arası, 6 x 21 matris) beyaz yakılır. Yeni bir komut gönderilmez. Her numara 2,5 sn yanar,
referans olarak Esc mavi yanar. Bir yan bar ya da ok üstü bar yanarsa ekrandaki numarayı not et.

Aula87 açıkken çalışmaz (ikisi birden klavyeye yazar): önce `python -m aula87 --quit`.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.system.instance import SingleInstance  # noqa: E402

SLOTS = 126            # 6 x 21 matris; kablolu protokolde de 126 LED yuvası var
HOLD = 2.5
FPS = 20


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", type=int, help="yalnızca bu LED numarası")
    args = ap.parse_args()
    if SingleInstance().running():
        print("Aula87 açık: önce kapat (python -m aula87 --quit).")
        return 1
    layout = Layout.load()
    used = {k.led for k in layout.keys}
    esc = next(k.led for k in layout.keys if k.id == "Escape")
    todo = [args.only] if args.only is not None else [i for i in range(SLOTS) if i not in used]
    if any(not 0 <= i < SLOTS for i in todo):
        print(f"LED numarası 0..{SLOTS - 1} arasında olmalı.")
        return 2
    print(f"{len(todo)} numara denenecek, her biri {HOLD} sn. Esc mavi yanıyorsa akış çalışıyor demek.")
    with Device() as dev:
        for led in todo:
            print(f"LED {led:3d} yanıyor", flush=True)
            colors = {esc: (0, 60, 255), led: (255, 255, 255)}
            pkts = P.aligned_packets(P.frame_groups(colors))     # motorun kayba dayanıklı biçimi
            end = time.monotonic() + HOLD
            while time.monotonic() < end:
                dev.send_frame(pkts)
                dev.drain()
                time.sleep(1 / FPS)
    print("bitti: klavye birkaç saniye içinde kendi efektine döner.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
