"""Desteklenen klavyeler.

Model ID = resmi uygulamanın KB.ini dosyalarındaki `Psd` satırının son byte'ı (alıcının 0x05 cevabında da, kablolu
tanıma cevabında da aynı yerde). Üç profilin tuş ve LED tablosu ([KEY] ve LedOpt satırları) birebir aynı
(Dev\\kb\\F87PRO, Dev\\kb\\1, Dev\\kb\\wired karşılaştırıldı): hepsine tek düzen (layouts/f87.json) yeter.
"""
from __future__ import annotations

MODELS = {
    0x0B: "F87 Pro",          # Dev\kb\F87PRO, Psd 3,0,0,0,1,b: alıcıyla doğrulandı
    0x8F: "F87",              # Dev\kb\1, Psd 3,0,0,0,0,8f
    0xA9: "F87 Pro Wired",    # Dev\kb\wired, Psd 3,0,0,0,0,a9 (yalnız kablolu sürüm)
}
# Aynı alıcıyı kullanan ama tuş düzeni farklı modeller (OpenRGB #5166): bağlanır ama düzen tutmaz
OTHER_MODELS = {0xA4: "F99", 0xCD: "F75"}


def name(model_id: int | None) -> str | None:
    if model_id is None:
        return None
    if model_id in MODELS:
        return f"AULA {MODELS[model_id]}"
    if model_id in OTHER_MODELS:
        return f"AULA {OTHER_MODELS[model_id]} (tuş düzeni desteklenmiyor)"
    return f"Bilinmeyen model 0x{model_id:02X}"
