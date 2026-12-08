"""Klavyenin tuş haritası tablosu: resmi uygulamanın yazdığı blokla birebir, atamaları ayırma."""
from pathlib import Path

import pytest

from aula87.device import protocol as P
from aula87.device.keytable import LAYER_FN1, KeyTable, entry
from aula87.layout import Layout

DATA = Path(__file__).resolve().parents[2] / "data"
# resmi uygulamanın kayıtta yazdığı tablo: CapsLock -> Esc ve kullanıcının önceki atamaları, geri kalanı fabrika
OFFICIAL = (DATA / "keymap_official.bin").read_bytes()
OFFICIAL_MAP = {"CapsLock": "Escape", "Insert": "Numpad4", "ScrollLock": "Numpad8", "Home": "Numpad5",
                "PageUp": "Numpad6", "PageDown": "NumLock"}


@pytest.fixture(scope="module")
def table():
    return KeyTable.from_layout(Layout.load())


def test_matches_official_table_byte_for_byte(table):
    assert table.build(OFFICIAL_MAP) == OFFICIAL
    default = table.default()
    diff = {i // 4 for i in range(512) if default[i] != OFFICIAL[i]}
    assert diff == {table.leds[k] for k in OFFICIAL_MAP}            # başka hiçbir yuva farklı değil


def test_packets_match_official_first_packet(table):
    packets = P.block_packets(0x01, table.build(OFFICIAL_MAP))
    assert len(packets) == 37 and packets[-1][4] == 8                # 36 x 14 + 8
    assert bytes(packets[0]).hex() == "130125000e00000029000000350000002b0000d0"


def test_entries():
    assert entry("ShiftLeft") == bytes([0, 0x02, 0, 0])
    assert entry("MetaRight") == bytes([0, 0x80, 0, 0])
    assert entry("F13") == bytes([0, 0, 0, 0x68]) and entry("F24") == bytes([0, 0, 0, 0x73])
    assert entry("Numpad0") == bytes([0, 0, 0, 0x62]) and entry("NumpadEnter") == bytes([0, 0, 0, 0x58])
    # resmi uygulamanın kayıttaki yuvaları: End kapalı, Home ses aç
    assert entry("") == bytes(4)
    assert entry("AudioVolumeUp") == bytes.fromhex("020000e9")
    assert entry("@lock") == bytes([0, 0x08, 0, 0x0F])                  # Win+L
    with pytest.raises(ValueError):
        entry("macro:m1")


def test_fn1_factory_table_agrees_with_media_codes(table):
    # FN1 fabrika tablosu (KB.ini [FN1], kayıttakiyle birebir): F7..F12 = önceki, oynat, sonraki, sessiz, ses -, ses +
    fn1 = (DATA / "keymap_fn1_factory.bin").read_bytes()
    assert len(fn1) == 512 and fn1[-2:] == b"\x5a\xa5"
    slot = lambda key: fn1[4 * table.leds[key]:4 * table.leds[key] + 4]
    for key, target in (("F7", "MediaTrackPrevious"), ("F8", "MediaPlayPause"), ("F9", "MediaTrackNext"),
                        ("F10", "AudioVolumeMute"), ("F11", "AudioVolumeDown"), ("F12", "AudioVolumeUp")):
        assert slot(key) == entry(target)
    packets = P.block_packets(0x01, fn1, mode=LAYER_FN1)
    assert bytes(packets[-1]).hex() == "13012524180000000000005aa500000000000074"   # kayıttaki son paket
    assert bytes(packets[0][:5]).hex() == "130125001e"


def test_fn_slot_is_never_written(table):
    assert table.default()[4 * 59:4 * 60] == bytes([0x0D, 0, 0, 0])
    with pytest.raises(ValueError):
        table.build({"Fn": "Escape"})


def test_split_keeps_software_only_mappings(table):
    remap = {"CapsLock": "Escape", "KeyA": "KeyB", "KeyB": "KeyA",          # takas: ikisi de klavyede
             "F1": "AudioVolumeMute", "F3": "",                             # medya, kapatma: klavyede
             "F2": "macro:m1",                                              # yazılamayan makro: yazılımda
             "Insert": "KeyZ", "KeyQ": "F2"}                                # Insert katmanda; F2 yazılımda atanmış
    hw, sw = table.split(remap, layer={"Insert": "Numpad4"})
    assert hw == {"CapsLock": "Escape", "KeyA": "KeyB", "KeyB": "KeyA", "F1": "AudioVolumeMute", "F3": ""}
    assert sw == {"F2": "macro:m1", "Insert": "KeyZ", "KeyQ": "F2"}


def test_split_macros(table):
    macro_keys = {"m1": frozenset({"ControlLeft", "KeyC"}), "m2": frozenset({"MetaLeft", "KeyE"}),
                  "m3": frozenset({"KeyX"})}
    remap = {"F1": "macro:m1", "F2": "macro:m2", "F3": "macro:m3", "KeyX": "KeyY", "F4": "macro:m9"}
    hw, sw = table.split(remap, macro_keys=macro_keys)
    # m3'ün bastığı X klavyede değişiyor ama makronun gönderdiği kod tablodan geçmiyor (yazılımda da öyle): klavyede
    assert hw == {"F1": "macro:m1", "F2": "macro:m2", "F3": "macro:m3", "KeyX": "KeyY"}
    assert sw == {"F4": "macro:m9"}                                      # yazılamayan makro
    hw, sw = table.split(remap, layer={"Home": "Numpad5"}, macro_keys=macro_keys)
    assert "F2" in sw                                                    # katman varken Win'e basan makro
    hw, sw = table.split({**remap, "KeyC": "macro:m9"}, macro_keys=macro_keys)
    assert "F1" in sw                                                    # m1'in bastığı C yazılımda atanmış


def test_split_drops_chains_until_stable(table):
    # KeyC -> KeyD yazılımda kalınca (D katmanda değil ama D yazılımda atanmış) zincir çözülür
    hw, sw = table.split({"KeyC": "KeyD", "KeyD": "macro:m9", "KeyE": "KeyC"})
    assert hw == {} and set(sw) == {"KeyC", "KeyD", "KeyE"}
    hw, _ = table.split({"CapsLock": "MetaLeft"}, layer={"Home": "Numpad5"})
    assert hw == {}                                                    # katman varken gerçek Win gönderilmez
    hw, _ = table.split({"CapsLock": "MetaLeft"})
    assert hw == {"CapsLock": "MetaLeft"}
