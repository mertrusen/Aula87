"""Tepsi menüsü: ışık durumunu gösterir ve değiştirir (simge görünmeden, menü nesneleri üzerinden)."""
from test_app import make_app

from aula87.system.instance import SingleInstance
from aula87.system.tray import Tray


def test_tray_menu_reflects_and_controls_lighting(tmp_path):
    app = make_app(tmp_path)
    calls = []
    tray = Tray(app, on_show=lambda: calls.append("show"), on_quit=lambda: calls.append("quit"))
    try:
        menu = {i.text: i for i in tray.icon.menu.items}
        assert menu["Yazılım ışığı"].checked and tray.icon.title == "Aula87 · Dalga"
        scenes = {i.text: i for i in menu["Sahne"].submenu.items}
        assert list(scenes) == [s["name"] for s in app.scenes]
        assert scenes["Dalga"].checked and not scenes["Kurgu"].checked

        scenes["Kurgu"](tray.icon)
        assert app.settings.scene == "edit" and tray.icon.title == "Aula87 · Kurgu"
        menu["Yazılım ışığı"](tray.icon)
        assert not app.settings.lighting_enabled and tray.icon.title == "Aula87 · donanım efekti"
        assert not any(i.checked for i in menu["Sahne"].submenu.items)   # donanım efektinde sahne seçili değil

        menu["Aula87'yi aç"](tray.icon)
        menu["Çıkış"](tray.icon)
        assert calls == ["show", "quit"]
    finally:
        tray.stop()


def test_single_instance_commands():
    import threading
    first = SingleInstance("Aula87Test")
    assert first.acquire()
    got = {c: threading.Event() for c in ("show", "quit")}
    first.listen({c: e.set for c, e in got.items()})
    try:
        second = SingleInstance("Aula87Test")
        assert not second.acquire() and second.running()
        assert second.signal_existing("show") and got["show"].wait(1)
        assert second.signal_existing("quit") and got["quit"].wait(1)
    finally:
        first.release()
    assert SingleInstance("Aula87Test").wait_gone(1)
    assert not SingleInstance("Aula87Test").signal_existing("quit")    # kimse yok
