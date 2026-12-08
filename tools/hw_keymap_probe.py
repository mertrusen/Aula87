"""Klavyenin hafızasındaki tuş haritasını (0x01) ve makroları (0x03) dener. Aula87 kapalıyken çalıştır.

    .\\.venv\\Scripts\\python.exe tools\\hw_keymap_probe.py [saniye] [kaynak=hedef ...]
        atamaları yazar, klavyeden gelen tuşları gösterir, sonunda fabrika tablosunu geri yazar
        (varsayılan: 25 sn, CapsLock=Escape)
    .\\.venv\\Scripts\\python.exe tools\\hw_keymap_probe.py --macro [saniye] [tuş] [kaynak=hedef ...]
        tuşa deneme makrosu yazar (Sol Shift, Sağ Shift, 1 sn bekle, Sol Shift; 2 kez), basınca gelen olayları ve
        aralarındaki süreyi gösterir; sonunda fabrika tablosu (varsayılan: 60 sn, ScrollLock)
    .\\.venv\\Scripts\\python.exe tools\\hw_keymap_probe.py --factory
        üç katmanı fabrika haline döndürür: Default (klavye haritasından), FN1 (data/keymap_fn1_factory.bin,
        KB.ini [FN1]), FN2 (boş)
    --wait=N: klavye uyuyorsa uyanmasını N sn bekler (varsayılan 120)
    --wired: USB kablosuyla bağlı klavyeye yazar (aynı bloklar, kablolu zarf; --factory kabloda yalnız Default)

Tuşlar Raw Input'tan, yalnızca AULA alıcısından (kanca yok, yazmaya dokunmaz). Deneme makrosu yalnız Shift'e basar:
öndeki pencereye bir şey yazmaz.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from aula87.device import hwmacro, wired  # noqa: E402
from aula87.device.keytable import LAYER_FN1, LAYER_FN2, KeyTable, empty_table  # noqa: E402
from aula87.device.transport import Device  # noqa: E402
from aula87.input.rawinput import RawKeyboard  # noqa: E402
from aula87.layout import Layout  # noqa: E402

CMD_KEYMAP_WRITE = 0x01
TEST_MACRO = {"name": "probe", "mode": "once", "repeat": 2,
              "steps": [{"t": "tap", "key": "ShiftLeft"}, {"t": "tap", "key": "ShiftRight"}, {"t": "wait", "ms": 1000},
                        {"t": "tap", "key": "ShiftLeft"}]}

args = sys.argv[1:]
factory = "--factory" in args
over_cable = "--wired" in args
macro = "--macro" in args
wake = next((float(a.split("=", 1)[1]) for a in args if a.startswith("--wait=")), 120.0)
args = [a for a in args if not a.startswith("--")]
seconds = float(args.pop(0)) if args and args[0].replace(".", "").isdigit() else (60.0 if macro else 25.0)
table = KeyTable.from_layout(Layout.load())
seen: list[tuple[float, str, bool]] = []


def on_key(code: str, down: bool) -> None:
    seen.append((time.monotonic(), code, down))
    print(f"  tuş: {code:14s} {'bas' if down else 'bırak'}", flush=True)


def listen() -> None:
    kb = RawKeyboard(on_key)
    kb.start()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(0.05)
    kb.stop()


def open_device():
    if not over_cable:
        return Device()
    found = wired.open_verified()
    if found is None:
        sys.exit("kablolu F87 bulunamadı (ya da model tanınmadı): hiçbir şey gönderilmedi")
    dev, psd = found
    print(f"kablolu klavye: AULA {wired.MODELS[psd[5]]} (Psd {psd.hex(' ')})", flush=True)
    return dev


with open_device() as d:
    model = d.model_id()
    if model is None:
        print(f"klavye uyuyor: bir tuşa bas ({wake:.0f} sn bekleniyor)", flush=True)
        end = time.monotonic() + wake
        while model is None and time.monotonic() < end:
            time.sleep(1)
            model = d.model_id()
    print(f"model: {model!r}", flush=True)
    if model is None:
        sys.exit("klavye cevap vermedi")
    if factory:
        t0 = time.monotonic()
        d.write_block(CMD_KEYMAP_WRITE, table.default())
        if over_cable:                    # FN katmanlarının kablolu biçimi görülmedi
            print(f"Default fabrika tablosu yazıldı ({time.monotonic() - t0:.2f} sn)", flush=True)
            sys.exit(0)
        d.write_block(CMD_KEYMAP_WRITE, (ROOT / "data" / "keymap_fn1_factory.bin").read_bytes(), mode=LAYER_FN1)
        d.write_block(CMD_KEYMAP_WRITE, bytes(empty_table()), mode=LAYER_FN2)
        print(f"Default, FN1, FN2 fabrika tabloları yazıldı ({time.monotonic() - t0:.2f} sn)", flush=True)
        sys.exit(0)
    d.write_block(CMD_KEYMAP_WRITE, table.default())
    print("fabrika tablosu yazıldı", flush=True)
    try:
        if macro:
            key = next((a for a in args if "=" not in a), "ScrollLock")
            block, slots = hwmacro.plan({"t": TEST_MACRO}, ["t"])
            mapping = {**dict(a.split("=", 1) for a in args if "=" in a), key: "macro:t"}   # yanına tuş atamaları
            d.write_block(CMD_KEYMAP_WRITE, table.build(mapping, slots))
            d.write_block(hwmacro.CMD_MACRO_WRITE, block)
            print(f"makro yazıldı: {key} ({len(block)} byte, olaylar {hwmacro.convert(TEST_MACRO).events}). "
                  f"{seconds:.0f} sn içinde {key}'a bir kez bas", flush=True)
        else:
            mapping = dict(a.split("=", 1) for a in args) or {"CapsLock": "Escape"}
            d.write_block(CMD_KEYMAP_WRITE, table.build(mapping))
            print(f"yazıldı: {mapping}. {seconds:.0f} sn tuşlar dinleniyor", flush=True)
        listen()
    finally:
        d.write_block(CMD_KEYMAP_WRITE, table.default())
        print("fabrika tablosu geri yazıldı", flush=True)

if macro and seen:
    t0 = seen[0][0]
    print("SONUÇ (ms, ilk olaydan):", [(round((t - t0) * 1000), c, "↓" if dn else "↑") for t, c, dn in seen],
          flush=True)
downs = [c for _, c, dn in seen if dn]
print(f"SONUÇ basılan: {downs}", flush=True)
