"""Dosya yolları: paket içi kaynaklar, kullanıcı ayarları, loglar."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP = "Aula87"


def _base() -> Path:
    # PyInstaller paketinde kaynaklar _MEIPASS altında
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS")) / "aula87"
    return Path(__file__).resolve().parent


def resource(*parts: str) -> Path:
    return _base().joinpath("resources", *parts)


def config_dir() -> Path:
    p = Path(os.environ.get("APPDATA", Path.home())) / APP
    p.mkdir(parents=True, exist_ok=True)
    return p


def local_dir() -> Path:
    p = Path(os.environ.get("LOCALAPPDATA", Path.home())) / APP
    p.mkdir(parents=True, exist_ok=True)
    return p
