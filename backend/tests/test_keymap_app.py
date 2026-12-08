"""Tuş atamalarının uygulamaya bağlanması: ayar, doğrulama, katman ışığı. Kanca kurulmaz (keyboard=False)."""
import json

import numpy as np
import pytest

from aula87.app import LAYER_RGB, App
from aula87.config.store import SettingsStore
from aula87.input import hook
from aula87.input.keymap import NUMPAD_LAYER

from test_app import FakeWorker


def make_app(tmp_path):
    return App(worker=FakeWorker(), store=SettingsStore(tmp_path / "settings.json"), keyboard=False)


def test_keymap_state_and_save(tmp_path):
    app = make_app(tmp_path)
    st = app.keymap_state()
    assert st["enabled"] and st["remap"] == {} and st["winLayer"] == {}
    assert st["available"] is False and st["active"] is False
    st = app.set_keymap({"onKeyboard": False, "remap": {"CapsLock": "Escape"}, "winLayer": NUMPAD_LAYER})
    assert st["remap"] == {"CapsLock": "Escape"} and st["winLayer"] == NUMPAD_LAYER
    assert app.remapper.remap == {"CapsLock": "Escape"}          # klavyeye yazma kapalı: yazılımda
    assert app.hook is None                       # köprü/test: kanca hiç kurulmaz
    app.save_now()
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))
    assert saved["keymap"]["remap"] == {"CapsLock": "Escape"}
    assert make_app(tmp_path).keymap_state()["winLayer"] == NUMPAD_LAYER


def test_keymap_rejects_bad_input(tmp_path):
    app = make_app(tmp_path)
    with pytest.raises(ValueError):
        app.set_keymap({"remap": {"CapsLock": "NoSuchKey"}})
    with pytest.raises(ValueError):
        app.set_keymap({"winLayer": {"MetaLeft": "Numpad1"}})
    with pytest.raises(ValueError):
        app.set_keymap({"macro": {}})
    assert app.keymap_state()["remap"] == {}


def test_broken_file_entries_are_dropped(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps(
        {"keymap": {"remap": {"CapsLock": "Escape", "Bogus": "KeyA"}, "win_layer": {"Home": "Numpad5"}}}),
        encoding="utf-8")
    app = make_app(tmp_path)
    assert app.keymap_state()["remap"] == {"CapsLock": "Escape"}
    assert app.keymap_state()["winLayer"] == {"Home": "Numpad5"}


def test_layer_overlay_lights_mapped_keys(tmp_path):
    app = make_app(tmp_path)
    app.set_keymap({"winLayer": {"Home": "Numpad5", "End": "Numpad2"}})
    app._on_layer(True)                             # Num Lock açıldı
    idx, rgb, dim = app.engine.overlay
    index = app.engine.ctx.index
    assert sorted(idx) == sorted([index["Home"], index["End"]]) and rgb == LAYER_RGB and not dim
    u8 = np.full((len(app.layout.keys), 3), 200, dtype=np.uint8)
    out = app.engine._with_overlay(u8)
    assert tuple(out[index["Home"]]) == LAYER_RGB
    assert out[index["KeyA"]].max() == 200          # kalıcı durum: sahne kısılmaz
    app.engine.overlay = (idx, rgb, True)
    assert app.engine._with_overlay(u8)[index["KeyA"]].max() == 40     # kısma isteyen işaret için
    app._on_layer(False)
    assert app.engine.overlay is None


def test_numpad_preset_and_win_end_need(tmp_path):
    # ↑ = Num 0, sağ alttaki → = Num Enter (kullanıcının isteği, 2026-12-04)
    assert NUMPAD_LAYER["ArrowUp"] == "Numpad0" and NUMPAD_LAYER["ArrowRight"] == "NumpadEnter"
    assert len(set(NUMPAD_LAYER.values())) == len(NUMPAD_LAYER)
    app = make_app(tmp_path)
    assert not app.numlock_used() and not app.remapper.triggers
    app.set_keymap({"winLayer": {"Home": "NumpadEnter"}})
    assert app.numlock_used() and app.remapper.triggers           # Num Lock katmanı: Win+End açık
    app.set_keymap({"winLayer": {}, "remap": {"Insert": "NumpadAdd"}})
    assert not app.numlock_used()                  # Enter, +, − Num Lock'tan etkilenmez
    app.set_keymap({"remap": {"Insert": "Numpad4"}})
    assert app.numlock_used() and app.remapper.triggers
    app.set_keymap({"enabled": False})
    assert not app.numlock_used()
    app.set_keymap({"enabled": True, "remap": {}, "winLayer": {}})
    m = app.save_macro({"name": "n", "steps": [{"t": "tap", "key": "Numpad1"}]})
    app.set_keymap({"remap": {"F9": "macro:" + m["id"]}})
    assert app.numlock_used()                      # makronun bastığı Num rakamı da sayılır


def test_win_end_keeps_end_in_software(tmp_path):
    app = make_app(tmp_path)
    app.set_keymap({"onKeyboard": True, "remap": {"End": "KeyA", "CapsLock": "Escape"}})
    hw, soft = app._keymap_split()
    assert "End" in hw                             # Win+End gerekmiyor: klavyeye yazılabilir
    app.set_keymap({"winLayer": {"Home": "Numpad5"}})
    hw, soft = app._keymap_split()
    assert "End" in soft and hw.get("CapsLock") == "Escape"      # kanca End'i tanımalı (Win+End)


def test_hook_feeds_lighting_only_while_raw_input_paused(tmp_path):
    app = make_app(tmp_path)
    pushed = []
    app.feed.push = lambda i, down: pushed.append((i, down))

    class Kb:
        paused = False
    app.keyboard = Kb()
    app._hook_key("KeyA", True)
    assert pushed == []                            # Raw Input zaten iletiyor
    Kb.paused = True
    app._hook_key("KeyA", True)
    assert pushed == [(app.engine.ctx.index["KeyA"], True)]


def test_hook_key_ids():
    assert hook.key_from_hook(0x13, 0x45, False) == "Pause"
    assert hook.key_from_hook(0x03, 0x46, True) == "Pause"          # Ctrl+Pause (Break)
    assert hook.key_from_hook(0x22, 0x51, True) == "PageDown"
    assert hook.key_from_hook(0xA1, 0x36, True) == "ShiftRight"
    assert hook.key_from_hook(0xA0, 0x2A, True) is None              # sahte Shift (gezinme tuşu öneki)
    assert hook.key_from_hook(0x5B, 0x5B, True) == "MetaLeft"


def test_hook_inputs():
    k = hook.key_input("Numpad7", True)
    assert k.wVk == 0x67 and k.dwFlags == 0 and k.dwExtraInfo == hook.TAG
    k = hook.key_input("NumpadEnter", False)
    assert k.wVk == 0x0D and k.dwFlags == hook.KEYEVENTF_EXTENDEDKEY | hook.KEYEVENTF_KEYUP
    k = hook.key_input("Escape", True)
    assert k.wVk == 0 and k.wScan == 0x01 and k.dwFlags == hook.KEYEVENTF_SCANCODE
    k = hook.key_input("ArrowUp", False)
    assert k.wScan == 0x48 and k.dwFlags == hook.KEYEVENTF_SCANCODE | hook.KEYEVENTF_EXTENDEDKEY | hook.KEYEVENTF_KEYUP
