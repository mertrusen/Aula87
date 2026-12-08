"""Efekt motoru: donanımsız, sahte worker ile."""
import numpy as np
import pytest

from aula87.device import protocol as P
from aula87.events import EventBus
from aula87.layout import Layout
from aula87.lighting.engine import SMOOTHNESS, Engine, Scene
from aula87.lighting.layers import Breathing, Gradient, GroupColors, Solid, Twinkle, Wave


class FakeWorker:
    def __init__(self, spacing=0.007):
        self.frames = []
        self.source = None
        self.spacing = spacing

    def set_frame(self, pkts):
        self.frames.append(pkts)

    def wake(self):
        pass

    def reset_pacing(self):
        self.resets = getattr(self, "resets", 0) + 1


def engine(fps=30, spacing=0.007):
    return Engine(Layout.load(), FakeWorker(spacing), EventBus(), fps=fps)


def test_engine_registers_as_frame_source():
    e = engine()
    assert e.worker.source is e
    assert not e.active
    e.set_scene(Scene((Solid("#0072B2"),)))
    assert e.active
    assert e.next_frame(e._t0 + 0.1)
    e.set_scene(None)
    assert e.next_frame(e._t0 + 0.2) is None
    assert e.worker.frames[-1] is None


def test_scene_switch_resets_frame_pacing_but_live_edit_does_not():
    """Sahne değişince worker kare aralığını yeni sahneden hesaplar; canlı düzenlemede (katman ekle/sırala) aralık sürer."""
    e = engine()
    e.set_scene(Scene((Solid("#0072B2"),)))
    assert e.worker.resets == 1
    e.replace_scene(Scene((Solid("#0072B2"), Twinkle())))
    assert e.worker.resets == 1
    e.set_scene(Scene((Wave(),)))
    assert e.worker.resets == 2


def test_solid_is_single_color_aligned_frame():
    e = engine()
    s = Scene((Solid("#0072B2"),))
    e.set_scene(s)
    first, _ = e.frame(0.0, s)
    assert len(first) == 11                     # akışın ilk karesi bütçe kadar pakete tamamlanır
    pkts, q = e.frame(0.1, s)
    # kayba dayanıklı biçim: her paket tek grup, 10 tuş, tam 14 byte. 87 tuş = 8 x 10 + 7 (3 tekrarla dolu) -> 9 paket
    assert len(pkts) == 9
    assert all(p[4] == 0x1E and p[2] == 9 for p in pkts)
    assert all(p[5:9] == [0, 0x72, 0xB2, 10] for p in pkts)
    assert (q == [0, 0x72, 0xB2]).all()


def test_uniform_scene_switches_to_single_solid_packet():
    """Bütün klavye aynı renkte kalınca tek paketlik 0x20 komutu; renk ayrışınca hemen hizalı kareye dönülür."""
    from aula87.lighting import engine as E
    e = engine()
    s = Scene((Solid("#101010"), Breathing(["#56B4E9"], period=3.0, min=0.05)))
    e.set_scene(s)
    frames = [e.frame(i / 30, s)[0] for i in range(E.UNIFORM_FRAMES + 3)]
    assert all(len(f) > 1 for f in frames[:E.UNIFORM_FRAMES - 1])
    assert all(len(f) == 1 and f[0][4] == P.LIVE_SOLID | 3 for f in frames[E.UNIFORM_FRAMES - 1:])
    s2 = Scene((Solid("#101010"), Solid("#E69F00", keys="wasd")))
    for layer in s2.layers:
        layer.bind(e.ctx)
    e._scene = s2                               # sahne değişmeden kare tek renkten çıkmış gibi (sayaç sıfırlanmadan)
    pkts, _ = e.frame(1.0, s2)
    assert len(pkts) > 1 and all(p[4] == 0x1E for p in pkts)


def test_black_frame_is_solid_black_packet():
    e = engine()
    s = Scene((Solid("#000000"),))
    e.set_scene(s)
    pkts, _ = e.frame(0.0, s)
    assert pkts == [P.solid_packet((0, 0, 0))]


def test_budget_is_fixed_and_frames_are_aligned():
    """Bütçe paket aralığından bağımsız (aralık büyüyünce kare/sn düşer, renk sayısı korunur); kareler hizalı."""
    for sp in (0.007, 0.010, 0.014):
        assert engine(spacing=sp).packet_budget == 11
    e = engine()
    s = Scene((Wave(["#0072B2", "#E69F00"], speed=0.8, size=0.7),))
    e.set_scene(s)
    pkts, _ = e.frame(1.0, s)
    assert e.stats["colors"] >= 6
    assert all(p[4] == 0x1E for p in pkts)


def test_every_layer_type_fits_budget():
    layers = [
        Gradient(["#0072B2", "#CC79A7"], speed=2.0),
        Wave(["#0072B2", "#E69F00"], speed=1.0),
        Breathing(["#F0E442"], keys="wasd"),
        Twinkle(["#FFFFFF", "#56B4E9"], count=80, seed=1),
        GroupColors([{"keys": ["KeyJ", "KeyK", "KeyL"], "color": "#56B4E9"}]),
    ]
    for fps in (15, 24, 30):
        e = engine(fps)
        for layer in layers:
            s = Scene((Solid("#14161C"), layer))
            e.set_scene(s)
            for t in np.linspace(0, 3, 12):
                pkts, _ = e.frame(float(t), s)
                assert len(pkts) <= e.packet_budget, (type(layer).__name__, fps, len(pkts))
                assert all(len(p) == 20 and p[0] == 0x13 for p in pkts)


@pytest.mark.parametrize("count,fade", [(15, 1.4), (5, 1.4), (35, 1.4), (60, 1.4), (4, 0.4), (26, 4.0), (80, 5.0), (1, 0.1)])
def test_twinkle_never_needs_color_limiting(count, fade):
    """Yıldızlar klavyenin renk sınırına takılmaz: giden kare çizilenin birebir aynısı. Eskiden karelerin %98'i
    sınırlanıyordu: parlaklık ileri geri zıplıyor, yıldızların bir kısmı yanlış renkte görünüyordu."""
    e = engine()
    s = Scene((Solid("#0A1A33"), Twinkle(["#FFFFFF", "#56B4E9", "#F0E442"], count=count, fade=fade, seed=3)))
    e.set_scene(s)
    lit = 0
    for i in range(int(11.3 * 12)):
        t = i / 11.3
        r = e.render(t, s)
        pkts, q = e.frame(t, s)
        assert np.array_equal(r, q) and len(pkts) <= e.packet_budget, (t, len(pkts))
        lit = max(lit, int((r != (10, 26, 51)).any(axis=1).sum()))   # zeminden farklı tuş
    assert lit > 0


@pytest.mark.parametrize("level", range(len(SMOOTHNESS)))
def test_smoothness_budget_limits_frames_and_twinkle_follows(level):
    """Akıcılık: kare başına paket bütçesi her kademede tutulur; yıldızlar yeni bütçeye göre yeniden plan yapar ve
    geçişten sonra (eski dalgalar sönünce) yine hiç sınırlanmaz."""
    budget = SMOOTHNESS[level][1]
    e = engine()
    wave = Scene((Wave(["#0072B2", "#E69F00"], speed=0.8, size=0.7),))
    e.set_scene(wave)
    e.set_budget(budget)
    assert e.packet_budget == budget and e.ctx.budget == budget
    for t in np.linspace(0, 2, 8):
        pkts, _ = e.frame(float(t), wave)
        assert len(pkts) <= budget
    s = Scene((Solid("#0A1A33"), Twinkle(["#FFFFFF", "#56B4E9", "#F0E442"], count=30, fade=1.4, seed=3)))
    e.set_budget(11)
    e.set_scene(s)
    fps = 11.3
    for i in range(30):
        e.frame(i / fps, s)
    e.set_budget(budget)                       # canlı değişim: sahne baştan kurulmaz
    # geçiş: eski dalgalar en çok bir sönme süresi yaşar, sonra motor 24 sığan kareyle renk sayısını geri açar (~2.5 sn)
    for i in range(30, 30 + int(fps * 4)):
        pkts, _ = e.frame(i / fps, s)
        assert len(pkts) <= budget
    for i in range(30 + int(fps * 4), 180):
        t = i / fps
        r = e.render(t, s)
        pkts, q = e.frame(t, s)
        assert np.array_equal(r, q) and len(pkts) <= budget, (t, len(pkts))


def test_mask_limits_layer():
    e = engine()
    s = Scene((Solid("#FFFFFF", keys=["Escape"]),))
    e.set_scene(s)
    _, q = e.frame(0.0, s)
    assert q.any(axis=1).sum() == 1


def test_brightness_and_blend_max():
    e = engine()
    s = Scene((Solid("#808080"), Solid("#FFFFFF", keys="wasd", blend="max", opacity=0.5)), brightness=0.5)
    e.set_scene(s)
    u8 = e.render(0.0, s)
    w = e.ctx.index["KeyW"]
    assert u8[w][0] == 64       # max(128, 128) * 0.5
