"""Çeviri denetimi: arayüzde ve arka uçta görünen her Türkçe metnin İngilizcesi sözlükte var mı?

    .\\.venv\\Scripts\\python.exe tools\\i18n_check.py           # eksikleri ve artık kullanılmayanları listeler
    .\\.venv\\Scripts\\python.exe tools\\i18n_check.py --json    # eksikler, sözlüğe eklemeye hazır JSON (değerler boş)

Sözlük: backend/aula87/resources/i18n/en.json (anahtar Türkçe metnin kendisi). Toplanan metinler:
- arayüz (frontend/src): t('…') ve tk('…') çağrıları
- efekt kataloğu: efekt adları ve açıklamaları, ayar etiketleri, ipuçları, birimleri, seçenekleri; kategoriler,
  paletler, karışımlar, tuş grupları; hazır sahnelerin adları, ipuçları ve katman adları; donanım efektlerinin adları
- Python: tr("…") / _t("…") çağrıları (tepsi, yeni sahne adı) ve arayüze gidebilen hata metinleri. Değişken parçalı
  hata (f-string) kalıp olarak toplanır: f"en fazla {MAX_SCENES} sahne" -> "en fazla {MAX_SCENES} sahne"; arayüz
  gelen metni kalıpla eşleştirip çevirir (frontend/src/i18n.ts, fromTemplate).
Testler (tests/test_i18n.py) eksik çeviri kalmadığını denetler.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DICT = ROOT / "backend" / "aula87" / "resources" / "i18n" / "en.json"
FRONTEND = ROOT / "frontend" / "src"
BACKEND = ROOT / "backend" / "aula87"
# arayüze hata olarak gidebilen metinlerin bulunduğu dosyalar
ERROR_FILES = ("app.py", "lighting/library.py", "device/hardware.py", "device/hwkeymap.py", "device/hwmacro.py",
               "input/keymap.py", "input/macros.py")

_JS_CALL = re.compile(r"""\b(?:t|tk)\(\s*(?:'((?:[^'\\\n]|\\.)*)'|"((?:[^"\\\n]|\\.)*)")""")
_PY_CALL = re.compile(r"""\b(?:_t|tr)\(\s*"((?:[^"\\\n]|\\.)*)"\s*[,)]""")
_PY_RAISE = re.compile(r"""raise \w+\((f?)"((?:[^"\\\n]|\\.)*)"\)""")
_PY_ERROR = re.compile(r"""self\.error = "((?:[^"\\\n]|\\.)*)\"""")


def _unescape(s: str) -> str:
    return re.sub(r"\\(.)", r"\1", s)


def _template(s: str) -> str:
    """f-string -> kalıp: {e.label} -> {e_label}, {LEVELS - 1} -> {LEVELS_1}, {value!r} -> {value}"""
    def name(m: re.Match) -> str:
        expr = m.group(1).split("!")[0].split(":")[0]
        return "{" + (re.sub(r"\W+", "_", expr).strip("_") or "x") + "}"
    return re.sub(r"\{([^{}]+)\}", name, s)


def frontend_strings() -> set[str]:
    out: set[str] = set()
    for f in FRONTEND.rglob("*.ts*"):
        for m in _JS_CALL.finditer(f.read_text(encoding="utf-8")):
            out.add(_unescape(m.group(1) if m.group(1) is not None else m.group(2)))
    return out


def catalog_strings() -> set[str]:
    from aula87.device.hardware import KEYS_WIRED_NOTE
    from aula87.device.hw_effects import EFFECTS
    from aula87.lighting import scenes
    from aula87.lighting.layers import catalog

    out: set[str] = {KEYS_WIRED_NOTE}
    cat = catalog()
    for e in cat["effects"]:
        out |= {e["name"], e["description"]}
        for p in e["params"]:
            out.add(p["label"])
            out |= {p[k] for k in ("hint", "unit") if p.get(k)}
            out |= {o["label"] for o in p.get("options", [])}
    for key in ("categories", "palettes", "blends", "groups"):
        out |= {x["name"] for x in cat[key]} | {x["hint"] for x in cat[key] if x.get("hint")}
    for s in scenes.load():
        out |= {s["name"]} | ({s["hint"]} if s.get("hint") else set())
        out |= {layer["name"] for layer in s["layers"] if layer.get("name")}
    out |= {e.label for e in EFFECTS.values()}
    return out


def python_strings() -> set[str]:
    out: set[str] = set()
    for f in BACKEND.rglob("*.py"):
        out |= {_unescape(m.group(1)) for m in _PY_CALL.finditer(f.read_text(encoding="utf-8"))}
    for rel in ERROR_FILES:
        text = (BACKEND / rel).read_text(encoding="utf-8")
        for m in _PY_RAISE.finditer(text):
            s = _unescape(m.group(2))
            out.add(_template(s) if m.group(1) else s)
        out |= {_unescape(m.group(1)) for m in _PY_ERROR.finditer(text)}
    return out


def needs_translation(s: str) -> bool:
    """Çevrilecek metin mi? Sayı, sembol, kod ve özel ad (yalnızca ASCII, Türkçe sözcük yok) olanlar atlanır."""
    s = s.strip()
    if not s or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]", s):
        return False
    if re.search(r"[çğıöşüÇĞİÖŞÜ]", s):
        return True
    # ASCII metin: bilinen özel adlar ve kısaltmalar çevrilmez
    return s not in KEEP


# İngilizcede aynı kalan ASCII metinler (sözlüğe yazmaya gerek yok)
KEEP = {
    "Normal", "WASD", "RGB", "Esc", "Enter", "Fn", "LED", "VK", "USB", "ms", "Hz", "°", "×", "%",
}


def collect() -> dict[str, set[str]]:
    return {"arayüz": frontend_strings(), "katalog": catalog_strings(), "python": python_strings()}


def check() -> tuple[list[str], list[str]]:
    """(eksik anahtarlar, sözlükte olup hiçbir yerde kullanılmayanlar)"""
    have = json.loads(DICT.read_text(encoding="utf-8"))
    used: set[str] = set().union(*collect().values())
    want = {s for s in used if needs_translation(s)}
    missing = sorted(s for s in want if not have.get(s))
    unused = sorted(k for k in have if k not in used)
    return missing, unused


def main() -> int:
    missing, unused = check()
    if "--json" in sys.argv:
        print(json.dumps({k: "" for k in missing}, ensure_ascii=False, indent=1))
        return 0
    for k in missing:
        print("EKSİK  ", k)
    for k in unused:
        print("ARTIK  ", k)
    print(f"{len(missing)} eksik, {len(unused)} kullanılmayan")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
