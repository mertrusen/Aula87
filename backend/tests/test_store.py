import json

from aula87.config.store import Settings, SettingsStore


def test_roundtrip(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    assert store.load() == Settings()                      # dosya yoksa varsayılanlar
    store.save(Settings(scene="edit", brightness=0.3))
    assert store.load().scene == "edit"
    assert store.load().brightness == 0.3


def test_corrupt_file_falls_back_to_backup(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.save(Settings(scene="twinkle"))
    store.save(Settings(scene="edit"))                     # öncekisi .bak olarak kalır
    store.path.write_text("{ yarım", encoding="utf-8")
    assert store.load().scene == "twinkle"


def test_invalid_field_keeps_valid_ones(tmp_path):
    store = SettingsStore(tmp_path / "settings.json")
    store.path.write_text(json.dumps({"scene": "edit", "brightness": 7, "eski_alan": 1}), encoding="utf-8")
    s = store.load()
    assert s.scene == "edit" and s.brightness == 1.0
