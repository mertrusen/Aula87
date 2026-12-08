"""Efekt kataloğu: her efekt her geçerli ayarla düzgün kare üretir, canlı düzenleme animasyonu bozmaz."""
import json
import math

import numpy as np
import pytest

from aula87.layout import Layout
from aula87.lighting import scenes
from aula87.lighting.engine import Scene, compose
from aula87.lighting.feed import SIZE as FEED_SIZE
from aula87.lighting.feed import KeyFeed
from aula87.lighting.layers import ALL, TYPES, Ctx, catalog, create, default_spec
from aula87.lighting.params import CATEGORIES, Param

LAYOUT = Layout.load()


def ctx(feed=None):
    return Ctx(LAYOUT, feed)


def check_frame(rgb, a, n=87):
    assert rgb.shape == (n, 3) and a.shape == (n,)
    assert np.isfinite(rgb).all() and np.isfinite(a).all()
    assert rgb.min() >= -1e-6 and rgb.max() <= 1 + 1e-5
    assert a.min() >= -1e-6 and a.max() <= 1 + 1e-5


def play(layer, c, seconds=2.0, fps=24):
    layer.bind(c)
    out = None
    for i in range(int(seconds * fps) + 1):
        out = layer.draw(i / fps, c)
        check_frame(*out)
    return out


def random_value(p: Param, rng):
    k = p.kind
    hexc = lambda: "#" + "".join(f"{v:02X}" for v in rng.integers(0, 256, 3))  # noqa: E731
    if k == "color":
        return hexc()
    if k == "palette":
        return [hexc() for _ in range(int(rng.integers(p.min_len, p.max_len + 1)))]
    if k == "number":
        return float(rng.uniform(p.min, p.max))
    if k == "int":
        return int(rng.integers(p.min, p.max + 1))
    if k == "enum":
        return p.options[int(rng.integers(len(p.options)))][0]
    if k == "bool":
        return bool(rng.integers(2))
    if k == "angle":
        return float(rng.uniform(0, 360))
    if k == "point":
        return [float(rng.random()), float(rng.random())]
    if k == "groups":
        keys = [k.id for k in LAYOUT.keys]
        return [{"keys": list(rng.choice(keys, 5)), "color": hexc()} for _ in range(2)]
    raise AssertionError(k)


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.TYPE)
def test_every_effect_renders_with_defaults(cls):
    rgb, a = play(cls(seed=1), ctx())
    if cls.TYPE not in ("solid",):
        pass
    assert a.max() >= 0  # biçim check_frame'de


@pytest.mark.parametrize("cls", ALL, ids=lambda c: c.TYPE)
def test_every_effect_survives_random_and_extreme_params(cls):
    rng = np.random.default_rng(3)
    c = ctx()
    for trial in range(6):
        params = {p.key: random_value(p, rng) for p in cls.PARAMS}
        play(cls(seed=trial, **params), c, seconds=1.0, fps=15)
    for pick in (min, max):          # sayıların uçları
        params = {p.key: pick(p.min, p.max) for p in cls.PARAMS if p.kind in ("number", "int")}
        play(cls(seed=1, **params), c, seconds=1.0, fps=15)
    # bozuk değerler varsayılana döner, motor düşmez
    params = {p.key: "bozuk" for p in cls.PARAMS}
    layer = cls(seed=1, **params)
    assert layer.p == cls(seed=1).p
    play(layer, c, seconds=0.5)


def test_catalog_is_complete_and_serializable():
    cat = catalog()
    json.dumps(cat, ensure_ascii=False)
    cats = {c for c, _ in CATEGORIES}
    assert len(cat["effects"]) == len(ALL) >= 30
    for e in cat["effects"]:
        assert e["name"] and e["description"] and e["category"] in cats, e["type"]
        keys = [p["key"] for p in e["params"]]
        assert len(keys) == len(set(keys)), e["type"]
    assert {b["id"] for b in cat["blends"]} == {"normal", "add", "max", "multiply"}
    # her kategoride en az bir efekt, tepki efektleri işaretli
    assert cats == {e["category"] for e in cat["effects"]}
    assert all(e["reactive"] == (e["category"] == "tepki") for e in cat["effects"])


def test_presets_use_only_known_types_and_params():
    for spec in scenes.load():
        ids = [layer["id"] for layer in spec["layers"]]
        assert len(ids) == len(set(ids)), spec["id"]
        for layer in spec["layers"]:
            cls = TYPES[layer["type"]]
            unknown = set(layer.get("params", {})) - {p.key for p in cls.PARAMS}
            assert not unknown, (spec["id"], layer["type"], unknown)


def test_default_spec_round_trips():
    for cls in ALL:
        layer = create(default_spec(cls.TYPE))
        assert layer.p == cls().p


def test_param_clean():
    p = Param("speed", "Hız", "number", 1.0, 0.0, 3.0)
    assert p.clean(5) == 3.0 and p.clean(-1) == 0.0 and p.clean("x") == 1.0 and p.clean(float("nan")) == 1.0
    c = Param("color", "Renk", "color", "#FFFFFF")
    assert c.clean("0072b2") == "#0072B2" and c.clean("#12") == "#FFFFFF"
    pal = Param("colors", "Renkler", "palette", ["#000000", "#FFFFFF"], min_len=2, max_len=3)
    assert pal.clean(["#111111"]) == ["#000000", "#FFFFFF"]
    assert pal.clean(["#111111", "zz", "#222222", "#333333", "#444444"]) == ["#111111", "#222222", "#333333"]
    a = Param("angle", "Yön", "angle", 0.0)
    assert a.clean(-90) == 270.0
    pt = Param("center", "Merkez", "point", [0.5, 0.5])
    assert pt.clean([2, -1]) == [1.0, 0.0] and pt.clean("x") == [0.5, 0.5]
    i = Param("count", "Sayı", "int", 4, 1, 8)
    assert i.clean(3.6) == 4 and isinstance(i.clean(3.6), int)


def test_live_speed_change_does_not_jump():
    c = ctx()
    wave = TYPES["wave"](speed=1.0)
    wave.bind(c)
    for i in range(25):
        wave.draw(i / 24, c)
    before = wave._phase
    wave.update(params={"speed": 3.0})
    wave.draw(25 / 24, c)
    assert math.isclose(wave._phase - before, 3.0 * 0.5 / 24, rel_tol=1e-6)


def test_update_keeps_animation_state():
    c = ctx()
    tw = TYPES["twinkle"](count=80, seed=4)
    play(tw, c, seconds=1.0)
    of, ph = tw._of.copy(), tw._ph.copy()
    assert (of >= 0).any()
    tw.update(params={"colors": ["#FFFFFF"]}, opacity=0.5)
    assert (tw._of == of).all() and (tw._ph == ph).all()     # yanan yıldızlar sönmedi
    rgb, a = tw.draw(1.05, c)
    check_frame(rgb, a)
    assert a.max() <= 0.5 + 1e-6
    assert (rgb[a > 0] == 1.0).all()            # yeni renk hemen geçerli


def test_twinkle_live_settings_do_not_jump():
    """Süre ve yıldız sayısı canlı değişince yanan yıldızlar olduğu yerden devam eder (eskiden faz = geçen süre / süre
    olduğu için süre değişince bütün yıldızlar bir anda başka parlaklığa zıplıyordu)."""
    c = ctx()
    tw = TYPES["twinkle"](count=35, fade=1.4, seed=2)
    tw.bind(c)
    fps = 11.3
    for i in range(30):
        tw.draw(i / fps, c)
    _, a0 = tw.draw(30 / fps, c)
    tw.update(params={"fade": 4.0, "count": 6})
    _, a1 = tw.draw(31 / fps, c)
    assert a0.max() > 0.5 and np.abs(a1 - a0).max() < 0.1


def test_mask_accepts_ids_groups_and_mixtures():
    c = ctx()
    assert c.mask(None).all() and c.mask("all").all()
    assert c.mask("wasd").sum() == 4
    assert c.mask(["letters", "Space"]).sum() == 27
    assert c.mask("Escape").sum() == 1
    assert c.mask(["yok"]).sum() == 0


def test_rows_and_geometry():
    c = ctx()
    assert c.rows == 6
    assert c.row[c.index["F1"]] == 0 and c.row[c.index["Space"]] == 5
    assert c.col[c.index["Escape"]] == 0 and c.col[c.index["F1"]] == 1
    assert c.parity[c.index["KeyQ"]] != c.parity[c.index["KeyW"]]
    assert 0.04 < c.unit < 0.07
    assert c.dist[c.index["KeyQ"], c.index["KeyQ"]] == 0


def test_demo_presses_are_deterministic_and_ordered():
    c1, c2 = ctx(), ctx()
    s1, e1 = c1.events(0, 3.0)
    s2, e2 = c2.events(0, 3.0)
    assert e1 == e2 and s1 == s2 and len(e1) >= 14
    times = [e[0] for e in e1]
    assert times == sorted(times)
    s3, e3 = c1.events(s1, 3.5)                 # kaldığı yerden devam
    assert all(e[0] > times[-1] for e in e3)


def test_feed_ignores_repeats_and_overflows_safely():
    f = KeyFeed(87)
    f.push(5, True, 1.0)
    f.push(5, True, 1.1)                        # otomatik tekrar
    f.push(5, False, 1.2)
    seq, ev = f.since(0)
    assert seq == 2 and [e[2] for e in ev] == [True, False]
    f.push(6, False, 1.3)                       # basılmamış tuşun bırakılması sayılmaz
    assert f.seq == 2
    for i in range(FEED_SIZE + 10):
        f.push(i % 87, True, 2.0 + i)
        f.push(i % 87, False, 2.5 + i)
    seq2, ev2 = f.since(0)
    assert len(ev2) == FEED_SIZE and seq2 == seq + 2 * (FEED_SIZE + 10)
    f.push(3, True, 1000.0)
    f.release_stale(now=1010.0)
    assert f.held[3]
    f.release_stale(now=1030.0)                 # bırakma olayı kaçmış: 20 sn sonra bırakılır
    assert not f.held[3]


def test_reactive_layers_follow_live_presses():
    feed = KeyFeed(87)
    c = ctx(feed)
    c.t0 = 100.0
    feed.push(c.index["KeyA"], True, 50.0)      # bağlanmadan önceki basış sayılmaz
    feed.push(c.index["KeyA"], False, 50.1)
    glow, ripple, heat = TYPES["keyGlow"](), TYPES["ripple"](), TYPES["heatmap"]()
    for layer in (glow, ripple, heat):
        layer.bind(c)
        _, a = layer.draw(0.0, c)
    assert glow.draw(0.01, c)[1].max() == 0
    k = c.index["KeyJ"]
    feed.push(k, True, 100.5)
    _, a = glow.draw(0.55, c)
    assert a[k] == 1.0 and a.sum() == 1.0
    feed.push(k, False, 100.6)
    _, a = glow.draw(0.6 + 0.8, c)              # bir sönme süresi sonra ~%37
    assert 0.3 < a[k] < 0.45
    _, a = ripple.draw(0.55, c)
    assert a[k] > 0.9
    _, a = ripple.draw(1.0, c)                  # halka büyüdü: merkez söndü, uzaktaki tuşlar yandı
    assert a[k] < a.max() and (a > 0.3).sum() > 3
    rgb, a = heat.draw(0.55, c)
    assert (rgb[k] > rgb[c.index["KeyQ"]]).any()


@pytest.mark.parametrize("kind", ["ripple", "cross"])
@pytest.mark.parametrize("start", ["Escape", "ArrowRight", "KeyG"])
def test_runner_reaches_the_far_end_visibly(kind, start):
    """Koşan ışık (halka, artı) seçili tuşların en uzağına gözle görülür halde varır, sonra tamamen söner.
    Eskiden ömür sabitti: Esc'ten çıkan halka klavyenin ortasında sönüyordu."""
    feed = KeyFeed(87)
    c = ctx(feed)
    layer = TYPES[kind]()
    layer.bind(c)
    i = c.index[start]
    reach = np.isfinite(layer._d[i])
    far = int(np.argmax(np.where(reach, layer._d[i], -1.0)))
    feed.push(i, True, 0.0)
    feed.push(i, False, 0.08)
    peak = np.zeros(87)
    t, fps = 0.0, 11.2                          # klavyeye giden kare hızı: halka kareler arasında tuş atlamamalı
    while t < 6.0:
        _, a = layer.draw(t, c)
        peak = np.maximum(peak, a)
        t += 1 / fps
    end = layer.draw(t, c)[1]
    edge = layer.p["edge"]
    assert peak[far] > 0.75 * edge              # en uzak tuş da yandı (uçta parlaklık, kare örneklemesi payıyla)
    assert peak[reach].min() > 0.75 * edge      # yolundaki her tuş yandı
    assert end.max() == 0.0 and layer._b == []  # bitti, iz kalmadı


def test_replace_scene_keeps_existing_layers_running():
    from aula87.events import EventBus
    from aula87.lighting.engine import Engine

    class W:
        def set_frame(self, p): pass

        def wake(self): pass

    e = Engine(LAYOUT, W(), EventBus())
    wave = TYPES["wave"]()
    e.set_scene(Scene((wave,)))
    for i in range(10):
        e.render(i / 24, e._scene)
    phase = wave._phase
    tw = TYPES["twinkle"](seed=1)
    e.replace_scene(Scene((wave, tw)))
    assert wave._phase == phase and tw.ctx is e.ctx
    e.edit(lambda: wave.update(params={"size": 1.5}))
    assert wave.p["size"] == 1.5 and wave._phase == phase


def test_multiply_blend_darkens():
    c = ctx()
    base = TYPES["solid"]("#FFFFFF")
    mask = TYPES["solid"]("#808080", blend="multiply")
    for layer in (base, mask):
        layer.bind(c)
    u8 = compose(c, Scene((base, mask)), 0.0)
    assert (u8 == 128).all()


def test_filmstrip_and_thumbnail_are_deterministic():
    c = ctx()
    f1 = scenes.filmstrip([default_spec("ripple")], c, seconds=1.0, fps=10, base="#000000")
    f2 = scenes.filmstrip([default_spec("ripple")], ctx(), seconds=1.0, fps=10, base="#000000")
    assert f1 == f2 and len(f1) == 10 and all(len(f) == 87 * 6 for f in f1)
    assert len(set(f1)) > 3                     # gerçekten oynuyor
    assert scenes.thumbnail(scenes.get("fire"), c) == scenes.thumbnail(scenes.get("fire"), ctx())


def test_twinkle_star_count_and_old_density_records():
    """"Sıklık" yerine "Yıldız sayısı": aynı anda yanan yıldız ortalaması bu sayıya yakın; eski kayıtlar çevrilir."""
    from aula87.lighting.library import clean_layer
    c = ctx()
    for count in (5, 15, 40):
        tw = TYPES["twinkle"](count=count, seed=7)
        tw.bind(c)
        lit = []
        for i in range(int(11.3 * 20)):
            _, a = tw.draw(i / 11.3, c)
            if i > 11.3 * 3:
                lit.append(int((tw._of >= 0).sum()))
        assert abs(np.mean(lit) - count) <= max(1.5, 0.12 * count), (count, np.mean(lit))
    old = {"colors": ["#FFFFFF"], "density": 0.15, "fade": 1.4}            # 1.0.1'in kaydı
    assert TYPES["twinkle"].migrate(old) == {"colors": ["#FFFFFF"], "count": 15, "fade": 1.4}
    assert TYPES["twinkle"](**old).p["count"] == 15
    spec = clean_layer({"type": "twinkle", "params": dict(old, density=2.0, fade=5.0)})
    assert spec["params"]["count"] == 79 and "density" not in spec["params"]   # 87 · 10 / 11
    assert TYPES["twinkle"].migrate({"count": 9, "density": 1.0}) == {"count": 9, "density": 1.0}   # yeni kayıt
    assert clean_layer({"type": "twinkle", "params": {"density": "bozuk"}})["params"]["count"] == 15
