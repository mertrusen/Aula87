"""Windows'un dili ve klavye düzeni: "Otomatik" seçeneği bunlara göre karar verir."""
from __future__ import annotations

import ctypes
import sys

# KLID (klavye düzeni kimliği) -> önizlemedeki harf baskısı
_LAYOUTS = {"0000041F": "tr-q", "0001041F": "tr-f"}


def keyboard_legends() -> str:
    """Etkin klavye düzenine göre: Türkçe Q -> "tr-q", Türkçe F -> "tr-f", diğerleri -> "us"."""
    if sys.platform != "win32":
        return "us"
    try:
        buf = ctypes.create_unicode_buffer(9)
        if ctypes.windll.user32.GetKeyboardLayoutNameW(buf):
            return _LAYOUTS.get(buf.value.upper(), "us")
    except (AttributeError, OSError):
        pass
    return "us"


def ui_language() -> str:
    """Windows arayüz dili Türkçeyse "tr", değilse "en"."""
    if sys.platform != "win32":
        return "en"
    try:
        langid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return "tr"
    return "tr" if langid & 0x3FF == 0x1F else "en"
