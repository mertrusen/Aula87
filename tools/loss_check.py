"""Gerçek klavyede paket kaybı kontrolü: akış içine model sorgusu (0x05) koyup cevapları sayar.
Klavye cevap vermiyorsa (uyku) önce uyanmasını bekler; ölçüm sırasında uyursa o turu baştan alır.

  python tools/loss_check.py [sorgu_sayısı]

Turlar:
  kareler arası 7 ms  : worker'ın hat bekçisinin sorguyu koyduğu yer (son paketten sonra, sonraki kareden önce)
  kare ortası 7 ms    : sorgu karenin içinde, kare paketleriyle aynı koşulda (kare paketleri için ölçü)
  kare ortası 4 ms    : kontrol turu, kayıp görünmeli (yöntem kaybı yakalıyor mu?)
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import demo_scene  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device, sleep_until  # noqa: E402
from aula87.events import EventBus  # noqa: E402
from aula87.layout import Layout  # noqa: E402
from aula87.lighting.engine import Engine  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 150
Q = P.query(P.CMD_MODEL)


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


def wait_awake(d, timeout=900) -> bool:
    told = False
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if clean_probe(d, wait=0.15):
            if told:
                print("klavye uyandı", flush=True)
                time.sleep(0.3)
            return True
        if not told:
            print("klavye cevap vermiyor (uykuda): bir tuşa basınca ölçüm başlayacak…", flush=True)
            told = True
        time.sleep(0.4)
    return False


class Asleep(Exception):
    pass


def run_once(d, spacing, pos, n):
    d.min_gap = spacing
    sent = got = 0
    outstanding = False
    miss_run = 0
    frames = 0

    def collect():
        nonlocal got, outstanding, miss_run
        for r in d.drain():
            if r.cmd == P.CMD_MODEL and outstanding:
                got += 1
                outstanding = False
                miss_run = 0

    def probe():
        nonlocal sent, outstanding, miss_run
        if outstanding:
            miss_run += 1
            if miss_run >= 4 and not clean_probe(d):
                raise Asleep
            if miss_run >= 4:
                miss_run = 0
        d.write(Q)
        sent += 1
        outstanding = True

    while sent < n:
        pkts, _ = eng.frame(time.perf_counter() - T0, scene)
        frames += 1
        do = frames % 3 == 0
        for i, p in enumerate(pkts):
            d.write(p)
            collect()
            if do and pos == "mid" and i == min(3, len(pkts) - 2):
                probe()
        if do and pos == "between":
            probe()
        collect()
    end = time.perf_counter() + 0.4
    while time.perf_counter() < end:
        for p in eng.frame(time.perf_counter() - T0, scene)[0]:
            d.write(p)
            collect()
    return sent, got


def run(d, name, spacing, pos, n):
    while True:
        try:
            sent, got = run_once(d, spacing, pos, n)
            break
        except Asleep:
            print(f"  ({name}: klavye ölçüm sırasında uyudu, tur baştan)", flush=True)
            if not wait_awake(d):
                return
    print(f"{name:22s} {sent} sorgu, {got} cevap, kayıp {sent - got} (%{100 * (sent - got) / sent:.1f})", flush=True)


with Device() as d:
    d.drain()
    if not wait_awake(d):
        sys.exit("klavye 15 dk içinde uyanmadı")
    run(d, "kareler arası 7 ms", 0.007, "between", N)
    run(d, "kare ortası 7 ms", 0.007, "mid", N)
    run(d, "kare ortası 4 ms", 0.004, "mid", max(30, N // 3))
print("bitti")
