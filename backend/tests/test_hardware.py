"""Klavyenin kendi efekti: okuma, gecikmeli yazma, renk paleti, uykuda bekletme. Sahte cihazla, donanımsız."""
from concurrent.futures import Future
from pathlib import Path

import pytest

from aula87.device import protocol as P
from aula87.device.blocks import ColorBlock, SettingsBlock
from aula87.device.hardware import HardwareEffects, HardwareError
from aula87.events import EventBus

DATA = Path(__file__).resolve().parents[2] / "data"
TEMPLATE = Path(__file__).resolve().parents[1] / "aula87" / "resources" / "colors_template.bin"


class FakeDev:
    def __init__(self):
        self.settings = (DATA / "settings_last.bin").read_bytes()
        self.writes: list[tuple[int, bytes]] = []
        self.asleep = False

    def read_settings(self):
        if self.asleep:
            raise IOError("ayar bloğu okunamadı")
        return self.settings

    def write_block(self, cmd, data):
        if self.asleep:
            raise IOError("onay gelmedi")
        self.writes.append((cmd, bytes(data)))
        if cmd == P.CMD_SETTINGS_WRITE:
            self.settings = bytes(data)


class SyncWorker:
    """İşi hemen, çağıran thread'de çalıştırır (gerçek worker gibi: OSError bağlantıyı koparırdı)."""

    def __init__(self, dev):
        self.dev = dev
        self.awake = True
        self.os_errors = 0

    def submit(self, job, priority=5):
        fut = Future()
        try:
            fut.set_result(job(self.dev))
        except OSError as e:
            self.os_errors += 1
            fut.set_exception(e)
        except Exception as e:
            fut.set_exception(e)
        return fut


def make(tmp_path, dev=None):
    dev = dev or FakeDev()
    bus = EventBus()
    seen = []
    hw = HardwareEffects(SyncWorker(dev), bus, tmp_path / "hw_colors.bin", TEMPLATE, tmp_path / "backup.bin",
                         on_change=seen.append, delay=60)
    return hw, dev, bus, seen


def test_reads_on_connect_and_backs_up_once(tmp_path):
    hw, dev, bus, seen = make(tmp_path)
    assert hw.state()["known"] is False
    bus.emit("device.connected", {"model": 0x0B, "awake": True})
    st = hw.state()
    assert st["known"] and st["effect"] == 3                       # kayıttaki blok: Gökkuşağı
    rainbow = next(e for e in st["effects"] if e["id"] == 3)
    assert rainbow["settings"] == {"brightness": 2, "speed": 2, "colorful": True, "color": "#FF0000"}
    assert (tmp_path / "backup.bin").read_bytes() == dev.settings
    dev.settings = dev.settings[:10] + b"\x01" + dev.settings[11:]
    hw.refresh()
    assert hw.state()["effect"] == 1
    assert (tmp_path / "backup.bin").read_bytes()[10] == 3         # yedek ilk okunan blok, üstüne yazılmaz


def test_changes_are_written_once_and_only_settings_block(tmp_path):
    hw, dev, bus, seen = make(tmp_path)
    hw.refresh()
    before = dev.settings
    hw.set({"effect": 8})
    hw.set({"brightness": 1})
    hw.set({"speed": 4})
    st = hw.state()
    assert st["pending"] and st["effect"] == 8                     # arayüz hemen görür, klavyeye henüz yazılmadı
    assert dev.writes == []
    hw.flush()
    assert [c for c, _ in dev.writes] == [P.CMD_SETTINGS_WRITE]    # tek yazma, renk bloğu yok
    b = SettingsBlock(dev.settings)
    assert b.effect == 8 and b.brightness(8) == 1 and b.speed(8) == 4
    changed = [i for i in range(128) if before[i] != dev.settings[i]]
    assert changed == [10, 56 + 16, 57 + 16]                       # çözülmemiş byte'lar olduğu gibi
    assert hw.state()["pending"] is False


def test_color_goes_to_palette_slot_and_both_blocks_are_written(tmp_path):
    hw, dev, bus, seen = make(tmp_path)
    hw.refresh()
    hw.set({"effect": 2, "color": "#56B4E9"})
    hw.flush()
    assert [c for c, _ in dev.writes] == [P.CMD_SETTINGS_WRITE, P.CMD_COLORS_WRITE]   # resmi uygulamanın sırası
    colors = ColorBlock(dev.writes[1][1])
    assert colors.color(2, 0) == (0x56, 0xB4, 0xE9)
    assert colors.data[42:45] == bytes([0x56, 0xB4, 0xE9])         # efekt 2'nin paleti 21*2'de
    assert colors.color(1, 0) == ColorBlock(TEMPLATE.read_bytes()).color(1, 0)   # başka efektlere dokunulmadı
    assert SettingsBlock(dev.settings).color_mode(2) == 0          # seçilen renk
    assert (tmp_path / "hw_colors.bin").read_bytes() == dev.writes[1][1]           # kayıt güncel
    st = next(e for e in hw.state()["effects"] if e["id"] == 2)["settings"]
    assert st["color"] == "#56B4E9" and st["colorful"] is False
    hw.set({"colorful": True})
    hw.flush()
    assert SettingsBlock(dev.settings).color_mode(2) == 7
    assert [c for c, _ in dev.writes][-1] == P.CMD_SETTINGS_WRITE  # renk değişmedi: renk bloğu yeniden yazılmadı


def test_sleeping_keyboard_does_not_drop_connection_and_change_waits(tmp_path):
    hw, dev, bus, seen = make(tmp_path)
    hw.refresh()
    dev.asleep = True
    hw.worker.awake = False
    hw.set({"effect": 7, "brightness": 3})
    hw.flush()
    assert hw.worker.os_errors == 0                                # OSError worker'a ulaşmadı (bağlantı kopmazdı)
    st = hw.state()
    assert st["pending"] and st["error"] and st["effect"] == 7
    hw.set({"speed": 1})                                           # beklerken yeni değişiklik
    dev.asleep = False
    hw.worker.awake = True
    bus.emit("device.link", {"awake": True})
    hw.flush()
    b = SettingsBlock(dev.settings)
    assert b.effect == 7 and b.brightness(7) == 3 and b.speed(7) == 1
    assert hw.state()["error"] is None and not hw.state()["pending"]


def test_read_failure_is_not_an_os_error(tmp_path):
    dev = FakeDev()
    dev.asleep = True
    hw, dev, bus, seen = make(tmp_path, dev)
    with pytest.raises(HardwareError):
        HardwareEffects._read_job(dev)
    bus.emit("device.connected", {"model": 0x0B, "awake": False})
    assert hw.state()["known"] is False and hw.worker.os_errors == 0
    with pytest.raises(ValueError):
        hw.set({"effect": 1})                                      # okunmadan yazılmaz
    dev.asleep = False
    bus.emit("device.link", {"awake": True})
    assert hw.state()["known"] is True


@pytest.mark.parametrize("changes", [
    {"brightness": 5}, {"speed": -1}, {"effect": 99}, {"effect": 3, "color": "#FFFFFF"},   # gökkuşağının rengi yok
    {"effect": 15, "colorful": True}, {"effect": 1, "color": "mavi"},
])
def test_invalid_changes_are_rejected(tmp_path, changes):
    hw, dev, bus, seen = make(tmp_path)
    hw.refresh()
    with pytest.raises(ValueError):
        hw.set(changes)
    assert not hw.pending()


def test_offline_mode_applies_without_device(tmp_path):
    class NoDevice:
        pass

    hw = HardwareEffects(NoDevice(), EventBus(), tmp_path / "c.bin", TEMPLATE, tmp_path / "b.bin", delay=60)
    st = hw.state()
    assert st["known"] and st["offline"] and len(st["effects"]) == 20
    hw.set({"effect": 13, "speed": 0})
    hw.flush()
    st = hw.state()
    assert st["effect"] == 13 and not st["pending"]
    assert next(e for e in st["effects"] if e["id"] == 13)["settings"]["speed"] == 0
