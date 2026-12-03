"""AULA F87 (2.4 GHz dongle 3554:FA09) test aracı.

Protokol: OpenRGB #5166 (AULA F99, aynı dongle).
20 byte paket: [0]=0x13 [1]=komut [2]=toplam paket [3]=paket no [4]=mod|uzunluk
[5..18]=veri [19]=ilk 19 byte toplamı & 0xFF.

Kullanım:
  python f87.py list            -> dongle'ın HID kanallarını listeler (sadece okuma)
  python f87.py model           -> model ID sorar (klavyede bir şey değiştirmez)
  python f87.py color FF0000    -> tüm klavyeyi tek renge boyar (mod 0x20)

Firmware / flash / reset komutu YOK ve eklenmeyecek.
"""
import sys
import time

import hid

VID, PID = 0x3554, 0xFA09
VENDOR_USAGE_PAGE = 0xFF02  # F99'da üretici komut kanalı


def hx(b):
    return " ".join(f"{x:02X}" for x in b)


def make_packet(cmd, payload=b"", mode_len=0x00, total=1, index=0):
    p = [0x13, cmd, total, index, mode_len] + list(payload)
    p = (p + [0] * 19)[:19]
    p.append(sum(p) & 0xFF)
    return p


def interfaces():
    return list(hid.enumerate(VID, PID))


def cmd_list():
    devs = interfaces()
    if not devs:
        print(f"{VID:04X}:{PID:04X} bulunamadı. Dongle takılı mı?")
        return
    for d in devs:
        print(
            f"up=0x{d['usage_page']:04X} u=0x{d['usage']:04X} if={d['interface_number']} "
            f"| {d['manufacturer_string']} | {d['product_string']}\n"
            f"    {d['path'].decode(errors='replace')}"
        )


def vendor_channels():
    devs = [d for d in interfaces() if d["usage_page"] >= 0xFF00]
    devs.sort(key=lambda d: d["usage_page"] != VENDOR_USAGE_PAGE)
    return devs


def read_replies(dev, seconds=1.0):
    out, end = [], time.time() + seconds
    while time.time() < end:
        r = dev.read(64, 100)
        if r:
            out.append(r)
    return out


# Paket gönderme yolları: hangisinin tuttuğunu bilmiyoruz, sırayla deneriz.
METHODS = {
    "out":       lambda dev, p: dev.write(p),
    "out+id0":   lambda dev, p: dev.write([0x00] + p),
    "feat":      lambda dev, p: dev.send_feature_report(p),
    "feat+id0":  lambda dev, p: dev.send_feature_report([0x00] + p),
}


def send(pkt, label, want_reply=True):
    chans = vendor_channels()
    if not chans:
        print("Üretici kanalı (usage_page 0xFFxx) yok.")
        return None
    print(f"TX ({label}): {hx(pkt)}")
    for d in chans:
        tag = f"up=0x{d['usage_page']:04X} u=0x{d['usage']:04X}"
        dev = hid.device()
        try:
            dev.open_path(d["path"])
        except Exception as e:
            print(f"  [{tag}] açılamadı: {e}")
            continue
        try:
            for name, fn in METHODS.items():
                try:
                    n = fn(dev, pkt)
                except Exception as e:
                    print(f"  [{tag}] {name}: hata ({e})")
                    continue
                if n is None or n <= 0:
                    print(f"  [{tag}] {name}: {n}")
                    continue
                print(f"  [{tag}] {name}: gönderildi ({n} byte)")
                replies = read_replies(dev, 1.0 if want_reply else 0.4)
                for r in replies:
                    print(f"     RX: {hx(r)}")
                if replies or not want_reply:
                    return d, name, replies
                print(f"  [{tag}] {name}: cevap yok, sonraki yol")
        finally:
            dev.close()
    return None


def cmd_model():
    res = send(make_packet(0x05), "model ID sor")
    if not res:
        print("Cevap gelmedi.")
        return
    _, method, replies = res
    for r in replies:
        off = 0 if r[0] == 0x13 else (1 if len(r) > 1 and r[1] == 0x13 else None)
        if off is None or len(r) < off + 11 or r[off + 1] != 0x05:
            continue
        mid = r[off + 10]
        names = {0xA4: "F99", 0xCD: "F75"}
        print(f">>> MODEL ID = 0x{mid:02X} {names.get(mid, '(yeni: F87 olabilir)')}  [yol: {method}]")


def cmd_color(hexrgb):
    rgb = bytes.fromhex(hexrgb)
    assert len(rgb) == 3, "renk RRGGBB olmalı"
    send(make_packet(0x88, rgb, mode_len=0x23), f"tek renk {hexrgb}", want_reply=False)


# ---------------------------------------------------------------------------
# Kalıcı ayarlar: resmi uygulamanın kullandığı blok komutları (capture app1)
#   0x44 ayar bloğunu oku (128 byte, 10 paket)    0x04 ayar bloğunu yaz
#   0x09 renk bloğunu yaz (512 byte, 37 paket)
# Ayar bloğu: [10]=efekt, [56+2*efekt]=parlaklık 0-4, [57+2*efekt]=hız<<4 | renk modu
# Renk bloğu: [21..23]=Fixed_on rengi (RGB)
# Bunlar klavyenin hafızasına yazılıyor: sürekli/yüksek hızda gönderme, sadece değişince.
# ---------------------------------------------------------------------------
import os

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
EFFECTS = ["?", "Fixed_on", "Respire", "Rainbow", "Flash_away", "Raindrops", "Ripples_shining",
           "Stars_twinkle", "Retro_snake", "Neon_stream", "Reaction", "Sine_wave",
           "Rotating_windmill", "Colorful_waterfall", "Blossoming", "Self-define", "OFF"]


def open_cmd():
    dev = hid.device()
    dev.open_path(vendor_channels()[0]["path"])
    return dev


def raw_packet(cmd, total, index, chunk):
    p = [0x13, cmd, total, index, len(chunk)] + list(chunk)
    p = (p + [0] * 19)[:19]
    p.append(sum(p) & 0xFF)
    return p


def wait_for(dev, cmd, index, timeout=0.5):
    end = time.time() + timeout
    while time.time() < end:
        r = dev.read(64, 50)
        if r and r[0] == 0x13 and r[1] == cmd and r[3] == index:
            return r
    return None


def read_settings(dev):
    dev.write(make_packet(0x44))
    parts, total, end = {}, None, time.time() + 1.0
    while time.time() < end and (total is None or len(parts) < total):
        r = dev.read(64, 50)
        if r and r[0] == 0x13 and r[1] == 0x44:
            total = r[2]
            parts[r[3]] = bytes(r[5:5 + r[4]])
    if total is None or len(parts) < total:
        raise RuntimeError("ayar bloğu okunamadı")
    return bytearray(b"".join(parts[i] for i in range(total)))


def write_block(dev, cmd, block):
    chunks = [block[i:i + 14] for i in range(0, len(block), 14)]
    for i, ch in enumerate(chunks):
        dev.write(raw_packet(cmd, len(chunks), i, ch))
        if not wait_for(dev, cmd, i):
            raise RuntimeError(f"komut 0x{cmd:02X} paket {i}: onay gelmedi")


def cmd_settings():
    dev = open_cmd()
    try:
        s = read_settings(dev)
    finally:
        dev.close()
    eff = s[10]
    print(f"efekt     : {eff} {EFFECTS[eff] if eff < len(EFFECTS) else '?'}")
    b, sc = s[56 + 2 * eff], s[57 + 2 * eff]
    print(f"parlaklık : {b}   hız: {sc >> 4}   renk modu: {sc & 0x0F}")
    for i in range(0, len(s), 16):
        print(f"  {i:3d}: {s[i:i+16].hex(' ').upper()}")


def cmd_effect(eff, bright=None, speed=None):
    dev = open_cmd()
    try:
        s = read_settings(dev)
        s[10] = eff
        if bright is not None:
            s[56 + 2 * eff] = bright
        if speed is not None:
            s[57 + 2 * eff] = (speed << 4) | (s[57 + 2 * eff] & 0x0F)
        write_block(dev, 0x04, bytes(s))
    finally:
        dev.close()
    print(f"efekt {eff} {EFFECTS[eff]} yazıldı (parlaklık={s[56 + 2 * eff]}, hız={s[57 + 2 * eff] >> 4})")


def cmd_fixed(hexrgb, bright=None):
    rgb = bytes.fromhex(hexrgb)
    colors = bytearray(open(os.path.join(DATA, "colors_last.bin"), "rb").read())
    colors[21:24] = rgb
    dev = open_cmd()
    try:
        s = read_settings(dev)
        s[10] = 1
        s[57 + 2] &= 0xF0  # renk modu 0 = seçilen renk
        if bright is not None:
            s[56 + 2] = bright
        write_block(dev, 0x04, bytes(s))
        write_block(dev, 0x09, bytes(colors))
    finally:
        dev.close()
    open(os.path.join(DATA, "colors_last.bin"), "wb").write(colors)
    print(f"Fixed_on {hexrgb} yazıldı (kalıcı)")


def keys_packets(groups):
    """groups: [(rgb_bytes, [led, ...]), ...] -> 0x88 mod 0x10 paketleri (OpenRGB #5166 düzeni).
    Veri akışı: R G B adet led1 led2 ... (gruplar art arda), 14 byte'lık paketlere bölünür."""
    stream = []
    for rgb, leds in groups:
        stream += list(rgb) + [len(leds)] + list(leds)
    chunks = [stream[i:i + 14] for i in range(0, len(stream), 14)] or [[]]
    return [make_packet(0x88, bytes(ch), mode_len=0x10 | len(ch), total=len(chunks), index=i)
            for i, ch in enumerate(chunks)]


def cmd_keys(specs, seconds=0.0, hz=10.0):
    """specs: 'RRGGBB:led,led,...' listesi. seconds>0 ise o süre boyunca tekrar gönderir."""
    groups = []
    for s in specs:
        c, leds = s.split(":")
        groups.append((bytes.fromhex(c), [int(x) for x in leds.split(",")]))
    pkts = keys_packets(groups)
    for p in pkts:
        print(f"TX: {hx(p)}")
    dev = open_cmd()
    dev.set_nonblocking(1)
    sent, end = 0, time.time() + seconds
    try:
        while True:
            for p in pkts:
                dev.write(p)
                time.sleep(0.01)
            sent += 1
            while dev.read(64):
                pass
            if time.time() >= end:
                break
            time.sleep(1.0 / hz)
    finally:
        dev.close()
    print(f"{sent} kez gönderildi")


def cmd_hold(hexrgb, seconds=10.0, hz=10.0):
    """Rengi sürekli yeniden gönderir (efekt modu ezmesin diye)."""
    rgb = bytes.fromhex(hexrgb)
    pkt = make_packet(0x88, rgb, mode_len=0x23)
    d = vendor_channels()[0]
    dev = hid.device()
    dev.open_path(d["path"])
    dev.set_nonblocking(1)
    sent, end = 0, time.time() + seconds
    try:
        while time.time() < end:
            dev.write(pkt)
            sent += 1
            while dev.read(64):  # gelen cevapları boşalt
                pass
            time.sleep(1.0 / hz)
    finally:
        dev.close()
    print(f"{hexrgb} {seconds:.0f} sn boyunca {sent} kez gönderildi ({hz:.0f} Hz)")


if __name__ == "__main__":
    a = sys.argv[1:] or ["list"]
    if a[0] == "hold" and len(a) >= 2:
        cmd_hold(a[1], float(a[2]) if len(a) > 2 else 10.0, float(a[3]) if len(a) > 3 else 10.0)
        sys.exit()
    if a[0] == "list":
        cmd_list()
    elif a[0] == "model":
        cmd_model()
    elif a[0] == "color" and len(a) == 2:
        cmd_color(a[1])
    elif a[0] == "keys" and len(a) >= 2:
        secs = 0.0
        if "--hold" in a:
            i = a.index("--hold")
            secs = float(a[i + 1])
            a = a[:i] + a[i + 2:]
        cmd_keys(a[1:], secs)
    elif a[0] == "settings":
        cmd_settings()
    elif a[0] == "effect" and len(a) >= 2:
        cmd_effect(int(a[1]), *(int(x) for x in a[2:4]))
    elif a[0] == "fixed" and len(a) >= 2:
        cmd_fixed(a[1], int(a[2]) if len(a) > 2 else None)
    else:
        print(__doc__)
