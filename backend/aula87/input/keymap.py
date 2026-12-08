"""Yazılım tuş atama: tek tuş değiştirme ve "Num Lock açıkken" katmanı. Saf mantık, Windows'a dokunmaz; kanca
(hook.py) her tuş olayında `Remapper.handle()` çağırır, dönen olayları SendInput ile gönderir.

Atamalar Aula87 açıkken (tepside de) çalışır. "Klavyeye yaz" açıkken tek tuş atamalarının yazılabilenleri klavyenin
hafızasına gider (device/keytable.py, hwkeymap.py) ve buraya hiç gelmez; Num Lock katmanı, medya tuşları, makrolar ve
tuş kapatma hep burada.

Num Lock katmanı (ör. sağ blok = numpad). F87'de Num Lock tuşu yok:
  - Win + End Num Lock'u açar/kapatır (TOGGLE_KEY). Durum Windows'un gerçek Num Lock'u: kanca izler, `numlock`a yazar.
  - Num Lock açıkken katmandaki tuşlar hedefini gönderir (Ctrl/Alt/Shift ile de), kapalıyken kendi işini yapar.
  - Win basılınca hemen gönderilmez, bekletilir: End gelirse Num Lock değişir, Win hiç gönderilmez (Başlat açılmaz).
  - Başka bir tuş gelirse Win ve o tuş sırayla, tuşun asıl haliyle gönderilir: Win+E, Win+Shift+S, Num Lock açıkken
    de Win+ok (pencere yaslama) çalışır. (Asıl tuş geçirilmez, yeniden gönderilir: geçirilse sistem onu bekletilen
    Win'den önce görürdü.) Win gerçekten basılıyken katman uygulanmaz.
  - Win tek başına bırakılırsa Win basılıp bırakılır: Başlat menüsü açılır.
  - Ctrl/Alt/Shift basılıyken gelen Win bekletilmez (Ctrl+Win+ok ile masaüstü değiştirme bozulmasın).
  - Win+L: gönderilen Win+L ekranı kilitlemez (Windows yalnızca gerçek tuşa bakar); kanca kilidi kendisi çağırır.

Basılı bir tuşun hedefi bırakılana kadar değişmez: Num Lock ya da ayar değişse de tuş takılı kalmaz.
"""
from __future__ import annotations

from .keycodes import SCAN

# klavyede olmayan ama gönderilebilen tuşlar: kimlik -> (VK kodu, genişletilmiş mi). Kimlikler DOM `code` adları.
VIRTUAL: dict[str, tuple[int, bool]] = {
    **{f"Numpad{i}": (0x60 + i, False) for i in range(10)},
    "NumpadDecimal": (0x6E, False), "NumpadAdd": (0x6B, False), "NumpadSubtract": (0x6D, False),
    "NumpadMultiply": (0x6A, False), "NumpadDivide": (0x6F, True), "NumpadEnter": (0x0D, True),
    **{f"F{n}": (0x7C + n - 13, False) for n in range(13, 25)},
    "AudioVolumeMute": (0xAD, True), "AudioVolumeDown": (0xAE, True), "AudioVolumeUp": (0xAF, True),
    "MediaTrackNext": (0xB0, True), "MediaTrackPrevious": (0xB1, True), "MediaStop": (0xB2, True),
    "MediaPlayPause": (0xB3, True),
}
# klavyedeki tuşlar (tarama koduyla gönderilir: o anki klavye düzeninde o tuş ne yazıyorsa o) + Pause
PHYSICAL = frozenset(SCAN) | {"Pause"}
TARGETS = PHYSICAL | frozenset(VIRTUAL)

WIN_KEYS = ("MetaLeft", "MetaRight")
MODIFIERS = frozenset({"ControlLeft", "ControlRight", "AltLeft", "AltRight", "ShiftLeft", "ShiftRight"})
LOCK = "@lock"          # özel hedef: ekranı kilitle (Win+L)
NUMLOCK = "@numlock"    # özel hedef: Num Lock'u aç/kapat (Win+End)
MACRO = "macro:"        # hedef "macro:<id>": tuş makroyu oynatır (macros.py), kendisi bir şey yazmaz
TOGGLE_KEY = "End"      # Win + bu tuş = Num Lock
SPECIAL = (LOCK, NUMLOCK)   # bir kez çalışır: basılı tutunca tekrarlamaz, bırakması yok
VK_L = 0x4C

# hazır ayar: Num Lock açıkken sağ blok numpad olur (PrtSc ScrLk Pause = 7 8 9 ... ↑ = 0, ← ↓ → = . + Enter)
NUMPAD_LAYER: dict[str, str] = {
    "PrintScreen": "Numpad7", "ScrollLock": "Numpad8", "Pause": "Numpad9",
    "Insert": "Numpad4", "Home": "Numpad5", "PageUp": "Numpad6",
    "Delete": "Numpad1", "End": "Numpad2", "PageDown": "Numpad3",
    "ArrowUp": "Numpad0", "ArrowLeft": "NumpadDecimal", "ArrowDown": "NumpadAdd", "ArrowRight": "NumpadEnter",
}
# Num Lock kapalıyken Windows bunları ok/Home/End gibi okur: bunlara atama varsa Win+End (Num Lock) da açılır
NUMLOCK_TARGETS = frozenset({f"Numpad{i}" for i in range(10)} | {"NumpadDecimal"})

Event = tuple[str, bool]      # (hedef kimliği, basıldı mı)
_PASS = None                  # basılı tuş: olduğu gibi geçirildi
_EATEN = ""                   # basılı tuş: yutuldu, bir şey gönderilmedi


class Remapper:
    """Tek iş parçacığından (kanca) çağrılır. `update()` başka iş parçacığından gelebilir: sözlükler bütün olarak
    değiştirilir, basılı tuşların durumu korunur."""

    def __init__(self, remap: dict[str, str] | None = None, layer: dict[str, str] | None = None,
                 toggle: bool | None = None, numlock: bool = False):
        self.remap: dict[str, str] = {}
        self.layer: dict[str, str] = {}
        self.triggers: frozenset[str] = frozenset()
        self.numlock = numlock                     # Windows'un Num Lock'u açık mı (kanca izler): katman bununla açık
        self.held: dict[str, str | None] = {}     # basılı fiziksel tuş -> gönderilen hedef / _PASS / _EATEN
        self.mods: set[str] = set()                # basılı Ctrl/Alt/Shift (fiziksel)
        self.win: str | None = None                # bekletilen Win tuşu
        self.state = "idle"                        # idle | pending (Win bekliyor) | used (Win+End/L oldu) | pass
        self.update(remap or {}, layer or {}, toggle)

    def update(self, remap: dict[str, str], layer: dict[str, str], toggle: bool | None = None) -> None:
        """toggle: Win+End Num Lock'u değiştirsin mi (varsayılan: katman varsa)."""
        self.remap = dict(remap)
        self.layer = dict(layer)
        if toggle is None:
            toggle = bool(self.layer)
        # yeniden atanmış Win tuşu bekletilmez (Win+End de onunla çalışmaz)
        self.triggers = frozenset(k for k in WIN_KEYS if k not in self.remap) if toggle else frozenset()

    @property
    def layer_active(self) -> bool:
        """Num Lock açık ve katmanda tuş var (katman tuşlarını yakmak için)."""
        return self.numlock and bool(self.layer)

    def handle(self, code: str, down: bool, vk: int = 0) -> tuple[bool, list[Event]]:
        """Fiziksel tuş olayı -> (asıl olay yutulsun mu, gönderilecek olaylar)."""
        if code in MODIFIERS:
            (self.mods.add if down else self.mods.discard)(code)
        return self._down(code, vk) if down else self._up(code)

    # ---- basış ----------------------------------------------------------------------------------
    def _down(self, code: str, vk: int) -> tuple[bool, list[Event]]:
        if code in self.held:                       # basılı tutma tekrarı: ilk basıştaki karar sürer
            h = self.held[code]
            if h is _PASS:
                return False, []
            return True, ([(h, True)] if h and h not in SPECIAL else [])

        if code in self.triggers and self.state == "idle":
            if self.mods:                           # Ctrl/Alt/Shift + Win: normal Windows kısayolu
                self.held[code] = _PASS
                return False, []
            self.win, self.state = code, "pending"
            self.held[code] = _EATEN
            return True, []

        if self.state in ("pending", "used"):
            if code == TOGGLE_KEY and not self.mods:     # Win+End: Num Lock (Win görünmez)
                self.held[code] = NUMLOCK
                self.state = "used"
                return True, [(NUMLOCK, True)]
            if vk == VK_L and not self.mods:        # Win+L: kilit kancadan
                self.held[code] = LOCK
                self.state = "used"
                return True, [(LOCK, True)]
            # Win normal kısayol olarak gider, ardından bu tuş asıl haliyle (katman yok; geçirilmez, sırası bozulmasın)
            target = self.remap.get(code, code)
            self.held[code] = target
            self.state = "pass"
            return True, [(self.win, True)] + ([(target, True)] if target else [])

        if self.numlock and code in self.layer and not self._win_down():
            target = self.layer[code]
            self.held[code] = target
            return True, ([(target, True)] if target else [])

        if code in self.remap:
            target = self.remap[code]
            self.held[code] = target
            return True, ([(target, True)] if target else [])
        self.held[code] = _PASS
        return False, []

    def _win_down(self) -> bool:
        """Win sisteme basılı görünüyor (bekletilen Win gönderildi ya da Ctrl/Alt/Shift + Win geçirildi): katman tuşları
        asıl işini yapar (Win+ok, Ctrl+Win+ok)."""
        return self.state == "pass" or any(k in self.held and self.held[k] is _PASS for k in WIN_KEYS)

    # ---- bırakma --------------------------------------------------------------------------------
    def _up(self, code: str) -> tuple[bool, list[Event]]:
        if code == self.win:
            win, state = self.win, self.state
            self.win, self.state = None, "idle"
            self.held.pop(code, None)
            if state == "pending":                   # tek başına Win: Başlat menüsü
                return True, [(win, True), (win, False)]
            if state == "pass":                      # Win daha önce gönderildi
                return True, [(win, False)]
            return True, []                          # Win+End / Win+L: Win hiç görünmedi
        if code not in self.held:                    # kanca açılmadan önce basılmış
            return False, []
        h = self.held.pop(code)
        if h is _PASS:
            return False, []
        return True, ([(h, False)] if h and h not in SPECIAL else [])

    def release_all(self) -> list[Event]:
        """Kanca kapanırken: gönderilmiş ve hâlâ basılı hedefleri bırak, kimse takılı kalmasın."""
        out = [(h, False) for h in self.held.values() if h and h not in SPECIAL]
        if self.state == "pass" and self.win:
            out.append((self.win, False))
        self.held.clear()
        self.mods.clear()
        self.win, self.state = None, "idle"
        return out


def clean(mapping: object, allow_disable: bool = True, forbid: tuple[str, ...] = (),
          macros: frozenset[str] | set[str] = frozenset()) -> dict[str, str]:
    """Arayüzden gelen atama tablosunu doğrula: kaynak klavyedeki bir tuş, hedef gönderilebilen bir tuş,
    var olan bir makro ("macro:<id>") ya da "" (devre dışı). Hatalıysa ValueError."""
    if not isinstance(mapping, dict) or len(mapping) > len(PHYSICAL):
        raise ValueError("geçersiz atama tablosu")
    out: dict[str, str] = {}
    for src, dst in mapping.items():
        src, dst = str(src), str(dst if dst is not None else "")
        if src not in PHYSICAL or src in forbid:
            raise ValueError(f"bu tuşa atama yapılamaz: {src}")
        if dst == "" and not allow_disable:
            raise ValueError("bu katmanda tuş kapatılamaz")
        if dst.startswith(MACRO):
            if dst[len(MACRO):] not in macros:
                raise ValueError("atanan makro bulunamadı")
        elif dst and dst not in TARGETS:
            raise ValueError(f"bilinmeyen hedef tuş: {dst}")
        if dst != src:                       # kendine atama = atama yok
            out[src] = dst
    return out
