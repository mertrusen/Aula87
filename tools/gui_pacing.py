"""Uygulamanın kendisi (pencere açık) gerçek klavyeye akarken kare zamanlaması. Başsız ölçümle (pacing_probe.py)
karşılaştırmak için: pencere ve arayüz süreci (çöp toplayıcı, GIL, WebView köprüsü) akışı geciktiriyor mu?
Uygulama koduna dokunmaz: Device.write'ı sarar, uygulama kapanınca (pencereden, tepsiden ya da --quit) analizi yazar.

python tools/gui_pacing.py      (etkin sahne neyse o akar; açık bir Aula87 varsa önce --quit)
"""
import logging
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.__main__ import main  # noqa: E402
from aula87.device import protocol as P  # noqa: E402
from aula87.device.transport import Device  # noqa: E402

log: list[tuple[float, int, int, int]] = []
events: list[tuple[float, str]] = []      # worker kayıtları (aralık değişimi, uyku, bağlantı özeti)
orig = Device.write


def write(self, pkt):
    orig(self, pkt)
    log.append((self._last_write, pkt[1], pkt[3], pkt[2]))


Device.write = write


class Grab(logging.Handler):
    def emit(self, rec):
        events.append((time.perf_counter(), rec.getMessage()))


logging.getLogger("aula87.device.worker").addHandler(Grab(logging.INFO))


def report() -> None:
    frames = [(t, n) for t, cmd, no, n in log if cmd == P.CMD_LIVE and no == 0]
    if len(frames) < 30:
        print("[zamanlama] yeterli kare yok", flush=True)
        return
    t0 = frames[0][0] + 3.0
    for t, msg in events:
        print(f"[worker] @{t - t0:6.1f} sn  {msg}")
    # sorgulu kare: paketlerinin hemen arkasından sorgu yazılmış kare (kendi aralığı bir paket uzun)
    probed = set()
    for i in range(1, len(log)):
        if log[i][1] != P.CMD_LIVE and log[i - 1][1] == P.CMD_LIVE:
            j = i - 1
            while j > 0 and log[j][2] != 0:
                j -= 1
            probed.add(log[j][0])
    starts = np.array([t for t, _ in frames])
    npk = np.array([n for _, n in frames])
    keep = starts >= t0                                   # açılışın ilk 3 sn'si hariç
    starts, npk = starts[keep], npk[keep]
    has_q = np.array([t in probed for t in starts])
    # paket aralığı: aynı karenin ardışık paketleri arası (5 sn'lik dilimlerde medyan)
    lt = np.array([x[0] for x in log])
    same = np.array([log[i][1] == P.CMD_LIVE and log[i][2] != 0 for i in range(len(log))])
    gaps = np.diff(lt)[same[1:]] * 1000
    gt = lt[1:][same[1:]] - starts[0]
    sl = [f"{np.median(gaps[(gt >= s) & (gt < s + 5)]):.2f}" for s in range(0, int(gt.max()) - 4, 5)
          if ((gt >= s) & (gt < s + 5)).any()]
    print("[zamanlama] paket aralığı (ms, 5 sn'lik dilimler):", " ".join(sl))
    fi = np.diff(starts) * 1000
    secs = starts[-1] - starts[0]
    # takılma: yerel medyana göre uzun aralık (paket aralığı değişince medyan da kayar, o takılma sayılmaz)
    local = np.array([np.median(fi[max(0, i - 10): i + 11]) for i in range(len(fi))])
    ratio = fi / local
    rel = starts - starts[0]
    print(f"[zamanlama] {len(starts)} kare, {secs:.0f} sn, {len(starts) / secs:.1f} kare/sn, paket/kare ort {npk.mean():.1f}")
    print(f"[zamanlama] kare aralığı (ms): medyan {np.median(fi):.1f}  p5 {np.percentile(fi, 5):.1f}  "
          f"p95 {np.percentile(fi, 95):.1f}  p99 {np.percentile(fi, 99):.1f}  max {fi.max():.1f}")
    print("[zamanlama] yerel medyandan uzun:",
          "  ".join(f"%{(k - 1) * 100:.0f}+ {int((ratio > k).sum())}" for k in (1.1, 1.25, 1.5, 2.0)), f"(toplam {len(fi)})")
    worst = np.argsort(ratio)[-8:][::-1]
    print("[zamanlama] en büyük takılmalar:",
          ", ".join(f"{fi[i]:.0f} ms (yerel {local[i]:.0f}) @{rel[i + 1]:.1f} sn" for i in worst))
    print("[zamanlama] saniye saniye kare/sn:", " ".join(str(x) for x in np.bincount(rel.astype(int))))
    q = has_q[:-1]
    if q.any() and (~q).any():
        print(f"[zamanlama] sorgulu karenin aralığı medyan {np.median(fi[q]):.1f} ms ({int(q.sum())} kare), "
              f"sorgusuz {np.median(fi[~q]):.1f} ms ({int((~q).sum())} kare)", flush=True)


code = 1
try:
    code = main([])
finally:
    report()
sys.exit(code)
