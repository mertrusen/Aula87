"""Efektlerin ortak yardımcıları: yön/merkez geometrisi, yumuşak eğriler, değer gürültüsü."""
from __future__ import annotations

import math

import numpy as np

TAU = 2.0 * math.pi


def proj(ctx, angle_deg: float, normalize: bool = True) -> np.ndarray:
    """Tuşların verilen yöndeki konumu. 0° soldan sağa, 90° yukarıdan aşağı. normalize: klavye boyunca 0..1."""
    a = math.radians(angle_deg)
    p = (ctx.x * math.cos(a) + ctx.y * math.sin(a)).astype(np.float32)
    if not normalize:
        return p
    lo, hi = float(p.min()), float(p.max())
    return (p - lo) / max(hi - lo, 1e-6)


def polar(ctx, center) -> tuple[np.ndarray, np.ndarray]:
    """Merkeze (klavye üzerinde 0..1, 0..1) göre uzaklık (genişlik cinsinden) ve açı (radyan)."""
    dx = ctx.x - float(center[0])
    dy = ctx.y - float(center[1]) * ctx.aspect
    return np.hypot(dx, dy).astype(np.float32), np.arctan2(dy, dx).astype(np.float32)


def mirror(s) -> np.ndarray:
    """0→1→0 üçgen dalga, periyot 1 (döngüde ek yeri görünmesin diye)."""
    s = np.mod(s, 1.0)
    return 1.0 - np.abs(1.0 - 2.0 * s)


def smooth(x) -> np.ndarray:
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def decay(dt: float, tau: float) -> float:
    """`tau` sn'lik üstel sönmenin `dt` sn'deki çarpanı (kare hızından bağımsız iz)."""
    return 0.0 if tau <= 1e-4 else math.exp(-dt / tau)


def segment_dist(u: np.ndarray, a: float, b: float) -> np.ndarray:
    """u'nun [a, b] aralığına uzaklığı: hızlı hareket eden bir ışık iki kare arasında tuş atlamasın."""
    lo, hi = (a, b) if a <= b else (b, a)
    return np.maximum(0.0, np.maximum(lo - u, u - hi))


# ---- değer gürültüsü (Perlin benzeri yumuşak rastgelelik, sabit tohum: her açılışta aynı desen) -------------
_rng = np.random.default_rng(20261203)
_PERM = _rng.permutation(256).astype(np.int64)
_VAL = _rng.random(256).astype(np.float32)


def noise1(x) -> np.ndarray:
    """1B yumuşak gürültü, 0..1."""
    x = np.asarray(x, dtype=np.float64)
    i = np.floor(x)
    f = (x - i).astype(np.float32)
    i = i.astype(np.int64)
    a = _VAL[_PERM[i & 255]]
    b = _VAL[_PERM[(i + 1) & 255]]
    s = f * f * (3.0 - 2.0 * f)
    return a + (b - a) * s


def noise2(x, y) -> np.ndarray:
    """2B yumuşak gürültü, 0..1."""
    x = np.asarray(x, dtype=np.float64)
    y = np.asarray(y, dtype=np.float64)
    xi, yi = np.floor(x), np.floor(y)
    fx, fy = (x - xi).astype(np.float32), (y - yi).astype(np.float32)
    xi, yi = xi.astype(np.int64), yi.astype(np.int64)

    def h(i, j):
        return _VAL[_PERM[(_PERM[i & 255] + j) & 255]]

    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)
    top = h(xi, yi) + (h(xi + 1, yi) - h(xi, yi)) * sx
    bot = h(xi, yi + 1) + (h(xi + 1, yi + 1) - h(xi, yi + 1)) * sx
    return top + (bot - top) * sy


def fbm(x, y, octaves: int = 3) -> np.ndarray:
    """Katmanlı gürültü (bulut gibi): her katman iki kat ince, yarı güçte."""
    total = np.zeros(np.shape(x), dtype=np.float32)
    amp, norm = 1.0, 0.0
    for o in range(octaves):
        total += amp * noise2(x, y)
        norm += amp
        x = np.asarray(x) * 2.03 + 17.0
        y = np.asarray(y) * 2.03 - 11.0
        amp *= 0.5
    return total / norm
