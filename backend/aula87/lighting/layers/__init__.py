"""Efekt kataloğu. Yeni efekt: sınıfı yaz, ALL'a ekle (sıra = arayüzdeki sıra, kategori içinde)."""
from __future__ import annotations

import copy

from ..params import BLENDS, CATEGORIES, GROUP_NAMES, PALETTES
from .audio import SoundPulse, Spectrum
from .base import Ctx, Layer
from .basic import GroupColors, Gradient, Radial, Solid
from .motion import Beam, Curtain, Flow, Meteors, Rings, Scanner, Snake, Swirl, Wave
from .nature import Aurora, Clouds, Fire, Lava, Ocean, Plasma
from .pulse import Breathing, Candle, Checker, Cycle, Heartbeat
from .reactive import Cross, Heatmap, KeyGlow, Ripple, Sparks, Spread
from .sparkle import Confetti, Fireflies, Twinkle

ALL: tuple[type[Layer], ...] = (
    Solid, Gradient, Radial, GroupColors,
    Wave, Flow, Scanner, Swirl, Rings, Beam, Meteors, Snake, Curtain,
    Breathing, Cycle, Heartbeat, Checker, Candle,
    Fire, Ocean, Aurora, Lava, Plasma, Clouds,
    Twinkle, Confetti, Fireflies,
    KeyGlow, Ripple, Cross, Spread, Sparks, Heatmap,
    Spectrum, SoundPulse,
)
TYPES: dict[str, type[Layer]] = {cls.TYPE: cls for cls in ALL}
assert len(TYPES) == len(ALL), "aynı TYPE iki kez"

LAYER_FIELDS = ("keys", "opacity", "blend", "enabled")


def create(spec: dict, seed: int | None = None) -> Layer:
    """Sahne dosyasındaki katman tanımından katman: {"type", "params": {...}, "keys", "opacity", "blend", "enabled"}.
    Eski düz biçim de ({"type", ...parametreler}) okunur."""
    cls = TYPES[spec["type"]]
    params = spec.get("params")
    if params is None:
        params = {k: v for k, v in spec.items() if k not in LAYER_FIELDS + ("type", "id", "name")}
    fields = {k: copy.deepcopy(spec[k]) for k in LAYER_FIELDS if k in spec}
    return cls(seed=seed, **fields, **params)


def default_spec(type_: str) -> dict:
    cls = TYPES[type_]
    return {"type": type_, "params": {p.key: copy.deepcopy(p.default) for p in cls.PARAMS},
            "keys": None, "opacity": 1.0, "blend": "normal", "enabled": True}


def catalog() -> dict:
    """Arayüz için: efektler (ayar şemasıyla), kategoriler, hazır paletler, karışımlar, tuş grupları."""
    return {
        "effects": [cls.schema() for cls in ALL],
        "categories": [{"id": c, "name": n} for c, n in CATEGORIES],
        "palettes": [{"id": i, "name": n, "colors": list(c)} for i, n, c in PALETTES],
        "blends": [{"id": b, "name": n, "hint": h} for b, n, h in BLENDS],
        "groups": [{"id": g, "name": n} for g, n in GROUP_NAMES.items()],
    }


__all__ = ["ALL", "TYPES", "Ctx", "Layer", "create", "default_spec", "catalog"] + [c.__name__ for c in ALL]
