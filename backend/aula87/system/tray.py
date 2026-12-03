"""Bildirim alanı simgesi: pencere kapalıyken de ışık çalışır; buradan açılır, sahne değişir, çıkılır."""
from __future__ import annotations

import threading
from typing import Callable

import pystray
from PIL import Image

from ..paths import resource


class Tray:
    def __init__(self, app, on_show: Callable[[], None], on_quit: Callable[[], None]):
        self._app = app
        self._on_show = on_show
        self._on_quit = on_quit
        menu = pystray.Menu(
            pystray.MenuItem("Aula87'yi aç", self._show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Yazılım ışığı", self._toggle, checked=lambda item: app.settings.lighting_enabled),
            pystray.MenuItem("Sahne", pystray.Menu(self._scene_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Çıkış", self._quit),
        )
        self.icon = pystray.Icon("Aula87", Image.open(resource("icons", "tray.png")), self._title(), menu)
        app.listen(self._on_event)

    def _title(self) -> str:
        s = self._app.settings
        if not s.lighting_enabled:
            return "Aula87 · donanım efekti"
        spec = next((x for x in self._app.scenes if x["id"] == s.scene), None)
        return f"Aula87 · {spec['name']}" if spec else "Aula87"

    def _scene_items(self):
        for spec in self._app.scenes:
            yield pystray.MenuItem(
                spec["name"],
                self._scene_action(spec["id"]),
                checked=lambda item, sid=spec["id"]: self._app.settings.lighting_enabled and self._app.settings.scene == sid,
                radio=True,
            )

    def _scene_action(self, scene_id: str):
        return lambda: self._app.set_scene(scene_id)

    def _show(self) -> None:
        self._on_show()

    def _toggle(self) -> None:
        self._app.set_enabled(not self._app.settings.lighting_enabled)

    def _quit(self) -> None:
        self._on_quit()

    def _on_event(self, topic: str, data: dict) -> None:
        if topic in ("lighting", "scenes"):
            self.icon.title = self._title()
            self.icon.update_menu()

    def start(self) -> None:
        threading.Thread(target=self.icon.run, daemon=True, name="tray").start()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass
