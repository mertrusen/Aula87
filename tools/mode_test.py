"""Donanım efektini geçici olarak değiştirip sabit mavi kare testi yapar, sonunda eski ayarları geri yükler.

python tools/mode_test.py <efekt_id> [saniye]     (19 = Self-define, 20 = OFF; klavyeye kodu yazılır: 21, 0)
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from aula87.device import protocol as P  # noqa: E402
from aula87.device.blocks import SettingsBlock  # noqa: E402
from aula87.device.hw_effects import EFFECTS, code_name, name  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.layout import Layout  # noqa: E402

effect = int(sys.argv[1])
SEG = float(sys.argv[2]) if len(sys.argv) > 2 else 15
L = Layout.load()
frame = P.frame_packets(P.frame_groups({k.led: (0, 0x72, 0xB2) for k in L.keys}))

with Device() as d:
    original = d.read_settings()
    backup = ROOT / "data" / f"settings_backup_{time.strftime('%Y%m%d_%H%M%S')}.bin"
    backup.write_bytes(original)
    s = SettingsBlock(original)
    print(f"şu anki efekt: kod {s.effect} {code_name(s.effect)}  (yedek: {backup.name})", flush=True)
    try:
        s.effect = EFFECTS[effect].code
        d.write_block(P.CMD_SETTINGS_WRITE, s.to_bytes())
        print(f"efekt {effect} {name(effect)} yazıldı; 3 sn kendi hali görünüyor", flush=True)
        time.sleep(3)
        t0 = time.monotonic()
        for label, fps in (("saniyede 24 kare", 24), ("saniyede 4 kare", 4)):
            print(f"[{time.monotonic() - t0:5.1f} sn] sabit mavi, {label}", flush=True)
            end = time.monotonic() + SEG
            nxt = time.monotonic()
            while time.monotonic() < end:
                d.send_frame(frame)
                d.drain()
                nxt += 1 / fps
                time.sleep(max(0.0, nxt - time.monotonic()))
            print("   akış durdu, 3 sn bekleniyor", flush=True)
            time.sleep(3)
    finally:
        d.write_block(P.CMD_SETTINGS_WRITE, original)
        print(f"eski ayarlar geri yüklendi (kod {original[10]} {code_name(original[10])})", flush=True)
