"""Tuş atamalarını klavyenin hafızasına yazma: yazıcı (sahte cihaz) ve uygulamaya bağlanması."""
import json

from aula87.app import App
from aula87.config.store import SettingsStore
from aula87.device import hwmacro
from aula87.device.hwkeymap import CMD_KEYMAP_WRITE, KeymapPlan, KeymapWriter
from aula87.device.keytable import KeyTable
from aula87.events import EventBus
from aula87.input.keymap import NUMPAD_LAYER
from aula87.layout import Layout

from test_app import FakeWorker
from test_hardware import SyncWorker

TABLE = KeyTable.from_layout(Layout.load())


class KeyDev:
    def __init__(self):
        self.writes: list[tuple[int, bytes]] = []
        self.asleep = False

    def write_block(self, cmd, data, mode=0):
        if self.asleep:
            raise IOError("onay gelmedi")
        self.writes.append((cmd, bytes(data)))


def make_writer(written=None):
    dev = KeyDev()
    bus = EventBus()
    seen = []
    w = KeymapWriter(SyncWorker(dev), bus, TABLE, written, on_change=lambda: seen.append(1),
                     on_written=seen.append, delay=60)
    return w, dev, bus, seen


def test_writes_full_table_once_after_connect():
    w, dev, bus, seen = make_writer()
    w.set({"CapsLock": "Escape"})
    w.flush()
    assert dev.writes == []                                        # bağlanmadan yazılmaz
    bus.emit("device.connected", {"link": "dongle"})
    assert dev.writes == [(CMD_KEYMAP_WRITE, TABLE.build({"CapsLock": "Escape"}))]
    assert w.written == {"CapsLock": "Escape"} and not w.state()["pending"]
    assert {"CapsLock": "Escape"} in seen                          # kaydedilsin
    w.set({"CapsLock": "Escape"})                                  # aynısı: yeniden yazılmaz
    w.flush()
    assert len(dev.writes) == 1


def test_sleeping_keyboard_waits_and_newer_request_wins():
    w, dev, bus, seen = make_writer(written={})
    bus.emit("device.connected", {"link": "dongle"})
    dev.asleep = True
    w.worker.awake = False
    w.set({"KeyA": "KeyB"})
    w.flush()
    assert w.state()["error"] and w.state()["pending"] and w.written == {}
    w.set({"KeyA": "KeyC"})
    dev.asleep = False
    w.worker.awake = True
    bus.emit("device.link", {"awake": True})
    assert dev.writes[-1][1] == TABLE.build({"KeyA": "KeyC"})
    assert w.written == {"KeyA": "KeyC"} and w.state()["error"] is None


def test_wired_link_writes_too():
    w, dev, bus, seen = make_writer(written={})
    bus.emit("device.connected", {"link": "wired"})
    w.set({"KeyA": "KeyB"})
    w.flush()
    assert dev.writes == [(CMD_KEYMAP_WRITE, TABLE.build({"KeyA": "KeyB"}))]       # zarfı WiredDevice çevirir
    assert w.written == {"KeyA": "KeyB"} and not w.state()["pending"]


def test_clear_leaves_untouched_keyboard_alone():
    w, dev, bus, seen = make_writer(written=None)
    bus.emit("device.connected", {"link": "dongle"})
    w.set({"KeyA": "KeyB"})                                        # gecikmede bekliyor
    w.clear()                                                      # hiç yazılmadı: iptal, dokunma
    w.flush()
    assert dev.writes == [] and w.written is None
    w.set({"KeyA": "KeyB"})
    w.flush()
    w.clear()
    w.flush()
    assert dev.writes[-1][1] == bytes(TABLE.default()) and w.written == {}


# ---- uygulama ---------------------------------------------------------------------------------------
def make_app(tmp_path):
    return App(worker=FakeWorker(), store=SettingsStore(tmp_path / "settings.json"), keyboard=False)


def test_writes_macro_block_after_table():
    w, dev, bus, seen = make_writer(written={})
    bus.emit("device.connected", {"link": "dongle"})
    block, slots = hwmacro.plan({"m1": {"name": "AB", "steps": [{"t": "tap", "key": "KeyA"}]}}, ["m1"])
    mapping = {"F1": "macro:m1"}
    w.set(KeymapPlan(mapping, TABLE.build(mapping, slots), block))
    w.flush()
    assert dev.writes == [(CMD_KEYMAP_WRITE, TABLE.build(mapping, slots)), (hwmacro.CMD_MACRO_WRITE, block)]
    sig = w.written_sig
    block2, slots2 = hwmacro.plan({"m1": {"name": "AB", "steps": [{"t": "tap", "key": "KeyB"}]}}, ["m1"])
    w.set(KeymapPlan(mapping, TABLE.build(mapping, slots2), block2))   # yalnız makronun içi değişti
    w.flush()
    assert len(dev.writes) == 4 and w.written_sig != sig


def test_app_splits_mappings_between_keyboard_and_software(tmp_path):
    app = make_app(tmp_path)
    remap = {"CapsLock": "Escape", "F1": "AudioVolumeMute", "Insert": "KeyZ"}
    app.set_keymap({"onKeyboard": False, "remap": remap, "winLayer": NUMPAD_LAYER})
    assert app.remapper.remap == remap                             # yazma kapalı: hepsi yazılımda
    assert app.hwkeymap.written is None                            # klavyeye dokunulmadı
    st = app.set_keymap({"onKeyboard": True})
    assert st["onKeyboard"] and st["keyboard"]["keys"] == ["CapsLock", "F1"]   # Insert Win katmanında
    assert app.remapper.remap == {"Insert": "KeyZ"}
    app.hwkeymap.flush()                                           # klavyesiz: yazılmış sayılır
    assert app.hwkeymap.written == {"CapsLock": "Escape", "F1": "AudioVolumeMute"}
    app.save_now()
    saved = json.loads((tmp_path / "settings.json").read_text(encoding="utf-8"))["keymap"]
    assert saved["on_keyboard"] is True and saved["written"] == {"CapsLock": "Escape", "F1": "AudioVolumeMute"}
    assert saved["written_sig"] == app.hwkeymap.written_sig
    again = make_app(tmp_path)
    assert again.hwkeymap.written_sig == app.hwkeymap.written_sig  # yeniden açılınca tekrar yazmaya gerek yok
    assert not again.hwkeymap.pending()


def test_app_writes_macros_that_keyboard_can_play(tmp_path):
    app = make_app(tmp_path)
    ab = app.save_macro({"name": "AB", "steps": [{"t": "tap", "key": "KeyA"}, {"t": "tap", "key": "KeyB"}]})
    tg = app.save_macro({"name": "Aç kapat", "mode": "toggle", "steps": [{"t": "tap", "key": "KeyA"}]})
    remap = {"F1": f"macro:{ab['id']}", "F2": f"macro:{tg['id']}"}
    st = app.set_keymap({"remap": remap, "onKeyboard": True})
    assert st["keyboard"]["keys"] == ["F1"]
    assert app.remapper.remap == {"F2": f"macro:{tg['id']}"}       # aç/kapat yazılımda
    ms = app.macros_state()["keyboard"]
    assert ms[ab["id"]] == {"on": True, "why": None}
    assert ms[tg["id"]]["on"] is False and ms[tg["id"]]["why"]
    app.hwkeymap.flush()
    sig = app.hwkeymap.written_sig
    app.save_macro({"id": ab["id"], "steps": [{"t": "tap", "key": "KeyC"}]})   # makronun içi değişti
    assert app.hwkeymap.pending()
    app.hwkeymap.flush()
    assert app.hwkeymap.written_sig != sig
    app.save_macro({"id": ab["id"], "steps": [{"t": "text", "text": "selam"}]})  # artık yazılamaz: yazılıma döner
    assert app.keymap_state()["keyboard"]["keys"] == []
    assert app.remapper.remap == remap


def test_app_turning_off_restores_factory_table(tmp_path):
    app = make_app(tmp_path)
    app.set_keymap({"remap": {"CapsLock": "Escape"}, "onKeyboard": True})
    app.hwkeymap.flush()
    app.set_keymap({"enabled": False})                             # acil kapatma da bu yoldan
    assert app.keymap_state()["keyboard"]["keys"] == []
    app.hwkeymap.flush()
    assert app.hwkeymap.written == {}
    app.set_keymap({"enabled": True})
    app.hwkeymap.flush()
    assert app.hwkeymap.written == {"CapsLock": "Escape"}
    app.set_keymap({"onKeyboard": False})
    app.hwkeymap.flush()
    assert app.hwkeymap.written == {} and app.remapper.remap == {"CapsLock": "Escape"}


def test_write_to_keyboard_is_default_but_empty_keymap_leaves_keyboard_alone(tmp_path):
    """1.1: "Klavyeye yaz" varsayılan açık. Atama yokken klavyeye hiçbir şey yazılmaz (resmi uygulamanın yazdıkları
    silinmesin); ilk atamayla yazılır, atamalar silinince fabrika tablosuna dönülür."""
    app = make_app(tmp_path)
    assert app.settings.keymap.on_keyboard
    app.hwkeymap.flush()
    assert app.hwkeymap.written is None and not app.hwkeymap.pending()
    app.set_keymap({"winLayer": NUMPAD_LAYER})                   # yalnız Num Lock katmanı: yazılımda
    app.hwkeymap.flush()
    assert app.hwkeymap.written is None
    app.set_keymap({"remap": {"CapsLock": "Escape"}})
    app.hwkeymap.flush()
    assert app.hwkeymap.written == {"CapsLock": "Escape"}
    app.set_keymap({"remap": {}})
    app.hwkeymap.flush()
    assert app.hwkeymap.written == {}                            # yazılmıştı: fabrika tablosu


def test_old_settings_turn_write_to_keyboard_on_once(tmp_path):
    from aula87.config.store import SETTINGS_VERSION, SettingsStore
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"keymap": {"remap": {"CapsLock": "Escape"}, "on_keyboard": False}}), encoding="utf-8")
    store = SettingsStore(path)
    s = store.load()
    assert s.keymap.on_keyboard and s.version == SETTINGS_VERSION and s.keymap.remap == {"CapsLock": "Escape"}
    s.keymap.on_keyboard = False                                 # kullanıcı sonra kapatırsa kapalı kalır
    store.save(s)
    assert not store.load().keymap.on_keyboard
