from aula87.ui.webcache import STAMP, drop_stale_cache


def test_cache_dropped_only_when_ui_bundle_changes(tmp_path):
    storage = tmp_path / "webview"
    index = tmp_path / "index.html"
    root = storage / "EBWebView" / "Default"
    local = root / "Local Storage"

    def fill():
        for d in (root / "Cache" / "Cache_Data", root / "Code Cache" / "js", local):
            d.mkdir(parents=True, exist_ok=True)
            (d / "f").write_bytes(b"x")

    index.write_text('<script src="./assets/index-OLD.js"></script>')
    fill()
    assert drop_stale_cache(storage, index)                 # ilk açılış: damga yok, temizlenir
    assert not (root / "Cache").exists() and not (root / "Code Cache").exists()
    assert (local / "f").exists()                           # arayüzün kendi ayarları kalır
    assert (storage / STAMP).exists()
    fill()
    assert not drop_stale_cache(storage, index)             # paket aynı: önbelleğe dokunulmaz
    assert (root / "Cache" / "Cache_Data" / "f").exists()
    index.write_text('<script src="./assets/index-NEW.js"></script>')
    assert drop_stale_cache(storage, index)                 # yeni derleme: eski index.html önbellekten açılmasın
    assert not (root / "Cache").exists()


def test_missing_webview_folder_is_fine(tmp_path):
    index = tmp_path / "index.html"
    index.write_text("x")
    assert drop_stale_cache(tmp_path / "yok", index)
    assert not drop_stale_cache(tmp_path / "yok", index)
