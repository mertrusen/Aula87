"""Paket kaybı matrisi: sorgu konumu x kare biçimi x paket aralığı x kare sonu boşluğu, iç içe turlarla
(koşullar zamanla değişirse hepsini aynı oranda etkilesin). Cevap gecikmesini de ölçer.

  python tools/loss_matrix.py [tur] [tur_başına_sorgu]
"""
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device, sleep_until  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402

ROUNDS = int(sys.argv[1]) if len(sys.argv) > 1 else 4
PER = int(sys.argv[2]) if len(sys.argv) > 2 else 15
Q = P.query(P.CMD_MODEL)

# ad: (biçim, konum, aralık sn, kare sonu ek boşluk sn)
CONDS = {
    "düz   arası  7":       ("plain", "between", 0.007, 0.0),
    "dolu  arası  7":       ("fixed", "between", 0.007, 0.0),
    "düz   orta   7":       ("plain", "mid", 0.007, 0.0),
    "dolu  orta   7":       ("fixed", "mid", 0.007, 0.0),
    "düz   arası  7 +7":    ("plain", "between", 0.007, 0.007),
    "düz   arası  7 +14":   ("plain", "between", 0.007, 0.014),
    "düz   arası 10":       ("plain", "between", 0.010, 0.0),
    "düz   orta  10":       ("plain", "mid", 0.010, 0.0),
    "düz   orta  12":       ("plain", "mid", 0.012, 0.0),
}


class FW:
    spacing = 0.007
    source = None

    def set_frame(self, p):
        pass

    def wake(self):
        pass


eng = Engine(Layout.load(), FW(), EventBus())
scene = demo_scene("wave")
eng.set_scene(scene)
T0 = time.perf_counter()


def make_frame(fmt):
    pkts, q = eng.frame(time.perf_counter() - T0, scene)
    if fmt == "fixed" and pkts[0][4] & 0xF0 == 0x10:
        colors = {eng.leds[i]: tuple(int(c) for c in q[i]) for i in range(len(q))}
        pkts = P.frame_packets(P.frame_groups(colors), fixed_packets=len(pkts))
    return pkts


def clean_probe(d, quiet=0.03, wait=0.2) -> bool:
    sleep_until(d.last_write + quiet)
    d.drain()
    d.write(Q)
    end = time.perf_counter() + wait
    while time.perf_counter() < end:
        if any(r.cmd == P.CMD_MODEL for r in d.drain()):
            return True
        time.sleep(0.003)
    return False


def wait_awake(d):
    told = False
    while not clean_probe(d, wait=0.15):
        if not told:
            print("klavye cevap vermiyor (uykuda): bir tuşa basınca devam…", flush=True)
            told = True
        time.sleep(0.4)


stats = {k: {"sent": 0, "got": 0, "lat": []} for k in CONDS}


def run_block(d, name, n):
    fmt, pos, sp, tail = CONDS[name]
    d.min_gap = sp
    st = stats[name]
    out_t = None          # cevap beklenen sorgunun anı
    misses = 0
    sent = 0
    frames = 0

    def collect():
        nonlocal out_t, misses
        for r in d.drain():
            if r.cmd == P.CMD_MODEL and out_t is not None:
                st["got"] += 1
                st["lat"].append(time.perf_counter() - out_t)
                out_t = None
                misses = 0

    def probe():
        nonlocal out_t, misses, sent
        if out_t is not None:
            misses += 1
            if misses >= 5:
                misses = 0
                if not clean_probe(d):
                    print(f"  ({name}: klavye uyudu)", flush=True)
                    wait_awake(d)
        d.write(Q)
        out_t = time.perf_counter()
        st["sent"] += 1
        sent += 1

    while sent < n:
        pkts = make_frame(fmt)
        frames += 1
        do = frames % 2 == 0
        for i, p in enumerate(pkts):
            d.write(p)
            collect()
            if do and pos == "mid" and i == min(3, len(pkts) - 2):
                probe()
        if tail:
            sleep_until(d.last_write + tail)
            collect()
        if do and pos == "between":
            probe()
        collect()
    # son sorgunun cevabı için birkaç kare daha (aynı koşulda)
    for _ in range(3):
        for p in make_frame(fmt):
            d.write(p)
            collect()


with Device() as d:
    d.drain()
    wait_awake(d)
    t_start = time.monotonic()
    for rnd in range(ROUNDS):
        for name in CONDS:
            run_block(d, name, PER)
        print(f"tur {rnd + 1}/{ROUNDS} bitti ({time.monotonic() - t_start:.0f} sn)", flush=True)

print(f"\n{'koşul':22s} {'sorgu':>6s} {'kayıp':>6s} {'oran':>7s}   cevap gecikmesi ms (medyan / p90)")
for name, st in stats.items():
    s, g = st["sent"], st["got"]
    lat = np.array(st["lat"]) * 1000 if st["lat"] else np.array([np.nan])
    print(f"{name:22s} {s:6d} {s - g:6d} {100 * (s - g) / max(1, s):6.1f}%   "
          f"{np.median(lat):5.1f} / {np.percentile(lat, 90):5.1f}")
