"""Kabloyla bağlı F87'de tuş tuş ışık ve yan barlar: klavyeye bakarak çalıştırılır.

    .\\.venv\\Scripts\\python.exe tools\\wired_led_probe.py [saniye]          # iki görüntü sırayla (varsayılan 180 sn)
    .\\.venv\\Scripts\\python.exe tools\\wired_led_probe.py 60 --walk 102-125  # numaraları tek tek yakar (2 sn)

Yalnızca uygulamanın kablolu akışta zaten kullandığı tuş tuş renk raporu gönderilir (wired.direct_report); önce
rapor biçimi ve model sorulur, F87 değilse hiçbir şey gönderilmez. Görüntüler 4 sn'de bir değişir:
  1) tuşlar mavi, haritada tuşu olmayan bütün LED numaraları beyaz
  2) tuşlar sönük; 102-109 mavi, 110-117 turuncu, 118-125 sarı, 0-101 arasındaki boş numaralar beyaz
--split: 1) yalnız tuşlar mavi, boş numaralar sönük  2) tuşlar sönük, yalnız boş numaralar beyaz
Sonuç (2026-12-08, F87 Pro kablolu): tuşlar doğru; yan barlar hiçbir boş numarada değil, ok üstü bar kendi
efektinde kalıyor (PROTOCOL.md "Kablolu bağlantı").
Aula87 açıkken çalışmaz (ikisi birden klavyeye yazar): önce `python -m aula87 --quit`.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from aula87.device import wired  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.system.instance import SingleInstance  # noqa: E402

BLUE, ORANGE, YELLOW, WHITE = (0, 80, 255), (255, 110, 0), (255, 220, 0), (255, 255, 255)
PHASE = 4.0
FPS = 30


def open_keyboard() -> wired.WiredDevice | None:
    for d in wired.candidates():
        caps = wired.report_caps(d["path"])
        if not caps or not caps.ok:
            continue
        dev = wired.WiredDevice(d["path"])
        psd = dev.psd()
        if psd[5] in wired.MODELS:
            print(f"kablolu klavye: AULA {wired.MODELS[psd[5]]} (Psd {psd.hex(' ')})")
            return dev
        print(f"tanınmayan model (Psd {psd.hex(' ')}): hiçbir şey gönderilmedi")
        dev.close()
    return None


def span(text: str) -> list[int]:
    out: list[int] = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("seconds", nargs="?", type=float, default=180)
    ap.add_argument("--walk", help="bu numaraları tek tek beyaz yak, ör. 102-125 ya da 6,23,29")
    ap.add_argument("--split", action="store_true", help="1) yalnız tuşlar  2) yalnız boş numaralar")
    args = ap.parse_args()
    if SingleInstance().running():
        print("Aula87 açık: önce kapat (python -m aula87 --quit).")
        return 1
    used = {k.led for k in Layout.load().keys}
    free = [i for i in range(wired.LED_SLOTS) if i not in used]
    one = {**{i: BLUE for i in used}, **{i: WHITE for i in free}}
    two = {i: (BLUE if i < 110 else ORANGE if i < 118 else YELLOW) if i >= 102 else WHITE for i in free}
    if args.split:
        one, two = {i: BLUE for i in used}, {i: WHITE for i in free}
    dev = open_keyboard()
    if dev is None:
        print("kablolu F87 bulunamadı")
        return 1
    walk = span(args.walk) if args.walk else []
    end = time.monotonic() + args.seconds
    shown = None
    try:
        while time.monotonic() < end:
            t = time.monotonic()
            if walk:
                led = walk[int(t / 2.0) % len(walk)]
                frame, label = {led: WHITE}, f"LED {led}"
            else:
                first = int(t / PHASE) % 2 == 0
                frame, label = (one, "1: tuşlar mavi") if first else (two, "2: tuşlar sönük, barlar renkli")
            if label != shown:
                print(label, flush=True)
                shown = label
            dev.send_frame([wired.direct_report(frame)])
            time.sleep(1 / FPS)
    finally:
        dev.close()
    print("bitti: klavye bir saniye içinde kendi efektine döner.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
