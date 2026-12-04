"""Windows ile başlatma: HKCU\\...\\Run altında "Aula87" değeri (yönetici gerekmez).

Yalnızca paketlenmiş sürümde (Aula87.exe) çalışır; geliştirme sürümünde kayıt yazılmaz.
"""
from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Aula87"


def command() -> str | None:
    """Kayda yazılacak komut; geliştirme sürümünde None."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --hidden'
    return None


def available() -> bool:
    return sys.platform == "win32" and command() is not None


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            value, _ = winreg.QueryValueEx(k, NAME)
    except OSError:
        return False
    return bool(value)


def set_enabled(on: bool) -> bool:
    """Kaydı yazar ya da siler. Yapılamadıysa (geliştirme sürümü, erişim) False."""
    cmd = command()
    if sys.platform != "win32" or (on and cmd is None):
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, cmd)
            else:
                try:
                    winreg.DeleteValue(k, NAME)
                except FileNotFoundError:
                    pass
    except OSError:
        log.exception("Windows ile başlatma ayarlanamadı")
        return False
    return True
