"""Klavyenin hafızasındaki tuş haritası. Resmi uygulamanın trafiğinden çözüldü (PROTOCOL.md, "Tuş haritası, makro,
kalıcı tuş tuş renk"). Saf kod: donanıma dokunmaz.

Tablo `0x01` ile yazılır (okuma komutu yok: resmi uygulama da okumuyor, her kaydette bütün tabloyu yazıyor). Paketlerin
uzunluk byte'ının üst yarısı katman: 0 Default, 1 FN1, 2 FN2. 512 byte = 128 yuva x 4 byte, son iki byte 5A A5.
Yuva numarası = tuşun LED numarası (KB.ini).
  00 MM 00 KK  tuş: MM değiştirici bit maskesi (01 LCtrl ... 80 RWin), KK HID kodu. Kısayol da böyle (Ctrl+Shift+Z =
               00 03 00 1D); değiştirici tuşun kendisi yalnız biti taşır. 00 00 00 00 = tuş kapalı.
  02 00 HH LL  medya (HID tüketici sayfası, 16 bit: E9 ses aç, 0192 hesap makinesi).
  03 KP SN SR  makro: KP kip (01 SN kez, 02 başka tuşa basılana kadar, 04 basılı tuttukça), SR makro bloğundaki sıra
               (`hwmacro.py`).
  0D 00 00 00  Fn (dokunulmaz). 07 / 08: FN1 katmanındaki klavye işlevleri (ışık, Win kilidi ...).
Aula87 yalnızca Default katmanı yazar; FN1'in fabrika tablosu `data/keymap_fn1_factory.bin` (KB.ini [FN1]), FN2'ninki
boş. Klavyeye yazılamayanlar yazılımda kalır (`split`).
"""
from __future__ import annotations

from typing import AbstractSet, Iterable, Mapping

TABLE_LEN = 512
TRAILER = b"\x5a\xa5"
SLOTS = 128
FN = "Fn"
FN_ENTRY = b"\x0d\x00\x00\x00"
DISABLED = b"\x00\x00\x00\x00"
LAYER_DEFAULT, LAYER_FN1, LAYER_FN2 = 0, 1, 2
LOCK = "@lock"          # keymap.LOCK: Win+L (klavyeden gelen gerçek Win+L ekranı kilitler)
MACRO = "macro:"        # keymap.MACRO

MOD_BITS: dict[str, int] = {
    "ControlLeft": 0x01, "ShiftLeft": 0x02, "AltLeft": 0x04, "MetaLeft": 0x08,
    "ControlRight": 0x10, "ShiftRight": 0x20, "AltRight": 0x40, "MetaRight": 0x80,
}
# değiştirici tuşların HID kodları (makro olaylarında)
MOD_USAGE: dict[str, int] = {k: 0xE0 + i for i, k in enumerate(MOD_BITS)}

USAGE: dict[str, int] = {
    **{f"Key{chr(ord('A') + i)}": 0x04 + i for i in range(26)},
    **{f"Digit{i}": 0x1D + i for i in range(1, 10)}, "Digit0": 0x27,
    "Enter": 0x28, "Escape": 0x29, "Backspace": 0x2A, "Tab": 0x2B, "Space": 0x2C, "Minus": 0x2D, "Equal": 0x2E,
    "BracketLeft": 0x2F, "BracketRight": 0x30, "Backslash": 0x31, "Semicolon": 0x33, "Quote": 0x34,
    "Backquote": 0x35, "Comma": 0x36, "Period": 0x37, "Slash": 0x38, "CapsLock": 0x39,
    **{f"F{i}": 0x39 + i for i in range(1, 13)},
    "PrintScreen": 0x46, "ScrollLock": 0x47, "Pause": 0x48, "Insert": 0x49, "Home": 0x4A, "PageUp": 0x4B,
    "Delete": 0x4C, "End": 0x4D, "PageDown": 0x4E, "ArrowRight": 0x4F, "ArrowLeft": 0x50, "ArrowDown": 0x51,
    "ArrowUp": 0x52, "NumLock": 0x53, "NumpadDivide": 0x54, "NumpadMultiply": 0x55, "NumpadSubtract": 0x56,
    "NumpadAdd": 0x57, "NumpadEnter": 0x58, **{f"Numpad{i}": 0x58 + i for i in range(1, 10)}, "Numpad0": 0x62,
    "NumpadDecimal": 0x63, "IntlBackslash": 0x64, "ContextMenu": 0x65,
    **{f"F{i}": 0x68 + i - 13 for i in range(13, 25)},
}

# medya hedefleri: HID tüketici sayfası (resmi uygulamanın Multimedia sekmesi ve KB.ini FN1 satırlarıyla aynı kodlar)
CONSUMER: dict[str, int] = {
    "AudioVolumeMute": 0xE2, "AudioVolumeDown": 0xEA, "AudioVolumeUp": 0xE9,
    "MediaTrackNext": 0xB5, "MediaTrackPrevious": 0xB6, "MediaStop": 0xB7, "MediaPlayPause": 0xCD,
}

WIN_KEYS = ("MetaLeft", "MetaRight")


def key_target(target: str) -> bool:
    """HID klavye sayfasında bir tuş mu (makro olayı olabilir mi)?"""
    return target in MOD_BITS or target in USAGE


def entry(target: str) -> bytes:
    """Hedefin yuva içeriği ("" = tuş kapalı). Makro ve yazılamayan hedefte ValueError."""
    if target == "":
        return DISABLED
    if target in MOD_BITS:
        return bytes((0, MOD_BITS[target], 0, 0))
    if target in USAGE:
        return bytes((0, 0, 0, USAGE[target]))
    if target in CONSUMER:
        return bytes((2, 0)) + CONSUMER[target].to_bytes(2, "big")
    if target == LOCK:
        return bytes((0, MOD_BITS["MetaLeft"], 0, USAGE["KeyL"]))
    raise ValueError(f"klavyeye yazılamayan hedef: {target}")


def writable_target(target: str) -> bool:
    """Makro dışında klavyeye yazılabilen hedef mi?"""
    return target == "" or key_target(target) or target in CONSUMER or target == LOCK


def empty_table() -> bytearray:
    data = bytearray(TABLE_LEN)
    data[-2:] = TRAILER
    return data


class KeyTable:
    """Klavyedeki tuşların yuvaları (LED numarası). `leds`: tuş kimliği -> LED numarası (klavye haritasından)."""

    def __init__(self, leds: Mapping[str, int]):
        bad = [k for k, i in leds.items() if not 0 <= i < SLOTS - 1]
        if bad:
            raise ValueError(f"yuva dışı LED: {bad}")
        self.leds = dict(leds)
        missing = [k for k in self.leds if k != FN and not key_target(k)]
        if missing:
            raise ValueError(f"HID kodu bilinmeyen tuş: {missing}")

    @classmethod
    def from_layout(cls, layout) -> "KeyTable":
        return cls({k.id: k.led for k in layout.keys})

    def writable_source(self, key: str) -> bool:
        return key in self.leds and key != FN

    def default(self) -> bytearray:
        """Default katmanın fabrika tablosu: her tuş kendisi, Fn yuvası 0D."""
        data = empty_table()
        for key, led in self.leds.items():
            data[4 * led:4 * led + 4] = FN_ENTRY if key == FN else entry(key)
        return data

    def build(self, mapping: Mapping[str, str], macro_slots: Mapping[str, bytes] | None = None) -> bytes:
        """Fabrika tablosu + atamalar (kaynak -> hedef). Makro hedefinin yuvası `macro_slots`'tan (makro id -> 4 byte,
        `hwmacro.plan`). Yazılamayan atamada ValueError."""
        data = self.default()
        for src, dst in mapping.items():
            if not self.writable_source(src):
                raise ValueError(f"bu tuş klavyeye yazılamaz: {src}")
            if dst.startswith(MACRO):
                slot = (macro_slots or {}).get(dst[len(MACRO):])
                if slot is None:
                    raise ValueError(f"klavyeye yazılamayan makro: {dst}")
            else:
                slot = entry(dst)
            led = self.leds[src]
            data[4 * led:4 * led + 4] = slot
        return bytes(data)

    def split(self, remap: Mapping[str, str], layer: Iterable[str] = (),
              macro_keys: Mapping[str, AbstractSet[str]] | None = None) -> tuple[dict[str, str], dict[str, str]]:
        """Tek tuş atamalarını (klavyeye yazılacak, yazılımda kalacak) diye ayır. Sonuç yazılımdakiyle aynı davranmalı:

        - Klavye kaynağı fiziksel tuş olarak değiştirir; yazılım (kanca) da tuşu kimliğinden tanır. Win katmanındaki bir
          tuş klavyede değişirse katman onu tanıyamaz: o atama yazılımda kalır.
        - Klavyenin gönderdiği tuşu kanca bir daha değiştirir (yazılımın kendi gönderdiğine dokunulmuyor). Hedefi ya da
          makrosunun bastığı tuşlardan biri yazılımda atanmış bir tuş olan atama yazılımda kalır.
        - Win katmanı varken Win gönderen atama (hedef Win, Win+L, Win'e basan makro) yazılımda kalır: klavyeden gelen
          gerçek Win katmanı açardı.
        - Makro yalnızca `macro_keys`'te varsa (klavyeye yazılabilen makro id -> bastığı tuşlar) klavyeye gider.
        """
        layer = set(layer)
        macro_keys = macro_keys or {}

        def sends(d: str) -> AbstractSet[str]:
            if d.startswith(MACRO):
                return macro_keys.get(d[len(MACRO):], frozenset())
            return {"MetaLeft", "KeyL"} if d == LOCK else {d}

        def ok(s: str, d: str) -> bool:
            if not self.writable_source(s) or s in layer:
                return False
            if d.startswith(MACRO):
                if d[len(MACRO):] not in macro_keys:
                    return False
            elif not writable_target(d):
                return False
            return not (layer and sends(d) & set(WIN_KEYS))

        hw = {s: d for s, d in remap.items() if ok(s, d)}
        while True:
            soft = layer | (set(remap) - set(hw))
            drop = [s for s, d in hw.items() if sends(d) & soft]
            if not drop:
                break
            for s in drop:
                del hw[s]
        return hw, {s: d for s, d in remap.items() if s not in hw}
