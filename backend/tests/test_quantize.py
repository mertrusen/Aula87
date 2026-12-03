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


def test_previous_palette_keeps_frames_stable():
    rng = np.random.default_rng(2)
    rgb = rng.integers(0, 256, (87, 3), dtype=np.uint8)
    a, pal = quantize(rgb, 8)
    b, _ = quantize(rgb, 8, pal)
    assert (a == b).mean() > 0.9
