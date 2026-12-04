"""İngilizce sözlük: arayüzde ve arka uçta görünen her Türkçe metnin çevirisi var mı, kalıplar tutarlı mı?"""
import importlib.util
import json
import re
from pathlib import Path

from aula87 import i18n
from aula87.lighting.library import SceneLibrary

ROOT = Path(__file__).resolve().parents[2]


def _checker():
    spec = importlib.util.spec_from_file_location("i18n_check", ROOT / "tools" / "i18n_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_visible_string_has_english():
    missing, _ = _checker().check()
    assert missing == [], f"en.json'da çevirisi olmayan metinler (tools/i18n_check.py): {missing[:10]}"


def test_placeholders_survive_translation():
    """Kalıptaki {ad}'lar çeviride de aynen olmalı, yoksa değer yerine kalıp görünür."""
    data = json.loads((ROOT / "backend/aula87/resources/i18n/en.json").read_text(encoding="utf-8"))
    for tr_text, en_text in data.items():
        assert set(re.findall(r"\{\w+\}", tr_text)) == set(re.findall(r"\{\w+\}", en_text)), tr_text


def test_tray_and_backend_lookup():
    assert i18n.tr("Çıkış", "en") == "Quit"
    assert i18n.tr("Çıkış", "tr") == "Çıkış"
    assert i18n.tr("sözlükte olmayan", "en") == "sözlükte olmayan"


def test_new_scene_names_follow_language(tmp_path):
    lib = SceneLibrary(tmp_path / "scenes.json")
    en = lambda s: i18n.tr(s, "en")  # noqa: E731
    assert lib.create(tr=en)["name"] == "New scene"
    assert lib.create(source="wave", tr=en)["name"] == "Wave copy"
    assert lib.create(source="wave")["name"] == "Dalga kopya"
    assert lib.create(tr=en)["name"] == "New scene 2"
