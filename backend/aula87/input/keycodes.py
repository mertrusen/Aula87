"""Fiziksel tuş kimliği (DOM `code` adları: KeyA, Backslash...) <-> Windows tarama kodu (set 1, E0 öneki).

Tarama kodu klavye düzeninden bağımsızdır: Türkçe Q, F ya da ABD düzeninde aynı fiziksel tuş aynı kodu verir. VK kodu
ise düzene göre değişir (Türkçe F'de harfler başka VK verir), o yüzden tuş tanıma tarama koduyla yapılır.
Kaynak: UI Events KeyboardEvent code spesifikasyonundaki tarama kodu tablosu.
"""
from __future__ import annotations

# code -> (tarama kodu, E0 önekli mi)
SCAN: dict[str, tuple[int, bool]] = {
    "Escape": (0x01, False),
    "F1": (0x3B, False), "F2": (0x3C, False), "F3": (0x3D, False), "F4": (0x3E, False), "F5": (0x3F, False),
    "F6": (0x40, False), "F7": (0x41, False), "F8": (0x42, False), "F9": (0x43, False), "F10": (0x44, False),
    "F11": (0x57, False), "F12": (0x58, False),
    "Backquote": (0x29, False),
    "Digit1": (0x02, False), "Digit2": (0x03, False), "Digit3": (0x04, False), "Digit4": (0x05, False),
    "Digit5": (0x06, False), "Digit6": (0x07, False), "Digit7": (0x08, False), "Digit8": (0x09, False),
    "Digit9": (0x0A, False), "Digit0": (0x0B, False),
    "Minus": (0x0C, False), "Equal": (0x0D, False), "Backspace": (0x0E, False),
    "Tab": (0x0F, False),
    "KeyQ": (0x10, False), "KeyW": (0x11, False), "KeyE": (0x12, False), "KeyR": (0x13, False), "KeyT": (0x14, False),
    "KeyY": (0x15, False), "KeyU": (0x16, False), "KeyI": (0x17, False), "KeyO": (0x18, False), "KeyP": (0x19, False),
    "BracketLeft": (0x1A, False), "BracketRight": (0x1B, False), "Backslash": (0x2B, False),
    "CapsLock": (0x3A, False),
    "KeyA": (0x1E, False), "KeyS": (0x1F, False), "KeyD": (0x20, False), "KeyF": (0x21, False), "KeyG": (0x22, False),
    "KeyH": (0x23, False), "KeyJ": (0x24, False), "KeyK": (0x25, False), "KeyL": (0x26, False),
    "Semicolon": (0x27, False), "Quote": (0x28, False), "Enter": (0x1C, False),
    "ShiftLeft": (0x2A, False),
    "KeyZ": (0x2C, False), "KeyX": (0x2D, False), "KeyC": (0x2E, False), "KeyV": (0x2F, False), "KeyB": (0x30, False),
    "KeyN": (0x31, False), "KeyM": (0x32, False),
    "Comma": (0x33, False), "Period": (0x34, False), "Slash": (0x35, False), "ShiftRight": (0x36, False),
    "IntlBackslash": (0x56, False),
    "ControlLeft": (0x1D, False), "MetaLeft": (0x5B, True), "AltLeft": (0x38, False), "Space": (0x39, False),
    "AltRight": (0x38, True), "MetaRight": (0x5C, True), "ContextMenu": (0x5D, True), "ControlRight": (0x1D, True),
    "PrintScreen": (0x37, True), "ScrollLock": (0x46, False),
    "Insert": (0x52, True), "Home": (0x47, True), "PageUp": (0x49, True),
    "Delete": (0x53, True), "End": (0x4F, True), "PageDown": (0x51, True),
    "ArrowUp": (0x48, True), "ArrowLeft": (0x4B, True), "ArrowDown": (0x50, True), "ArrowRight": (0x4D, True),
}

FROM_SCAN: dict[tuple[int, bool], str] = {v: k for k, v in SCAN.items()}
# tarama kodu tek başına yetmeyen tuşlar
FROM_SCAN[(0x54, False)] = "PrintScreen"      # Alt+PrintScreen (SysRq)
FROM_SCAN[(0x46, True)] = "Pause"             # Ctrl+Pause (Break)

VK_PAUSE = 0x13
VK_FAKE = 0xFF        # klavyenin eklediği sahte kodlar (Shift+gezinme, PrintScreen öneki, Pause'un ikinci yarısı)


def key_from_raw(make: int, e0: bool, e1: bool, vkey: int) -> str | None:
    """Raw Input klavye kaydından fiziksel tuş kimliği (bilinmiyorsa None)."""
    if vkey == VK_PAUSE:
        return "Pause"
    if vkey == VK_FAKE or e1:
        return None
    return FROM_SCAN.get((make, e0))
