"""Işık sahneleri: hazır sahneler (resources/scenes.json) ve sahne tanımından motor sahnesi.

Sahne tanımı: {"id", "name", "hint", "layers": [katman, ...]} ve katman
{"id", "type", "params": {...}, "keys": null|"grup"|[...], "opacity", "blend", "enabled"}; alttan üste sıralı.
Parametre şeması her efektin PARAMS'ında (lighting/layers). Arayüzün sahte arka ucu aynı dosyayı okur.
"""
from __future__ import annotations

import json
from functools import lru_cache

import numpy as np

from ..paths import resource
from .engine import Scene, compose
from .layers import TYPES, Ctx, create
from .params import GROUP_NAMES


@lru_cache(maxsize=1)
def load() -> tuple[dict, ...]:
    data = json.loads(resource("scenes.json").read_text(encoding="utf-8"))
    return tuple(data["scenes"])


def get(scene_id: str) -> dict | None:
    return next((s for s in load() if s["id"] == scene_id), None)


def build(spec: dict, brightness: float = 1.0, seed: int | None = None) -> Scene:
    return Scene(tuple(create(layer, seed) for layer in spec["layers"] if layer.get("type") in TYPES), brightness)


def layer_colors(layer: dict) -> list[str]:
    """Katmanın kullandığı renkler (katman şeridindeki renk çipleri için), şemadan."""
    cls = TYPES.get(layer["type"])
    if cls is None:
        return []
    params = layer.get("params", {})
    out: list[str] = []
    for prm in cls.PARAMS:
        value = prm.clean(params.get(prm.key, prm.default))
        if prm.kind == "color":
            out.append(value)
        elif prm.kind == "palette":
            out.extend(value)
        elif prm.kind == "groups":
            out.extend(g["color"] for g in value)
    return out


def layer_keys(layer: dict) -> str:
    if layer["type"] == "groupColors":
        groups = layer.get("params", {}).get("groups", [])
        return f"{len(groups)} grup"
    keys = layer.get("keys")
    if isinstance(keys, str):
        return GROUP_NAMES.get(keys, keys)
    if isinstance(keys, list):
        return f"{len(keys)} tuş" if not all(k in GROUP_NAMES for k in keys) else \
            ", ".join(GROUP_NAMES[k] for k in keys)
    return "Tümü"


def describe(spec: dict) -> list[dict]:
    """Katmanlar paneli için özet; üstteki katman önce (kurgu programlarındaki iz sırası gibi)."""
    out = []
    for layer in reversed(spec["layers"]):
        cls = TYPES.get(layer["type"])
        out.append({
            "id": layer.get("id", ""),
            "type": layer["type"],
            "name": layer.get("name") or (cls.NAME if cls else layer["type"]),
            "blend": layer.get("blend", "normal"),
            "opacity": layer.get("opacity", 1.0),
            "enabled": layer.get("enabled", True),
            "colors": layer_colors(layer),
            "keys": layer_keys(layer),
        })
    return out


def _play(scene: Scene, ctx: Ctx, t_end: float, step: float = 0.05):
    for layer in scene.layers:
        layer.bind(ctx)
    u8 = compose(ctx, scene, 0.0)
    for t in np.arange(step, t_end + 1e-6, step):
        u8 = compose(ctx, scene, float(t))
    return u8


def thumbnail(spec: dict, ctx: Ctx, seconds: float = 1.5) -> str:
    """Sahne küçük resmi için bir kare (RRGGBB'ler art arda, tuş sırasıyla). Sahne `seconds` kadar oynatılır ki
    yıldız gibi zamanla biriken efektler de dolu görünsün. Rastgelelik sabit tohumlu: her açılışta aynı resim."""
    return _play(build(spec, seed=7), ctx, seconds).tobytes().hex()


def filmstrip(layers: list[dict], ctx: Ctx, seconds: float = 3.0, fps: float = 15.0, warmup: float = 1.0,
              base: str | None = None) -> list[str]:
    """Efekt önizlemesi: `seconds` sürelik kareler (hex, tuş sırasıyla). Tepki efektleri yazma taklidiyle oynar.
    base: saydam efektlerin altına konacak zemin rengi."""
    specs = ([{"type": "solid", "params": {"color": base}}] if base else []) + list(layers)
    scene = build({"layers": specs}, seed=7)
    _play(scene, ctx, warmup)
    frames = []
    for i in range(int(round(seconds * fps))):
        frames.append(compose(ctx, scene, warmup + (i + 1) / fps).tobytes().hex())
    return frames
