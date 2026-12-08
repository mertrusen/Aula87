"""Uygulama çekirdeği ve arayüz köprüsü: donanımsız, sahte worker ile."""
import json
import time

import pytest

from aula87.app import App
from aula87.config.store import SettingsStore
from aula87.ui.api import Api, UiPusher


class FakeWorker:
    def __init__(self):
        self.source = None
        self.spacing = 0.007
        self.connected = False
        self.awake = None
        self.model_id = None
        self.frames = []

    def start(self):
        pass

    def stop(self):
        pass

    def join(self, timeout=None):
        pass

    def wake(self):
        pass

    def set_frame(self, pkts):
        self.frames.append(pkts)


def make_app(tmp_path):
    return App(worker=FakeWorker(), store=SettingsStore(tmp_path / "settings.json"), keyboard=False)


def test_snapshot_lists_presets_with_thumbnails(tmp_path):
    snap = make_app(tmp_path).snapshot()
    ids = [p["id"] for p in snap["presets"]]
    assert ids[0] == "wave" and len(ids) == len(set(ids))
    assert all(len(p["thumb"]) == 87 * 6 for p in snap["presets"])
    assert snap["lighting"] == {"enabled": True, "preset": "wave", "brightness": 1.0, "profile": None}
    assert snap["settings"]["language"] == "auto" and snap["settings"]["profiles"] == []
    assert snap["device"] == {"connected": False, "awake": None, "model": None, "modelId": None, "link": None}


def test_scene_switch_and_disable(tmp_path):
    app = make_app(tmp_path)
    seen = []
    app.listen(lambda t, d: seen.append((t, d)))
    app.start()
    assert app.engine.active
    st = app.set_scene("edit")
    assert st["preset"] == "edit" and ("lighting", st) in seen
    resumed = []
    app.hardware.resume = lambda: resumed.append(1)   # kabloda ayar bloğu yeniden yazılır (test_wired)
    app.set_enabled(False)
    assert not app.engine.active                      # klavye kendi efektine döner
    assert resumed == [1]
    app.set_brightness(0.5)
    app.set_enabled(False)
    assert resumed == [1]                             # akış zaten durmuşken bir daha yazılmaz
    assert app.frame() == {"colors": None, "live": True}
    with pytest.raises(ValueError):
        app.set_scene("yok")
    app.set_scene("wave")                             # sahne seçmek ışığı yeniden açar
    assert app.engine.active and app.settings.lighting_enabled


def test_save_scene_as_self_define(tmp_path):
    """Kendi deseni: sahnenin görüntüsü LED sırasıyla klavyeye, yazılım ışığı kapanır ki klavyede görünsün."""
    app = make_app(tmp_path)
    app.start()
    app.set_scene("warm")
    seen = []
    app.hardware.save_keys = lambda keys: seen.append(keys) or {"effect": 19}
    app.save_hardware_keys()
    keys = seen[0]
    assert len(keys) == 384 and not app.settings.lighting_enabled
    assert app.engine.snapshot() is None                          # ışık kapandı
    assert all(any(keys[led * 3:led * 3 + 3]) for led in app.engine.leds)   # sıcak sahne: bütün tuşlar yanıyor
    unused = set(range(128)) - set(app.engine.leds)
    assert all(keys[i * 3:i * 3 + 3] == b"\x00\x00\x00" for i in unused)
    app.save_hardware_keys()                                      # ışık kapalıyken: seçili sahnenin küçük resmi
    assert len(seen[1]) == 384 and any(seen[1])


def test_frame_is_preview_without_stream_and_live_with_it(tmp_path):
    app = make_app(tmp_path)
    app.start()
    f = app.frame()
    assert f["live"] is False and len(f["colors"]) == 87 * 6
    assert app.engine.next_frame(time.perf_counter())
    f = app.frame()
    assert f["live"] is True and len(f["colors"]) == 87 * 6


def test_brightness_keeps_animation_running(tmp_path):
    app = make_app(tmp_path)
    app.set_scene("warm")
    app.start()
    t0 = app.engine._t0
    full = app.engine.preview(time.perf_counter()).max()
    app.set_brightness(0.5)
    assert app.engine._t0 == t0                       # sahne baştan başlamadı
    assert app.engine.preview(time.perf_counter()).max() == pytest.approx(full * 0.5, abs=1)


def test_settings_persist(tmp_path):
    app = make_app(tmp_path)
    app.set_scene("twinkle")
    app.set_brightness(0.5)
    app.save_now()
    assert make_app(tmp_path).lighting_state() == {"enabled": True, "preset": "twinkle", "brightness": 0.5,
                                                   "profile": None}


def test_device_events_are_translated_for_ui(tmp_path):
    app = make_app(tmp_path)
    seen = {}
    app.listen(lambda t, d: seen.__setitem__(t, d))
    app.worker.connected, app.worker.awake, app.worker.model_id, app.worker.kind = True, True, 0x0B, "dongle"
    app.bus.emit("device.connected", {"model": 0x0B, "awake": True, "link": "dongle"})
    assert seen["device"] == {"connected": True, "awake": True, "model": "AULA F87 Pro", "modelId": 11,
                              "link": "dongle"}
    app.bus.emit("device.stats", {"pps": 140, "fps": 10.0, "spacing_ms": 7.5, "awake": True, "probes": 30,
                                  "lost": 1, "loss_pct": 2.5})
    assert seen["link"] == {"spacingMs": 7.5, "lossPct": 2.5, "probes": 30, "lost": 1}
    app.bus.emit("engine.stats", {"fps": 10.2, "colors": 8, "packets": 11, "budget": 11, "spacing_ms": 7.5})
    assert seen["stream"] == {"fps": 10.2, "colors": 8, "packets": 11, "budget": 11, "pps": 140}
    app.worker.awake = False
    app.bus.emit("device.link", {"awake": False, "spacing_ms": 7.5, "probes": 31, "lost": 1, "loss_pct": 2.5})
    assert seen["device"]["awake"] is False


def test_stream_readouts_reset_when_stream_goes_quiet(tmp_path, monkeypatch):
    import aula87.app as A
    app = make_app(tmp_path)
    seen = {}
    app.listen(lambda t, d: seen.__setitem__(t, d))
    app.bus.emit("engine.stats", {"fps": 10.2, "colors": 8, "packets": 11, "budget": 11, "spacing_ms": 7.0})
    monkeypatch.setattr(A, "STREAM_STALE", 0.0)
    app.heartbeat()
    assert seen["stream"]["fps"] == 0 and seen["stream"]["packets"] == 0


def test_api_exposes_only_call_and_reports_errors(tmp_path):
    app = make_app(tmp_path)
    api = Api(app)
    # pywebview js_api'nin alt çizgisiz her özniteliğini JS'e açıyor: sadece call görünmeli
    assert [n for n in dir(api) if not n.startswith("_")] == ["call"]
    assert api.call("snapshot")["ok"]
    assert api.call("layout")["result"]["keys"][0]["u"] == [0, 0, 1, 1]
    r = api.call("lighting.setPreset", {"id": "yok"})
    assert not r["ok"] and "yok" in r["error"]
    assert not api.call("bilinmeyen")["ok"]
    assert api.call("lighting.setBrightness", {"value": 0.25})["result"]["brightness"] == 0.25


def test_pusher_batches_events_and_skips_repeated_frames(tmp_path):
    app = make_app(tmp_path)
    app.set_scene("warm")
    app.start()
    sent = []
    p = UiPusher(app, sent.append)
    app.set_brightness(0.8)
    assert {t for t, _ in p.tick()} == {"lighting", "frame"}
    assert {t for t, _ in json.loads(sent[0])} == {"lighting", "frame"}
    assert p.tick() == []                              # sabit sahne: aynı kare tekrar gitmez
    p.force_frame()
    assert [t for t, _ in p.tick()] == ["frame"]
    p.visible = False                                  # pencere gizli: hiçbir şey gitmez (askıdaki sayfa uyanmasın)
    app.set_scene("wave")
    app.set_scene("fire")
    assert p.tick() == []
    p.visible = True                                   # görününce bekleyenler son haliyle, tek pakette
    p.force_frame()
    batch = p.tick()
    assert [t for t, _ in batch] == ["lighting", "frame"] and batch[0][1]["preset"] == "fire"


def test_pusher_thread_stops(tmp_path):
    app = make_app(tmp_path)
    p = UiPusher(app, lambda s: None)
    p.start()
    p.ready.set()
    time.sleep(0.1)
    p.halt()
    p.join(1)
    assert not p.is_alive()


# ---- sahne düzenleme ---------------------------------------------------------------------------------
def test_editing_active_scene_updates_engine_in_place(tmp_path):
    app = make_app(tmp_path)
    app.start()
    app.set_scene("wave")
    wave = app.engine._scene.layers[0]
    for i in range(10):
        app.engine.render(i / 24, app.engine._scene)
    phase = wave._phase
    layer = app.update_layer("wave", "l1", {"params": {"speed": 2.0, "size": 1.2}, "opacity": 0.5})
    assert layer["params"]["speed"] == 2.0 and app.library.is_modified("wave")
    assert app.engine._scene.layers[0] is wave                      # aynı nesne: animasyon sürüyor
    assert wave.p["speed"] == 2.0 and wave.opacity == 0.5 and wave._phase == phase


def test_structure_changes_keep_existing_layer_objects(tmp_path):
    app = make_app(tmp_path)
    app.start()
    spec = app.create_scene(name="Benim")
    sid = spec["id"]
    assert app.settings.scene == sid
    base, wave = app.engine._scene.layers
    spec = app.add_layer(sid, "twinkle")
    assert [x["type"] for x in spec["layers"]] == ["solid", "wave", "twinkle"]
    layers = app.engine._scene.layers
    assert layers[0] is base and layers[1] is wave and layers[2].TYPE == "twinkle"
    spec = app.move_layer(sid, "l3", 1)
    assert [x["id"] for x in spec["layers"]] == ["l1", "l3", "l2"]
    assert app.engine._scene.layers[2] is wave
    spec = app.duplicate_layer(sid, "l2")
    spec = app.remove_layer(sid, "l1")
    assert [x["id"] for x in spec["layers"]] == ["l3", "l2", "l4"]
    assert len(app.engine._scene.layers) == 3


def test_deleting_active_scene_falls_back_and_lists_update(tmp_path):
    app = make_app(tmp_path)
    seen = []
    app.listen(lambda t, d: seen.append(t))
    app.start()
    sid = app.create_scene(source="fire")["id"]
    assert "scenes" in seen
    assert any(p["id"] == sid and not p["builtin"] for p in app.presets())
    res = app.delete_scene(sid)
    assert res["active"] == "wave" and app.settings.scene == "wave"
    assert all(p["id"] != sid for p in app.presets())


def test_thumbnails_refresh_after_edits(tmp_path):
    app = make_app(tmp_path)
    app.start()
    before = next(p["thumb"] for p in app.presets() if p["id"] == "warm")
    app.update_layer("warm", "l1", {"params": {"color": "#0072B2"}})
    app._thumb_job.flush()
    after = next(p for p in app.presets() if p["id"] == "warm")
    assert after["thumb"] != before and after["thumb"][:6] == "0072b2" and after["modified"]


def test_library_is_saved_and_reloaded(tmp_path):
    app = make_app(tmp_path)
    app.start()
    sid = app.create_scene(name="Kalıcı")["id"]
    app.stop()
    again = make_app(tmp_path)
    assert again.library.get(sid)["name"] == "Kalıcı" and again.settings.scene == sid


def test_api_scene_and_effect_calls(tmp_path):
    app = make_app(tmp_path)
    api = Api(app)
    app.start()
    cat = api.call("effects.catalog")["result"]
    assert len(cat["effects"]) >= 30
    prev = api.call("effects.preview", {"type": "ripple", "seconds": 1, "fps": 10})["result"]
    assert prev["fps"] == 10 and len(prev["frames"]) == 10
    sid = api.call("scene.create", {"name": "API"})["result"]["id"]
    res = api.call("layer.add", {"scene": sid, "type": "fire"})
    assert res["ok"] and res["result"]["layers"][-1]["type"] == "fire"
    res = api.call("layer.update", {"scene": sid, "layer": "l3", "changes": {"params": {"height": 0.9}}})
    assert res["result"]["params"]["height"] == 0.9
    bad = api.call("layer.add", {"scene": sid, "type": "yağmur"})
    assert not bad["ok"] and "efekt" in bad["error"]
    assert not api.call("scene.delete", {"id": "wave"})["ok"]
    snap = api.call("snapshot")["result"]
    assert snap["catalog"]["effects"] and any(p["id"] == sid for p in snap["presets"])


def test_effect_posters_cover_every_effect(tmp_path):
    from aula87.lighting.layers import ALL

    app = make_app(tmp_path)
    posters = Api(app).call("effects.posters")["result"]
    assert set(posters) == {cls.TYPE for cls in ALL}
    assert all(len(frame) == len(app.layout.keys) * 6 for frame in posters.values())
    # seyrek efektler de boş görünmesin: en dolu an seçilir, zeminden parlak tuş olur
    assert any(int(posters["ripple"][i:i + 2], 16) > 0x40 for i in range(0, len(posters["ripple"]), 2))
    assert app.effect_posters() is posters          # bir kez hesaplanır


def test_settings_validate_and_emit(tmp_path):
    app = make_app(tmp_path)
    api = Api(app)
    seen = []
    app.listen(lambda t, d: seen.append(t))
    res = api.call("settings.set", {"changes": {"language": "en", "legends": "tr-q", "closeToTray": False}})
    assert res["ok"] and res["result"]["language"] == "en" and res["result"]["legends"] == "tr-q"
    assert app.settings.close_to_tray is False and "settings" in seen
    for bad in ({"language": "de"}, {"legends": "iso"}, {"nope": 1}):
        r = api.call("settings.set", {"changes": bad})
        assert not r["ok"] and r["error"]
    assert app.settings.language == "en"
    sysinfo = api.call("settings.get")["result"]["system"]
    assert sysinfo["language"] in ("tr", "en") and sysinfo["legends"] in ("us", "tr-q", "tr-f")
    app.save_now()
    assert SettingsStore(tmp_path / "settings.json").load().legends == "tr-q"


def test_smoothness_sets_budget_and_packet_floor(tmp_path):
    from aula87.lighting.engine import SMOOTHNESS, SMOOTHNESS_DEFAULT
    app = make_app(tmp_path)
    api = Api(app)
    assert app.settings.smoothness == SMOOTHNESS_DEFAULT
    assert app.engine.packet_budget == SMOOTHNESS[SMOOTHNESS_DEFAULT][1]
    floors = []
    app.worker.set_floor = floors.append
    res = api.call("settings.set", {"changes": {"smoothness": 4}})
    assert res["ok"] and res["result"]["smoothness"] == 4
    assert app.engine.packet_budget == SMOOTHNESS[4][1] and floors == [SMOOTHNESS[4][0]]
    for bad in (-1, 5, "x"):
        assert not api.call("settings.set", {"changes": {"smoothness": bad}})["ok"]
    assert app.settings.smoothness == 4
    app.save_now()
    again = App(worker=FakeWorker(), store=SettingsStore(tmp_path / "settings.json"), keyboard=False)
    assert again.engine.packet_budget == SMOOTHNESS[4][1]       # açılışta uygulanır


def test_profiles_are_cleaned(tmp_path):
    app = make_app(tmp_path)
    st = app.set_settings({"profiles": [
        {"exe": r"C:\Program Files\Adobe\Adobe After Effects 2025\Support Files\AfterFX.exe", "scene": "edit"},
        {"exe": "Resolve", "name": "DaVinci Resolve", "scene": "ocean"}]})
    assert [(p["exe"], p["scene"]) for p in st["profiles"]] == [("afterfx.exe", "edit"), ("resolve.exe", "ocean")]
    with pytest.raises(ValueError):
        app.set_settings({"profiles": [{"exe": "a.exe", "scene": "edit"}, {"exe": "A.EXE", "scene": "wave"}]})
    with pytest.raises(ValueError):
        app.set_settings({"profiles": [{"exe": "", "scene": "edit"}]})
    with pytest.raises(ValueError):
        app.set_settings({"profiles": [{"exe": "a.exe", "scene": ""}]})
    assert len(app.settings.profiles) == 2                # hatalı liste eskisini bozmaz


def test_profile_follows_foreground_program(tmp_path):
    app = make_app(tmp_path)
    app.start()
    app.set_settings({"profiles": [{"exe": "afterfx.exe", "name": "After Effects", "scene": "edit"}]})
    seen = []
    app.listen(lambda t, d: seen.append((t, d)))
    app._on_foreground("afterfx.exe")
    st = app.lighting_state()
    assert st["preset"] == "edit" and st["profile"] == {"exe": "afterfx.exe", "name": "After Effects"}
    assert app.settings.scene == "wave"                    # ayardaki sahne değişmez
    assert ("lighting", st) in seen
    assert {ls["id"] for ls in app.library.get("edit")["layers"]} == set(app._live)
    app._on_foreground("notepad.exe")
    assert app.lighting_state()["preset"] == "wave" and app.lighting_state()["profile"] is None
    # elle seçim kazanır: program öndeyken kural uygulanmaz, başka program gelip dönünce yeniden uygulanır
    app._on_foreground("afterfx.exe")
    app.set_scene("fire")
    assert app.lighting_state()["preset"] == "fire" and app.lighting_state()["profile"] is None
    app._on_foreground("afterfx.exe")
    assert app.lighting_state()["preset"] == "fire"
    app._on_foreground("explorer.exe")
    app._on_foreground("afterfx.exe")
    assert app.lighting_state()["preset"] == "edit"
    # kapalı profiller ve kapalı yazılım ışığı kuralı devre dışı bırakır
    app.set_settings({"profilesEnabled": False})
    assert app.lighting_state()["preset"] == "fire"
    app.set_settings({"profilesEnabled": True})
    assert app.lighting_state()["preset"] == "edit"
    app.set_enabled(False)
    assert app.lighting_state()["profile"] is None and not app.engine.active


def test_profile_scene_edits_go_live_and_deleting_it_falls_back(tmp_path):
    app = make_app(tmp_path)
    app.start()
    sid = app.create_scene("Kurgu kopyası", "edit")["id"]
    app.set_scene("wave")
    app.set_settings({"profiles": [{"exe": "resolve.exe", "scene": sid}]})
    app._on_foreground("resolve.exe")
    assert app.active_scene == sid
    app.add_layer(sid, "fire")
    assert len(app._live) == len(app.library.get(sid)["layers"])
    app.delete_scene(sid)
    assert app.active_scene == "wave" and app.lighting_state()["profile"] is None