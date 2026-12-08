"""Geliştirme köprüsü: arayüzü tarayıcıda (Vite, localhost:5173) gerçek Python motoruyla çalıştırır.
Sahte arka uca (bridge/mock.ts) her efekti ikinci kez yazmak gerekmez; önizleme motorun kendisi.

  python -m aula87 --serve            klavyesiz: sadece önizleme, açık uygulamaya ve klavyeye dokunmaz
  python -m aula87 --serve --device   klavyeyi de sürer (açık Aula87 varsa başlamaz)

Ayarlar ayrı klasörde (%APPDATA%\\Aula87\\dev): denemeler gerçek ayarlara karışmaz.
Vite /api'yi buraya yönlendirir (vite.config.ts). Uygulama penceresindeki köprünün aynısı:
  POST /api/call   {method, params} -> {ok, result | error}
  GET  /api/events SSE; her mesaj bir olay paketi [[konu, veri], ...]
  GET  /api/ping
Sadece 127.0.0.1'i dinler.
"""
from __future__ import annotations

import json
import logging
import os
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .api import Api, UiPusher

log = logging.getLogger(__name__)

# port tutuluysa (ör. Windows'ta HTTP.sys ayırmış): AULA87_DEV_PORT ile değişir, Vite de aynısını okur
PORT = int(os.environ.get("AULA87_DEV_PORT") or 8765)
KEEPALIVE = 15.0        # SSE: bu kadar sessizlikte yorum satırı (kopan bağlantı fark edilsin)


class Hub:
    """Olay paketlerini bağlı SSE istemcilerine dağıtır. Yavaş istemci birikmez: kuyruğu dolunca eskiler atılır."""

    def __init__(self):
        self._clients: set[queue.Queue] = set()
        self._lock = threading.Lock()

    def add(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=90)
        with self._lock:
            self._clients.add(q)
        return q

    def remove(self, q: queue.Queue) -> None:
        with self._lock:
            self._clients.discard(q)

    def send(self, payload: str) -> None:
        with self._lock:
            clients = list(self._clients)
        for q in clients:
            try:
                q.put_nowait(payload)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(payload)
                except (queue.Empty, queue.Full):
                    pass


class DevServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, app, port: int = PORT):
        self.app = app
        self.hub = Hub()
        self.pusher = UiPusher(app, self.hub.send)
        self.api = Api(app, on_ready=self.pusher.force_frame)
        super().__init__(("127.0.0.1", port), Handler)

    def start(self) -> None:
        self.pusher.ready.set()
        self.pusher.start()

    def stop(self) -> None:
        self.pusher.halt()
        self.shutdown()
        self.server_close()


class Handler(BaseHTTPRequestHandler):
    server: DevServer
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args) -> None:
        log.debug("http: " + fmt, *args)

    def _json(self, obj, status: int = 200) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self) -> None:
        if self.path != "/api/call":
            return self._json({"ok": False, "error": "yok"}, 404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self._json({"ok": False, "error": "geçersiz JSON"}, 400)
        self._json(self.server.api.call(str(body.get("method", "")), body.get("params")))

    def do_GET(self) -> None:
        if self.path == "/api/ping":
            return self._json({"ok": True, "device": self.server.app.device_state()})
        if self.path != "/api/events":
            return self._json({"ok": False, "error": "yok"}, 404)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        q = self.server.hub.add()
        self.server.pusher.force_frame()
        try:
            while True:
                try:
                    chunk = f"data: {q.get(timeout=KEEPALIVE)}\n\n"
                except queue.Empty:
                    chunk = ": canlı\n\n"
                self.wfile.write(chunk.encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.server.hub.remove(q)
            self.close_connection = True


def serve(device: bool, port: int = PORT) -> int:
    import sys

    from ..app import App, NullWorker
    from ..config.store import SettingsStore
    from ..paths import config_dir
    from ..system.instance import SingleInstance

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    instance = None
    if device:
        instance = SingleInstance()
        if not instance.acquire():
            print("Aula87 açık, klavyeyi o kullanıyor. Önce kapat: python -m aula87 --quit", file=sys.stderr)
            return 1
    # klavyesiz köprüde tuş ataması kancası yok: gerçek uygulama da açık olabilir, yazılan tuşlara dokunmasın
    app = App(worker=None if device else NullWorker(), store=SettingsStore(config_dir() / "dev" / "settings.json"),
              hooks=device)
    try:
        server = DevServer(app, port)
    except OSError as e:
        print(f"{port} portu açılamadı ({e}). Köprü zaten çalışıyor olabilir.", file=sys.stderr)
        return 1
    app.start()
    server.start()
    print(f"geliştirme köprüsü: http://127.0.0.1:{port}/api ({'klavyeli' if device else 'klavyesiz'}). "
          f"Arayüz: cd frontend; npm run dev", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        app.stop()
        if instance:
            instance.release()
    return 0
