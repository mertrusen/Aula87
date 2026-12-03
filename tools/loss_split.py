"""Kaybolan ne: klavyeye giden sorgu mu, klavyeden dönen cevap mı?

Her 0x05 sorgusuna klavye iki rapor döndürüyor: 0x05 cevabı ve hemen ardından 0x0A durum paketi.
  hiçbiri gelmedi  -> sorgu klavyeye ulaşmadı (aşağı yönde kayıp: kare paketleri de aynı yolda kaybolur)
  sadece 0x0A      -> sorgu ulaştı, 0x05 cevabı yukarı yönde kayboldu (kare paketleri için sorun değil)
python tools/loss_split.py [sorgu_sayısı] [aralık_ms...]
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

N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
SPACINGS = [float(x) / 1000 for x in sys.argv[2:]] or [0.007]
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


def clean_probe(d, wait=0.2) -> bool:
    sleep_until(d.last_write + 0.03)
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


def run(d, spacing, pos, n):
    d.min_gap = spacing
    res = {"ikisi": 0, "sadece 0A": 0, "sadece 05": 0, "hiçbiri": 0}
    cur = None            # [05 geldi, 0A geldi]
    sent = frames = 0
    other = 0

    def collect():
        nonlocal other
        for r in d.drain():
            if cur is None:
                other += 1
            elif r.cmd == P.CMD_MODEL:
                cur[0] = True
            elif r.cmd == P.CMD_STATUS:
                cur[1] = True
            else:
                other += 1

    def close():
        nonlocal cur
        if cur is not None:
            key = {(True, True): "ikisi", (False, True): "sadece 0A", (True, False): "sadece 05",
                   (False, False): "hiçbiri"}[tuple(cur)]
            res[key] += 1
        cur = None

    def probe():
        nonlocal cur, sent
        close()
        d.write(Q)
        cur = [False, False]
        sent += 1

    while sent < n:
        pkts, _ = eng.frame(time.perf_counter() - T0, scene)
        frames += 1
        do = frames % 2 == 0
        for i, p in enumerate(pkts):
            d.write(p)
            collect()
            if do and pos == "orta" and i == min(3, len(pkts) - 2):
                probe()
        if do and pos == "arası":
            probe()
        collect()
    for _ in range(3):
        for p in eng.frame(time.perf_counter() - T0, scene)[0]:
            d.write(p)
            collect()
    close()
    down = res["hiçbiri"]
    print(f"{spacing * 1000:4.1f} ms  {pos:5s}: {n} sorgu | ikisi {res['ikisi']}, sadece 0x0A {res['sadece 0A']}, "
          f"sadece 0x05 {res['sadece 05']}, hiçbiri {down}  -> aşağı yönde kayıp %{100 * down / n:.1f}"
          + (f"  (başka rapor {other})" if other else ""), flush=True)
    return down


with Device() as d:
    d.drain()
    wait_awake(d)
    for sp in SPACINGS:
        for pos in ("arası", "orta"):
            run(d, sp, pos, N)
