"""Klavyenin kendi (donanım) efekti: seçim, parlaklık, hız, renk.

Klavyenin hafızasına yazılır: uygulama kapalıyken ya da yazılım ışığı kapalıyken klavye bunu oynatır (çıkışta
bırakılan efekt de budur).

- Ayar bloğu (0x44 okunur, 0x04 yazılır): bağlanınca bir kez okunur; ilk okunan blok bir kez yedeklenir.
- Renk bloğu (0x09 yazılır, okuma komutu bilinmiyor): her efektin 7 renklik paleti. İçeriğin kaydı bizde
  (hw_colors.bin, ilk seferde resmi uygulamanın yazdığı bloktan). Yalnızca bir renk değişince yazılır; o zaman da
  resmi uygulama gibi önce ayar bloğu, sonra renk bloğu.
- Değişiklikler birikir, son değişiklikten WRITE_DELAY sonra tek seferde yazılır: sürgü sürüklenirken klavyenin
  hafızasına her adımda yazılmasın. Yazmadan hemen önce blok yeniden okunur, yalnızca istenen alanlar değişir
  (çözülmemiş byte'lar olduğu gibi kalır).
- Klavye uyurken okuma/yazma cevapsız kalır: bekleyen değişiklik klavye uyanınca yazılır. Bu cevapsızlık bağlantı
  hatası sayılmaz (worker OSError'da bağlantıyı koparıp yeniden kurar; burada HardwareError'a çevrilir).
- Kablolu bağlantıda bloklar aynı, zarfı wired.py çeviriyor (ayar okuma/yazma, renk bloğu). Kendi deseninin (0x02)
  kablolu karşılığı görülmedi: kabloda kaydedilemez, bekleyen kaydetme alıcıyla bağlanınca yazılır.
- Kendi deseni (Self-define): tuş tuş renkler 0x02 ile (128 LED x RGB). Resmi uygulamanın sırası: ayar bloğu okunur,
  efekt 21 ve [9] = 1 ile yazılır (0x04), sonra renkler (0x02). Okuma komutu bilinmiyor.
- [9] Kendi deseni bayrağı: 1 kaldıkça klavye hangi efekt seçilirse seçilsin kendi desenini oynatıyor (klavyede
  görüldü, 2026-12-04: efekt 8, [9] = 1 -> kendi deseni). İlk okunan blokta 0'dı. Her yazmada yalnız Kendi deseni
  seçiliyken 1, yoksa 0 yazılır; bağlanınca takılı bulunursa kendiliğinden düzeltilir.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

from ..debounce import Debounce
from ..events import EventBus
from . import protocol as P
from .blocks import COLORS_LEN, SETTINGS_LEN, TRAILER, ColorBlock, SettingsBlock
from .hw_effects import BY_CODE, COLOR_MODE_CUSTOM, COLOR_MODE_RAINBOW, EFFECTS, LEVELS, SELF_DEFINE

log = logging.getLogger(__name__)

KEYS_LEN = 128 * 3        # Self-define: LED başına RGB
SELF_DEFINE_FLAG = 9      # ayar bloğunda Kendi deseni bayrağı: 1 iken her efekt kendi deseni olarak oynuyor
WRITE_DELAY = 0.5
RETRY_DELAY = 3.0
KEYS_WIRED_NOTE = ("Kablolu bağlantıda kendi deseni kaydedilemiyor: bu komutun kablolu karşılığı henüz bilinmiyor. "
                   "Alıcıyla bağlanınca kaydedilebilir.")


class HardwareError(RuntimeError):
    """Klavye okuma/yazmaya cevap vermedi (uyku, menzil). Bağlantı hatası değil."""


def default_block() -> SettingsBlock:
    """Klavyesiz önizleme için makul bir ayar bloğu."""
    data = bytearray(SETTINGS_LEN)
    data[-2:] = TRAILER
    b = SettingsBlock(bytes(data))
    b.effect = EFFECTS[1].code
    for e in EFFECTS.values():
        b.set_brightness(4, e.code)
        b.set_speed(2, e.code)
        b.set_color_mode(COLOR_MODE_RAINBOW if e.random else COLOR_MODE_CUSTOM, e.code)
    return b


def current_id(b: SettingsBlock) -> int | None:
    """Bloktaki etkin efektin numarası (kod tanınmıyorsa None)."""
    e = BY_CODE.get(b.effect)
    return e.id if e else None


def flag_stuck(b: SettingsBlock) -> bool:
    """Kendi deseni bayrağı efektle uyuşmuyor mu (1 iken başka efekt seçili: klavye kendi desenini oynatır)."""
    return bool(b.data[SELF_DEFINE_FLAG]) != (b.effect == EFFECTS[SELF_DEFINE].code)


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(rgb)


def _rgb(value: Any) -> tuple[int, int, int]:
    s = str(value).strip().lstrip("#")
    if len(s) != 6:
        raise ValueError(f"renk #RRGGBB olmalı: {value!r}")
    try:
        return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
    except ValueError:
        raise ValueError(f"renk #RRGGBB olmalı: {value!r}") from None


def _level(value: Any, what: str) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{what} 0-{LEVELS - 1} olmalı") from None
    if not 0 <= v < LEVELS:
        raise ValueError(f"{what} 0-{LEVELS - 1} olmalı")
    return v


class HardwareEffects:
    def __init__(self, worker: Any, bus: EventBus, colors_path: Path, template: Path, backup_path: Path,
                 on_change: Callable[[dict], None] | None = None, delay: float = WRITE_DELAY):
        self.worker = worker
        self.online = hasattr(worker, "submit")        # NullWorker (klavyesiz önizleme): yazma yok
        self.colors_path = colors_path
        self.backup_path = backup_path
        self.on_change = on_change
        self._lock = threading.RLock()
        self._block: SettingsBlock | None = None if self.online else default_block()
        self._colors = ColorBlock(self._load_colors(template))
        self._want_effect: int | None = None
        self._want: dict[int, dict[str, int]] = {}      # efekt -> {brightness, speed, mode}
        self._colors_dirty = False
        self._keys: bytes | None = None                  # yazılmayı bekleyen Self-define renkleri (LED sırasıyla)
        self._fix_flag = False                           # klavyede Kendi deseni bayrağı takılı: düzeltilecek
        self._resume = False                             # kablo: ayar bloğu aynen yeniden yazılacak (bkz. resume)
        self._busy = False                               # yazma ya da okuma işi worker'da
        self._read_pending = False
        self.error: str | None = None
        self.link: str | None = None                     # bağlantı yolu: "dongle", "wired", None (bağlı değil)
        self._writer = Debounce(delay, self._flush)
        self._retry = Debounce(RETRY_DELAY, self._kick)
        bus.subscribe("device.connected", self._on_connected)
        bus.subscribe("device.disconnected", self._on_disconnected)
        bus.subscribe("device.link", self._on_link)

    @property
    def keys_supported(self) -> bool:
        """Kendi deseni bu bağlantıda kaydedilebilir mi (kabloluda hayır)."""
        return self.link != "wired"

    # ---- dosyalar -----------------------------------------------------------------------------------
    def _load_colors(self, template: Path) -> bytes:
        for path in (self.colors_path, template):
            try:
                data = path.read_bytes()
            except OSError:
                continue
            if len(data) == COLORS_LEN:
                return data
            log.warning("renk bloğu kaydı bozuk, atlandı: %s", path)
        data = bytearray(COLORS_LEN)
        data[506:508] = TRAILER
        return bytes(data)

    def _save_colors(self, data: bytes) -> None:
        try:
            self.colors_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.colors_path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(self.colors_path)
        except OSError:
            log.exception("renk bloğu kaydı yazılamadı")

    def _backup_once(self, data: bytes) -> None:
        if self.backup_path.exists():
            return
        try:
            self.backup_path.parent.mkdir(parents=True, exist_ok=True)
            self.backup_path.write_bytes(data)
            log.info("klavyenin ayar bloğu yedeklendi: %s", self.backup_path)
        except OSError:
            log.exception("ayar bloğu yedeklenemedi")

    # ---- durum --------------------------------------------------------------------------------------
    def _view(self) -> SettingsBlock | None:
        """Klavyedeki blok + yazılmayı bekleyen değişiklikler (arayüz bunu gösterir)."""
        if self._block is None:
            return None
        b = SettingsBlock(self._block.to_bytes())
        self._apply(b, self._want_effect, self._want)
        return b

    @staticmethod
    def _apply(b: SettingsBlock, effect: int | None, want: dict[int, dict[str, int]]) -> None:
        """effect ve want anahtarları efekt numarası; bloğa klavyenin koduyla yazılır."""
        if effect is not None:
            b.effect = EFFECTS[effect].code
        b.data[SELF_DEFINE_FLAG] = 1 if b.effect == EFFECTS[SELF_DEFINE].code else 0
        for e, f in want.items():
            code = EFFECTS[e].code
            if "brightness" in f:
                b.set_brightness(f["brightness"], code)
            if "speed" in f:
                b.set_speed(f["speed"], code)
            if "mode" in f:
                b.set_color_mode(f["mode"], code)

    def pending(self) -> bool:
        return (self._want_effect is not None or bool(self._want) or self._colors_dirty or self._keys is not None
                or self._fix_flag or self._resume)

    def state(self) -> dict:
        with self._lock:
            b = self._view()
            effects = []
            for e in EFFECTS.values():
                item = {"id": e.id, "name": e.label, "official": e.name, "speed": e.speed,
                        "brightness": e.brightness, "color": e.color, "colorful": e.random, "hidden": e.hidden,
                        "settings": None}
                if b is not None:
                    mode = b.color_mode(e.code)
                    slot = mode if mode < 7 else 0
                    item["settings"] = {"brightness": b.brightness(e.code), "speed": b.speed(e.code),
                                        "colorful": mode == COLOR_MODE_RAINBOW,
                                        "color": _hex(self._colors.color(e.id, slot))}
                effects.append(item)
            return {"known": b is not None, "effect": current_id(b) if b is not None else None, "effects": effects,
                    "pending": self.pending() or self._busy, "error": self.error, "offline": not self.online,
                    "keysNote": None if self.keys_supported else KEYS_WIRED_NOTE}

    def _emit(self) -> None:
        if self.on_change is not None:
            self.on_change(self.state())

    # ---- değişiklik ---------------------------------------------------------------------------------
    def set(self, changes: dict) -> dict:
        """changes: effect (etkinleştir), brightness, speed (0-4), colorful (bool), color (#RRGGBB).
        Ayarlar etkin efekte (ya da aynı çağrıda seçilene) uygulanır."""
        with self._lock:
            if self._block is None:
                raise ValueError("klavyenin ayarları henüz okunmadı (klavye uyuyorsa bir tuşa bas)")
            view = self._view()
            effect = current_id(view)
            if "effect" in changes:
                effect = int(changes["effect"])
                if effect not in EFFECTS:
                    raise ValueError(f"böyle bir donanım efekti yok: {effect}")
            e = EFFECTS.get(effect) if effect is not None else None
            if e is None:
                effect = view.effect                     # mesajda klavyedeki ham kod
                raise ValueError(f"klavyedeki efekt ({effect}) tanınmıyor; önce listeden bir efekt seç")
            f: dict[str, int] = {}
            if "brightness" in changes:
                f["brightness"] = _level(changes["brightness"], "parlaklık")
            if "speed" in changes:
                f["speed"] = _level(changes["speed"], "hız")
            rgb = _rgb(changes["color"]) if changes.get("color") is not None else None
            if rgb is not None and not e.color:
                raise ValueError(f"{e.label} efektinin rengi seçilemiyor")
            if changes.get("colorful") is not None:
                if changes["colorful"] and not e.random:
                    raise ValueError(f"{e.label} efektinin renkli modu yok")
                f["mode"] = COLOR_MODE_RAINBOW if changes["colorful"] else COLOR_MODE_CUSTOM
            if rgb is not None:
                f["mode"] = COLOR_MODE_CUSTOM
                self._colors.set_color(effect, rgb, 0)
                self._colors_dirty = True
            if "effect" in changes:
                self._want_effect = effect
            if f:
                self._want.setdefault(effect, {}).update(f)
            self.error = None
        self._writer.poke()
        self._emit()
        return self.state()

    def save_keys(self, rgb: bytes) -> dict:
        """Tuş tuş renkleri (LED sırasıyla 128 x RGB) klavyenin hafızasına yazar ve Kendi deseni efektini seçer:
        uygulama kapalıyken de klavye bu renklerle yanar."""
        with self._lock:
            if not self.keys_supported:
                raise ValueError(KEYS_WIRED_NOTE)
            if self._block is None:
                raise ValueError("klavyenin ayarları henüz okunmadı (klavye uyuyorsa bir tuşa bas)")
            if len(rgb) != KEYS_LEN:
                raise ValueError(f"tuş renkleri {len(rgb)} byte, {KEYS_LEN} olmalı")
            self._keys = bytes(rgb)
            self._want_effect = SELF_DEFINE
            self.error = None
        self._writer.poke()
        self._emit()
        return self.state()

    def flush(self) -> None:
        """Bekleyen yazmayı hemen başlat (çıkışta, testlerde)."""
        self._writer.cancel()
        self._flush()

    def resume(self) -> None:
        """Tuş tuş akış durdu (yazılım ışığı kapandı, uygulama kapanıyor): kabloda klavye kendi efektine
        kendiliğinden dönmüyor, tuşlar sönük kalıyor. Ayar bloğu aynen yeniden yazılınca seçili efekti yeniden
        başlatıyor. Alıcıda gerekmez: orada akış kesilince klavye kendisi döner."""
        if not self.online:
            return
        with self._lock:
            if self.link != "wired":
                return
            self._resume = True
        self._writer.cancel()
        self._flush()

    def wait_idle(self, timeout: float) -> bool:
        """Worker'daki okuma/yazma işi bitene kadar bekler (çıkışta). Bittiyse True."""
        end = time.monotonic() + timeout
        while self._busy and time.monotonic() < end:
            time.sleep(0.02)
        return not self._busy

    # ---- klavyeyle konuşma (worker thread'inde) ----------------------------------------------------
    def _kick(self) -> None:
        """Bağlandı / uyandı / tekrar zamanı: okunmadıysa oku, bekleyen varsa yaz."""
        with self._lock:
            need_read = self._block is None
        if need_read:
            self.refresh()
        else:
            self._flush()

    def _on_connected(self, topic: str, d: dict) -> None:
        with self._lock:
            was, self.link = self.link, d.get("link", "dongle")
        if was != self.link:
            self._emit()                         # Kendi deseni notu
        self._kick()

    def _on_disconnected(self, topic: str, d: dict) -> None:
        with self._lock:
            was, self.link = self.link, None
        if was == "wired":
            self._emit()

    def _on_link(self, topic: str, d: dict) -> None:
        if d.get("awake") and (self._block is None or self.pending()) and not self._busy:
            self._kick()

    def refresh(self) -> None:
        """Ayar bloğunu klavyeden yeniden oku."""
        if not self.online:
            return
        with self._lock:
            if self._busy:
                self._read_pending = True
                return
            self._busy = True
        fut = self.worker.submit(self._read_job, priority=1)
        fut.add_done_callback(self._read_done)

    @staticmethod
    def _read_job(dev) -> bytes:
        try:
            return dev.read_settings()
        except OSError as e:          # IOError dahil: klavye cevap vermedi; bağlantı kopmasın
            raise HardwareError(str(e)) from None

    def _read_done(self, fut) -> None:
        with self._lock:
            self._busy = False
            self._read_pending = False
            try:
                data = fut.result()
                block = SettingsBlock(data)
            except Exception as e:
                log.info("klavyenin ayar bloğu okunamadı: %s", e)    # uyanınca device.link ile yeniden
                return
            self._block = block
            self._backup_once(data)
            if flag_stuck(block):
                log.info("Kendi deseni bayrağı takılı (efekt kodu %d): düzeltiliyor", block.effect)
                self._fix_flag = True
            again = self.pending()
        self._emit()
        if again:
            self._writer.poke()

    def _flush(self) -> None:
        with self._lock:
            if not self.pending():
                return
            if not self.online:
                self._apply(self._block, self._want_effect, self._want)
                self._want_effect, self._want, self._colors_dirty, self._keys = None, {}, False, None
                self._fix_flag = self._resume = False
                emit = True
            elif self._busy or self._block is None or (self._keys is not None and not self.keys_supported):
                return                           # iş bitince / okununca / (kendi deseni) alıcıyla bağlanınca
            else:
                emit = False
                self._busy = True
                job = (self._want_effect, self._want, self._colors.to_bytes() if self._colors_dirty else None,
                       self._keys, self._resume)
                self._want_effect, self._want, self._colors_dirty, self._keys = None, {}, False, None
                self._fix_flag = self._resume = False
        if emit:
            self._emit()
            return
        fut = self.worker.submit(lambda dev: self._write_job(dev, *job), priority=1)
        fut.add_done_callback(lambda f: self._write_done(f, *job))

    def _write_job(self, dev, effect: int | None, want: dict, colors: bytes | None, keys: bytes | None,
                   resume: bool = False) -> bytes:
        try:
            data = dev.read_settings()
            b = SettingsBlock(data)
            self._apply(b, effect, want)             # [9] de burada: yalnız Kendi deseni seçiliyse 1
            new = b.to_bytes()
            if new != data or colors is not None or keys is not None or resume:
                dev.write_block(P.CMD_SETTINGS_WRITE, new)
            if colors is not None:
                dev.write_block(P.CMD_COLORS_WRITE, colors)
            if keys is not None:
                dev.write_block(P.CMD_KEYS_WRITE, keys)
            return new
        except OSError as e:
            raise HardwareError(str(e)) from None

    def _write_done(self, fut, effect: int | None, want: dict, colors: bytes | None, keys: bytes | None,
                    resume: bool = False) -> None:
        with self._lock:
            self._busy = False
            self._read_pending = False         # yazma işi bloğu zaten yeniden okudu
            try:
                data = fut.result()
            except Exception as e:
                # yazılamadı: istekleri geri koy (bu arada gelen daha yenileri öncelikli)
                log.info("donanım efekti yazılamadı: %s", e)
                if self._want_effect is None:
                    self._want_effect = effect
                for e_id, f in want.items():
                    cur = self._want.setdefault(e_id, {})
                    for k, v in f.items():
                        cur.setdefault(k, v)
                if colors is not None:
                    self._colors_dirty = True
                if keys is not None and self._keys is None:
                    self._keys = keys
                if resume and self.link == "wired":
                    self._resume = True
                self._fix_flag = self._block is not None and flag_stuck(self._block)
                self.error = "Klavye cevap vermedi: uyuyorsa bir tuşa bas, uyanınca yazılır."
                # uyuduğu biliniyorsa zamanlayıcıyla deneme (her deneme worker'ı ~1 sn bekletir): uyanınca
                # device.link olayıyla yazılır
                retry = getattr(self.worker, "awake", None) is not False
            else:
                self._block = SettingsBlock(data)
                if colors is not None:
                    self._save_colors(colors)
                self.error = None
                retry = False
                log.info("donanım efekti yazıldı: kod %d", self._block.effect)
            again = self.pending()
        self._emit()
        if retry:
            self._retry.poke()
        elif again and self.error is None:
            self._writer.poke()
