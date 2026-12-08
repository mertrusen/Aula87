"""Makroların klavyeye yazılacak biçimi: resmi uygulamanın bloklarıyla birebir, Aula87 makrosundan çevirme."""
import pytest

from aula87.device import hwmacro as H
from aula87.device import protocol as P

# resmi uygulamanın kayıtta yazdığı bloklar (2026-12-04): "AB" = A bas/bırak, B 300 ms, bırak; "KC" = Ctrl+C
OFFICIAL_AB = bytes.fromhex("040015000441004200000032048000320400012c0580003205")
OFFICIAL_KC_AB = bytes.fromhex("080015001d001500044b004300100032e00000320680003206900032e0"
                               "0441004200000032048000320400012c0580003205")
OFFICIAL_AB_KC = bytes.fromhex("080015001d0015000441004200000032048000320400012c0580003205"
                               "044b004300100032e00000320680003206900032e0")
AB = H.HwMacro("AB", H.MODE_TIMES, 1, ((0x00, 50, 0x04), (0x80, 50, 0x04), (0x00, 300, 0x05), (0x80, 50, 0x05)),
               frozenset({"KeyA", "KeyB"}))
KC = H.HwMacro("KC", H.MODE_TIMES, 3, ((0x10, 50, 0xE0), (0x00, 50, 0x06), (0x80, 50, 0x06), (0x90, 50, 0xE0)),
               frozenset({"ControlLeft", "KeyC"}))


def test_blocks_match_official_byte_for_byte():
    assert H.encode([AB]) == OFFICIAL_AB
    assert H.encode([KC, AB]) == OFFICIAL_KC_AB
    assert H.encode([AB, KC]) == OFFICIAL_AB_KC
    packets = P.block_packets(H.CMD_MACRO_WRITE, OFFICIAL_AB)
    assert [bytes(p).hex() for p in packets] == ["130302000e04001500044100420000003204807c",
                                                 "130302010b00320400012c058000320500000043"]


def test_key_slots_match_official():
    # kayıtta: Pause = AB bir kez, ScrollLock = KC 3 kez, PrtSc = AB basılı tuttukça, Insert = KC başka tuşa kadar
    assert AB.slot(1) == bytes.fromhex("03010101")
    assert KC.slot(0) == bytes.fromhex("03010300")
    hold = H.HwMacro("AB", H.MODE_HOLD, 1, AB.events, AB.keys)
    assert hold.slot(0) == bytes.fromhex("03040100")
    assert H.MODE_UNTIL_ANY == 0x02


def test_convert_aula87_macro():
    spec = {"name": "Kopyala ve yapıştır", "mode": "once", "repeat": 2,
            "steps": [{"t": "down", "key": "ControlLeft"}, {"t": "tap", "key": "KeyC"}, {"t": "wait", "ms": 300},
                      {"t": "wait", "ms": 200}, {"t": "up", "key": "ControlLeft"}]}
    m = H.convert(spec)
    assert m.mode == H.MODE_TIMES and m.count == 2
    assert m.events == ((0x10, 10, 0xE0), (0x00, 10, 0x06), (0x80, 500, 0x06), (0x90, 10, 0xE0))
    assert m.keys == {"ControlLeft", "KeyC"}
    assert m.body()[0] == 16 and m.body()[1:17].decode("utf-16-le") == "Kopyala "   # ad 8 harfe kısalır
    hold = H.convert({"mode": "hold", "repeat": 5, "steps": [{"t": "tap", "key": "Space"}]})
    assert hold.mode == H.MODE_HOLD and hold.count == 1


def test_convert_releases_keys_left_down():
    m = H.convert({"steps": [{"t": "down", "key": "ShiftLeft"}, {"t": "tap", "key": "KeyA"}]})
    assert m.events[-1] == (0x90, 10, 0xE1)                            # Shift sonunda bırakılır


@pytest.mark.parametrize("spec", [
    {"mode": "toggle", "steps": [{"t": "tap", "key": "KeyA"}]},
    {"steps": [{"t": "text", "text": "merhaba"}]},
    {"steps": [{"t": "tap", "key": "AudioVolumeUp"}]},
    {"steps": [{"t": "wait", "ms": 100}, {"t": "tap", "key": "KeyA"}]},
    {"steps": []},
    {"steps": [{"t": "tap", "key": "KeyA"}] + [{"t": "wait", "ms": 60_000}] * 2},
])
def test_convert_rejects_what_keyboard_cannot_do(spec):
    with pytest.raises(ValueError):
        H.convert(spec)
    assert H.why_not(spec)


def test_plan_indexes_and_size_limit():
    tap = {"steps": [{"t": "tap", "key": "KeyA"}]}
    big = {"steps": [{"t": "tap", "key": "KeyA"}] * 60}                # 120 olay: 480 byte
    specs = {"a": tap, "b": {"mode": "toggle", **tap}, "c": big, "d": big, "e": tap}
    block, slots = H.plan(specs, ["a", "b", "c", "d", "e", "missing"])
    assert set(slots) == {"a", "c", "e"}                               # b aç/kapat, d sığmıyor
    assert slots["a"][3] == 0 and slots["c"][3] == 1 and slots["e"][3] == 2
    assert len(block) <= H.MAX_BLOCK
    assert H.plan({}, []) == (b"", {})
