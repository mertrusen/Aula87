"""Arayüz köprüsü: JS'ten çağrılar (Api) ve JS'e olaylar (UiPusher).

JS tarafı: frontend/src/bridge/api.ts. Sözleşme: frontend/src/bridge/types.ts.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from typing import Any, Callable

log = logging.getLogger(__name__)


class Api:
    """pywebview js_api nesnesi. JS: window.pywebview.api.call(method, params) -> {ok, result} | {ok: false, error}.

    pywebview, js_api nesnesinin alt çizgiyle başlamayan bütün özniteliklerini (iç içe nesneleri de) JS'e açar;
    bu yüzden dışarıda sadece `call` var, uygulama nesnesi `_app` olarak saklı."""

    def __init__(self, app, on_ready: Callable[[], None] | None = None):
        self._app = app
        self._on_ready = on_ready
        self._methods: dict[str, Callable[[dict], Any]] = {
            "snapshot": lambda p: app.snapshot(),
            "layout": lambda p: app.layout.data,
            "lighting.setPreset": lambda p: app.set_scene(str(p["id"])),
            "lighting.setEnabled": lambda p: app.set_enabled(bool(p["enabled"])),
            "lighting.setBrightness": lambda p: app.set_brightness(float(p["value"])),
            "hardware.get": lambda p: app.hardware.state(),
            "hardware.set": lambda p: app.set_hardware(dict(p.get("changes") or {})),
            "hardware.refresh": lambda p: app.hardware.refresh(),
            "hardware.saveKeys": lambda p: app.save_hardware_keys(),
            "effects.catalog": lambda p: app.catalog(),
            "effects.preview": lambda p: app.preview_effect(p),
            "effects.posters": lambda p: app.effect_posters(),
            "scene.get": lambda p: app.scene_info(str(p["id"])),
            "scene.create": lambda p: app.create_scene(p.get("name"), p.get("from")),
            "scene.rename": lambda p: app.rename_scene(str(p["id"]), str(p["name"])),
            "scene.delete": lambda p: app.delete_scene(str(p["id"])),
            "scene.reset": lambda p: app.reset_scene(str(p["id"])),
            "layer.add": lambda p: app.add_layer(str(p["scene"]), str(p["type"]), p.get("index")),
            "layer.update": lambda p: app.update_layer(str(p["scene"]), str(p["layer"]), dict(p.get("changes") or {})),
            "layer.remove": lambda p: app.remove_layer(str(p["scene"]), str(p["layer"])),
            "layer.move": lambda p: app.move_layer(str(p["scene"]), str(p["layer"]), int(p["index"])),
            "layer.duplicate": lambda p: app.duplicate_layer(str(p["scene"]), str(p["layer"])),
            "settings.get": lambda p: app.settings_state(),
            "settings.set": lambda p: app.set_settings(dict(p.get("changes") or {})),
            "system.programs": lambda p: app.programs(),
            "keymap.get": lambda p: app.keymap_state(),
            "keymap.set": lambda p: app.set_keymap(dict(p.get("changes") or {})),
            "macros.get": lambda p: app.macros_state(),
            "macros.save": lambda p: app.save_macro(dict(p.get("macro") or {})),
            "macros.delete": lambda p: app.delete_macro(str(p["id"])),
            "macros.play": lambda p: app.play_macro(str(p["id"])),
            "macros.stop": lambda p: app.stop_macros(),
            "ui.ready": self._ready,
        }

    def call(self, method: str, params: dict | None = None) -> dict:
        fn = self._methods.get(method)
        if fn is None:
            return {"ok": False, "error": f"bilinmeyen çağrı: {method}"}
        try:
            return {"ok": True, "result": fn(params or {})}
        except ValueError as e:              # kullanıcı hatası (LibraryError dahil): iz kaydı gerekmez
            log.info("arayüz çağrısı reddedildi: %s: %s", method, e)
            return {"ok": False, "error": str(e)}
        except Exception as e:
            log.exception("arayüz çağrısı hata verdi: %s", method)
            return {"ok": False, "error": str(e)}

    def _ready(self, params: dict) -> None:
        if self._on_ready:
            self._on_ready()
        return None


def emit_script(payload: str) -> str:
    """Olay paketini (JSON) uygulama penceresinde çalışacak JS'e çevirir (bkz. bridge/api.ts)."""
    return "window.__aulaEmit&&window.__aulaEmit(" + payload + ")"


class UiPusher(threading.Thread):
    """Arayüze olay iter. Durum olaylarını biriktirir (aynı konunun ara değerleri atlanır) ve klavye karesiyle
    birlikte en fazla 30 kez/sn tek pakette gönderir. Pencere gizliyken kare gönderilmez.

    send: paketi (JSON metni: [[konu, veri], ...]) arayüze ulaştırır. Pencerede run_js(emit_script(...)),
    geliştirme köprüsünde SSE (ui/devserver.py)."""

    INTERVAL = 1 / 30

    def __init__(self, app, send: Callable[[str], Any]):
        super().__init__(daemon=True, name="ui-pusher")
        self._app = app
        self._send = send
        self._pending: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._halt = threading.Event()        # not: Thread'in kendi _stop'u var, adı çakışmasın
        self._last_frame: str | None = None
        self._force = True
        self.ready = threading.Event()          # sayfa "ui.ready" dedi
        self.visible = True
        app.listen(self._on_event)

    def _on_event(self, topic: str, data: dict) -> None:
        with self._lock:
            self._pending[topic] = data

    def force_frame(self) -> None:
        """Sıradaki kare aynı olsa da gitsin (sayfa yeniden yüklendi, pencere yeniden göründü)."""
        self._force = True

    def halt(self) -> None:
        self._halt.set()
        self.ready.set()

    def tick(self) -> list:
        """Bir gönderim turu; gönderilen paketi döndürür (testler için ayrı).
        Pencere gizliyken hiçbir şey gönderilmez (askıdaki sayfa uyanmasın): olaylar konu başına son haliyle bekler,
        pencere görününce tek pakette gider."""
        if not self.visible:
            return []
        with self._lock:
            batch = list(self._pending.items())
            self._pending.clear()
        if self.visible:
            frame = self._app.frame()
            if self._force or frame["colors"] != self._last_frame:
                batch.append(("frame", frame))
                self._last_frame = frame["colors"]
                self._force = False
        if batch:
            self._send(json.dumps(batch, separators=(",", ":")))
        return batch

    def run(self) -> None:
        self.ready.wait()
        next_beat = time.monotonic() + 1.0
        while not self._halt.is_set():
            t0 = time.monotonic()
            try:
                self.tick()
            except Exception:
                log.exception("arayüze gönderim başarısız")
            if t0 >= next_beat:
                self._app.heartbeat()
                next_beat = t0 + 1.0
            self._halt.wait(max(0.0, self.INTERVAL - (time.monotonic() - t0)))
