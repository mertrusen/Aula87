"""Dil: kaynak metinler Türkçe; İngilizcesi resources/i18n/en.json'da (arayüzle ortak sözlük, anahtar Türkçe metin).

Arayüz sözlüğü kendisi kullanır (frontend/src/i18n.ts); Python tarafında tepsi menüsü için.
"""
from __future__ import annotations

import json
import logging
from functools import lru_cache

from .paths import resource
from .system import locale as syslocale

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _english() -> dict[str, str]:
    try:
        data = json.loads(resource("i18n", "en.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        log.warning("İngilizce sözlük okunamadı")
        return {}


def resolve(setting: str) -> str:
    """Ayardaki dil ("auto", "tr", "en") -> gerçek dil."""
    return syslocale.ui_language() if setting == "auto" else setting


def tr(text: str, lang: str) -> str:
    """Metnin istenen dildeki hali (sözlükte yoksa kendisi)."""
    return _english().get(text, text) if lang == "en" else text
