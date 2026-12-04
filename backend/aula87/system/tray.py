"""Bildirim alanı simgesi: pencere kapalıyken de ışık çalışır; buradan açılır, sahne değişir, çıkılır.
Menü uygulamanın diline uyar (Ayarlar > Dil)."""
from __future__ import annotations

import threading
from typing import Callable

import pystray
from PIL import Image

from ..i18n import resolve, tr
from ..paths import resource


class Tray:
    def __init__(self, app, on_show: Callable[[], None], on_quit: Callable[[], None]):
        self._app = app
        self._on_show = on_show
        self._on_quit = on_quit
        self._lang = resolve(app.settings.language)
        menu = pystray.Menu(
            pystray.MenuItem(lambda item: self._t("Aula87'yi aç"), self._show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: self._t("Yazılım ışığı"), self._toggle,
                             checked=lambda item: app.settings.lighting_enabled),
            pystray.MenuItem(lambda item: self._t("Sahne"), pystray.Menu(self._scene_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: self._t("Çıkış"), self._quit),
        )
        self.icon = pystray.Icon("Aula87", Image.open(resource("icons", "tray.png")), self._title(), menu)
        app.listen(self._on_event)

    def _t(self, text: str) -> str:
        return tr(text, self._lang)

    def _scene_name(self, spec: dict) -> str:
        # hazır sahnelerin adı çevrilir; kullanıcının verdiği ad olduğu gibi kalır
        builtin = self._app.library.is_builtin(spec["id"])
        return self._t(spec["name"]) if builtin else spec["name"]

    def _title(self) -> str:
        app = self._app
        if not app.settings.lighting_enabled:
            return "Aula87 · " + self._t("donanım efekti")
        spec = next((x for x in app.scenes if x["id"] == app.active_scene), None)
        if spec is None:
            return "Aula87"
        title = f"Aula87 · {self._scene_name(spec)}"
        profile = app.lighting_state().get("profile")
        return f"{title} ({profile['name']})" if profile else title

    def _scene_items(self):
        for spec in self._app.scenes:
            yield pystray.MenuItem(
                self._scene_name(spec),
                self._scene_action(spec["id"]),
                checked=lambda item, sid=spec["id"]: self._app.settings.lighting_enabled and self._app.active_scene == sid,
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
        if topic == "settings":
            self._lang = resolve(self._app.settings.language)
        if topic in ("lighting", "scenes", "settings"):
            self.icon.title = self._title()
            self.icon.update_menu()

    def start(self) -> None:
        threading.Thread(target=self.icon.run, daemon=True, name="tray").start()

    def stop(self) -> None:
        try:
            self.icon.stop()
        except Exception:
            pass
