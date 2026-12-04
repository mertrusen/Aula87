"""Kullanıcı ayarları: %APPDATA%\\Aula87\\settings.json.

Kaydetme atomik: önce .tmp'ye yazılır, sonra yerine konur; bir önceki hali .bak olarak kalır.
Bozuk ya da eski biçimli dosya uygulamayı düşürmez: okunabilen alanlar alınır, gerisi varsayılan.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..paths import config_dir

log = logging.getLogger(__name__)


LANGUAGES = ("auto", "tr", "en")
# klavyedeki harf baskısı (önizlemede görünen): ABD, ABD dizilimi + Türkçe Q harfleri, Türkçe F
LEGENDS = ("auto", "us", "tr-q", "tr-f")


class Profile(BaseModel):
    """Program öne gelince açılan sahne."""
    model_config = ConfigDict(extra="ignore")

    exe: str = Field(min_length=1, max_length=260)     # küçük harfle, ör. "afterfx.exe"
    name: str = Field("", max_length=80)
    scene: str = Field(min_length=1)


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    lighting_enabled: bool = True
    scene: str = "wave"
    brightness: float = Field(1.0, ge=0.0, le=1.0)
    close_to_tray: bool = True
    language: str = Field("auto", pattern="^(auto|tr|en)$")
    legends: str = Field("auto", pattern="^(auto|us|tr-q|tr-f)$")
    profiles_enabled: bool = True
    profiles: list[Profile] = Field(default_factory=list)


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = path or config_dir() / "settings.json"

    def _read(self, path: Path) -> dict | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            log.warning("ayar dosyası okunamadı: %s", path)
            return None

    def load(self) -> Settings:
        data = self._read(self.path)
        if data is None:
            data = self._read(self.path.with_suffix(".bak"))
        if data is None:
            return Settings()
        try:
            return Settings.model_validate(data)
        except ValidationError:
            # alan alan kurtar: geçerli olanlar kalsın
            ok = {}
            for name in Settings.model_fields:
                if name in data:
                    try:
                        Settings.model_validate({name: data[name]})
                        ok[name] = data[name]
                    except ValidationError:
                        pass
            log.warning("ayar dosyasında geçersiz alanlar var, onlar varsayılana döndü")
            return Settings.model_validate(ok)

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(settings.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        if self.path.exists():
            shutil.copyfile(self.path, self.path.with_suffix(".bak"))
        os.replace(tmp, self.path)  # ana dosya hiçbir an yarım ya da yok değil
