"""Sese tepki: analiz, seviyeler, ölçerin tembel açılıp kapanması, katmanlar (donanımsız, sahte ses kaynağıyla)."""
import math
import time

import numpy as np

from aula87.audio import meter as M
from aula87.layout import Layout
from aula87.lighting.layers import Ctx, SoundPulse, Spectrum


def tone(hz: float, rate: int = 48000, n: int = M.FFT, amp: float = 0.5) -> np.ndarray:
    return (amp * np.sin(2 * np.pi * hz * np.arange(n) / rate)).astype(np.float32)


def test_tone_lands_in_its_band():
    rate = 48000
    edges = M.band_edges(rate)
    for hz in (60.0, 440.0, 3000.0, 12000.0):
        mags = M.analyze(tone(hz, rate), rate)
        i = int(np.argmax(mags))
        a, b = edges[i]
        assert a - 1 <= hz * M.FFT / rate <= b + 1, (hz, i, edges[i])


def test_levels_normalize_and_fall():
    lv = M.Levels()
    loud = M.analyze(tone(100.0), 48000)
    for k in range(30):
        lv.push(loud, 1 / 60, k / 60)
    assert lv.levels.max() > 0.9 and lv.bass > 0.3
    for k in range(60):                     # sessizlik: seviye düşer, bir saniyede söner
        lv.push(np.zeros(M.BANDS, np.float32), 1 / 60, 0.5 + k / 60)
    assert lv.levels.max() < 0.05


def test_beats_are_counted():
    lv = M.Levels()
    kick = M.analyze(tone(70.0), 48000)
    quiet = np.zeros(M.BANDS, np.float32)
    t = 0.0
    for beat in range(4):                   # 120 bpm: 0,1 sn vuruş, 0,4 sn sessizlik
        for k in range(6):
            lv.push(kick, 1 / 60, t)
            t += 1 / 60
        for k in range(24):
            lv.push(quiet, 1 / 60, t)
            t += 1 / 60
    assert lv.beats == 4


class FakeSource:
    rate = 48000

    def __init__(self):
        self.closed = False
        self.t = 0

    def read(self):
        self.t += 1
        return tone(200.0, n=480)

    def close(self):
        self.closed = True


def test_meter_starts_on_read_and_stops_when_idle(monkeypatch):
    monkeypatch.setattr(M, "IDLE_STOP", 0.3)
    src = FakeSource()
    m = M.AudioMeter(opener=lambda: src)
    assert not m.running
    deadline = time.monotonic() + 2
    fr = m.read()
    while fr.energy == 0 and time.monotonic() < deadline:
        time.sleep(0.02)
        fr = m.read()
    assert m.running and fr.energy > 0
    time.sleep(0.8)                          # okuyan yok: kendiliğinden kapanır, kaynak serbest
    assert not m.running and src.closed
    assert m.read().energy == 0             # yeniden okuyunca yeniden açılır


def test_meter_open_failure_is_quiet(monkeypatch):
    def fail():
        raise OSError("aygıt yok")
    m = M.AudioMeter(opener=fail)
    assert m.read().energy == 0
    time.sleep(0.1)
    assert not m.running and m.error == "aygıt yok"


def test_synthetic_meter_is_deterministic():
    s = M.SyntheticMeter()
    a, b = s.read(1.234), s.read(1.234)
    assert np.array_equal(a.levels, b.levels) and a.beats == b.beats == math.floor(1.234 * 2)


class FixedMeter:
    def __init__(self, levels, beats=0):
        self.frame = M.AudioFrame(np.asarray(levels, np.float32), float(np.mean(levels)), float(np.mean(levels[:3])),
                                  beats)

    def read(self, t=None):
        return self.frame


def test_spectrum_bars_rise_from_bottom_bass_on_left():
    ctx = Ctx(Layout.load())
    lv = np.zeros(M.BANDS, np.float32)
    lv[:3] = 1.0                             # yalnızca bas
    ctx.audio = FixedMeter(lv)
    layer = Spectrum(peaks=False)
    layer.bind(ctx)
    rgb, a = layer.draw(0.0, ctx)
    left = ctx.x < np.percentile(ctx.x, 12)
    right = ctx.x > np.percentile(ctx.x, 70)
    assert a[left].mean() > 0.8 and a[right].max() < 0.05
    # alttan üste renk geçişi: en alt sıra paletin ilk rengi (mavi baskın)
    bottom = left & (ctx.row == ctx.rows - 1)
    assert (rgb[bottom][:, 2] > rgb[bottom][:, 0]).all()


def test_sound_pulse_changes_color_on_beat_and_spawns_ring():
    ctx = Ctx(Layout.load())
    lv = np.full(M.BANDS, 0.8, np.float32)
    ctx.audio = FixedMeter(lv, beats=0)
    layer = SoundPulse()
    layer.bind(ctx)
    rgb0, _ = layer.draw(0.0, ctx)
    ctx.audio = FixedMeter(lv, beats=1)
    for k in range(1, 12):
        rgb1, _ = layer.draw(k / 30, ctx)
    assert not np.allclose(rgb0, rgb1) and layer._i == 1


def test_previews_never_open_real_audio():
    ctx = Ctx(Layout.load())                # önizleme bağlamı: ctx.audio yok
    for cls in (Spectrum, SoundPulse):
        layer = cls()
        layer.bind(ctx)
        frames = [layer.draw(k / 15, ctx)[0] for k in range(30)]
        assert max(float(f.max()) for f in frames) > 0.3     # önizleme "müziği" görünür
