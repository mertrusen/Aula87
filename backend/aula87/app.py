"""Uygulama çekirdeği: cihaz işçisi + efekt motoru + ayarlar + sahne kütüphanesi. Arayüz (ui/api.py) ve tepsi
buradan konuşur.

Durum değişiklikleri `listen()` ile kaydolan dinleyicilere (arayüz itici) arayüzün sözleşmesindeki biçimde gider:
  device   {connected, awake, model, modelId, link}      (link: "dongle" alıcı, "wired" USB kablosu, None)
  link     {spacingMs, lossPct, probes, lost}
  stream   {fps, colors, packets, budget, pps}
  lighting {enabled, preset, brightness, profile}        (preset: klavyede oynayan sahne; profile: {exe, name} | None)
  scenes   [{id, name, hint, builtin, modified, layers, thumb}]   (sahne listesi değişti / küçük resimler yenilendi)
  settings {language, legends, closeToTray, startWithWindows, autostartAvailable, profilesEnabled, profiles, system}

Sahne düzenleme: arayüz düzenlenen sahnenin tek sahibi, çağrının sonucunu alır (yankı olayı yok; sürgü sürüklenirken
eski bir yankı değeri geri itmesin). Etkin sahnede ayar değişince motordaki katman nesnesi yerinde güncellenir
(animasyon sürer); katman eklenip çıkınca sahne, var olan katman nesneleri korunarak yeniden kurulur.

Profiller: bir program öne gelince (system/foreground.py) kuralındaki sahne oynar; ayarlardaki sahne (settings.scene)
değişmez, program kapanınca ona dönülür. Program öndeyken elle sahne seçilirse o programın profili, başka bir program
öne gelene kadar uygulanmaz (elle seçim kazanır).
"""
from __future__ import annotations

import copy
import logging
import threading
import time
from typing import Any, Callable

from pydantic import ValidationError

from . import __version__, i18n
from .config.store import Profile, Settings, SettingsStore
from .debounce import Debounce
from .device import models
from .device.hardware import HardwareEffects
from .device.worker import DeviceWorker
from .events import EventBus
from .layout import Layout
from .paths import resource
from .lighting import scenes
from .lighting.engine import PACKET_BUDGET, Engine, Scene
from .lighting.feed import KeyFeed
from .lighting.layers import ALL, TYPES, Ctx, Layer, catalog, default_spec, create as create_layer
from .lighting.library import LibraryError, SceneLibrary
from .system import autostart
from .system import locale as syslocale

log = logging.getLogger(__name__)

# arayüzdeki ayar adı -> Settings alanı (doğrudan atanabilenler)
SETTING_FIELDS = {"language": "language", "legends": "legends", "closeToTray": "close_to_tray",
                  "profilesEnabled": "profiles_enabled"}
MAX_PROFILES = 50
OWN_PROGRAMS = ("python.exe", "pythonw.exe", "aula87.exe", "msedgewebview2.exe")

Listener = Callable[[str, dict], None]
SAVE_DELAY = 1.0      # ayarlar son değişiklikten bu kadar sonra diske yazılır (parlaklık sürüklenirken)
STREAM_STALE = 1.6    # bu kadar süre motor istatistiği gelmezse akış durmuş sayılır
THUMB_DELAY = 0.4     # düzenleme durduktan bu kadar sonra küçük resimler yenilenir
PREVIEW_BASE = "#0B0D12"   # efekt önizlemelerinde saydam efektlerin altındaki zemin


def _fullness(frame_hex: str) -> int:
    """Karedeki ışık miktarı (tuş başına en parlak kanal toplamı): efektin en dolu anını seçmek için."""
    b = bytes.fromhex(frame_hex)
    return sum(max(b[i], b[i + 1], b[i + 2]) for i in range(0, len(b), 3))


class NullWorker:
    """Klavyesiz çalışma (geliştirme köprüsü): hiç bağlanmaz, motor sadece arayüze önizleme üretir."""
    source = None
    spacing = 0.008
    connected = False
    kind = None
    awake = None
    model_id = None

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def join(self, timeout: float | None = None) -> None:
        pass

    def wake(self) -> None:
        pass

    def set_frame(self, packets) -> None:
        pass


class App:
    def __init__(self, worker: Any = None, store: SettingsStore | None = None, layout: Layout | None = None,
                 keyboard: bool = True, programs: bool | None = None, audio: bool | None = None):
        self.bus = EventBus()
        self.layout = layout or Layout.load()
        self.store = store or SettingsStore()
        self.settings: Settings = self.store.load()
        self.worker = worker if worker is not None else DeviceWorker(self.bus)
        # tuşa tepki efektleri: gerçek basışlar (Raw Input) motorun bağlamına; küçük resim ve önizlemeler ayrı bağlamda
        # yazma taklidiyle oynar
        self.feed = KeyFeed(len(self.layout.keys))
        self.engine = Engine(self.layout, self.worker, self.bus, feed=self.feed)
        self.preview_ctx = Ctx(self.layout)
        self.keyboard = None
        if keyboard:
            from .input.rawinput import RawKeyboard
            self.keyboard = RawKeyboard(self._on_key, on_tick=self.feed.release_stale)
        self.library = SceneLibrary(self.store.path.parent / "scenes.json")
        if self.library.get(self.settings.scene) is None:
            self.settings.scene = self.library.all()[0]["id"]
        # klavyenin kendi efekti (yazılım ışığı kapalıyken ve uygulama kapanınca görünen)
        cfg = self.store.path.parent
        self.hardware = HardwareEffects(self.worker, self.bus, cfg / "hw_colors.bin", resource("colors_template.bin"),
                                        cfg / "settings_block_backup.bin",
                                        on_change=lambda st: self._emit("hardware", st))
        self._lock = threading.RLock()          # sahne düzenleme + motor senkronu
        self._live: dict[str, Layer] = {}        # etkin sahnenin katman nesneleri (katman id -> nesne)
        self._thumbs: dict[str, str] = {}
        self._dirty: set[str] = set()
        self._posters: dict[str, str] | None = None
        self._catalog = catalog()
        self._listeners: list[Listener] = []
        self._stream = {"fps": 0.0, "colors": 0, "packets": 0, "budget": PACKET_BUDGET, "pps": 0}
        self._stream_at = 0.0
        self._link = {"spacingMs": round(getattr(self.worker, "spacing", 0.008) * 1000, 2), "lossPct": 0.0,
                      "probes": 0, "lost": 0}
        self._save_settings = Debounce(SAVE_DELAY, self.save_now)
        self._save_library = Debounce(SAVE_DELAY, self._write_library)
        self._thumb_job = Debounce(THUMB_DELAY, self._refresh_thumbs)
        # profiller: öndeki program, etkin kural, elle seçimle bu program için askıya alınan kural
        self._foreground = ""
        self._dismissed = ""
        self._profile: Profile | None = None
        self.watcher = None
        if keyboard if programs is None else programs:
            from .system.foreground import ForegroundWatcher
            self.watcher = ForegroundWatcher(self._on_foreground)
        # sese tepki efektleri: gerçek ses yalnızca klavyede oynayan sahnede (önizlemeler belirli bir "müzik" çalar);
        # yakalama ilk okumada açılır, efekt kalkınca kendiliğinden kapanır
        if keyboard if audio is None else audio:
            from .audio import AudioMeter
            self.engine.ctx.audio = AudioMeter()
        self.bus.subscribe("device.connected", lambda t, d: self._emit("device", self.device_state()))
        self.bus.subscribe("device.disconnected", self._on_disconnected)
        self.bus.subscribe("device.link", self._on_link)
        self.bus.subscribe("device.stats", self._on_link)
        self.bus.subscribe("engine.stats", self._on_engine)

    # ---- yaşam döngüsü -------------------------------------------------------------------------
    def start(self) -> None:
        if self.keyboard is not None:
            self.keyboard.start()
        self.worker.start()
        self._apply()
        if self.watcher is not None:
            self.watcher.start()

    def stop(self) -> None:
        if self.watcher is not None:
            self.watcher.stop()
        self.engine.set_scene(None)
        self.hardware.flush()     # bekleyen donanım efekti yazması kaybolmasın
        self.hardware.wait_idle(3.0)
        time.sleep(0.15)          # son "dur" klavyeye gitsin
        self.worker.stop()
        self.worker.join(2)
        if self.keyboard is not None:
            self.keyboard.stop()
        self._save_library.flush()
        self.save_now()

    def _on_key(self, code: str, down: bool) -> None:
        i = self.engine.ctx.index.get(code)
        if i is not None:
            self.feed.push(i, down)

    # ---- dinleyiciler ----------------------------------------------------------------------------
    def listen(self, fn: Listener) -> None:
        self._listeners.append(fn)

    def _emit(self, topic: str, data) -> None:
        for fn in list(self._listeners):
            try:
                fn(topic, data)
            except Exception:
                log.exception("arayüz dinleyicisi hata verdi: %s", topic)

    # ---- durum -------------------------------------------------------------------------------------
    def device_state(self) -> dict:
        w = self.worker
        model_id = getattr(w, "model_id", None)
        connected = bool(getattr(w, "connected", False))
        link = getattr(w, "kind", None) if connected else None
        return {"connected": connected, "awake": getattr(w, "awake", None) if connected else None,
                "model": models.name(model_id), "modelId": model_id, "link": link}

    def lighting_state(self) -> dict:
        s = self.settings
        p = self._profile
        return {"enabled": s.lighting_enabled, "preset": self.active_scene, "brightness": round(s.brightness, 3),
                "profile": {"exe": p.exe, "name": p.name or p.exe} if p is not None else None}

    @property
    def active_scene(self) -> str:
        """Klavyede oynayan sahne: etkin profilinki ya da ayarlardaki."""
        p = self._profile
        return p.scene if p is not None else self.settings.scene

    def settings_state(self) -> dict:
        s = self.settings
        return {"language": s.language, "legends": s.legends, "closeToTray": s.close_to_tray,
                "startWithWindows": autostart.is_enabled(), "autostartAvailable": autostart.available(),
                "profilesEnabled": s.profiles_enabled, "profiles": [p.model_dump() for p in s.profiles],
                "system": {"language": syslocale.ui_language(), "legends": syslocale.keyboard_legends()}}

    def stream_state(self) -> dict:
        return dict(self._stream)

    def link_state(self) -> dict:
        return dict(self._link)

    @property
    def scenes(self) -> list[dict]:
        """Bütün sahneler (tepsi menüsü için)."""
        return self.library.all()

    def presets(self) -> list[dict]:
        """Sahne listesi: sahne şeridi ve tepsi için özet + küçük resim."""
        with self._lock:
            return [self._summary(s) for s in self.library.all()]

    def _summary(self, spec: dict) -> dict:
        sid = spec["id"]
        thumb = self._thumbs.get(sid)
        if thumb is None:
            thumb = self._thumbs[sid] = scenes.thumbnail(spec, self.preview_ctx)
        return {"id": sid, "name": spec["name"], "hint": spec["hint"], "builtin": self.library.is_builtin(sid),
                "modified": self.library.is_modified(sid), "layers": scenes.describe(spec), "thumb": thumb}

    def catalog(self) -> dict:
        return self._catalog

    def snapshot(self) -> dict:
        return {"version": __version__, "device": self.device_state(), "link": self.link_state(),
                "stream": self.stream_state(), "lighting": self.lighting_state(), "presets": self.presets(),
                "catalog": self._catalog, "hardware": self.hardware.state(), "settings": self.settings_state()}

    # ---- ayarlar ve profiller -------------------------------------------------------------------------
    def set_settings(self, changes: dict) -> dict:
        s = self.settings
        for key, value in changes.items():
            if key in SETTING_FIELDS:
                try:
                    setattr(s, SETTING_FIELDS[key], value)
                except ValidationError:
                    raise ValueError(f"geçersiz ayar: {key}") from None
            elif key == "profiles":
                s.profiles = self._clean_profiles(value)
            elif key == "startWithWindows":
                if not autostart.set_enabled(bool(value)):
                    raise ValueError("Windows ile başlatma yalnızca kurulu sürümde (Aula87.exe) ayarlanabilir.")
            else:
                raise ValueError(f"bilinmeyen ayar: {key}")
        self.save_soon()
        if "profiles" in changes or "profilesEnabled" in changes:
            self._update_profile()
        state = self.settings_state()
        self._emit("settings", state)
        return state

    @staticmethod
    def _clean_profiles(value) -> list[Profile]:
        if not isinstance(value, list) or len(value) > MAX_PROFILES:
            raise ValueError("geçersiz profil listesi")
        out: list[Profile] = []
        for item in value:
            if not isinstance(item, dict):
                raise ValueError("geçersiz profil")
            # yalnızca dosya adı, küçük harf: "C:\...\AfterFX.exe" yapıştırılsa da çalışsın
            exe = str(item.get("exe", "")).strip().strip('"').replace("/", "\\").rsplit("\\", 1)[-1].lower()
            if exe and not exe.endswith(".exe"):
                exe += ".exe"
            if not exe or exe == ".exe":
                raise ValueError("programın adı boş")
            if any(p.exe == exe for p in out):
                raise ValueError(f"{exe} için zaten bir kural var")
            try:
                out.append(Profile(exe=exe, name=str(item.get("name") or "").strip()[:80],
                                   scene=str(item.get("scene") or "")))
            except ValidationError:
                raise ValueError("geçersiz profil: sahne seçilmedi") from None
        return out

    def programs(self) -> list[str]:
        """Şu an görünür penceresi olan programlar (profil eklerken seçmek için)."""
        from .system.foreground import running_programs
        return [p for p in running_programs() if p not in OWN_PROGRAMS]

    def _match_profile(self) -> Profile | None:
        s = self.settings
        exe = self._foreground
        if not (s.profiles_enabled and s.lighting_enabled and exe) or exe == self._dismissed:
            return None
        for p in s.profiles:
            if p.exe == exe and self.library.get(p.scene) is not None:
                return p
        return None

    def _on_foreground(self, exe: str) -> None:
        self._foreground = exe
        if exe != self._dismissed:
            self._dismissed = ""          # başka program öne geldi: elle seçimin askısı biter
        self._update_profile()

    def _update_profile(self) -> None:
        """Öndeki programa göre kuralı seç; klavyede oynayan sahne değiştiyse kur."""
        with self._lock:
            before = (self._profile, self.active_scene)
            self._profile = self._match_profile()
            if (self._profile, self.active_scene) == before:
                return
            if self.settings.lighting_enabled and self.active_scene != before[1]:
                self._apply()
        state = self.lighting_state()
        self._emit("lighting", state)

    # ---- klavyenin kendi efekti -----------------------------------------------------------------------
    def set_hardware(self, changes: dict) -> dict:
        """Donanım efektini değiştirir. Klavyede görünsün diye yazılım ışığı kapanır (sahne seçince geri gelir)."""
        state = self.hardware.set(changes)
        if self.settings.lighting_enabled:
            self.set_enabled(False)
        return state

    # ---- ışık ----------------------------------------------------------------------------------------
    def set_scene(self, scene_id: str) -> dict:
        if self.library.get(scene_id) is None:
            raise ValueError(f"böyle bir sahne yok: {scene_id}")
        self.settings.scene = scene_id
        self.settings.lighting_enabled = True
        if self._profile is not None:     # elle seçim kazanır: bu program öndeyken kuralı uygulanmaz
            self._dismissed = self._foreground
        return self._lighting_changed(apply=True)

    def set_enabled(self, enabled: bool) -> dict:
        self.settings.lighting_enabled = bool(enabled)
        return self._lighting_changed(apply=True)

    def set_brightness(self, value: float) -> dict:
        self.settings.brightness = min(1.0, max(0.0, float(value)))
        self.engine.set_brightness(self.settings.brightness)
        return self._lighting_changed(apply=False)

    def _lighting_changed(self, apply: bool) -> dict:
        if apply:
            self._apply()
        self.save_soon()
        state = self.lighting_state()
        self._emit("lighting", state)
        return state

    def _apply(self) -> None:
        with self._lock:
            s = self.settings
            self._profile = self._match_profile()
            if s.lighting_enabled:
                spec = self.library.get(self.active_scene)
                self._live = {ls["id"]: create_layer(ls) for ls in spec["layers"]}
                self.engine.set_scene(Scene(tuple(self._live.values()), s.brightness))
            else:
                self._live = {}
                self.engine.set_scene(None)   # klavye kendi donanım efektine döner
                self._set_stream_idle()

    def _sync_live(self) -> None:
        """Etkin sahnenin katmanları eklendi/çıktı/sırası değişti: var olan nesneler kaldığı yerden sürer."""
        s = self.settings
        if not s.lighting_enabled:
            return
        spec = self.library.get(self.active_scene)
        live: dict[str, Layer] = {}
        for ls in spec["layers"]:
            obj = self._live.get(ls["id"])
            if obj is None or obj.TYPE != ls["type"]:
                obj = create_layer(ls)
            live[ls["id"]] = obj
        self._live = live
        self.engine.replace_scene(Scene(tuple(live.values()), s.brightness))

    # ---- sahne düzenleme -----------------------------------------------------------------------------
    def scene_info(self, scene_id: str) -> dict:
        with self._lock:
            return self.library.info(scene_id)

    def create_scene(self, name: str | None = None, source: str | None = None) -> dict:
        with self._lock:
            lang = i18n.resolve(self.settings.language)
            spec = self.library.create(name, source, tr=lambda s: i18n.tr(s, lang))
            self._changed(spec["id"], list_now=True)
            self.set_scene(spec["id"])
            return self.library.info(spec["id"])

    def rename_scene(self, scene_id: str, name: str) -> dict:
        with self._lock:
            self.library.rename(scene_id, name)
            self._changed(scene_id, thumb=False, list_now=True)
            if scene_id == self.active_scene:
                self._emit("lighting", self.lighting_state())      # tepsi başlığı
            return self.library.info(scene_id)

    def delete_scene(self, scene_id: str) -> dict:
        with self._lock:
            playing = scene_id == self.active_scene
            self.library.delete(scene_id)
            self._thumbs.pop(scene_id, None)
            self._save_library.poke()
            if self.settings.scene == scene_id:
                self.settings.scene = self.library.all()[0]["id"]
            if playing:                        # profilin sahnesi silindiyse kural da devre dışı kalır
                self._lighting_changed(apply=True)
            self._emit("scenes", self.presets())
            return {"active": self.active_scene}

    def reset_scene(self, scene_id: str) -> dict:
        with self._lock:
            self.library.reset(scene_id)
            if scene_id == self.active_scene:
                self._apply()                  # parametreler topluca değişti: baştan kur
            self._changed(scene_id, list_now=True)
            return self.library.info(scene_id)

    def add_layer(self, scene_id: str, type_: str, index: int | None = None) -> dict:
        with self._lock:
            self.library.add_layer(scene_id, type_, index)
            self._changed(scene_id, structure=True)
            return self.library.info(scene_id)

    def update_layer(self, scene_id: str, layer_id: str, changes: dict) -> dict:
        with self._lock:
            layer, applied = self.library.update_layer(scene_id, layer_id, changes)
            if applied and scene_id == self.active_scene:
                obj = self._live.get(layer_id)
                if obj is not None:
                    fields = {k: v for k, v in applied.items() if k != "params"}
                    self.engine.edit(lambda: obj.update(params=applied.get("params"), **fields))
            self._changed(scene_id, list_now="name" in changes or "enabled" in changes)
            return copy.deepcopy(layer)

    def remove_layer(self, scene_id: str, layer_id: str) -> dict:
        with self._lock:
            self.library.remove_layer(scene_id, layer_id)
            self._changed(scene_id, structure=True)
            return self.library.info(scene_id)

    def move_layer(self, scene_id: str, layer_id: str, index: int) -> dict:
        with self._lock:
            self.library.move_layer(scene_id, layer_id, index)
            self._changed(scene_id, structure=True)
            return self.library.info(scene_id)

    def duplicate_layer(self, scene_id: str, layer_id: str) -> dict:
        with self._lock:
            self.library.duplicate_layer(scene_id, layer_id)
            self._changed(scene_id, structure=True)
            return self.library.info(scene_id)

    def _changed(self, scene_id: str, structure: bool = False, thumb: bool = True, list_now: bool = False) -> None:
        if structure:
            list_now = True
            if scene_id == self.active_scene:
                self._sync_live()
        if thumb:
            self._dirty.add(scene_id)
            self._thumb_job.poke()
        self._save_library.poke()
        if list_now:
            self._emit("scenes", self.presets())

    def _refresh_thumbs(self) -> None:
        with self._lock:
            dirty, self._dirty = self._dirty, set()
            specs = [copy.deepcopy(s) for s in self.library.all() if s["id"] in dirty]
        for spec in specs:                     # kilitsiz: küçük resim ~10 ms, düzenlemeyi bekletmesin
            self._thumbs[spec["id"]] = scenes.thumbnail(spec, self.preview_ctx)
        if specs:
            self._emit("scenes", self.presets())

    def _write_library(self) -> None:
        with self._lock:
            try:
                self.library.save()
            except OSError:
                log.exception("sahneler kaydedilemedi")

    def preview_effect(self, p: dict) -> dict:
        """Efekt kütüphanesindeki kartlar için kısa önizleme: kareler (hex), yazma taklidiyle."""
        specs = p.get("layers")
        if not isinstance(specs, list):
            specs = [{"type": p.get("type"), "params": p.get("params") or {}}]
        specs = [s for s in specs if isinstance(s, dict) and s.get("type") in TYPES]
        if not specs:
            raise LibraryError("önizlenecek efekt yok")
        seconds = min(8.0, max(0.5, float(p.get("seconds", 3.0))))
        fps = min(30.0, max(5.0, float(p.get("fps", 15.0))))
        frames = scenes.filmstrip(specs, self.preview_ctx, seconds, fps, base=p.get("base", PREVIEW_BASE))
        return {"fps": fps, "frames": frames}

    def effect_posters(self) -> dict[str, str]:
        """Efekt listesinin küçük resimleri: her efektin varsayılan ayarlarla en dolu anı. Bir kez hesaplanır
        (~0,5 sn); yıldız, tuş tepkisi gibi seyrek efektler de boş görünmesin diye en çok ışıklı kare seçilir."""
        if self._posters is None:
            out = {}
            for cls in ALL:
                frames = scenes.filmstrip([default_spec(cls.TYPE)], self.preview_ctx, 3.0, 8.0, base=PREVIEW_BASE)
                out[cls.TYPE] = max(frames, key=_fullness)
            self._posters = out
        return self._posters

    def frame(self) -> dict:
        """Arayüzün klavye önizlemesi için son kare. Akış varken klavyeye giden kare (renk sınırlı, live),
        alıcı yokken motorun aynı sahneden önizlemesi."""
        if not self.settings.lighting_enabled:
            return {"colors": None, "live": True}
        now = time.perf_counter()
        colors = self.engine.last_colors
        if colors is not None and now - self.engine.last_frame_at < 0.5:
            return {"colors": colors.tobytes().hex(), "live": True}
        u8 = self.engine.preview(now)
        return {"colors": None if u8 is None else u8.tobytes().hex(), "live": False}

    # ---- cihaz olayları ------------------------------------------------------------------------------
    def _on_disconnected(self, topic: str, data: dict) -> None:
        self._emit("device", self.device_state())
        self._set_stream_idle()

    def _on_link(self, topic: str, d: dict) -> None:
        self._link = {"spacingMs": d.get("spacing_ms", self._link["spacingMs"]),
                      "lossPct": d.get("loss_pct", self._link["lossPct"]),
                      "probes": d.get("probes", self._link["probes"]), "lost": d.get("lost", self._link["lost"])}
        if "pps" in d:
            self._stream["pps"] = d["pps"]
        self._emit("link", self.link_state())
        self._emit("device", self.device_state())

    def _on_engine(self, topic: str, d: dict) -> None:
        self._stream.update(fps=d["fps"], colors=d["colors"], packets=d["packets"], budget=d["budget"])
        self._stream_at = time.monotonic()
        self._emit("stream", self.stream_state())

    def _set_stream_idle(self) -> None:
        if self._stream["fps"] or self._stream["packets"]:
            self._stream.update(fps=0.0, colors=0, packets=0, pps=0)
            self._emit("stream", self.stream_state())

    def heartbeat(self) -> None:
        """Arayüz itici saniyede bir çağırır: akış sessizce durduysa (alıcı çıktı, klavye uyudu) göstergeleri sıfırla."""
        if self._stream_at and time.monotonic() - self._stream_at > STREAM_STALE:
            self._stream_at = 0.0
            self._set_stream_idle()

    # ---- ayar kaydı -----------------------------------------------------------------------------------
    def save_soon(self) -> None:
        self._save_settings.poke()

    def save_now(self) -> None:
        try:
            self.store.save(self.settings)
        except OSError:
            log.exception("ayarlar kaydedilemedi")
