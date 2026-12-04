"""Renk sınırlama: bir karedeki farklı renk sayısını paket bütçesine sığdırır.

Sıra: birebir aynılar birleşir -> sığmazsa OKLab'de ağırlıklı k-means (önceki karenin paletinden başlar, kareler
arası titreme olmasın diye). Siyah tuşlar renk sayılmaz.

Kareye hâkim renk (yanan tuşların en az DOMINANT kadarı, çoğunlukla zemin) paletin sabit üyesidir, birebir korunur;
ona yakın sönük renkler (halkanın, kıvılcımın kuyruğu) tam zemine düşer. Eskiden k-means'ten önce her kanal 4 bite
aşağı yuvarlanıyordu: koyu zemin #0B0F18 -> #000011 (neredeyse siyah), zemine yakın mavi kuyruk -> #001111 (camgöbeği).
Halka dalgasında halka yayılırken bütün zemin kararıyor, arkasında yeşilimsi tuşlar kalıyor, halka bitince zemin
birden geri sıçrıyordu (2026-12-04).
"""
from __future__ import annotations

import numpy as np

from .color import oklab_to_srgb, srgb_to_oklab


def _unique(rgb: np.ndarray, lit: np.ndarray) -> int:
    if not lit.any():
        return 0
    return len(np.unique(rgb[lit], axis=0))


def _dist(lab: np.ndarray, C: np.ndarray) -> np.ndarray:
    return np.linalg.norm(lab[:, None, :] - C[None, :, :], axis=2)


def _seed(lab: np.ndarray, k: int, iterations: int = 6) -> np.ndarray:
    """En uzak nokta seçimi + birkaç k-means turu (sadece ilk kare / k değişince)."""
    C = [lab[np.argmin(np.linalg.norm(lab - lab.mean(axis=0), axis=1))]]
    while len(C) < k:
        C.append(lab[np.argmax(np.min(_dist(lab, np.array(C)), axis=1))])
    C = np.array(C)
    for _ in range(iterations):
        a = np.argmin(_dist(lab, C), axis=1)
        for j in range(k):
            if (a == j).any():
                C[j] = lab[a == j].mean(axis=0)
    return C


class StableQuantizer:
    """Kareler arasında hafızası olan renk sınırlayıcı (animasyonda titreme olmasın diye).

    Her karede sıfırdan k-means yapmak paleti zıplatıyor ve aynı renkteki tuş demeti bir anda başka renge
    geçiyordu (klavyede "rastgele yerlerde yanıp sönme"). Burada:
      - palet merkezleri yavaşça kayar (EMA, lr),
      - bir tuş, yeni merkez eskisinden en az `margin` (OKLab) kadar yakın değilse eski rengini korur,
      - renk sayısı bütçeye sığıyorsa renkler birebir gönderilir; kesin moda dönüş için birkaç kare sığması gerekir.
    """

    def __init__(self, margin: float = 0.03, lr: float = 0.25, exact_frames: int = 12):
        self.margin = margin
        self.lr = lr
        self.exact_frames = exact_frames
        self.reset()

    def reset(self) -> None:
        self.C: np.ndarray | None = None
        self.assign: np.ndarray | None = None
        self._fits = 0

    def __call__(self, rgb: np.ndarray, k: int) -> tuple[np.ndarray, np.ndarray]:
        lit = rgb.any(axis=1)
        n_unique = _unique(rgb, lit)
        if n_unique <= k:
            self._fits += 1
            if self.C is None or self._fits >= self.exact_frames:
                self.reset()
                pal = np.unique(rgb[lit], axis=0) if lit.any() else np.zeros((0, 3), np.uint8)
                return rgb, pal
        else:
            self._fits = 0

        lab = srgb_to_oklab(rgb / 255.0)
        idx = np.flatnonzero(lit)
        L = lab[idx]
        if self.C is None or len(self.C) != k:
            self.C = _seed(L, min(k, len(np.unique(rgb[lit], axis=0))))
            self.assign = np.full(len(rgb), -1)
        C = self.C
        d = _dist(L, C)
        best = np.argmin(d, axis=1)
        prev = self.assign[idx]
        valid = (prev >= 0) & (prev < len(C))
        keep = valid.copy()
        keep[valid] = d[valid, prev[valid]] <= d[valid, best[valid]] + self.margin
        a = np.where(keep, prev, best)

        # merkezleri yavaşça kaydır; boş kalan merkezi en kötü temsil edilen tuşa taşı
        err = d[np.arange(len(a)), a]
        for j in range(len(C)):
            m = a == j
            if m.any():
                C[j] = (1 - self.lr) * C[j] + self.lr * L[m].mean(axis=0)
            else:
                w = int(np.argmax(err))
                C[j] = L[w]
                err[w] = 0
        self.assign[:] = -1
        self.assign[idx] = a

        palette = np.clip(np.round(oklab_to_srgb(C) * 255), 0, 255).astype(np.uint8)
        palette[~palette.any(axis=1)] = 1      # yanması gereken tuş siyaha yuvarlanıp sönmesin
        out = np.zeros_like(rgb)
        out[idx] = palette[a]
        return out, np.unique(out[lit], axis=0)


DOMINANT = 0.25       # yanan tuşların bu kadarını kaplayan renk paletin sabit üyesi (birebir korunur)
SAME = 0.02           # OKLab: bu kadar yakın iki palet rengi aynı sayılır


def quantize(rgb: np.ndarray, max_colors: int, prev_palette: np.ndarray | None = None,
             iterations: int = 6) -> tuple[np.ndarray, np.ndarray]:
    """rgb: uint8 [N,3]. Döner: (yeni rgb uint8 [N,3], kullanılan palet uint8 [K,3])."""
    lit = rgb.any(axis=1)
    if _unique(rgb, lit) <= max_colors:
        return rgb, np.unique(rgb[lit], axis=0) if lit.any() else np.zeros((0, 3), np.uint8)

    colors, inverse, counts = np.unique(rgb[lit], axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    lab = srgb_to_oklab(colors / 255.0)
    w = counts.astype(np.float64)
    k = max_colors
    top = int(np.argmax(w))
    pin = k >= 2 and w[top] >= DOMINANT * w.sum()

    # başlangıç: hâkim renk (sabit) + önceki paletin renkleri + en uzak nokta seçimi
    centers: list[np.ndarray] = [lab[top]] if pin else []
    if prev_palette is not None and len(prev_palette):
        for c in srgb_to_oklab(prev_palette / 255.0):
            if len(centers) >= k:
                break
            if pin and np.linalg.norm(c - lab[top]) < SAME:
                continue
            centers.append(c)
    if not centers:
        centers = [lab[top]]
    while len(centers) < k:
        d = np.min(_dist(lab, np.array(centers)), axis=1)
        if d.max() <= 0.0:
            break
        centers.append(lab[np.argmax(d * w)])
    C = np.array(centers[:k])

    for _ in range(iterations):
        assign = np.argmin(_dist(lab, C), axis=1)
        moved = False
        for j in range(len(C)):
            if pin and j == 0:
                continue
            m = assign == j
            if m.any():
                c = np.average(lab[m], axis=0, weights=w[m])
                if not np.allclose(c, C[j]):
                    C[j], moved = c, True
        if not moved:
            break
    assign = np.argmin(_dist(lab, C), axis=1)
    palette = np.clip(np.round(oklab_to_srgb(C) * 255), 0, 255).astype(np.uint8)
    if pin:
        palette[0] = colors[top]

    out = np.zeros_like(rgb)
    out[lit] = palette[assign[inverse]]
    # siyaha yuvarlanan renkleri en az 1 tutarak sönmesini engelle
    dead = lit & ~out.any(axis=1)
    out[dead] = 1
    used = np.unique(out[lit], axis=0)
    return out, used
