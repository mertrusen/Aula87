"""Kablolu F87'nin USB arayüzlerini listeler (yalnızca okur, klavyeye hiçbir şey göndermez).

    .\\.venv\\Scripts\\python.exe tools\\wired_info.py

Kablo takılıyken çalıştır: her HID arayüzünün usage page'i ve Windows'un bildirdiği rapor boyutları yazılır. Uygulama
yalnızca "feature 520 B, ID 6" olan arayüzle konuşur (PROTOCOL.md "Kablolu bağlantı").
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import hid  # noqa: E402

from aula87.device import wired  # noqa: E402


def main() -> int:
    found = [d for d in hid.enumerate(wired.VID, wired.PID)]
    if not found:
        print(f"Kablolu klavye yok (VID {wired.VID:04X} PID {wired.PID:04X}). Kabloyu tak, klavyenin modunu kabloya al.")
        return 1
    for d in sorted(found, key=lambda x: (x["interface_number"], x["usage_page"], x["usage"])):
        caps = wired.report_caps(d["path"])
        line = (f"if {d['interface_number']}  usage_page 0x{d['usage_page']:04X}  usage 0x{d['usage']:04X}  "
                f"{d.get('product_string') or ''}")
        if caps:
            ids = ",".join(str(i) for i in sorted(caps.feature_ids)) or "-"
            line += f"\n      giriş {caps.input} B, çıkış {caps.output} B, feature {caps.feature} B (ID {ids})"
            if caps.ok:
                line += "  <- uygulamanın kullanacağı kanal"
        print(line)
    ok = [d for d in wired.candidates() if (c := wired.report_caps(d["path"])) and c.ok]
    print("\nUygun kanal bulundu." if ok else "\nUygun kanal yok: uygulama bu klavyeye hiçbir şey göndermez.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
