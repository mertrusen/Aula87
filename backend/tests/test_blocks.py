"""Ayar/renk bloğu testleri. Örnek bloklar resmi uygulamanın son yazdığı bloklar (data/*.bin)."""
from pathlib import Path

import pytest

from aula87.device.blocks import ColorBlock, SettingsBlock

DATA = Path(__file__).resolve().parents[2] / "data"


def settings():
    return SettingsBlock((DATA / "settings_last.bin").read_bytes())


def test_capture_state_matches_official_app_screenshot():
    s = settings()
    assert s.effect == 3            # Rainbow
    assert s.brightness() == 2
    assert s.speed() == 2
    assert s.color_mode() == 7      # renkli


def test_set_fixed_on_like_verified_command():
    s = settings()
    s.effect = 1
    s.set_brightness(4)
    s.set_color_mode(0)
    assert s.data[10] == 1
    assert s.data[58] == 4
    assert s.data[59] & 0x0F == 0
    assert s.speed(1) == 4          # hız dokunulmadan kaldı


def test_speed_keeps_color_mode():
    s = settings()
    s.set_speed(1, effect=3)
    assert s.data[63] == 0x17


def test_validation():
    with pytest.raises(ValueError):
        SettingsBlock(bytes(128))   # 5A A5 yok
    s = settings()
    with pytest.raises(ValueError):
        s.set_brightness(5)


def test_color_block_fixed_rgb():
    c = ColorBlock((DATA / "colors_last.bin").read_bytes())
    c.fixed_rgb = (0, 0, 255)
    assert c.data[21:24] == b"\x00\x00\xff"
    assert c.fixed_rgb == (0, 0, 255)
    assert c.data[-6:-4] == b"\x5a\xa5"


def test_color_block_is_a_palette_per_effect():
    """Resmi uygulamanın yazdığı blok: efekt e'nin 7 renklik paleti 21*e'de. Varsayılan palet kırmızı, yeşil, mavi,
    sarı, mor, camgöbeği, beyaz; ilk renk efektin "seçilen rengi" (Fixed_on'da doğrulandı)."""
    c = ColorBlock((DATA / "colors_last.bin").read_bytes())
    default = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255), (255, 255, 255)]
    assert c.palette(1) == default                  # Fixed_on: ilk renk kırmızı (f87.py fixed FF0000 ile yazıldı)
    assert c.palette(2) == default
    assert c.palette(5)[0] == (255, 255, 255) and c.palette(5)[1:] == default[1:]   # resmi uygulamada değiştirilmiş
    assert c.palette(8)[0] == (0xFE, 0xFB, 0xF1)
    assert c.palette(13) == default and c.palette(14) == [(0, 0, 0)] * 7        # paletler 13'te bitiyor
    c.set_color(4, (1, 2, 3), slot=6)
    assert c.data[21 * 4 + 18:21 * 4 + 21] == b"\x01\x02\x03"
    for bad in ((0, 0), (24, 0), (1, 7)):
        with pytest.raises(ValueError):
            c.color(*bad)
