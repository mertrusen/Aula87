"""Efekt parametre şeması.

Her katman türü ayarlarını `Param` listesiyle tanımlar (layers/*.py, PARAMS). Arayüz ayar panelini bu tanımdan
kurar (effects.catalog): yeni bir efekt eklemek için sadece Python sınıfı yazılır.

Değerler her zaman temizlenir (`Param.clean`): sınır dışı sayı kırpılır, bozuk renk varsayılana döner. Kayıtlı sahne
dosyası elle bozulsa ya da eski sürümden kalsa da motor düşmez.

Renk körü dostu varsayılanlar: kırmızı-yeşil ayrımına dayanan bir palet yok (Okabe-Ito, mavi/turuncu/sarı/pembe).
"""
from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass
from typing import Any

_HEX = re.compile(r"^#?([0-9a-fA-F]{6})$")

KINDS = ("color", "palette", "number", "int", "enum", "bool", "angle", "point", "groups")


def clean_hex(value: Any, default: str | None) -> str | None:
    if isinstance(value, str):
        m = _HEX.match(value.strip())
        if m:
            return "#" + m.group(1).upper()
    return default


@dataclass(frozen=True)
class Param:
    key: str
    label: str
    kind: str
    default: Any
    min: float | None = None
    max: float | None = None
    step: float | None = None
    unit: str = ""              # gösterim birimi ("sn", "×", "°", "%", "bpm")
    scale: float = 1.0          # gösterim çarpanı (0..1 değeri yüzde göstermek için 100)
    options: tuple[tuple[str, str], ...] = ()   # enum: (değer, etiket)
    hint: str = ""
    min_len: int = 1            # palette
    max_len: int = 8

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"parametre türü {self.kind}?")

    def clean(self, value: Any) -> Any:
        k = self.kind
        try:
            if k == "color":
                return clean_hex(value, self.default)
            if k == "palette":
                if not isinstance(value, (list, tuple)):
                    return list(self.default)
                out = [c for c in (clean_hex(v, None) for v in value) if c]
                return out[: self.max_len] if len(out) >= self.min_len else list(self.default)
            if k in ("number", "int"):
                x = float(value)
                if not math.isfinite(x):
                    return self.default
                if self.min is not None:
                    x = max(self.min, x)
                if self.max is not None:
                    x = min(self.max, x)
                return int(round(x)) if k == "int" else x
            if k == "angle":
                x = float(value)
                return x % 360.0 if math.isfinite(x) else self.default
            if k == "enum":
                return value if value in {v for v, _ in self.options} else self.default
            if k == "bool":
                return bool(value) if isinstance(value, (bool, int, float)) else self.default
            if k == "point":
                x, y = float(value[0]), float(value[1])
                if not (math.isfinite(x) and math.isfinite(y)):
                    return list(self.default)
                return [min(1.0, max(0.0, x)), min(1.0, max(0.0, y))]
            if k == "groups":
                out = []
                for g in value:
                    keys = [s for s in g.get("keys", []) if isinstance(s, str)]
                    out.append({"keys": keys, "color": clean_hex(g.get("color"), "#FFFFFF")})
                return out if out else copy.deepcopy(self.default)
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            pass
        return copy.deepcopy(self.default)

    def to_json(self) -> dict:
        d: dict[str, Any] = {"key": self.key, "label": self.label, "kind": self.kind,
                             "default": copy.deepcopy(self.default)}
        for name in ("min", "max", "step"):
            if getattr(self, name) is not None:
                d[name] = getattr(self, name)
        if self.unit:
            d["unit"] = self.unit
        if self.scale != 1.0:
            d["scale"] = self.scale
        if self.options:
            d["options"] = [{"value": v, "label": lab} for v, lab in self.options]
        if self.hint:
            d["hint"] = self.hint
        if self.kind == "palette":
            d["minLen"], d["maxLen"] = self.min_len, self.max_len
        return d


# ---- sık kullanılan parametreler ------------------------------------------------------------------
def color(default: str, key: str = "color", label: str = "Renk") -> Param:
    return Param(key, label, "color", default)


def colors(default: list[str], label: str = "Renkler", min_len: int = 1, max_len: int = 8, hint: str = "") -> Param:
    return Param("colors", label, "palette", list(default), min_len=min_len, max_len=max_len, hint=hint)


def speed(default: float, max: float = 3.0, unit: str = "×", label: str = "Hız", hint: str = "",
          lo: float = 0.0) -> Param:
    return Param("speed", label, "number", default, lo, max, 0.01, unit, hint=hint)


def angle(default: float = 0.0, label: str = "Yön") -> Param:
    return Param("angle", label, "angle", default, unit="°", hint="0° soldan sağa, 90° yukarıdan aşağı")


def center(default: tuple[float, float] = (0.5, 0.5)) -> Param:
    return Param("center", "Merkez", "point", list(default), hint="klavye üzerinde, 0..1")


def seconds(key: str, label: str, default: float, lo: float, hi: float, step: float = 0.05, hint: str = "") -> Param:
    return Param(key, label, "number", default, lo, hi, step, "sn", hint=hint)


def size(key: str, label: str, default: float, lo: float, hi: float, hint: str = "klavye genişliği cinsinden"
         ) -> Param:
    return Param(key, label, "number", default, lo, hi, 0.01, "×", hint=hint)


def fraction(key: str, label: str, default: float, lo: float = 0.0, hi: float = 1.0, hint: str = "") -> Param:
    return Param(key, label, "number", default, lo, hi, 0.01, "%", scale=100.0, hint=hint)


def choice(key: str, label: str, default: str, options: tuple[tuple[str, str], ...]) -> Param:
    return Param(key, label, "enum", default, options=options)


# ---- paletler, kategoriler, karışımlar ------------------------------------------------------------------
OKABE = ["#0072B2", "#56B4E9", "#CC79A7", "#E69F00", "#F0E442"]
# döngüsel efektler için: sarı ile mavi yan yana gelince araya yeşilimsi ton girer, aralarında buz beyazı köprü var
LOOP = ["#0072B2", "#56B4E9", "#E8F1F8", "#F0E442", "#E69F00", "#CC79A7"]

PALETTES: tuple[tuple[str, str, list[str]], ...] = (
    ("okabe", "Okabe-Ito", OKABE),
    ("loop", "Gökyüzü döngüsü", LOOP),
    ("studio", "Stüdyo", ["#F2A93B", "#6FA8DC", "#ECEAE4"]),
    ("ocean", "Okyanus", ["#031B33", "#0072B2", "#56B4E9", "#BFE8FF"]),
    ("sunset", "Gün batımı", ["#2B1055", "#7B3FA0", "#CC79A7", "#E69F00", "#F0E442"]),
    ("ember", "Kor", ["#1A0500", "#7A1E00", "#D35400", "#F5A623", "#FFE8A0"]),
    ("ice", "Buz", ["#FFFFFF", "#BFE8FF", "#56B4E9", "#0072B2"]),
    ("lavender", "Lavanta", ["#2A1B3D", "#6D5BA6", "#A88BEB", "#E9D8FD"]),
    ("amber", "Amber", ["#1A1206", "#7A4E12", "#F2A93B", "#FFE3B0"]),
    ("mono", "Beyaz", ["#FFFFFF", "#7A7A7A"]),
    # renk körlüğünde kırmızı ile yeşil ayırt edilemez; varsayılan hiçbir yerde değil, isteyene seçenek
    ("rainbow", "Tam renk çarkı", ["#FF0000", "#FFFF00", "#00FF00", "#00FFFF", "#0000FF", "#FF00FF"]),
)

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("temel", "Temel"),
    ("hareket", "Hareket"),
    ("nabiz", "Nabız"),
    ("doga", "Doğa"),
    ("parilti", "Parıltı"),
    ("tepki", "Tuşa tepki"),
    ("ses", "Sese tepki"),
)

# Katmanın alttakiyle nasıl birleştiği: (id, kısa ad, tek cümlelik açıklama). Adlar eskiden "Normal / Toplama /
# En açık / Çarpma" idi; kullanıcı ne yaptıklarını anlamadı, şimdi ne yaptığını söyleyen kısa adlar + açıklama.
BLENDS: tuple[tuple[str, str, str], ...] = (
    ("normal", "Üstüne", "Bu katman alttakinin üstüne çizilir; ışık olmayan tuşlarda alttaki görünür."),
    ("add", "Ekle", "Işıklar toplanır: alttaki korunur, üstüne bu katmanın ışığı eklenir."),
    ("max", "Parlak", "Her tuşta iki katmandan hangisi parlaksa o görünür."),
    ("multiply", "Karart", "Alttakini bu katmanın rengiyle karartır: beyaz dokunmaz, siyah söndürür."),
)
BLEND_IDS = tuple(b[0] for b in BLENDS)

GROUP_NAMES = {
    "all": "Tümü", "letters": "Harfler", "numbers": "Rakamlar", "frow": "F sırası", "nav": "Gezinme",
    "arrows": "Oklar", "mods": "Değiştiriciler", "wasd": "WASD",
}
