"""Giriş noktası.

  python -m aula87                     arayüz (pencere + tepsi); zaten açıksa onun penceresini öne getirir
  python -m aula87 --dev               arayüzü Vite geliştirme sunucusundan aç (npm run dev), geliştirici araçları açık
  python -m aula87 --hidden            tepside gizli başla
  python -m aula87 --quit              çalışan Aula87'yi kapat (kapanana kadar bekler)
  python -m aula87 --serve [--device]  geliştirme köprüsü: arayüz tarayıcıda gerçek motorla (ui/devserver.py)
  python -m aula87 --headless --demo sweep|wave|... [--seconds 15] [--stats]
"""
from __future__ import annotations

import argparse
import logging
import sys
import time

from .device import protocol as P
from .device.transport import Device, NotFound
from .layout import Layout


def demo_sweep(seconds: float) -> None:
    """Beyaz dikey çizgi soldan sağa süpürülür: konum -> LED eşlemesini gözle doğrulamak için."""
    layout = Layout.load()
    width = 0.07
    period = 2.5
    fps = 30
    frames = sent = 0
    t0 = time.perf_counter()
    with Device() as dev:
        while (t := time.perf_counter() - t0) < seconds:
            x = (t % period) / period * (1 + 2 * width) - width
            colors = {k.led: (255, 255, 255) for k in layout.keys if abs(k.cx - x) < width / 2}
            pkts = P.frame_packets(P.frame_groups(colors))
            dev.send_frame(pkts)
            dev.drain()
            frames += 1
            sent += len(pkts)
            time.sleep(max(0.0, (frames / fps) - (time.perf_counter() - t0)))
    dt = time.perf_counter() - t0
    print(f"süpürme bitti: {frames} kare, {frames / dt:.1f} kare/sn, {sent / dt:.0f} paket/sn")


def demo_scene(name: str):
    """Hazır sahnelerden biri (resources/scenes.json, id ile)."""
    from .lighting import scenes
    spec = scenes.get(name)
    if spec is None:
        raise SystemExit(f"sahne yok: {name} (var olanlar: {', '.join(s['id'] for s in scenes.load())})")
    return scenes.build(spec)


SHOWCASE = ["wave", "twinkle", "gradient", "breathing"]


def demo_engine(names: list[str], seconds: float, stats: bool, hwtest: bool) -> None:
    """Worker + motor ile başsız animasyon. Birden fazla sahne aynı akış içinde, boşluksuz art arda oynar
    (sahneler arasında klavye donanım efektine dönmez). hwtest: akış sürerken ayar bloğunu okuyup aynen geri yazar."""
    from .device import protocol as Pm
    from .device.worker import DeviceWorker
    from .events import EventBus
    from .lighting.engine import Engine

    bus = EventBus()
    bus.subscribe("device.connected", lambda t, d: print(
        f"[cihaz] bağlandı, model 0x{d['model'] or 0:02X}" + ("" if d["awake"] else ", klavye cevap vermiyor")))
    bus.subscribe("device.disconnected", lambda t, d: print(f"[cihaz] bağlantı kesildi: {d['reason']}"))
    bus.subscribe("device.link", lambda t, d: print(
        f"[hat] klavye {'uyanık' if d['awake'] else 'cevap vermiyor (uykuda?)'}, paket aralığı {d['spacing_ms']} ms "
        f"(sorgu {d['probes']}, kayıp {d['lost']})", flush=True))
    worker = DeviceWorker(bus)
    engine = Engine(Layout.load(), worker, bus)
    if stats:
        bus.subscribe("engine.stats", lambda t, d: print(
            f"[motor] {d['fps']:5.1f} kare/sn  {d['colors']:2d} renk  {d['packets']:2d}/{d['budget']} paket   "
            f"[usb] {worker.pps:4.0f} paket/sn  aralık {d['spacing_ms']} ms  "
            f"kayıp sorgu {worker.probes_lost}/{worker.probes}", flush=True))
    worker.start()
    t_conn = time.monotonic()
    while not worker.connected and time.monotonic() - t_conn < 5:
        time.sleep(0.05)
    try:
        for i, name in enumerate(names):
            if len(names) > 1:
                print(f"[sahne] {name}", flush=True)
            engine.set_scene(demo_scene(name))
            if worker.connected and not worker.awake:
                print("[cihaz] klavye uykuda: bir tuşa basınca başlayacak…", flush=True)
                t_w = time.monotonic()
                while not worker.awake and time.monotonic() - t_w < 600:
                    time.sleep(0.1)
                engine.set_scene(demo_scene(name))
            t0 = time.monotonic()
            if hwtest and i == 0:
                time.sleep(4)
                print("[test] akış sürerken ayar bloğu okunup aynen geri yazılıyor…")
                ts = time.monotonic()
                data = worker.submit(lambda d: d.read_settings(), priority=1).result(timeout=5)
                worker.submit(lambda d: d.write_block(Pm.CMD_SETTINGS_WRITE, data), priority=1).result(timeout=5)
                print(f"[test] tamam: {len(data)} byte okundu ve yazıldı, {time.monotonic() - ts:.2f} sn")
            time.sleep(max(0.0, seconds - (time.monotonic() - t0)))
    except KeyboardInterrupt:
        pass
    finally:
        engine.set_scene(None)
        time.sleep(0.2)
        worker.stop()
        worker.join(2)
        print(f"[özet] sorgu {worker.probes}, kayıp {worker.probes_lost}, "
              f"paket aralığı {worker.spacing * 1000:.2f} ms (ölçülen {worker.packet_time * 1000:.2f} ms)")


def setup_logging() -> None:
    from logging.handlers import RotatingFileHandler

    from .paths import local_dir
    handlers: list[logging.Handler] = [
        RotatingFileHandler(local_dir() / "aula87.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")]
    if sys.stderr is not None:            # paketlenmiş pencere uygulamasında konsol yok
        handlers.append(logging.StreamHandler())
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=handlers)


def run_gui(dev: bool, hidden: bool) -> int:
    from .system.instance import SingleInstance
    instance = SingleInstance()
    if not instance.acquire():
        instance.signal_existing()       # zaten açık: onun penceresini öne getir
        return 0
    setup_logging()
    from .app import App
    from .system.tray import Tray
    from .ui.window import MainWindow, run

    app = App()
    win = MainWindow(app, dev=dev, hidden=hidden)
    tray = Tray(app, on_show=win.show, on_quit=win.quit)
    instance.listen({"show": win.show, "hide": win.hide, "quit": win.quit})
    app.start()
    tray.start()
    win.pusher.start()
    try:
        run(win)
    finally:
        win.pusher.halt()
        tray.stop()
        app.stop()
        instance.release()
    return 0


def quit_running() -> int:
    from .system.instance import SingleInstance
    instance = SingleInstance()
    if not instance.signal_existing("quit"):
        print("Çalışan Aula87 yok.", file=sys.stderr)
        return 1
    if not instance.wait_gone(10):
        print("Aula87 10 sn içinde kapanmadı.", file=sys.stderr)
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="aula87")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--demo", help="sweep | showcase | hwtest | hazır sahne id'si (wave, fire, ocean, ...)")
    ap.add_argument("--seconds", type=float, default=15, help="sahne başına süre")
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--dev", action="store_true", help="arayüz Vite sunucusundan (localhost:5173)")
    ap.add_argument("--hidden", action="store_true", help="tepside gizli başla")
    ap.add_argument("--quit", action="store_true", help="çalışan Aula87'yi kapat")
    ap.add_argument("--serve", action="store_true", help="geliştirme köprüsü (tarayıcıda gerçek motor)")
    ap.add_argument("--device", action="store_true", help="--serve ile: klavyeyi de sür")
    args = ap.parse_args(argv)

    if args.quit:
        return quit_running()
    if args.serve:
        from .ui.devserver import serve
        return serve(device=args.device)
    if not args.demo:
        if args.headless:
            ap.error("--headless için --demo gerekli")
        return run_gui(args.dev, args.hidden)
    try:
        if args.demo == "sweep":
            demo_sweep(args.seconds)
        elif args.demo == "hwtest":
            demo_engine(["wave"], args.seconds, True, True)
        elif args.demo == "showcase":
            demo_engine(SHOWCASE, args.seconds, args.stats, False)
        else:
            demo_engine([args.demo], args.seconds, args.stats, False)
    except NotFound as e:
        print(f"Klavye bulunamadı: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
