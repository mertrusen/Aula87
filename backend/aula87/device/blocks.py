"""Kalıcı ayar blokları. Resmi uygulamanın trafiğinden çözüldü (PROTOCOL.md).

Ayar bloğu (128 byte, 0x44 ile okunur, 0x04 ile yazılır):
  [10]          aktif donanım efektinin kodu (hw_effects.py'deki code: 1-18 numarayla aynı, Self-define 21, OFF 0)
  [56 + 2e]     kodu e olan efektin parlaklığı 0-4
  [57 + 2e]     yüksek nibble hız 0-4, düşük nibble renk modu (0 = seçilen renk, 7 = renkli)
  [126..127]    5A A5
Renk bloğu (512 byte, 0x09 ile yazılır; okuma komutu bilinmiyor):
  [21e .. 21e+20]  efekt e'nin 7 renklik paleti (RGB x 7). Renk modu 0-6 paletteki renklerden birini seçer.
  [21..23]         Fixed_on'un (efekt 1) ilk rengi: doğrulanan "sabit renk"
  [506..507]       5A A5
"""
from __future__ import annotations

SETTINGS_LEN = 128
COLORS_LEN = 512
TRAILER = b"\x5a\xa5"

EFFECT_OFFSET = 10
PAIR_BASE = 56
FIXED_RGB_OFFSET = 21
PALETTE_LEN = 21          # 7 renk x RGB
SLOTS = 7
COLORS_END = 506          # renk bloğunun 5A A5'i burada

RGB = tuple[int, int, int]


class SettingsBlock:
    def __init__(self, data: bytes):
        if len(data) != SETTINGS_LEN:
            raise ValueError(f"ayar bloğu {len(data)} byte, {SETTINGS_LEN} olmalı")
        if data[-2:] != TRAILER:
            raise ValueError("ayar bloğu 5A A5 ile bitmiyor")
        self.data = bytearray(data)

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    def _pair(self, effect: int) -> int:
        off = PAIR_BASE + 2 * effect
        if not 0 <= off + 1 < SETTINGS_LEN - 2:
            raise ValueError(f"efekt {effect} ayar bloğunun dışında")
        return off

    @property
    def effect(self) -> int:
        return self.data[EFFECT_OFFSET]

    @effect.setter
    def effect(self, value: int) -> None:
        self._pair(value)
        self.data[EFFECT_OFFSET] = value

    def brightness(self, effect: int | None = None) -> int:
        return self.data[self._pair(self.effect if effect is None else effect)]

    def set_brightness(self, value: int, effect: int | None = None) -> None:
        if not 0 <= value <= 4:
            raise ValueError("parlaklık 0-4")
        self.data[self._pair(self.effect if effect is None else effect)] = value

    def speed(self, effect: int | None = None) -> int:
        return self.data[self._pair(self.effect if effect is None else effect) + 1] >> 4

    def set_speed(self, value: int, effect: int | None = None) -> None:
        if not 0 <= value <= 4:
            raise ValueError("hız 0-4")
        off = self._pair(self.effect if effect is None else effect) + 1
        self.data[off] = (value << 4) | (self.data[off] & 0x0F)

    def color_mode(self, effect: int | None = None) -> int:
        return self.data[self._pair(self.effect if effect is None else effect) + 1] & 0x0F

    def set_color_mode(self, value: int, effect: int | None = None) -> None:
        if not 0 <= value <= 0x0F:
            raise ValueError("renk modu 0-15")
        off = self._pair(self.effect if effect is None else effect) + 1
        self.data[off] = (self.data[off] & 0xF0) | value


class ColorBlock:
    def __init__(self, data: bytes):
        if len(data) != COLORS_LEN:
            raise ValueError(f"renk bloğu {len(data)} byte, {COLORS_LEN} olmalı")
        self.data = bytearray(data)

    def to_bytes(self) -> bytes:
        return bytes(self.data)

    @property
    def fixed_rgb(self) -> tuple[int, int, int]:
        r, g, b = self.data[FIXED_RGB_OFFSET:FIXED_RGB_OFFSET + 3]
        return r, g, b

    @fixed_rgb.setter
    def fixed_rgb(self, rgb: tuple[int, int, int]) -> None:
        self.data[FIXED_RGB_OFFSET:FIXED_RGB_OFFSET + 3] = bytes(rgb)

    def _slot(self, effect: int, slot: int) -> int:
        if not 0 <= slot < SLOTS:
            raise ValueError(f"palet yuvası {slot}, 0-{SLOTS - 1} olmalı")
        off = PALETTE_LEN * effect
        if effect < 1 or off + PALETTE_LEN > COLORS_END:
            raise ValueError(f"efekt {effect} renk bloğunun dışında")
        return off + 3 * slot

    def color(self, effect: int, slot: int = 0) -> RGB:
        off = self._slot(effect, slot)
        r, g, b = self.data[off:off + 3]
        return r, g, b

    def set_color(self, effect: int, rgb: RGB, slot: int = 0) -> None:
        off = self._slot(effect, slot)
        self.data[off:off + 3] = bytes(rgb)

    def palette(self, effect: int) -> list[RGB]:
        return [self.color(effect, s) for s in range(SLOTS)]
