"""Klavyenin kendi (donanım) efektleri.

İsimler: resmi uygulamanın Text/en/text.xml (tc_kb_ledN). Yetenekler: KB.ini LedOptN satırları
("hw effect speed light direct random color"). LedMask=0x22120 resmi arayüzde gizlenen efektler
(bit n-1 = efekt n): 6, 9, 14, 18. Doğrulanan id'ler: 1 Fixed_on, 2 Respire, 3 Rainbow.

Numara = LedOpt sırası (1-20), gizliler dahil; arayüzdeki görünen sıra değil. Dayanak (PROTOCOL.md, "Renk bloğu"):
resmi uygulamanın yazdığı ayar bloğunda 1-20 için ayrı parlaklık/hız çifti var (17-20'nin varsayılanı farklı) ve renk
bloğundaki paletler tam 13'te bitiyor: görünen ve renk seçilebilen son efekt LedOpt sırasıyla 13 (Sine_wave). Görünen
sırayla olsaydı 11 olurdu.

Klavyeye yazılan kod (`code`) LedOpt satırının ilk sütunu ("hw"): 1-18 numarayla aynı, Self-define 21, OFF 0. Ayar
bloğunda etkin efekt ve parlaklık/hız çifti bu kodla (PROTOCOL.md, "Tuş tuş renk (kalıcı)": resmi uygulama
Self-define için 0x15 yazdı). Arayüz ve ayarlar numarayı kullanır.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HwEffect:
    id: int
    name: str          # resmi uygulamadaki adı
    label: str         # arayüzdeki adı
    speed: bool        # hız ayarı var mı
    brightness: bool   # parlaklık ayarı var mı
    color: bool        # tek renk seçilebiliyor mu
    random: bool       # renkli (gökkuşağı) modu var mı
    hidden: bool       # resmi arayüzde gizli
    verified: bool = False
    code: int = 0      # klavyeye yazılan kod (KB.ini LedOpt ilk sütunu)


# id: (isim, arayüz adı, speed, light, random, color)
_TABLE = {
    1: ("Fixed_on", "Sabit", 0, 1, 1, 1),
    2: ("Respire", "Nefes", 1, 1, 1, 1),
    3: ("Rainbow", "Gökkuşağı", 1, 1, 0, 0),
    4: ("Flash_away", "Parlayıp sönme", 1, 1, 1, 1),
    5: ("Raindrops", "Damlalar", 1, 1, 1, 1),
    6: ("Rainbow_wheel", "Gökkuşağı çarkı", 1, 1, 1, 1),
    7: ("Ripples_shining", "Parlayan halkalar", 1, 1, 1, 1),
    8: ("Stars_twinkle", "Yıldızlar", 1, 1, 1, 1),
    9: ("Shadow_disappear", "Kaybolan gölge", 1, 1, 1, 1),
    10: ("Retro_snake", "Yılan", 1, 1, 1, 1),
    11: ("Neon_stream", "Neon akış", 1, 1, 1, 1),
    12: ("Reaction", "Tepki", 1, 1, 1, 1),
    13: ("Sine_wave", "Sinüs dalgası", 1, 1, 1, 1),
    14: ("Retinue_scanning", "Tarama", 1, 1, 1, 1),
    15: ("Rotating_windmill", "Yel değirmeni", 1, 1, 0, 0),
    16: ("Colorful_waterfall", "Renkli şelale", 1, 1, 0, 0),
    17: ("Blossoming", "Çiçek açma", 1, 1, 0, 0),
    18: ("Rotating_storm", "Dönen fırtına", 1, 1, 1, 1),
    19: ("Self-define", "Kendi deseni", 0, 1, 0, 0),
    20: ("OFF", "Kapalı", 0, 0, 0, 0),
}
_HIDDEN = {6, 9, 14, 18}
_VERIFIED = {1, 2, 3}
_CODES = {19: 21, 20: 0}          # gerisi numarayla aynı

EFFECTS: dict[int, HwEffect] = {
    i: HwEffect(i, n, lb, bool(s), bool(l), bool(c), bool(r), i in _HIDDEN, i in _VERIFIED, _CODES.get(i, i))
    for i, (n, lb, s, l, r, c) in _TABLE.items()
}
BY_CODE: dict[int, HwEffect] = {e.code: e for e in EFFECTS.values()}

FIXED_ON = 1
SELF_DEFINE = 19
OFF = 20
COLOR_MODE_CUSTOM = 0
COLOR_MODE_RAINBOW = 7
LEVELS = 5            # parlaklık ve hız 0-4


def name(effect_id: int) -> str:
    e = EFFECTS.get(effect_id)
    return e.name if e else f"#{effect_id}"


def code_name(code: int) -> str:
    """Ayar bloğundaki koddan ad (araçlar için)."""
    e = BY_CODE.get(code)
    return e.name if e else f"kod {code}"
