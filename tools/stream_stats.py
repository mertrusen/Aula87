"""Bir USB kaydındaki 0x88 canlı kare akışının istatistikleri (resmi uygulama referansı için).
python tools/stream_stats.py captures/<ad>/frames.txt
"""
import sys
from collections import Counter

import numpy as np

rows = []
for line in open(sys.argv[1], encoding="utf-8-sig"):
    f = line.rstrip("\n").split(";")
    if len(f) < 9:
        continue
    _, t, src, dst, ttype, ep, capdata, frag, hiddata = f[:9]
    data = capdata or frag or hiddata
    if not data:
        continue
    b = bytes.fromhex(data.replace(":", ""))
    d = "TX" if src == "host" else ("RX" if ep == "0x82" else None)
    if d is None:
        continue
    if d == "TX" and 0x13 in b[:9] and b[0] != 0x13:
        b = b[b.index(0x13):]
    rows.append((float(t), d, b))

cmds = Counter((d, b[1]) for _, d, b in rows if len(b) > 1)
print("komutlar:", {f"{d} 0x{c:02X}": n for (d, c), n in sorted(cmds.items())})

live = [(t, b) for t, d, b in rows if d == "TX" and b[1] == 0x88 and (b[4] >> 4) == 1]
print(f"0x88 mod 0x10 paket: {len(live)}")
ts = np.array([t for t, _ in live])
gaps = np.diff(ts) * 1000
print(f"paketler arası (ms): medyan {np.median(gaps):.1f}  p10 {np.percentile(gaps, 10):.1f}  "
      f"p90 {np.percentile(gaps, 90):.1f}  min {gaps.min():.1f}")

# kareler: index 0 ile başlayan diziler
frames, cur = [], []
for t, b in live:
    if b[3] == 0 and cur:
        frames.append(cur)
        cur = []
    cur.append((t, b))
if cur:
    frames.append(cur)
starts = np.array([fr[0][0] for fr in frames])
fi = np.diff(starts) * 1000
print(f"kare sayısı {len(frames)}  kare aralığı (ms): medyan {np.median(fi):.1f}  p10 {np.percentile(fi, 10):.1f}  "
      f"p90 {np.percentile(fi, 90):.1f}")
print("kare başına paket:", dict(sorted(Counter(len(fr) for fr in frames).items())))
bad = sum(1 for fr in frames if [b[3] for _, b in fr] != list(range(fr[0][1][2])))
print(f"eksik/sırasız kare: {bad}")
mid_partial = sum(1 for fr in frames for _, b in fr[:-1] if (b[4] & 0x0F) != 14)
print(f"son paket dışında kısa paket: {mid_partial}")
last_len = Counter(fr[-1][1][4] & 0x0F for fr in frames)
print("son paket uzunluğu:", dict(sorted(last_len.items())))
# kare içi süre
dur = np.array([(fr[-1][0] - fr[0][0]) * 1000 for fr in frames if len(fr) > 1])
print(f"kare gönderme süresi (ms): medyan {np.median(dur):.1f}")

# renk/tuş sayısı
def parse(fr):
    stream = [x for _, b in fr for x in b[5:5 + (b[4] & 0x0F)]]
    items, i = [], 0
    while i + 4 <= len(stream):
        rgb, n = tuple(stream[i:i + 3]), stream[i + 3]
        if n == 0:
            break
        items.append((rgb, stream[i + 4:i + 4 + n]))
        i += 4 + n
    return items

nc = [len(parse(fr)) for fr in frames]
nk = [sum(len(l) for _, l in parse(fr)) for fr in frames]
print(f"renk/kare: medyan {np.median(nc):.0f} max {max(nc)}   tuş/kare: medyan {np.median(nk):.0f} max {max(nk)}")
# zaman dilimlerine göre (efekt değişimleri)
print("\nzaman çizelgesi (5 sn dilimler): kare/sn, paket/sn")
t0 = ts[0]
for s in np.arange(0, ts[-1] - t0 + 5, 5):
    m = (starts >= t0 + s) & (starts < t0 + s + 5)
    p = (ts >= t0 + s) & (ts < t0 + s + 5)
    print(f"  {s:4.0f}-{s + 5:3.0f} sn: {m.sum() / 5:5.1f} kare/sn  {p.sum() / 5:6.1f} paket/sn")
other = [(t, b) for t, d, b in rows if not (d == "TX" and b[1] == 0x88 and (b[4] >> 4) == 1)]
print("\n0x88/0x10 dışındaki paketler:")
for t, b in other:
    print(f"  {t:8.3f} {'TX' if b else ''} {b.hex(' ').upper()}")
