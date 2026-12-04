import numpy as np

from aula87.lighting.quantize import quantize


def n_colors(rgb):
    lit = rgb.any(axis=1)
    return len(np.unique(rgb[lit], axis=0)) if lit.any() else 0


def test_untouched_when_within_budget():
    rgb = np.array([[255, 0, 0], [0, 0, 255], [0, 0, 255], [0, 0, 0]], dtype=np.uint8)
    out, pal = quantize(rgb, 4)
    assert (out == rgb).all()
    assert len(pal) == 2


def test_budget_respected_for_full_gradient():
    rng = np.random.default_rng(1)
    rgb = rng.integers(0, 256, (87, 3), dtype=np.uint8)
    for k in (1, 4, 16, 30):
        out, pal = quantize(rgb, k)
        assert n_colors(out) <= k


def test_black_stays_black_and_lit_stays_lit():
    rgb = np.zeros((87, 3), dtype=np.uint8)
    rgb[:40] = np.linspace(4, 255, 40)[:, None].astype(np.uint8)
    out, _ = quantize(rgb, 3)
    assert not out[40:].any()
    assert out[:40].any(axis=1).all()


def ring_frame():
    """Koyu zemin + üstünde sönerek yayılan mavi bir halka (halka dalgası karesi gibi): bütçeyi aşıyor."""
    bg = np.array([0x0B, 0x0F, 0x18], dtype=np.float64)
    ring = np.array([0x56, 0xB4, 0xE9], dtype=np.float64)
    rgb = np.tile(bg, (87, 1))
    alpha = np.concatenate([np.linspace(1.0, 0.1, 27), [0.02, 0.015, 0.01]])    # en sonda zemine çok yakın kuyruk
    rgb[:30] = alpha[:, None] * ring + (1 - alpha[:, None]) * bg
    return np.round(rgb).astype(np.uint8), bg.astype(np.uint8)


def test_dominant_background_is_kept_exactly():
    """Zemin (kareye hâkim renk) birebir kalır. Eskiden kanallar önce 4 bite yuvarlanıyordu: #0B0F18 -> #000011,
    halka geçerken bütün zemin kararıyor, arkasında camgöbeği tuşlar kalıyordu."""
    rgb, bg = ring_frame()
    for k in (3, 6, 10):
        out, pal = quantize(rgb, k)
        assert n_colors(out) <= k
        assert (out[30:] == bg).all()
        prev = pal
        out2, _ = quantize(rgb, k, prev)        # önceki paletle de (canlı akış böyle çağırır)
        assert (out2[30:] == bg).all()


def test_faint_tail_falls_back_to_background():
    """Zemine çok yakın sönük kuyruk zemine düşer, başka bir renge (camgöbeği, zeytin) dönmez."""
    rgb, bg = ring_frame()
    out, _ = quantize(rgb, 6)
    faint = np.flatnonzero(np.abs(rgb[:30].astype(int) - bg.astype(int)).max(axis=1) <= 4)
    assert len(faint) == 3 and (out[faint] == bg).all()


def test_previous_palette_keeps_frames_stable():
    rng = np.random.default_rng(2)
    rgb = rng.integers(0, 256, (87, 3), dtype=np.uint8)
    a, pal = quantize(rgb, 8)
    b, _ = quantize(rgb, 8, pal)
    assert (a == b).mean() > 0.9
