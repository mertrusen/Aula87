"""Kablolu bağlantı: raporlar, cihaz, worker'ın kablo/alıcı seçimi. Donanımsız, sahte hidapi nesnesiyle."""
import threading
import time

from pathlib import Path

import numpy as np
import pytest

from aula87.device import wired as WD
from aula87.device import worker as W
from aula87.device import protocol as P
from aula87.device.hardware import HardwareEffects
from aula87.device.hwkeymap import CMD_KEYMAP_WRITE
from aula87.device.hwmacro import CMD_MACRO_WRITE
from aula87.device.keytable import KeyTable
from aula87.events import EventBus
from aula87.input.rawinput import KEYBOARDS, accepts
from aula87.layout import Layout

PSD_F87PRO = bytes([0x03, 0, 0, 0, 0x01, 0x0B])
SETTINGS = (Path(__file__).resolve().parents[2] / "data" / "settings_last.bin").read_bytes()
RealWiredDevice = WD.WiredDevice          # testler WD.WiredDevice'ı sahte fabrikayla değiştiriyor


class FakeFeatureHid:
    """Kablolu klavyenin komut kanalı gibi: tanıma sorusuna Psd ile cevap verir, gönderilen raporları kaydeder."""

    def __init__(self, psd=PSD_F87PRO, answer=True, fail_send=False):
        self.psd = psd
        self.settings = SETTINGS
        self.answer = answer
        self.fail_send = fail_send
        self.sent: list[tuple[float, bytes]] = []
        self._reply: bytes | None = None
        self.closed = False

    def send_feature_report(self, data):
        data = bytes(data)
        if self.fail_send:
            return -1
        self.sent.append((time.perf_counter(), data))
        if data[1] == WD.CMD_READ and self.answer:
            r = bytearray(data)
            r[8:14] = self.psd
            self._reply = bytes(r)
        elif data[1] == WD.CMD_SETTINGS_READ and self.answer:
            self._reply = data[:8] + self.settings              # resmi kayıtta cevap 136 byte
        elif data[1] == 0x04:
            self.settings = data[8:8 + 128]
        return len(data)

    def get_feature_report(self, report_id, length):
        r, self._reply = self._reply, None
        return list(r) if r else [report_id] + [0] * (length - 1)

    def close(self):
        self.closed = True


def wired_dev(fake, path=b"wired-1"):
    d = RealWiredDevice(dev=fake)
    d.path = path
    return d


# ---- raporlar --------------------------------------------------------------------------------------
def test_probe_report_is_the_read_command():
    r = WD.probe_report()
    assert len(r) == WD.REPORT_LEN
    assert r[:7] == bytes([0x06, 0x82, 0x01, 0x00, 0x01, 0x00, 0x06]) and not any(r[7:])


def test_parse_probe():
    reply = bytearray(WD.probe_report())
    reply[8:14] = PSD_F87PRO
    assert WD.parse_probe(reply) == PSD_F87PRO
    assert WD.parse_probe(None) is None
    assert WD.parse_probe(b"\x06\x82") is None                       # kısa
    other = bytearray(reply)
    other[1] = 0x08
    assert WD.parse_probe(other) is None                               # başka bir komutun raporu


def test_direct_report_layout():
    r = WD.direct_report({0: (255, 1, 2), 14: (0, 0, 255), 125: (9, 8, 7)})
    assert len(r) == WD.REPORT_LEN
    assert (r[0], r[1], r[4], r[6], r[7]) == (0x06, 0x08, 0x01, 0x7A, 0x01)    # 0x017A = 126 LED x 3
    assert r[8:11] == bytes([255, 1, 2])
    assert r[8 + 42:8 + 45] == bytes([0, 0, 255])
    assert r[8 + 375:8 + 378] == bytes([9, 8, 7])
    lit = {0, 1, 2, 42, 43, 44, 375, 376, 377}
    assert all(b == 0 for i, b in enumerate(r[8:]) if i not in lit)     # verilmeyen LED'ler söner
    with pytest.raises(ValueError):
        WD.direct_report({126: (1, 1, 1)})


def test_report_builder_matches_direct_report():
    layout = Layout.load()
    leds = [k.led for k in layout.keys]
    rng = np.random.default_rng(1)
    u8 = rng.integers(0, 256, (len(leds), 3), dtype=np.uint8)
    build = WD.ReportBuilder(leds)
    assert build(u8) == WD.direct_report({led: tuple(int(c) for c in u8[i]) for i, led in enumerate(leds)})
    with pytest.raises(ValueError):
        WD.ReportBuilder([0, 200])


def test_caps_must_match_the_protocol():
    assert WD.Caps(0, 0, 520, frozenset({6})).ok
    assert not WD.Caps(0, 0, 520, frozenset({5})).ok
    assert not WD.Caps(0, 64, 64, frozenset({6})).ok


# ---- cihaz -----------------------------------------------------------------------------------------
def test_device_reads_psd_and_sends_frames():
    fake = FakeFeatureHid()
    d = wired_dev(fake)
    assert d.psd() == PSD_F87PRO and d.model_id() == 0x0B
    frame = WD.direct_report({3: (1, 2, 3)})
    d.send_frame([frame])
    assert fake.sent[-1][1] == frame


def test_block_reports_match_official_wired_capture():
    """Resmi uygulamanın kablolu kaydındaki zarflar (2026-12-08): blok alıcıdakiyle aynı, tek raporda."""
    table = bytes(KeyTable.from_layout(Layout.load()).default())
    r = WD.block_report(CMD_KEYMAP_WRITE, table)          # kayıtta son tablo fabrika tablosuydu, byte byte bu
    assert r[:8] == bytes.fromhex("0603000001000002") and r[8:520] == table and len(r) == WD.REPORT_LEN
    macro = bytes.fromhex("04000b0002410000003204800032 04".replace(" ", ""))   # tek makro "A"
    r = WD.block_report(CMD_MACRO_WRITE, macro)
    assert r[:8] == bytes.fromhex("060500000100 0f00".replace(" ", "")) and r[8:23] == macro and not any(r[23:])
    assert WD.block_report(P.CMD_SETTINGS_WRITE, SETTINGS)[:8] == bytes.fromhex("0604000001008000")
    assert WD.block_report(P.CMD_COLORS_WRITE, bytes(512))[:8] == bytes.fromhex("060a000001000002")
    assert WD.settings_read_report()[:8] == bytes.fromhex("0684000001008000")
    assert not any(WD.settings_read_report()[8:])
    with pytest.raises(ValueError):
        WD.block_report(P.CMD_COLORS_WRITE, bytes(513))


def test_device_reads_settings_and_writes_blocks():
    fake = FakeFeatureHid()
    d = wired_dev(fake)
    assert d.read_settings() == SETTINGS
    new = bytearray(SETTINGS)
    new[72] = 2
    d.write_block(P.CMD_SETTINGS_WRITE, bytes(new))
    assert fake.sent[-1][1] == WD.block_report(P.CMD_SETTINGS_WRITE, bytes(new)) and d.read_settings() == new
    with pytest.raises(OSError):
        wired_dev(FakeFeatureHid(answer=False)).read_settings()


def test_device_rejects_what_it_cannot_do():
    d = wired_dev(FakeFeatureHid())
    for call in (lambda: d.write([0x13] * 20), lambda: d.write_block(P.CMD_KEYS_WRITE, bytes(384)),
                 lambda: d.write_block(CMD_KEYMAP_WRITE, bytes(512), mode=1)):
        with pytest.raises(WD.Unsupported):
            call()
    assert not [s for s in d.dev.sent if s[1][1] not in (WD.CMD_READ,)]   # hiçbir şey gönderilmedi
    assert not issubclass(WD.Unsupported, OSError)        # worker bağlantıyı koparmasın
    with pytest.raises(ValueError):
        d.send_frame([[0x13] * 20])                        # alıcı paketi bu kanala gitmez


def test_device_errors_are_io_errors():
    with pytest.raises(OSError):
        wired_dev(FakeFeatureHid(fail_send=True)).send_frame([WD.direct_report({})])
    with pytest.raises(OSError):
        wired_dev(FakeFeatureHid(answer=False)).psd()


# ---- worker: bağlantı seçimi -----------------------------------------------------------------------
@pytest.fixture
def wired_env(monkeypatch):
    """Sahte kablolu cihaz listesi. env['fakes'][path] = FakeFeatureHid; env['caps'] her yol için."""
    env = {"paths": [b"wired-1"], "caps": WD.Caps(0, 0, 520, frozenset({6})), "fakes": {}, "opened": []}

    def device(path):
        env["opened"].append(path)
        fake = env["fakes"].setdefault(path, FakeFeatureHid())
        return wired_dev(fake, path)

    monkeypatch.setattr(WD, "candidates", lambda: [{"path": p} for p in env["paths"]])
    monkeypatch.setattr(WD, "report_caps", lambda path: env["caps"])
    monkeypatch.setattr(WD, "WiredDevice", device)
    monkeypatch.setattr(WD, "REPLY_WAIT", 0.0)
    return env


def test_worker_prefers_the_cable(wired_env):
    bus = EventBus()
    seen = []
    bus.subscribe("device.connected", lambda t, d: seen.append(d))
    w = W.DeviceWorker(bus)
    dev = w._connect_wired()
    assert dev is not None and w.kind == "wired" and w.connected and w.awake and w.model_id == 0x0B
    assert seen == [{"model": 0x0B, "awake": True, "link": "wired"}]


def test_unknown_wired_model_gets_nothing_but_the_probe(wired_env):
    wired_env["fakes"][b"wired-1"] = fake = FakeFeatureHid(psd=bytes([3, 0, 0, 0, 0, 0x55]))
    w = W.DeviceWorker(EventBus())
    assert w._connect_wired() is None and fake.closed
    assert [s[1][1] for s in fake.sent] == [WD.CMD_READ]          # tek gönderilen: tanıma sorusu
    assert w._connect_wired() is None and len(fake.sent) == 1      # bir daha denenmez
    assert not w._wired_waiting()


def test_wrong_report_format_is_never_written(wired_env):
    wired_env["caps"] = WD.Caps(0, 64, 64, frozenset({4}))
    w = W.DeviceWorker(EventBus())
    assert w._connect_wired() is None
    assert wired_env["opened"] == []                               # açılmadı bile


def test_silent_wired_device_is_given_up_and_retried_after_replug(wired_env):
    wired_env["fakes"][b"wired-1"] = fake = FakeFeatureHid(answer=False)
    w = W.DeviceWorker(EventBus())
    for _ in range(W.WIRED_TRIES + 2):
        assert w._connect_wired() is None
    assert len(fake.sent) == W.WIRED_TRIES and not w._wired_waiting()
    wired_env["paths"] = []                                        # çıkarıldı
    w._connect_wired()
    wired_env["paths"] = [b"wired-1"]                              # yeniden takıldı
    fake.answer = True
    assert w._connect_wired() is not None


# ---- worker: kablolu akış --------------------------------------------------------------------------
class ReportSource:
    def __init__(self, max_fps=30, static=False):
        self.active = True
        self.max_fps = max_fps
        self.static = static
        self.calls = 0

    def next_frame(self, now):
        self.calls += 1
        c = 0 if self.static else self.calls % 250
        return [WD.direct_report({1: (c, 0, 255)})]


def run_wired(worker, dev, seconds, between=None):
    t = threading.Thread(target=worker._loop_wired, args=(dev,), daemon=True)
    t.start()
    for wait, action in between or ():
        time.sleep(wait)
        action()
    time.sleep(seconds)
    worker.stop()
    t.join(2)
    assert not t.is_alive()


def test_wired_stream_runs_at_max_fps_without_probes():
    fake = FakeFeatureHid()
    w = W.DeviceWorker(EventBus())
    w.kind = "wired"
    w.source = ReportSource(max_fps=30)
    run_wired(w, wired_dev(fake), 0.7)
    times = [t for t, d in fake.sent]
    assert all(d[1] == WD.CMD_LEDS for t, d in fake.sent)          # sorgu yok, sadece kare
    assert 17 <= len(times) <= 24
    iv = sorted(b - a for a, b in zip(times, times[1:]))
    assert abs(iv[len(iv) // 2] - 1 / 30) < 0.003


def test_wired_static_frame_is_only_repeated_as_keepalive():
    fake = FakeFeatureHid()
    w = W.DeviceWorker(EventBus())
    src = w.source = ReportSource(static=True)
    run_wired(w, wired_dev(fake), 0.62)
    assert src.calls > 10 and 3 <= len(fake.sent) <= 6


def test_wired_unplug_is_noticed_while_idle():
    fake = FakeFeatureHid()
    w = W.DeviceWorker(EventBus())
    dev = wired_dev(fake)
    errors = []

    def loop():
        try:
            w._loop_wired(dev)
        except W.LinkChange as e:
            errors.append(e)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    time.sleep(0.1)
    w._wired_scan = (time.perf_counter(), frozenset())            # bekçi: cihaz listede yok
    t.join(1.0)
    w.stop()
    assert errors and not t.is_alive()


def test_dongle_loop_switches_when_a_cable_appears():
    from aula87.device.transport import Device
    from tests.test_worker import FakeHid, FakeSource

    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource()
    w._wired_scan = (time.perf_counter(), frozenset({b"wired-1"}))
    errors = []

    def loop():
        try:
            w._loop(Device(dev=FakeHid(), min_gap=w.spacing))
        except W.LinkChange as e:
            errors.append(e)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    t.join(2.0)
    w.stop()
    assert errors and not t.is_alive()


# ---- motor, donanım efekti, tuş dinleyici ---------------------------------------------------------
def test_engine_sends_exact_colors_in_one_report_when_wired():
    from aula87.lighting.engine import Engine, Scene
    from aula87.lighting.layers import create

    class Wk:
        kind = "wired"
        spacing = 0.008

    layout = Layout.load()
    eng = Engine(layout, Wk(), EventBus())
    eng.set_scene(Scene((create({"type": "gradient"}),), 1.0))
    reports = eng.next_frame(time.perf_counter())
    assert len(reports) == 1 and len(reports[0]) == WD.REPORT_LEN
    u8 = eng.last_colors
    assert eng.stats["packets"] == 1 and eng.stats["colors"] > 16     # alıcının renk sınırı yok
    led = layout.keys[0].led
    assert reports[0][8 + 3 * led:11 + 3 * led] == bytes(u8[0])


def test_hardware_effects_over_the_cable_but_not_self_define(tmp_path):
    from test_hardware import TEMPLATE, SyncWorker
    bus = EventBus()
    fake = FakeFeatureHid()
    hw = HardwareEffects(SyncWorker(wired_dev(fake)), bus, tmp_path / "c.bin", TEMPLATE, tmp_path / "b.bin",
                         delay=60)
    bus.emit("device.connected", {"model": 0x0B, "awake": True, "link": "wired"})
    st = hw.state()
    assert st["known"] and st["keysNote"]                              # ayar bloğu kablodan okundu
    hw.set({"effect": 2, "brightness": 1})
    hw.flush()
    cmds = [s[1][1] for s in fake.sent]
    assert cmds[-2:] == [WD.CMD_SETTINGS_READ, 0x04] and hw.state()["effect"] == 2
    hw.set({"color": "#3366ff"})
    hw.flush()
    assert fake.sent[-1][1][:8] == bytes.fromhex("060a000001000002")   # renk bloğu kablolu zarfla
    with pytest.raises(ValueError):
        hw.save_keys(bytes(384))                                        # Kendi deseninin kablolu komutu yok
    bus.emit("device.disconnected", {"reason": "kablo"})
    bus.emit("device.connected", {"model": 0x0B, "awake": True, "link": "dongle"})
    assert hw.state()["keysNote"] is None


def test_stream_stop_restarts_keyboard_effect_over_the_cable_only(tmp_path):
    """Kabloda akış durunca klavye kendi efektine dönmüyor: ayar bloğu aynen yeniden yazılır. Alıcıda hiçbir şey."""
    from test_hardware import TEMPLATE, SyncWorker
    bus = EventBus()
    fake = FakeFeatureHid()
    hw = HardwareEffects(SyncWorker(wired_dev(fake)), bus, tmp_path / "c.bin", TEMPLATE, tmp_path / "b.bin",
                         delay=60)
    hw.resume()
    assert fake.sent == []                                              # bağlı değil: yazma yok
    bus.emit("device.connected", {"model": 0x0B, "awake": True, "link": "wired"})
    n = len(fake.sent)
    hw.resume()
    sent = fake.sent[n:]
    assert [s[1][1] for s in sent] == [WD.CMD_SETTINGS_READ, 0x04]
    assert sent[-1][1][8:8 + WD.SETTINGS_LEN] == SETTINGS                # değişmeden, aynen
    assert not hw.state()["pending"]
    bus.emit("device.disconnected", {"reason": "kablo"})
    bus.emit("device.connected", {"model": 0x0B, "awake": True, "link": "dongle"})
    n = len(fake.sent)
    hw.resume()
    assert fake.sent[n:] == [] and not hw.pending()


def test_raw_input_counts_both_links():
    assert accepts(r"\\?\HID#VID_3554&PID_FA09&MI_00#a&1#{x}\KBD", KEYBOARDS)
    assert accepts(r"\\?\hid#vid_258a&pid_010c&mi_00#7&2#{x}\kbd", KEYBOARDS)
    assert not accepts(r"\\?\HID#VID_046D&PID_C31C&MI_00#7&3#{x}\KBD", KEYBOARDS)
    assert not accepts(r"\\?\HID#VID_258A&PID_0049&MI_00#7&4#{x}\KBD", KEYBOARDS)   # başka Sinowealth klavye
