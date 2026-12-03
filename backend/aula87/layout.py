"""Klavye haritası: tuş id'si, LED numarası, VK, konum (resources/layouts/f87.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cached_property

from .paths import resource


@dataclass(frozen=True)
class Key:
    id: str
    label: str
    led: int
    vk: int
    sc: int
    ext: bool
    rect: tuple[int, int, int, int]
    remappable: bool
    cx: float  # 0..1, tuvalin genişliğine göre
    cy: float  # 0..1, tuvalin yüksekliğine göre
    u: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)  # klavye birimi: x, y, genişlik, yükseklik


class Layout:
    def __init__(self, data: dict):
        self.data = data          # arayüze olduğu gibi gider
        self.model = data["model"]
        self.model_id = data["modelId"]
        self.width = data["canvas"]["w"]
        self.height = data["canvas"]["h"]
        self.groups: dict[str, list[str]] = data["groups"]
        keys = []
        for k in data["keys"]:
            x1, y1, x2, y2 = k["rect"]
            keys.append(Key(k["id"], k["label"], k["led"], k["vk"], k["sc"], k["ext"], (x1, y1, x2, y2),
                            k["remappable"], (x1 + x2) / 2 / self.width, (y1 + y2) / 2 / self.height,
                            tuple(k.get("u", (0.0, 0.0, 1.0, 1.0)))))
        self.keys: list[Key] = keys

    @classmethod
    def load(cls, name: str = "f87") -> "Layout":
        return cls(json.loads(resource("layouts", f"{name}.json").read_text(encoding="utf-8")))

    @cached_property
    def by_id(self) -> dict[str, Key]:
        return {k.id: k for k in self.keys}

    @cached_property
    def by_led(self) -> dict[int, Key]:
        return {k.led: k for k in self.keys}

    @cached_property
    def by_vk(self) -> dict[int, Key]:
        return {k.vk: k for k in self.keys}

    def group(self, name: str) -> list[Key]:
        return [self.by_id[i] for i in self.groups[name]]
