"""Klavyenin kendi (donanım) efektleri.

İsimler: resmi uygulamanın Text/en/text.xml (tc_kb_ledN). Yetenekler: KB.ini LedOptN satırları
("hw effect speed light direct random color"). LedMask=0x22120 resmi arayüzde gizlenen efektler
(bit n-1 = efekt n): 6, 9, 14, 18. Doğrulanan id'ler: 1 Fixed_on, 2 Respire, 3 Rainbow.
19-20 için LedOpt satırı yok, doğrulanmadı.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HwEffect:
    id: int
    name: str
    speed: bool        # hız ayarı var mı
    brightness: bool   # parlaklık ayarı var mı
    color: bool        # tek renk seçilebiliyor mu
    random: bool       # renkli (gökkuşağı) modu var mı
    hidden: bool       # resmi arayüzde gizli
    verified: bool = False


# id: (isim, speed, light, random, color)
_TABLE = {
    1: ("Fixed_on", 0, 1, 1, 1),
    2: ("Respire", 1, 1, 1, 1),
    3: ("Rainbow", 1, 1, 0, 0),
    4: ("Flash_away", 1, 1, 1, 1),
    5: ("Raindrops", 1, 1, 1, 1),
    6: ("Rainbow_wheel", 1, 1, 1, 1),
    7: ("Ripples_shining", 1, 1, 1, 1),
    8: ("Stars_twinkle", 1, 1, 1, 1),
    9: ("Shadow_disappear", 1, 1, 1, 1),
    10: ("Retro_snake", 1, 1, 1, 1),
    11: ("Neon_stream", 1, 1, 1, 1),
    12: ("Reaction", 1, 1, 1, 1),
    13: ("Sine_wave", 1, 1, 1, 1),
    14: ("Retinue_scanning", 1, 1, 1, 1),
    15: ("Rotating_windmill", 1, 1, 0, 0),
    16: ("Colorful_waterfall", 1, 1, 0, 0),
    17: ("Blossoming", 1, 1, 0, 0),
    18: ("Rotating_storm", 1, 1, 1, 1),
    19: ("Self-define", 0, 1, 0, 0),
    20: ("OFF", 0, 0, 0, 0),
}
_HIDDEN = {6, 9, 14, 18}
_VERIFIED = {1, 2, 3}

EFFECTS: dict[int, HwEffect] = {
    i: HwEffect(i, n, bool(s), bool(l), bool(c), bool(r), i in _HIDDEN, i in _VERIFIED)
    for i, (n, s, l, r, c) in _TABLE.items()
}

FIXED_ON = 1
COLOR_MODE_CUSTOM = 0
COLOR_MODE_RAINBOW = 7


def name(effect_id: int) -> str:
    e = EFFECTS.get(effect_id)
    return e.name if e else f"#{effect_id}"
