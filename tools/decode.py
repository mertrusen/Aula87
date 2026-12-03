"""tshark frames.txt dökümünü okunur zaman çizelgesine çevirir.

Kullanım: python decode.py frames.txt [--all]
Varsayılan: sadece komut kanalı (host -> ep0 SET_REPORT ve ep 0x82 cevapları).
Art arda gelen birebir aynı paketler tek satıra katlanır.
"""
import sys

path = sys.argv[1]
show_all = "--all" in sys.argv

rows = []
for line in open(path, encoding="utf-8-sig"):
    f = line.rstrip("\n").split(";")
    if len(f) < 9:
        continue
    num, t, src, dst, ttype, ep, capdata, frag, hiddata = f[:9]
    data = capdata or frag or hiddata
    if not data:
        continue
    if src == "host":
        d = "TX"
    elif ep == "0x82":
        d = "RX"
    elif show_all:
        d = f"in{ep}"
    else:
        continue
    b = bytes.fromhex(data.replace(":", ""))
    # SET_REPORT öneki varsa 0x13'ten başlat
    if d == "TX" and 0x13 in b[:9] and b[0] != 0x13:
        b = b[b.index(0x13):]
    rows.append((float(t), d, b))

prev, count, t0 = None, 0, None
def flush():
    if prev is not None:
        t, d, b = prev
        rep = f"  x{count}" if count > 1 else ""
        print(f"{t:8.3f} {d} {b.hex(' ').upper()}{rep}")

last_t = None
for r in rows:
    if last_t is not None and r[0] - last_t > 2.0:
        flush(); prev, count = None, 0
        print(f"--------- boşluk {r[0] - last_t:.1f} sn ---------")
    if prev and prev[1] == r[1] and prev[2] == r[2]:
        count += 1
    else:
        flush()
        prev, count = r, 1
    last_t = r[0]
flush()
