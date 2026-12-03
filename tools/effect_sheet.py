"""Efekt kataloğunun görsel özeti: her efekt bir satır, zaman içinde birkaç kare (koyu zemin üstünde).

python tools/effect_sheet.py [çıktı.png] [tür ...]
Gözle kontrol için: renk sayısı sınırı (klavyeye giden hal) da uygulanır, klavyede ne görüneceği bu.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from aula87.layout import Layout  # noqa: E402
from aula87.lighting import scenes  # noqa: E402
from aula87.lighting.engine import compose  # noqa: E402
from aula87.lighting.layers import ALL, Ctx, default_spec  # noqa: E402
from aula87.lighting.quantize import quantize  # noqa: E402

TIMES = (0.4, 1.2, 2.0, 2.8, 3.6)
SCALE = 0.62
LABEL_W = 150


def board(draw, layout, colors, ox, oy):
    for k, c in zip(layout.keys, colors):
        x1, y1, x2, y2 = (v * SCALE for v in k.rect)
        draw.rounded_rectangle([ox + x1, oy + y1, ox + x2, oy + y2], radius=2, fill=tuple(int(v) for v in c))


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("effect_sheet.png")
    only = set(sys.argv[2:])
    layout = Layout.load()
    ctx = Ctx(layout)
    classes = [c for c in ALL if not only or c.TYPE in only]
    bw, bh = int(layout.width * SCALE) + 8, int(layout.height * SCALE) + 8
    img = Image.new("RGB", (LABEL_W + bw * len(TIMES), bh * len(classes)), (20, 20, 19))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("segoeui.ttf", 15)
    except OSError:
        font = ImageFont.load_default()
    for row, cls in enumerate(classes):
        spec = {"layers": [{"type": "solid", "params": {"color": "#0B0D12"}}, default_spec(cls.TYPE)]}
        scene = scenes.build(spec, seed=7)
        for layer in scene.layers:
            layer.bind(ctx)
        t, col, palette = 0.0, 0, None
        draw.text((10, row * bh + bh / 2 - 9), cls.NAME, fill=(236, 234, 228), font=font)
        while col < len(TIMES):
            t += 1 / 24
            u8 = compose(ctx, scene, t)
            if t >= TIMES[col]:
                q, palette = quantize(u8, 8, palette)
                board(draw, layout, q, LABEL_W + col * bw + 4, row * bh + 4)
                col += 1
    img.save(out)
    print(out)


if __name__ == "__main__":
    main()
