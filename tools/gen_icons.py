"""Uygulama simgesini çizer: önden hafif üstten bakılan bir tuş kapağı ve altından vuran amber ışık
(arayüzdeki BrandMark ile aynı çizim, 26 birimlik ızgara).

Çıktı: backend/aula87/resources/icons/aula87.ico (16-256 px), tray.png (64 px)
Kullanım: python tools/gen_icons.py
"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "aula87" / "resources" / "icons"

SKIRT = (35, 35, 33, 255)     # tuş kapağının eteği (koyu: açık görev çubuğunda da seçilsin)
DISH = (62, 62, 57, 255)      # üst yüzey
LINE = (236, 234, 228, 255)   # #ECEAE4 ana metin (koyu görev çubuğunda kenar)
AMBER = (242, 169, 59, 255)   # #F2A93B tally

# etek: üstte dar, altta geniş yamuk (tuş kapağı silueti)
SKIRT_PTS = [(6.4, 3.0), (19.6, 3.0), (23.4, 18.4), (2.6, 18.4)]


def draw(size: int) -> Image.Image:
    s = 8                                   # süper örnekleme: kenarlar yumuşak çıksın
    n = size * s
    k = n / 26
    bold = 1.0 if size >= 48 else 1.35 if size >= 24 else 1.7   # küçük boyda çizgiler kalınlaşır
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pts = [(x * k, y * k) for x, y in SKIRT_PTS]
    d.polygon(pts, fill=SKIRT)
    d.line(pts + [pts[0], pts[1]], fill=LINE, width=round(1.25 * bold * k), joint="curve")
    d.rounded_rectangle([7.9 * k, 4.9 * k, 18.1 * k, 14.2 * k], radius=1.9 * k, fill=DISH)
    d.rounded_rectangle([4.6 * k, 20.6 * k, 21.4 * k, 23.0 * k], radius=1.2 * k, fill=AMBER)
    return img.resize((size, size), Image.LANCZOS)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [draw(s) for s in sizes]
    frames[-1].save(OUT / "aula87.ico", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    draw(64).save(OUT / "tray.png")
    draw(256).save(OUT / "aula87.png")
    print(f"simgeler -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
