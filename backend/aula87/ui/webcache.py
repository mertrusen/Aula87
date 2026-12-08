"""WebView2'nin önbelleği arayüzden eski kalmasın.

pywebview'un yerel sunucusu (127.0.0.1:42001) Cache-Control göndermiyor: kendi koyduğu `no-cache` başlığını bottle'ın
`static_file` yanıtı eziyor (yanıt nesnesi başlıkları baştan yazıyor). WebView2 de index.html'i Last-Modified'a bakarak
saatlerce önbellekten açıyor, sunucuya hiç sormuyor. Arayüz yeniden derlenince ya da sürüm yükselince pencere yeni arka
uçla eski paketi çalıştırıyordu (görüldü: Klavye sekmesinde efekt listesi kilitliydi, eski arayüz artık gönderilmeyen
bir alana bakıyordu).

index.html'in içinde paketlerin hash'li adları var: içeriği değişince WebView2'nin HTTP ve kod önbelleği pencere
açılmadan silinir. Yerel depolama (arayüzün kendi ayarları) ayrı klasörde, dokunulmaz.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path

log = logging.getLogger(__name__)

STAMP = "ui_stamp"
CACHES = ("Cache", "Code Cache")


def drop_stale_cache(storage: Path, index: Path) -> bool:
    """Arayüz paketi son açılıştan beri değiştiyse önbelleği siler. Silindiyse True. Silinemeyen (kilitli) dosya
    kalırsa damga yazılmaz, bir sonraki açılışta yeniden denenir."""
    stamp = hashlib.sha1(index.read_bytes()).hexdigest()
    mark = storage / STAMP
    try:
        if mark.read_text(encoding="ascii").strip() == stamp:
            return False
    except OSError:
        pass
    root = storage / "EBWebView" / "Default"
    for name in CACHES:
        shutil.rmtree(root / name, ignore_errors=True)
    left = [name for name in CACHES if (root / name).exists()]
    if left:
        log.warning("WebView2 önbelleği silinemedi (%s): pencere eski arayüzü açabilir", ", ".join(left))
        return False
    try:
        storage.mkdir(parents=True, exist_ok=True)
        mark.write_text(stamp, encoding="ascii")
    except OSError:
        log.exception("arayüz damgası yazılamadı")
    log.info("arayüz paketi değişmiş: WebView2 önbelleği temizlendi")
    return True
