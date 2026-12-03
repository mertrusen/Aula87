"""DeviceWorker: HID'nin tek sahibi olan thread.

- İşler (kalıcı yazma/okuma) öncelik kuyruğundan gelir ve sırayla, bloklayarak çalışır.
- Canlı kareler iki yoldan gelir:
  * kaynak (`source`, ör. Engine): hat boşaldığı anda kaynaktan sıradaki kare istenir (pull). Kare gönderileceği an
    üretildiği için gecikme ve atlama olmaz.
  * posta kutusu (`set_frame`): hazır paket listesi (sweep demosu, testler).
  Aynı kare değişmeden duruyorsa KEEPALIVE'da bir tekrarlanır (donanım efekti geri gelmesin diye).
- Kare aralığı eşit tutulur: son PERIOD_HOLD içindeki en uzun karenin gerçek süresi (paket × ölçülen paket süresi,
  sorgu hariç), en fazla max_fps. Kısa ve uzun kareler karışınca aralık oynamaz (kayan pencerenin en büyüğü: pencere
  dolunca bir anlığına kısalıp geri uzamaz). Sahne değişince (reset_pacing) yeni sahnenin karelerinden baştan başlar.
- Paket aralığı (`spacing`): klavye paketleri tek tek işliyor, bir sonraki paket önceki alınmadan gelirse önceki
  kayboluyor. Kablosuz hattın durumu zamanla değişiyor (ölçülen kayıp 7 ms'de %0 ile %8 arası), bu yüzden aralık
  sabit değil: hat bekçisi kaybı ölçer, LinkMonitor aralığı SPACING_MIN..SPACING_MAX arasında ayarlar.
- Hat bekçisi: akış sürerken PROBE_EVERY_FRAMES karede bir, karenin hemen arkasına model sorgusu (0x05) eklenir.
  Sorgu, aralığa sığan (paketi aralığın gerektirdiğinden az) bir karenin boş yuvasına konur, kare süresine eklenmez;
  kareler hep doluysa 2 x PROBE_EVERY_FRAMES'te bir zorla eklenir (o kare bir paket uzar, aralık değişmez).
  Klavye her sorguya iki rapor döndürür (0x05 cevabı + 0x0A durum); biri bile gelirse sorgu klavyeye ulaşmıştır.
  İkisi de gelmezse sorgu yolda kaybolmuştur (kare paketleri de aynı yolda kaybolur).
  Art arda iki sorgu kaybolursa akış kısa süre durdurulup temiz bir sorgu atılır: o da cevapsızsa klavye uykuda ya da
  menzil dışında (dongle paketleri yine kabul eder) -> `awake` False, aralığa dokunulmaz, saniyede bir sorulur.
- Bağlantı (dongle) koparsa kapanır, RESCAN aralığında yeniden dener.
Olaylar: device.connected {model, awake}, device.disconnected {reason}, device.status {raw}, device.stats {...},
         device.link {awake, spacing_ms, probes, lost, loss_pct}
"""
from __future__ import annotations

import itertools
import logging
import queue
import threading
import time
from collections import deque
from concurrent.futures import Future
from typing import Any, Callable, Protocol

from ..events import EventBus
from . import protocol as P
from .transport import MIN_GAP, Device, NotFound, sleep_until

log = logging.getLogger(__name__)

KEEPALIVE = 0.15          # değişmeyen kare bu aralıkla yeniden gönderilir
RESCAN = 2.0
STATS_EVERY = 1.0
# kare aralığı, bu süre içindeki en uzun kareye göre. Tam klavye sahneleri 10 ve 11 paketlik kareler arasında gidip
# geliyor; 1 sn'de ara ara 11 paketlik kare gelmeyen bir an aralığı %9 kısaltıyor, sonra geri uzuyordu: ateş, okyanus,
# kutup ışığında dakikada 7-17 kez kısa hızlanıp yeniden yavaşlama (göze "arada yavaşlıyor"). 3 sn: 0-0.7/dk,
# ortalama hız %0.4 düşük (2026-12-04, motorun gerçek paket sayılarıyla benzetim).
PERIOD_HOLD = 3.0
PROBE_EVERY_FRAMES = 3    # akış sürerken bu kadar karede bir sorgu (bant genişliğinin ~%3'ü)
PROBE_EVERY = 2.0         # posta kutusu akışında (kaynak yokken) sorgu aralığı, sn
PROBE_ASLEEP_EVERY = 1.0  # klavye cevap vermiyorken (uyanınca hemen fark etmek için)
PROBE_IDLE_EVERY = 30.0   # akış yokken (klavyeyi gereksiz meşgul etmemek için seyrek)
PROBE_TIMEOUT = 0.12      # cevap normalde 7-17 ms'de gelir
CONFIRM_GAP = 0.02        # temiz sorgudan önce hat bu kadar sessiz kalır
CONFIRM_TIMEOUT = 0.1
SPACING_MIN = MIN_GAP     # 7.5 ms (gerçekte ~8): iyi koşulda ölçülen kayıp sınırının üstünde pay
SPACING_START = SPACING_MIN   # en hızlıdan başla: kayıp olursa hat bekçisi birkaç saniyede açar (8 ms'den inmek ~75 sn)
SPACING_MAX = 0.014
COARSE_WAIT = 0.016       # Event.wait Windows'ta ~15.6 ms adımlarla uyanır; son kısmı time.sleep ile bekle

Job = Callable[[Device], Any]
QUERY = P.query(P.CMD_MODEL)
REPLIES = (P.CMD_MODEL, P.CMD_STATUS)


class FrameSource(Protocol):
    active: bool
    max_fps: float

    def next_frame(self, now: float) -> list[list[int]] | None: ...


class LinkMonitor:
    """Sorgu sonuçlarından kayıp oranını izler, paket aralığını ayarlar. Saf mantık (zamanlama yok).

    - son 20 sorguda 3+ kayıp (>= %15): aralık +1 ms
    - son 40 sorguda 2+ kayıp (>= %5):  aralık +0.5 ms
    - art arda SHRINK_AFTER sorunsuz sorgu: aralık -0.5 ms (en az SPACING_MIN)
    Değişiklikten sonra pencere sıfırlanır (yeni aralığın kaybı ayrıca ölçülür). Denge, kaybın ~%1 olduğu aralık.
    """
    WINDOW = 40
    # ~40 sn sorunsuz akış: koşullar düzelince aralık geri iner. Benzetimde (tests) kötü hatta ortalama kayıp:
    # 80 -> %1.6, 120 -> %1.2, 150 -> %1.0; aralık sırasıyla 10.0 / 10.7 / 11.0 ms. Kayıp ile hız arasında orta yol.
    SHRINK_AFTER = 120
    UP_BIG, UP, DOWN = 0.001, 0.0005, 0.0005

    def __init__(self, spacing: float, lo: float = SPACING_MIN, hi: float = SPACING_MAX):
        self.spacing = min(hi, max(lo, spacing))
        self.lo, self.hi = lo, hi
        self.window: deque[int] = deque(maxlen=self.WINDOW)
        self.ok_run = 0
        self.changed_at_pct = 0.0     # son değişiklik anında penceredeki kayıp (değişiklik pencereyi sıfırlar)

    @property
    def loss_pct(self) -> float:
        return 100.0 * sum(self.window) / len(self.window) if self.window else 0.0

    def result(self, lost: bool) -> bool:
        """Bir sorgunun sonucu. Aralık değiştiyse True."""
        self.window.append(int(lost))
        if lost:
            self.ok_run = 0
            w = list(self.window)
            if sum(w[-20:]) >= 3:
                return self._set(self.spacing + self.UP_BIG)
            if sum(w) >= 2:
                return self._set(self.spacing + self.UP)
            return False
        self.ok_run += 1
        if self.ok_run >= self.SHRINK_AFTER:
            self.ok_run = 0
            return self._set(self.spacing - self.DOWN)
        return False

    def _set(self, value: float) -> bool:
        value = round(min(self.hi, max(self.lo, value)), 6)
        if abs(value - self.spacing) < 1e-9:
            return False
        self.spacing = value
        self.changed_at_pct = self.loss_pct
        self.window.clear()
        return True


class DeviceWorker(threading.Thread):
    def __init__(self, bus: EventBus, spacing: float = SPACING_START):
        super().__init__(name="DeviceWorker", daemon=True)
        self.bus = bus
        self._jobs: queue.PriorityQueue = queue.PriorityQueue()
        self._seq = itertools.count()
        self._frame: list[list[int]] | None = None
        self._frame_id = 0
        self._wake = threading.Event()
        self._stop = threading.Event()
        self.source: FrameSource | None = None
        self.link = LinkMonitor(spacing)
        self.spacing = self.link.spacing
        self.packet_time = self.spacing   # ölçülen gerçek paket aralığı (uyku zamanlayıcısı biraz geç uyanır)
        self._pace_reset = False          # sahne değişti: kare aralığı baştan hesaplanacak
        self.connected = False            # dongle açık
        self.awake: bool | None = None    # klavye cevap veriyor mu (None: bilinmiyor)
        self.model_id: int | None = None
        # istatistik
        self._pkts = 0
        self._frames = 0
        self.pps = 0.0
        self.fps_out = 0.0
        self.probes = 0
        self.probes_lost = 0              # klavye uyanıkken yolda kaybolan sorgular

    # ---- dış API (her thread'den çağrılabilir) -------------------------------------------------
    def submit(self, job: Job, priority: int = 5) -> Future:
        """job(device) worker thread'inde çalışır. Küçük priority önce çalışır."""
        fut: Future = Future()
        self._jobs.put((priority, next(self._seq), job, fut))
        self._wake.set()
        return fut

    def set_frame(self, packets: list[list[int]] | None) -> None:
        """Hazır kare bırakır (kaynak yokken kullanılır). None: akışı durdur (klavye donanım efektine döner)."""
        self._frame = packets
        self._frame_id += 1
        self._wake.set()

    def wake(self) -> None:
        self._wake.set()

    def reset_pacing(self) -> None:
        """Sahne değişti: kare aralığı yeni sahnenin karelerinden hesaplanır (eski sahnenin uzun kareleri
        PERIOD_HOLD boyunca tutmasın; ör. ateşten nefese geçince nefes hemen hızlı akar)."""
        self._pace_reset = True
        self._wake.set()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()

    # ---- thread ----------------------------------------------------------------------------------
    def run(self) -> None:
        dev: Device | None = None
        while not self._stop.is_set():
            if dev is None:
                dev = self._connect()
                if dev is None:
                    self._stop.wait(RESCAN)
                    continue
            try:
                self._loop(dev)
            except (OSError, IOError, ValueError) as e:
                log.warning("cihaz hatası: %s", e)
                self._disconnect(dev, str(e))
                dev = None
        if dev is not None:
            self._disconnect(dev, "durduruldu")

    def _connect(self) -> Device | None:
        try:
            dev = Device(min_gap=self.spacing)
            dev.drain()
            self.model_id = dev.model_id()
        except NotFound:
            return None
        except (OSError, IOError) as e:
            log.debug("bağlanılamadı: %s", e)
            return None
        self.connected = True
        self.awake = self.model_id is not None
        log.info("bağlandı, model 0x%02X, klavye %s", self.model_id or 0, "uyanık" if self.awake else "cevap vermiyor")
        self.bus.emit("device.connected", {"model": self.model_id, "awake": self.awake})
        return dev

    def _disconnect(self, dev: Device, reason: str) -> None:
        log.info("bağlantı kapandı (%s): %d yazma, %d tanesi gecikmiş yazma yüzünden bekledi; sorgu %d, kayıp %d",
                 reason, dev.writes, dev.delayed, self.probes, self.probes_lost)
        try:
            dev.close()
        except Exception:
            pass
        if self.connected:
            self.connected = False
            self.bus.emit("device.disconnected", {"reason": reason})

    def _emit_link(self) -> None:
        self.bus.emit("device.link", {"awake": self.awake, "spacing_ms": round(self.spacing * 1000, 2),
                                      "probes": self.probes, "lost": self.probes_lost,
                                      "loss_pct": round(self.link.loss_pct, 1)})

    def _set_awake(self, value: bool) -> None:
        if self.awake == value:
            return
        self.awake = value
        log.info("klavye %s", "uyandı" if value else "cevap vermiyor (uyku ya da menzil dışı)")
        self._emit_link()

    def _on_report(self, r: P.Reply) -> None:
        """Klavyeden herhangi bir rapor gelmesi uyanık olduğunu gösterir."""
        self._set_awake(True)
        if r.cmd == P.CMD_STATUS:
            self.bus.emit("device.status", {"raw": r.raw.hex(" ")})

    def _probe_result(self, dev: Device, lost: bool) -> None:
        self.probes += 1
        self.probes_lost += int(lost)
        if self.link.result(lost):
            self.spacing = self.link.spacing
            dev.min_gap = self.spacing
            log.info("paket aralığı %.2f ms (son %d sorguda kayıp %%%.1f)", self.spacing * 1000,
                     self.link.WINDOW if lost else self.link.SHRINK_AFTER, self.link.changed_at_pct)
            self._emit_link()

    def _confirm(self, dev: Device) -> bool:
        """Akışı kısa süre durdurup tek, temiz bir sorgu gönderir. Cevap gelirse klavye uyanık demektir."""
        sleep_until(dev.last_write + CONFIRM_GAP)
        got = False
        for r in dev.drain():
            self._on_report(r)
            got |= r.cmd in REPLIES
        if got:
            return True
        dev.write(QUERY)
        end = time.perf_counter() + CONFIRM_TIMEOUT
        while time.perf_counter() < end:
            for r in dev.drain():
                self._on_report(r)
                got |= r.cmd in REPLIES
            if got:
                return True
            time.sleep(0.002)
        return False

    def _wait(self, until: float) -> None:
        """`until` (perf_counter) anına kadar bekle; iş ya da uyandırma gelirse erken dön."""
        d = until - time.perf_counter()
        if d > COARSE_WAIT + 0.002:
            if self._wake.wait(d - COARSE_WAIT):
                self._wake.clear()
                return
        sleep_until(until)

    def _loop(self, dev: Device) -> None:
        dev.min_gap = self.spacing
        sent_id = -1
        last_pkts: list[list[int]] | None = None
        last_send = 0.0
        next_frame_at = 0.0
        period = 0.0
        recent: deque[tuple[float, float]] = deque()    # (an, kare süresi): son PERIOD_HOLD içindeki kareler
        now = time.perf_counter()
        last_stats = now
        frames_since_probe = 0
        next_probe = now + (0.5 if self.awake else 0.2)   # zamana bağlı sorgu (uyku, posta kutusu, boşta)
        probe_at: float | None = None
        probe_got = False
        misses = 0
        while not self._stop.is_set():
            # 1) işler
            try:
                _, _, job, fut = self._jobs.get_nowait()
            except queue.Empty:
                job = None
            if job is not None:
                if fut.set_running_or_notify_cancel():
                    try:
                        fut.set_result(job(dev))
                    except (OSError, IOError) as e:
                        fut.set_exception(e)
                        raise
                    except Exception as e:  # iş hatası bağlantıyı koparmaz
                        fut.set_exception(e)
                continue

            # 2) canlı kare (+ gerekirse arkasına sorgu)
            now = time.perf_counter()
            src = self.source
            streaming = src is not None and src.active
            sent = False
            if streaming:
                if now >= next_frame_at:
                    try:
                        pkts = src.next_frame(now)
                    except Exception:
                        log.exception("kare üretilemedi")
                        pkts = None
                    if pkts:
                        start = now
                        n = len(pkts)
                        if pkts != last_pkts or now - last_send >= KEEPALIVE:
                            if probe_at is not None:
                                due = False
                            elif not self.awake:
                                due = now >= next_probe
                            else:
                                # sorgu, aralığa sığan karenin boş yuvasına: kare süresini uzatmaz (eskiden her
                                # kare sorgulu kare kadar sürüyordu, ~%9 yavaş). Kareler hep doluysa zorla.
                                k = frames_since_probe + 1
                                pt = max(self.packet_time, self.spacing)
                                fits = (n + 1) * pt <= period + 0.25 * pt
                                due = (k >= PROBE_EVERY_FRAMES and fits) or k >= 2 * PROBE_EVERY_FRAMES
                            out = pkts + [QUERY] if due else pkts
                            start = dev.send_frame(out)
                            if len(out) > 1:
                                g = (dev.last_write - start) / (len(out) - 1)
                                self.packet_time += 0.1 * (max(g, self.spacing) - self.packet_time)
                            if due:
                                probe_at, probe_got, frames_since_probe = dev.last_write, False, 0
                                next_probe = probe_at + PROBE_ASLEEP_EVERY
                            else:
                                frames_since_probe += 1
                            self._pkts += len(pkts)
                            self._frames += 1
                            last_pkts, last_send, sent = pkts, now, True
                        # eşit aralık: son PERIOD_HOLD içindeki en uzun karenin süresi (sorgu hariç), ilk paketten
                        # sayılır. Kayan pencerenin en büyüğü: pencere dolunca aralık bir kare kısalıp geri uzamaz.
                        p = max(1.0 / max(1.0, src.max_fps), n * max(self.packet_time, self.spacing))
                        if self._pace_reset:
                            self._pace_reset = False
                            recent.clear()
                        recent.append((now, p))
                        while now - recent[0][0] > PERIOD_HOLD:
                            recent.popleft()
                        period = max(x for _, x in recent)
                        next_frame_at = start + period
                    else:
                        next_frame_at = now + 0.05
            else:
                last_pkts = None
                period = 0.0
                recent.clear()
                frame, fid = self._frame, self._frame_id
                if frame and (fid != sent_id or now - last_send >= KEEPALIVE):
                    dev.send_frame(frame)
                    self._pkts += len(frame)
                    self._frames += 1
                    sent_id, last_send, sent = fid, now, True
                # zamana bağlı sorgu: posta kutusu akışında karenin arkasına, boşta tek başına
                if probe_at is None and time.perf_counter() >= next_probe and (sent or not frame):
                    dev.write(QUERY)
                    probe_at, probe_got = dev.last_write, False
                    every = PROBE_IDLE_EVERY if not frame else (PROBE_EVERY if self.awake else PROBE_ASLEEP_EVERY)
                    next_probe = probe_at + every

            # 3) gelen raporlar ve sorgu sonucu
            for r in dev.drain():
                self._on_report(r)
                if probe_at is not None and r.cmd in REPLIES:
                    probe_got = True
            if probe_at is not None and probe_got:
                probe_at = None
                misses = 0
                self._probe_result(dev, lost=False)
            elif probe_at is not None and time.perf_counter() - probe_at > PROBE_TIMEOUT:
                probe_at = None
                if self.awake is False:
                    pass                                   # hâlâ uykuda
                elif misses >= 1 and not self._confirm(dev):
                    misses = 0
                    self._set_awake(False)                 # temiz sorgu da cevapsız: uyku, kayıp sayma
                else:
                    misses += 1
                    self._probe_result(dev, lost=True)     # klavye uyanık, sorgu yolda kayboldu

            # 4) istatistik
            now = time.perf_counter()
            if now - last_stats >= STATS_EVERY:
                dt = now - last_stats
                self.pps, self.fps_out = self._pkts / dt, self._frames / dt
                self._pkts = self._frames = 0
                last_stats = now
                self.bus.emit("device.stats", {"pps": round(self.pps), "fps": round(self.fps_out, 1),
                                               "spacing_ms": round(self.spacing * 1000, 2), "awake": self.awake,
                                               "probes": self.probes, "lost": self.probes_lost,
                                               "loss_pct": round(self.link.loss_pct, 1)})

            # 5) bekle
            if streaming:
                until = next_frame_at
            elif self._frame:
                until = last_send + KEEPALIVE
            else:
                until = min(now + 0.25, next_probe)
            if probe_at is not None:
                until = min(until, now + 0.03)
            if not self._jobs.empty():
                continue
            self._wait(until)
