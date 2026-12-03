from aula87.input.keycodes import SCAN, key_from_raw
from aula87.layout import Layout


def test_every_layout_key_has_a_scan_code():
    missing = [k.id for k in Layout.load().keys if k.id not in SCAN and k.id not in ("Fn", "Pause")]
    assert missing == []          # Fn donanımda işlenir, Pause VK ile tanınır


def test_scan_codes_are_unique():
    assert len(set(SCAN.values())) == len(SCAN)


def test_raw_records_map_to_keys():
    assert key_from_raw(0x1E, False, False, 0x41) == "KeyA"
    assert key_from_raw(0x1E, False, False, 0x51) == "KeyA"     # düzen VK'yı değiştirse de tarama kodu aynı
    assert key_from_raw(0x1D, False, False, 0x11) == "ControlLeft"
    assert key_from_raw(0x1D, True, False, 0x11) == "ControlRight"
    assert key_from_raw(0x48, True, False, 0x26) == "ArrowUp"
    assert key_from_raw(0x2A, True, False, 0xFF) is None         # Shift+ok tuşlarının sahte Shift'i
    assert key_from_raw(0x1D, False, True, 0x13) == "Pause"
    assert key_from_raw(0x45, False, False, 0xFF) is None        # Pause'un ikinci yarısı
    assert key_from_raw(0x37, True, False, 0x2C) == "PrintScreen"
    assert key_from_raw(0x54, False, False, 0x2C) == "PrintScreen"
