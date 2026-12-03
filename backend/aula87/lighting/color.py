"""Renk yardımcıları: hex, sRGB <-> OKLab (numpy, vektörel)."""
from __future__ import annotations

import numpy as np


def hex_to_rgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def rgbf(s: str) -> np.ndarray:
    """'#RRGGBB' -> float32 [3] 0..1"""
    return np.array(hex_to_rgb(s), dtype=np.float32) / 255.0


def _to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929],
                [0.2119034982, 0.6806995451, 0.1073969566],
                [0.0883024619, 0.2817188376, 0.6299787005]], dtype=np.float64)
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468],
                [1.9779984951, -2.4285922050, 0.4505937099],
                [0.0259040371, 0.7827717662, -0.8086757660]], dtype=np.float64)
_M1i = np.linalg.inv(_M1)
_M2i = np.linalg.inv(_M2)


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    """[..., 3] 0..1 sRGB -> OKLab"""
    lms = _to_linear(rgb.astype(np.float64)) @ _M1.T
    return np.cbrt(lms) @ _M2.T


def oklab_to_srgb(lab: np.ndarray) -> np.ndarray:
    lms = (lab @ _M2i.T) ** 3
    return _to_srgb(lms @ _M1i.T)


class Ramp:
    """Renk listesinden geçiş tablosu: renkler OKLab'de karıştırılır (maviden turuncuya geçerken araya çamurlu ya
    da yeşilimsi ton girmez). Örnekleme tablodan, kare başına hızlı. cyclic: son renkten ilkine de geçer (döngü)."""

    SIZE = 512

    def __init__(self, colors: list[str], cyclic: bool = False):
        rgb = np.stack([rgbf(c) for c in colors])
        self.cyclic = cyclic
        if len(colors) == 1:
            self.lut = np.repeat(rgb, self.SIZE, axis=0).astype(np.float32)
            return
        lab = srgb_to_oklab(rgb)
        if cyclic:
            lab = np.vstack([lab, lab[:1]])
        pos = np.linspace(0.0, 1.0, len(lab))
        u = np.linspace(0.0, 1.0, self.SIZE)
        out = np.stack([np.interp(u, pos, lab[:, c]) for c in range(3)], axis=1)
        self.lut = oklab_to_srgb(out).astype(np.float32)

    def __call__(self, u: np.ndarray | float) -> np.ndarray:
        u = np.asarray(u, dtype=np.float32)
        if self.cyclic:
            u = np.mod(u, 1.0)
        i = np.clip(np.rint(u * (self.SIZE - 1)), 0, self.SIZE - 1).astype(np.int32)
        return self.lut[i]


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3 - 2 * t)
