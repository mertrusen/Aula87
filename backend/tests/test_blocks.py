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
