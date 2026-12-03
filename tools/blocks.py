"""Çok paketli yazma bloklarını (0x04 ayar, 0x09 renk) birleştirip adım adım farkını gösterir.

Kullanım: python blocks.py frames.txt
"""
import sys

rows = []
for line in open(sys.argv[1], encoding="utf-8-sig"):
    f = line.rstrip("\n").split(";")
    if len(f) < 9 or f[2] != "host":
        continue
    data = f[6] or f[7] or f[8]
    if not data:
        continue
    b = bytes.fromhex(data.replace(":", ""))
    if b[0] != 0x13 and 0x13 in b[:9]:
        b = b[b.index(0x13):]
    rows.append((float(f[1]), b))

def blocks(cmd):
    cur, start = {}, None
    for t, b in rows:
        if b[1] != cmd:
            continue
        total, idx, ln = b[2], b[3], b[4] & 0x0F if b[4] < 0x10 else b[4]
        ln = b[4]
        if idx == 0:
            cur, start = {}, t
        cur[idx] = b[5:5 + ln]
        if idx == total - 1 and len(cur) == total:
            yield start, b"".join(cur[i] for i in range(total))

single = {}
for t, b in rows:
    if b[1] not in (0x04, 0x09, 0x44):
        single.setdefault(b[1], []).append((t, b))
print("== Tek paketli komutlar")
for c, lst in single.items():
    for t, b in lst:
        print(f"{t:8.3f}  {b.hex(' ').upper()}")

if "--dump" in sys.argv:
    out = sys.argv[sys.argv.index("--dump") + 1]
    for cmd, fname in ((0x04, "settings_last.bin"), (0x09, "colors_last.bin")):
        last = None
        for _, blk in blocks(cmd):
            last = blk
        if last:
            open(f"{out}/{fname}", "wb").write(last)
            print(f"{fname}: {len(last)} byte yazıldı")
    sys.exit()

for cmd, name in ((0x04, "AYAR 0x04"), (0x09, "RENK 0x09")):
    print(f"\n== {name}")
    prev = None
    for t, blk in blocks(cmd):
        if prev is None:
            print(f"{t:8.3f}  ilk blok ({len(blk)} byte):")
            for i in range(0, len(blk), 16):
                print(f"          {i:3d}: {blk[i:i+16].hex(' ').upper()}")
        else:
            diffs = [(i, prev[i], blk[i]) for i in range(min(len(prev), len(blk))) if prev[i] != blk[i]]
            txt = ", ".join(f"[{i}] {a:02X}->{b:02X}" for i, a, b in diffs[:24]) or "aynı"
            more = f" (+{len(diffs) - 24})" if len(diffs) > 24 else ""
            print(f"{t:8.3f}  {txt}{more}")
        prev = blk
