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


class Keymap(BaseModel):
    """Tuş atamaları: tek tuş değiştirme ve Win basılıyken katmanı. Tuş kimlikleri DOM `code` adları; hedef "" = tuş
    kapalı. İçerik uygulamada keymap.clean ile ayrıca doğrulanır.
    on_keyboard: tek tuş atamalarından (makrolar dahil) yazılabilenler klavyenin hafızasına yazılır (Aula87 kapalıyken
    de çalışır), gerisi yazılımda. 1.1'den beri varsayılan açık; hiç atama yokken klavyeye dokunulmaz. written: Aula87'nin klavyeye son yazdığı atamalar (None = hiç yazmadı, klavyeye
    dokunulmaz); written_sig: yazılan tablo + makro bloğunun özeti (device/hwkeymap.py)."""
    model_config = ConfigDict(extra="ignore")

    enabled: bool = True
    remap: dict[str, str] = Field(default_factory=dict)
    win_layer: dict[str, str] = Field(default_factory=dict)
    on_keyboard: bool = True
    written: dict[str, str] | None = None
    written_sig: str | None = None


class Macro(BaseModel):
    """Yazılım makrosu (input/macros.py). Adımların içeriği uygulamada macros.clean_steps ile ayrıca doğrulanır."""
    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field("", max_length=60)
    mode: str = Field("once", pattern="^(once|hold|toggle)$")
    repeat: int = Field(1, ge=1, le=99)
    steps: list[dict] = Field(default_factory=list)


SETTINGS_VERSION = 2       # 2: "Klavyeye yaz" açık (1.1), eski dosyalar bir kez çevrilir (SettingsStore.migrate)


class Settings(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)

    version: int = SETTINGS_VERSION
    lighting_enabled: bool = True
    scene: str = "wave"
    brightness: float = Field(1.0, ge=0.0, le=1.0)
    close_to_tray: bool = True
    language: str = Field("auto", pattern="^(auto|tr|en)$")
    legends: str = Field("auto", pattern="^(auto|us|tr-q|tr-f)$")
    # ışık akışı: 0 en çok renk ... 4 en akıcı (lighting/engine.py SMOOTHNESS)
    smoothness: int = Field(1, ge=0, le=4)
    profiles_enabled: bool = True
    profiles: list[Profile] = Field(default_factory=list)
    keymap: Keymap = Field(default_factory=Keymap)
    macros: list[Macro] = Field(default_factory=list)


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

    @staticmethod
    def migrate(data: dict) -> dict:
        """Eski sürümün dosyası: 1.0'da "Klavyeye yaz" varsayılan kapalıydı ve çoğu kişi hiç açmadı. 1.1'de atamalar
        uygulama kapalıyken de çalışsın diye bir kez açılır (sonra kullanıcı kapatırsa kapalı kalır)."""
        version = data.get("version", 1)
        if not isinstance(version, int) or version < 2:
            keymap = data.get("keymap")
            if isinstance(keymap, dict):
                keymap["on_keyboard"] = True
            data["version"] = SETTINGS_VERSION
        return data

    def load(self) -> Settings:
        data = self._read(self.path)
        if data is None:
            data = self._read(self.path.with_suffix(".bak"))
        if data is None:
            return Settings()
        data = self.migrate(data)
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
                        if isinstance(data[name], list):     # liste (profiller, makrolar): geçerli öğeler kalsın
                            items = []
                            for item in data[name]:
                                try:
                                    Settings.model_validate({name: [item]})
                                    items.append(item)
                                except ValidationError:
                                    pass
                            ok[name] = items
            log.warning("ayar dosyasında geçersiz alanlar var, onlar varsayılana döndü")
            return Settings.model_validate(ok)

    def save(self, settings: Settings) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(settings.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
        if self.path.exists():
            shutil.copyfile(self.path, self.path.with_suffix(".bak"))
        os.replace(tmp, self.path)  # ana dosya hiçbir an yarım ya da yok değil
