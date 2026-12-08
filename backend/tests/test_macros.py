"""Makrolar: adım doğrulama, oynatıcı kipleri (sahte gönderici, hiçbir tuş gönderilmez), uygulama ve kanca bağlantısı."""
import json
import threading
import time

import pytest

from aula87.app import App
from aula87.config.store import SettingsStore
from aula87.input import hook
from aula87.input import macros as mc
from aula87.input.keymap import MACRO, clean

from test_app import FakeWorker


class Rec:
    """Sahte gönderici: tuş olaylarını ve metinleri sırayla kaydeder."""

    def __init__(self):
        self.events: list[tuple] = []
        self._lock = threading.Lock()

    def keys(self, events):
        with self._lock:
            self.events += [("k", code, down) for code, down in events]

    def text(self, s):
        with self._lock:
            self.events.append(("t", s))

    def taps(self, key):
        return sum(1 for e in self.events if e == ("k", key, True))

    def balanced(self):
        """Her basılan tuş bırakılmış mı (takılı tuş yok)."""
        held: dict[str, int] = {}
        for e in self.events:
            if e[0] == "k":
                held[e[1]] = held.get(e[1], 0) + (1 if e[2] else -1)
        return all(v == 0 for v in held.values())


def player(macros: dict[str, dict]):
    rec = Rec()
    p = mc.MacroPlayer(rec.keys, rec.text)
    p.update(macros)
    return p, rec


def spec(steps, mode="once", repeat=1):
    return {"steps": mc.clean_steps(steps), "mode": mode, "repeat": repeat}


def wait_idle(p, timeout=2.0):
    end = time.monotonic() + timeout
    while p.running and time.monotonic() < end:
        time.sleep(0.005)
    assert not p.running


# ---- adımlar -------------------------------------------------------------------------------------

def test_clean_steps_accepts_and_normalizes():
    steps = mc.clean_steps([
        {"t": "down", "key": "ControlLeft", "extra": 1}, {"t": "tap", "key": "KeyC"}, {"t": "up", "key": "ControlLeft"},
        {"t": "wait", "ms": "40"}, {"t": "text", "text": "Ağaç"}, {"t": "tap", "key": "F13"},
        {"t": "tap", "key": "MediaPlayPause"},
    ])
    assert steps[0] == {"t": "down", "key": "ControlLeft"}
    assert steps[3] == {"t": "wait", "ms": 40}
    assert steps[4] == {"t": "text", "text": "Ağaç"}


@pytest.mark.parametrize("bad", [
    "nope", [1], [{"t": "jump"}], [{"t": "tap", "key": "NoSuchKey"}], [{"t": "tap"}],
    [{"t": "wait", "ms": -1}], [{"t": "wait", "ms": mc.MAX_WAIT_MS + 1}], [{"t": "wait", "ms": "abc"}],
    [{"t": "text", "text": "x" * (mc.MAX_TEXT + 1)}], [{"t": "wait", "ms": 1}] * (mc.MAX_STEPS + 1),
])
def test_clean_steps_rejects(bad):
    with pytest.raises(ValueError):
        mc.clean_steps(bad)


def test_stuck_keys():
    steps = mc.clean_steps([{"t": "down", "key": "ShiftLeft"}, {"t": "down", "key": "KeyA"}, {"t": "up", "key": "KeyA"}])
    assert mc.stuck_keys(steps) == ["ShiftLeft"]


# ---- oynatıcı ------------------------------------------------------------------------------------

def test_once_plays_steps_in_order():
    p, rec = player({"m1": spec([{"t": "down", "key": "ControlLeft"}, {"t": "tap", "key": "KeyC"},
                                 {"t": "up", "key": "ControlLeft"}, {"t": "text", "text": "ok"}])})
    p.handle("m1", True)
    p.handle("m1", False)
    wait_idle(p)
    assert rec.events == [("k", "ControlLeft", True), ("k", "KeyC", True), ("k", "KeyC", False),
                          ("k", "ControlLeft", False), ("t", "ok")]


def test_once_repeat_and_retrigger_ignored():
    p, rec = player({"m1": spec([{"t": "tap", "key": "KeyA"}, {"t": "wait", "ms": 30}], repeat=3)})
    p.handle("m1", True)
    p.handle("m1", False)
    p.handle("m1", True)                     # oynarken yeniden basmak bir şey yapmaz
    p.handle("m1", False)
    wait_idle(p)
    assert rec.taps("KeyA") == 3 and rec.balanced()


def test_hold_repeats_until_release_and_finishes_the_round():
    p, rec = player({"m1": spec([{"t": "tap", "key": "KeyA"}, {"t": "wait", "ms": 25}, {"t": "tap", "key": "KeyB"}],
                                mode="hold")})
    p.handle("m1", True)
    for _ in range(5):                       # basılı tutunca gelen tuş tekrarları
        time.sleep(0.03)
        p.handle("m1", True)
    p.handle("m1", False)
    wait_idle(p)
    a, b = rec.taps("KeyA"), rec.taps("KeyB")
    assert a >= 3 and a == b and rec.balanced()     # tur yarıda kalmaz: her A'nın B'si var


def test_toggle_starts_and_stops_on_second_press():
    p, rec = player({"m1": spec([{"t": "tap", "key": "KeyA"}, {"t": "wait", "ms": 20}], mode="toggle")})
    p.handle("m1", True)
    p.handle("m1", True)                     # tuş tekrarı: kapatmaz
    p.handle("m1", False)
    time.sleep(0.15)
    assert p.running == ["m1"]
    p.handle("m1", True)
    p.handle("m1", False)
    wait_idle(p)
    assert rec.taps("KeyA") >= 3 and rec.balanced()


def test_stop_all_releases_held_keys_immediately():
    p, rec = player({"m1": spec([{"t": "down", "key": "ShiftLeft"}, {"t": "wait", "ms": 5000}])})
    assert p.play("m1")
    time.sleep(0.05)
    assert not p.play("m1")                  # zaten oynuyor
    t0 = time.monotonic()
    p.stop_all()
    assert time.monotonic() - t0 < 0.5 and not p.running
    assert rec.events == [("k", "ShiftLeft", True), ("k", "ShiftLeft", False)]


def test_unreleased_down_is_released_at_the_end():
    p, rec = player({"m1": spec([{"t": "down", "key": "AltLeft"}, {"t": "tap", "key": "Tab"}])})
    p.handle("m1", True)
    wait_idle(p)
    assert rec.events[-1] == ("k", "AltLeft", False) and rec.balanced()


def test_text_newline_and_tab_are_keys():
    p, rec = player({"m1": spec([{"t": "text", "text": "a\nb\tc\r"}])})
    p.play("m1")
    wait_idle(p)
    assert rec.events == [("t", "a"), ("k", "Enter", True), ("k", "Enter", False), ("t", "b"),
                          ("k", "Tab", True), ("k", "Tab", False), ("t", "c")]


def test_no_step_loop_is_throttled():
    p, rec = player({"m1": spec([{"t": "tap", "key": "KeyA"}], mode="toggle")})
    p.handle("m1", True)
    time.sleep(0.2)
    p.handle("m1", False)
    p.handle("m1", True)
    wait_idle(p)
    assert 3 <= rec.taps("KeyA") <= 0.2 / mc.MIN_LOOP_S + 3      # saniyede binlerce değil


def test_update_stops_running_and_unknown_is_ignored():
    p, rec = player({"m1": spec([{"t": "wait", "ms": 5000}])})
    p.play("m1")
    p.update({})
    assert not p.running
    p.handle("m1", True)                     # silinmiş makro: bir şey olmaz
    assert not p.running
    with pytest.raises(ValueError):
        p.play("m1")


def test_dispatch_thread_handles_triggers():
    p, rec = player({"m1": spec([{"t": "tap", "key": "KeyQ"}])})
    p.start()
    try:
        p.trigger("m1", True)
        p.trigger("m1", False)
        end = time.monotonic() + 2
        while rec.taps("KeyQ") < 1 and time.monotonic() < end:
            time.sleep(0.005)
        wait_idle(p)
    finally:
        p.stop()
    assert rec.taps("KeyQ") == 1


# ---- tuş atama ve kanca ----------------------------------------------------------------------------

def test_keymap_accepts_known_macro_targets_only():
    assert clean({"Insert": MACRO + "m1"}, macros={"m1"}) == {"Insert": "macro:m1"}
    with pytest.raises(ValueError):
        clean({"Insert": MACRO + "m2"}, macros={"m1"})


def test_hook_routes_macro_targets_without_sending():
    got = []
    kh = hook.KeyHook(None, on_macro=lambda mid, down: got.append((mid, down)))
    assert kh._out([("macro:m1", True), ("macro:m1", False)])
    assert got == [("m1", True), ("m1", False)]
    assert hook.send([("macro:m1", True)]) == 0      # SendInput'a hiç gitmez


def test_text_inputs_are_unicode_and_tagged():
    recs = hook.text_inputs("ğ")
    assert [(r.wVk, r.wScan, r.dwFlags, r.dwExtraInfo) for r in recs] == [
        (0, 0x011F, hook.KEYEVENTF_UNICODE, hook.TAG), (0, 0x011F, hook.KEYEVENTF_UNICODE | hook.KEYEVENTF_KEYUP, hook.TAG)]
    assert [r.wScan for r in hook.text_inputs("😀")][::2] == [0xD83D, 0xDE00]     # vekil çifti


# ---- uygulama --------------------------------------------------------------------------------------

def make_app(tmp_path):
    return App(worker=FakeWorker(), store=SettingsStore(tmp_path / "settings.json"), keyboard=False)


def test_app_save_assign_delete(tmp_path):
    app = make_app(tmp_path)
    m = app.save_macro({"name": "Kopyala", "steps": [{"t": "down", "key": "ControlLeft"}, {"t": "tap", "key": "KeyC"},
                                                      {"t": "up", "key": "ControlLeft"}]})
    assert m["id"] == "m1" and m["mode"] == "once" and m["name"] == "Kopyala"
    unnamed = app.save_macro({"steps": []})
    assert unnamed["id"] == "m2" and unnamed["name"]           # adı boşsa "Makro 2"
    app.save_macro({"id": "m1", "mode": "hold"})
    assert app.macros_state()["macros"][0]["mode"] == "hold"
    assert app.player._macros["m1"]["mode"] == "hold"
    app.set_keymap({"winLayer": {"Insert": "macro:m1", "Home": "Numpad5"}})
    with pytest.raises(ValueError):
        app.set_keymap({"remap": {"CapsLock": "macro:m9"}})
    app.delete_macro("m1")                                      # atandığı tuş da serbest kalır
    assert app.keymap_state()["winLayer"] == {"Home": "Numpad5"}
    assert [x["id"] for x in app.macros_state()["macros"]] == ["m2"]
    assert "macros" in app.snapshot()


def test_app_rejects_bad_macro_and_preview_play(tmp_path):
    app = make_app(tmp_path)
    with pytest.raises(ValueError):
        app.save_macro({"steps": [{"t": "tap", "key": "Nope"}]})
    with pytest.raises(ValueError):
        app.save_macro({"mode": "forever"})
    with pytest.raises(ValueError):
        app.save_macro({"id": "m7", "name": "yok"})
    assert app.macros_state()["macros"] == []
    m = app.save_macro({"steps": [{"t": "tap", "key": "KeyA"}]})
    with pytest.raises(ValueError):                             # köprü / test: hiçbir tuş gönderilmez
        app.play_macro(m["id"])
    assert app.macros_state()["available"] is False


def test_app_persists_and_drops_only_broken_macros(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({
        "macros": [
            {"id": "m1", "name": "iyi", "steps": [{"t": "tap", "key": "KeyA"}]},
            {"id": "m2", "name": "kötü adım", "steps": [{"t": "tap", "key": "Nope"}]},
            {"id": "bad id!", "name": "kötü kimlik"},
            {"id": "m3", "mode": "hold", "repeat": 2, "steps": []},
        ],
        "keymap": {"remap": {"CapsLock": "macro:m2", "F1": "macro:m1"}},
    }), encoding="utf-8")
    app = make_app(tmp_path)
    assert [m["id"] for m in app.macros_state()["macros"]] == ["m1", "m3"]
    assert app.keymap_state()["remap"] == {"F1": "macro:m1"}     # silinen makronun ataması da düştü
    app.save_now()
    assert [m["id"] for m in make_app(tmp_path).macros_state()["macros"]] == ["m1", "m3"]
