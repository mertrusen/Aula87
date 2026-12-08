"""Uygulama penceresi: pywebview + WebView2, yerel Windows çerçevesi (Snap çalışır), koyu başlık çubuğu."""
from __future__ import annotations

import ctypes
import logging

import webview

from .. import __version__
from ..paths import local_dir, resource
from .api import Api, UiPusher, emit_script
from .webcache import drop_stale_cache

log = logging.getLogger(__name__)

BG = "#141413"
DEV_URL = "http://localhost:5173"
APP_ID = "Aula87.Aula87"
# arayüz kendini uygulama penceresinde olduğunu kullanıcı ajanındaki "Aula87/" ile anlar (yoksa sahte arka uç)
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0.0.0 Safari/537.36 Edg/130.0.0.0 Aula87/" + __version__)

# DWM öznitelikleri (Windows 11)
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_SYSTEMBACKDROP_TYPE = 38


def storage_dir():
    """WebView2'nin kalıcı klasörü (yerel depolama, önbellek)."""
    return local_dir() / "webview"


def _colorref(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def trim_memory() -> None:
    """Pencere tepsiye inince: Python ve .NET çöpü toplanır, kullanılmayan sayfalar Windows'a geri verilir
    (ışık motorunun sıcak sayfaları hemen geri gelir; kalan bellek görev yöneticisinde de düşer)."""
    import gc
    gc.collect()
    try:
        from System import GC
        GC.Collect()
    except Exception:
        pass
    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.psapi.EmptyWorkingSet(ctypes.c_void_p(k32.GetCurrentProcess()))
    except (AttributeError, OSError):
        pass


def set_app_id() -> None:
    """Görev çubuğunda kendi grubumuz ve simgemiz. Yoksa pencere python.exe'nin grubuna (sabitlenmişse onun
    düğmesine, Python simgesiyle) düşüyor. Paketlenmiş sürümün kısayolu da aynı kimliği taşımalı (M6)."""
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError):
        log.warning("görev çubuğu kimliği ayarlanamadı")


def style_title_bar(hwnd: int) -> None:
    """Başlık çubuğu zemin renginde: uygulamanın üstünde ayrı bir şerit gibi durmasın."""
    dwm = ctypes.windll.dwmapi

    def put(attr: int, value: int) -> None:
        v = ctypes.c_int(value)
        dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), attr, ctypes.byref(v), ctypes.sizeof(v))

    put(DWMWA_USE_IMMERSIVE_DARK_MODE, 1)
    put(DWMWA_SYSTEMBACKDROP_TYPE, 1)                 # Mica yok: başlık rengi tutarlı kalsın
    put(DWMWA_CAPTION_COLOR, _colorref(BG))
    put(DWMWA_TEXT_COLOR, _colorref("#BDB9B0"))
    put(DWMWA_BORDER_COLOR, _colorref("#2E2E2B"))


class MainWindow:
    def __init__(self, app, dev: bool = False, hidden: bool = False):
        self.app = app
        self.dev = dev
        self.quitting = False
        if dev:
            url = DEV_URL
        else:
            index = resource("ui_dist", "index.html")
            if not index.exists():
                raise FileNotFoundError(f"arayüz derlenmemiş ({index}). Çalıştır: cd frontend; npm run build")
            drop_stale_cache(storage_dir(), index)    # yoksa WebView2 eski paketi önbellekten açabiliyor
            url = str(index)
        set_app_id()
        self.api = Api(app, on_ready=self._on_ui_ready)
        self.window = webview.create_window(
            "Aula87", url, js_api=self.api, width=1440, height=900, min_size=(1100, 700),
            background_color=BG, hidden=hidden, text_select=False)
        self.pusher = UiPusher(app, lambda payload: self.window.run_js(emit_script(payload)))
        self.pusher.visible = not hidden
        ev = self.window.events
        ev.shown += self._on_shown
        ev.closing += self._on_closing
        ev.minimized += lambda: self._set_visible(False)
        ev.restored += lambda: self._set_visible(True)

    # ---- olaylar ---------------------------------------------------------------------------------------
    def _on_ui_ready(self) -> None:
        self.pusher.force_frame()
        self.pusher.ready.set()

    def _on_shown(self) -> None:
        try:
            style_title_bar(int(self.window.native.Handle.ToInt64()))
        except Exception:
            log.exception("başlık çubuğu rengi ayarlanamadı")

    def _on_closing(self) -> bool:
        """Kapatma düğmesi: ayara göre tepsiye gizlen (ışık çalışmaya devam eder) ya da çık."""
        if self.quitting or not self.app.settings.close_to_tray:
            self.quitting = True
            return True
        self.hide()
        return False

    def _set_visible(self, visible: bool) -> None:
        self.pusher.visible = visible
        if visible:
            self.pusher.force_frame()

    def _webview_memory(self, low: bool) -> None:
        """Tepsideyken WebView2 belleğini bırakır: önbellekler atılır, sayfa askıya alınır (iş parçacıkları durur).
        Pencere görününce kaldığı yerden sürer. Eski WebView2 sürümünde sessizce geçer."""
        form = getattr(self.window, "native", None)
        if form is None or getattr(form, "webview", None) is None:
            return

        def apply():
            try:
                core = form.webview.CoreWebView2
                if core is None:
                    return
                from Microsoft.Web.WebView2.Core import CoreWebView2MemoryUsageTargetLevel as Level
                core.MemoryUsageTargetLevel = Level.Low if low else Level.Normal
                if low:
                    core.TrySuspendAsync()
                elif core.IsSuspended:
                    core.Resume()
            except Exception:
                log.debug("WebView2 bellek ayarı yapılamadı", exc_info=True)

        try:
            from System import Func, Type
            form.Invoke(Func[Type](apply))
        except Exception:
            log.debug("WebView2 bellek ayarı çağrılamadı", exc_info=True)

    # ---- komutlar (tepsi ve ikinci örnek de çağırır, herhangi bir thread'den) -----------------------
    def show(self) -> None:
        self._webview_memory(False)
        self.window.show()
        self.window.restore()
        self._set_visible(True)

    def hide(self) -> None:
        self._set_visible(False)
        self.window.hide()
        self._webview_memory(True)
        trim_memory()

    def quit(self) -> None:
        self.quitting = True
        self.pusher.halt()
        self.window.destroy()


def run(win: MainWindow) -> None:
    """GUI döngüsü (ana thread'de, pencere kapanana kadar döner)."""
    webview.start(
        gui="edgechromium",
        debug=win.dev,
        private_mode=False,
        storage_path=str(storage_dir()),
        user_agent=USER_AGENT,
        icon=str(resource("icons", "aula87.ico")),
    )
