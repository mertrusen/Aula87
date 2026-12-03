"""Resmi uygulamanın KB.ini dosyasından kendi klavye haritamızı üretir (bir kez çalıştırılır, çıktı repoda durur).

Kullanım: python tools/gen_layout.py [KB.ini yolu]
          python tools/gen_layout.py --units   (sadece mevcut f87.json'daki "u" alanlarını yeniden hesaplar)
Çıktı:    backend/aula87/resources/layouts/f87.json
"""
import ctypes
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SRC = Path(ARGS[0] if ARGS else r"C:\Program Files (x86)\AULA\F87 PRO\Dev\kb\F87PRO\KB.ini")
OUT = ROOT / "backend" / "aula87" / "resources" / "layouts" / "f87.json"

# Windows VK -> KeyboardEvent.code adı
VK_CODE = {
    0x1B: "Escape", 0x08: "Backspace", 0x09: "Tab", 0x0D: "Enter", 0x14: "CapsLock", 0x20: "Space",
    0x2C: "PrintScreen", 0x91: "ScrollLock", 0x13: "Pause", 0x2D: "Insert", 0x2E: "Delete",
    0x24: "Home", 0x23: "End", 0x21: "PageUp", 0x22: "PageDown",
    0x25: "ArrowLeft", 0x26: "ArrowUp", 0x27: "ArrowRight", 0x28: "ArrowDown",
    0xA0: "ShiftLeft", 0xA1: "ShiftRight", 0xA2: "ControlLeft", 0xA3: "ControlRight",
    0xA4: "AltLeft", 0xA5: "AltRight", 0x5B: "MetaLeft", 0x5D: "ContextMenu", 0xFA: "Fn",
    0xC0: "Backquote", 0xBD: "Minus", 0xBB: "Equal", 0xDB: "BracketLeft", 0xDD: "BracketRight",
    0xDC: "Backslash", 0xBA: "Semicolon", 0xDE: "Quote", 0xBC: "Comma", 0xBE: "Period", 0xBF: "Slash",
}
VK_CODE.update({0x70 + i: f"F{i + 1}" for i in range(12)})
VK_CODE.update({0x30 + i: f"Digit{i}" for i in range(10)})
VK_CODE.update({0x41 + i: f"Key{chr(0x41 + i)}" for i in range(26)})

LABELS = {"Escape": "Esc", "Backspace": "Backspace", "CapsLock": "Caps", "PrintScreen": "PrtSc",
          "ScrollLock": "ScrLk", "Pause": "Pause", "Insert": "Ins", "Delete": "Del", "Home": "Home",
          "End": "End", "PageUp": "PgUp", "PageDown": "PgDn", "ArrowLeft": "←", "ArrowUp": "↑",
          "ArrowRight": "→", "ArrowDown": "↓", "ShiftLeft": "Shift", "ShiftRight": "Shift",
          "ControlLeft": "Ctrl", "ControlRight": "Ctrl", "AltLeft": "Alt", "AltRight": "Alt",
          "MetaLeft": "Win", "ContextMenu": "Menu", "Fn": "Fn", "Space": "", "Enter": "Enter",
          "Tab": "Tab", "Backquote": "`", "Minus": "-", "Equal": "=", "BracketLeft": "[",
          "BracketRight": "]", "Backslash": "\\", "Semicolon": ";", "Quote": "'", "Comma": ",",
          "Period": ".", "Slash": "/"}

MAPVK_VK_TO_VSC_EX = 4
user32 = ctypes.WinDLL("user32")


def scancode(vk):
    sc = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC_EX)
    return sc & 0xFF, bool(sc & 0xFF00)


def label(code):
    if code in LABELS:
        return LABELS[code]
    if code.startswith("Key"):
        return code[3:]
    if code.startswith("Digit"):
        return code[5:]
    return code  # F1..F12


def unit_geometry(keys):
    """Her tuşa klavye birimi cinsinden konum ekler: "u": [x, y, genişlik, yükseklik] (1u = bir harf tuşu adımı).

    KB.ini'deki kutular resmi uygulamanın resmine elle yerleştirilmiş, ±2 px oynak. Tuş adımı aynı sıradaki
    yan yana 1u tuşların ortalama aralığından ölçülür (blok boşlukları ve oynak aralıklar elenir), sonra her
    tuş çeyrek birime oturtulur. Arayüz klavyeyi bu temiz ızgaradan çizer."""
    cap = statistics.median(k["rect"][3] - k["rect"][1] for k in keys)       # 1u tuşun kutu boyu
    row_of, row, prev = {}, 0, None
    for y in sorted({k["rect"][1] for k in keys}):
        if prev is not None and y - prev > cap / 2:
            row += 1
        row_of[y], prev = row, y
    rows = {}
    for k in keys:
        if abs((k["rect"][2] - k["rect"][0]) - cap) <= 2:
            rows.setdefault(row_of[k["rect"][1]], []).append(k["rect"][0])
    diffs = [b - a for xs in rows.values() for a, b in zip(sorted(xs), sorted(xs)[1:])]
    med = statistics.median(diffs)
    pitch = statistics.mean(d for d in diffs if abs(d - med) <= 0.1 * med)
    gap = pitch - cap
    x0 = min(k["rect"][0] for k in keys)
    y0 = min(k["rect"][1] for k in keys)

    def q(v):
        return round(v * 4) / 4

    for k in keys:
        x1, y1, x2, _ = k["rect"]
        k["u"] = [q((x1 - x0) / pitch), q((y1 - y0) / pitch), max(1.0, q((x2 - x1 + gap) / pitch)), 1.0]
    return pitch


def units_only():
    data = json.loads(OUT.read_text(encoding="utf-8"))
    pitch = unit_geometry(data["keys"])
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    w = max(k["u"][0] + k["u"][2] for k in data["keys"])
    h = max(k["u"][1] + k["u"][3] for k in data["keys"])
    print(f"tuş adımı {pitch:.2f} px, klavye {w}u x {h}u -> {OUT.relative_to(ROOT)}")


def main():
    if "--units" in sys.argv:
        return units_only()
    text = SRC.read_text(encoding="utf-8", errors="replace")
    section = text.split("[KEY]", 1)[1].split("[FN1]", 1)[0]
    keys = []
    for m in re.finditer(r"^K(\d+)=([^\n]+)", section, re.M):
        f = [x.strip() for x in m.group(2).split(",")]
        x1, y1, x2, y2 = map(int, f[:4])
        vk, led = int(f[5], 16), int(f[7])
        code = VK_CODE[vk]
        sc, ext = scancode(vk) if code != "Fn" else (0, False)
        keys.append({"id": code, "label": label(code), "led": led, "vk": vk, "sc": sc, "ext": ext,
                     "rect": [x1, y1, x2, y2], "remappable": code != "Fn", "k": int(m.group(1))})
    keys.sort(key=lambda k: k["k"])
    for k in keys:
        del k["k"]

    leds = [k["led"] for k in keys]
    assert len(set(leds)) == len(leds), "LED numaraları tekrar ediyor"
    ids = [k["id"] for k in keys]
    assert len(set(ids)) == len(ids), "tuş id'leri tekrar ediyor"

    pad = 12
    minx = min(k["rect"][0] for k in keys) - pad
    miny = min(k["rect"][1] for k in keys) - pad
    for k in keys:
        x1, y1, x2, y2 = k["rect"]
        k["rect"] = [x1 - minx, y1 - miny, x2 - minx, y2 - miny]
    w = max(k["rect"][2] for k in keys) + pad
    h = max(k["rect"][3] for k in keys) + pad
    unit_geometry(keys)

    def ids_where(pred):
        return [k["id"] for k in keys if pred(k["id"])]

    groups = {
        "all": ids,
        "letters": ids_where(lambda c: c.startswith("Key")),
        "numbers": ids_where(lambda c: c.startswith("Digit")),
        "frow": [f"F{i}" for i in range(1, 13)],
        "nav": ["PrintScreen", "ScrollLock", "Pause", "Insert", "Home", "PageUp",
                "Delete", "End", "PageDown"],
        "arrows": ["ArrowUp", "ArrowLeft", "ArrowDown", "ArrowRight"],
        "mods": ["ShiftLeft", "ShiftRight", "ControlLeft", "ControlRight", "AltLeft", "AltRight",
                 "MetaLeft", "ContextMenu", "Fn"],
        "wasd": ["KeyW", "KeyA", "KeyS", "KeyD"],
    }
    for g in groups.values():
        assert all(i in ids for i in g)

    layout = {
        "model": "F87", "modelId": 0x0B, "canvas": {"w": w, "h": h},
        "source": "AULA F87 PRO KB.ini [KEY]", "keys": keys, "groups": groups,
        "zones": {"sideLeft": {"controllable": False}, "sideRight": {"controllable": False},
                  "arrowBar": {"controllable": False}},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(layout, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(keys)} tuş, {len(set(leds))} benzersiz LED, tuval {w}x{h} -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
