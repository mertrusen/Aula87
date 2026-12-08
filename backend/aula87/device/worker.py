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
- Kablolu bağlantı (wired.py): klavye USB kablosuyla bağlıysa ve tanınırsa alıcının yerine o kullanılır (kayıp yok,
  kare tek rapor). Ayrı bir bekçi thread'i WIRED_SCAN'de bir cihaz listesine bakar: kablo takılınca alıcıdan kabloya,
  çıkınca alıcıya geçilir. Tanınmayan kablolu cihaz WIRED_TRIES denemeden sonra (biçimi uymuyorsa hemen) bırakılır,
  çıkarılıp takılınca yeniden denenir.
Olaylar: device.connected {model, awake, link}, device.disconnected {reason}, device.status {raw},
         device.stats {...}, device.link {awake, spacing_ms, probes, lost, loss_pct, link}
         (link: "dongle" alıcı, "wired" USB kablosu)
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
from . import wired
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
WIRED_SCAN = 2.0          # kablolu klavye takıldı/çıktı mı, bu aralıkla bakılır
WIRED_TRIES = 3           # tanıma sorusuna cevap vermeyen kablolu cihaz bu kadar denemeden sonra bırakılır

Job = Callable[[Device], Any]
QUERY = P.query(P.CMD_MODEL)
REPLIES = (P.CMD_MODEL, P.CMD_STATUS)


class LinkChange(Exception):
    """Bağlantı yolu değişiyor (kablo takıldı/çıkarıldı): mevcut bağlantı kapanır, yeniden bağlanılır."""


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
        self._dev: Device | None = None   # açık bağlantı (aralık ayarı dışarıdan değişince güncellenir)
        self.packet_time = self.spacing   # ölçülen gerçek paket aralığı (uyku zamanlayıcısı biraz geç uyanır)
        self._pace_reset = False          # sahne değişti: kare aralığı baştan hesaplanacak
        self.connected = False            # dongle ya da kablolu klavye açık
        self.kind: str | None = None      # bağlantı yolu: "dongle" ya da "wired"
        self.awake: bool | None = None    # klavye cevap veriyor mu (None: bilinmiyor)
        self.model_id: int | None = None
        self._wired_scan: tuple[float, frozenset] = (0.0, frozenset())   # bekçinin son listesi: (an, yollar)
        self._wired_tries: dict[bytes, int] = {}                          # tanınmayan kablolu cihaz -> deneme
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

    def set_floor(self, lo: float) -> None:
        """Paket aralığının alt sınırı (Ayarlar > Akıcılık). Hemen en hızlıdan başlar; kayıp olursa hat bekçisi aralığı
        açar, sorunsuz akışta yine bu sınıra iner."""
        lo = round(min(SPACING_MAX, max(0.005, float(lo))), 6)
        link = self.link
        link.lo = lo
        link.ok_run = 0
        link._set(lo)
        self.spacing = link.spacing
        dev = self._dev
        if dev is not None:
            dev.min_gap = self.spacing        # yazma anında okunur (tek float, kilit gerekmez)
        log.info("paket aralığı alt sınırı %.2f ms", lo * 1000)
        self._emit_link()
        self.reset_pacing()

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
        threading.Thread(target=self._watch_wired, name="WiredWatch", daemon=True).start()
        dev = None
        while not self._stop.is_set():
            if dev is None:
                dev = self._connect()
                if dev is None:
                    self._stop.wait(RESCAN)
                    continue
            try:
                if dev.kind == "wired":
                    self._loop_wired(dev)
                else:
                    self._loop(dev)
            except LinkChange as e:
                log.info("bağlantı yolu değişiyor: %s", e)
                self._disconnect(dev, str(e))
                dev = None
            except (OSError, IOError, ValueError) as e:
                log.warning("cihaz hatası: %s", e)
                self._disconnect(dev, str(e))
                dev = None
        if dev is not None:
            self._disconnect(dev, "durduruldu")

    def _watch_wired(self) -> None:
        """Bekçi: kablolu klavye takıldı/çıktı mı. Ayrı thread'de, çünkü cihaz takılıyken liste ~40 ms sürüyor
        (hidapi bu sırada GIL'i bırakıyor, akış takılmıyor; ölçüldü). Cihaz yokken ~0.5 ms."""
        while not self._stop.wait(WIRED_SCAN):
            try:
                paths = frozenset(d["path"] for d in wired.candidates())
            except Exception as e:
                log.debug("kablolu cihaz listesi alınamadı: %s", e)
                continue
            self._wired_scan = (time.perf_counter(), paths)

    def _wired_waiting(self) -> bool:
        """Takılı ve henüz denenmesi bitmemiş bir kablolu klavye var mı."""
        return any(self._wired_tries.get(p, 0) < WIRED_TRIES for p in self._wired_scan[1])

    def _connect(self):
        dev = self._connect_wired()
        if dev is not None:
            return dev
        try:
            dev = Device(min_gap=self.spacing)
            dev.drain()
            self.model_id = dev.model_id()
        except NotFound:
            return None
        except (OSError, IOError) as e:
            log.debug("bağlanılamadı: %s", e)
            return None
        self.kind = "dongle"
        self.connected = True
        self.awake = self.model_id is not None
        log.info("bağlandı, model 0x%02X, klavye %s", self.model_id or 0, "uyanık" if self.awake else "cevap vermiyor")
        self.bus.emit("device.connected", {"model": self.model_id, "awake": self.awake, "link": "dongle"})
        return dev

    def _connect_wired(self) -> wired.WiredDevice | None:
        """Kabloyla bağlı klavyeyi dener. Göndermeden önce rapor biçimine bakılır (salt okuma); biçim uymuyorsa ya da
        tanıma cevabındaki model F87 ailesinden değilse cihaza başka hiçbir şey gönderilmez."""
        try:
            paths = [d["path"] for d in wired.candidates()]
        except Exception as e:
            log.debug("kablolu cihaz listesi alınamadı: %s", e)
            return None
        self._wired_scan = (time.perf_counter(), frozenset(paths))
        for p in [p for p in self._wired_tries if p not in paths]:
            del self._wired_tries[p]                  # çıkarıldı: yeniden takılınca baştan denenir
        for path in paths:
            tries = self._wired_tries.get(path, 0)
            if tries >= WIRED_TRIES:
                continue
            caps = wired.report_caps(path)
            if caps is None or not caps.ok:
                # F87'nin üç üretici kanalı var, yalnız biri bu protokolün (feature 520 B, ID 6): diğerleri normal
                (log.warning if len(paths) == 1 else log.debug)(
                    "kablolu klavye: rapor biçimi bu protokole uymuyor (%s), hiçbir şey gönderilmedi", caps)
                self._wired_tries[path] = WIRED_TRIES
                continue
            try:
                dev = wired.WiredDevice(path)
            except (OSError, IOError) as e:
                log.warning("kablolu klavye açılamadı: %s", e)
                self._wired_tries[path] = tries + 1
                continue
            try:
                psd = dev.psd()
            except (OSError, IOError) as e:
                log.warning("kablolu klavye tanıma sorusuna cevap vermedi (%d. deneme): %s", tries + 1, e)
                dev.close()
                self._wired_tries[path] = tries + 1
                continue
            if psd[5] not in wired.MODELS:
                log.warning("kablolu klavye tanınmadı (Psd %s): başka bir şey gönderilmedi", psd.hex(" "))
                dev.close()
                self._wired_tries[path] = WIRED_TRIES
                continue
            self._wired_tries.pop(path, None)
            self.kind, self.connected, self.awake, self.model_id = "wired", True, True, psd[5]
            log.info("kabloyla bağlandı: AULA %s (Psd %s)", wired.MODELS[psd[5]], psd.hex(" "))
            self.bus.emit("device.connected", {"model": self.model_id, "awake": True, "link": "wired"})
            return dev
        return None

    def _disconnect(self, dev, reason: str) -> None:
        self._dev = None
        log.info("bağlantı kapandı (%s): %d yazma, %d tanesi gecikmiş yazma yüzünden bekledi; sorgu %d, kayıp %d",
                 reason, dev.writes, dev.delayed, self.probes, self.probes_lost)
        try:
            dev.close()
        except Exception:
            pass
        if self.connected:
            self.connected = False
            self.kind = None
            self.bus.emit("device.disconnected", {"reason": reason})

    def _emit_link(self) -> None:
        self.bus.emit("device.link", {"awake": self.awake, "spacing_ms": round(self.spacing * 1000, 2),
                                      "probes": self.probes, "lost": self.probes_lost,
                                      "loss_pct": round(self.link.loss_pct, 1), "link": self.kind})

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

    def _run_job(self, dev) -> bool:
        """Kuyrukta iş varsa birini çalıştırır (True). OSError bağlantıyı koparır; diğer hatalar sadece işe döner."""
        try:
            _, _, job, fut = self._jobs.get_nowait()
        except queue.Empty:
            return False
        if fut.set_running_or_notify_cancel():
            try:
                fut.set_result(job(dev))
            except (OSError, IOError) as e:
                fut.set_exception(e)
                raise
            except Exception as e:  # iş hatası bağlantıyı koparmaz
                fut.set_exception(e)
        return True

    def _emit_stats(self, now: float, last_stats: float) -> None:
        dt = now - last_stats
        self.pps, self.fps_out = self._pkts / dt, self._frames / dt
        self._pkts = self._frames = 0
        self.bus.emit("device.stats", {"pps": round(self.pps), "fps": round(self.fps_out, 1),
                                       "spacing_ms": round(self.spacing * 1000, 2), "awake": self.awake,
                                       "probes": self.probes, "lost": self.probes_lost,
                                       "loss_pct": round(self.link.loss_pct, 1), "link": self.kind})

    def _loop_wired(self, dev: wired.WiredDevice) -> None:
        """Kablolu akış: kare tek rapor, kayıp yok. Hat bekçisi, sorgu ve paket aralığı gerekmez; kare aralığı
        1/max_fps (raporun gönderilmesi daha uzun sürüyorsa o). Değişmeyen kare KEEPALIVE'da bir tekrarlanır."""
        last: list | None = None
        last_send = 0.0
        next_frame_at = 0.0
        sent_id = -1
        now = time.perf_counter()
        last_stats = connected_at = now
        while not self._stop.is_set():
            if self._run_job(dev):
                continue
            now = time.perf_counter()
            src = self.source
            streaming = src is not None and src.active
            if streaming:
                if now >= next_frame_at:
                    try:
                        reports = src.next_frame(now)
                    except Exception:
                        log.exception("kare üretilemedi")
                        reports = None
                    if reports:
                        start = now
                        if reports != last or now - last_send >= KEEPALIVE:
                            start = dev.send_frame(reports)
                            self._pkts += len(reports)
                            self._frames += 1
                            last, last_send = reports, now
                        next_frame_at = start + max(1.0 / max(1.0, src.max_fps), dev.send_time * len(reports))
                    else:
                        next_frame_at = now + 0.05
            else:
                last = None
                frame, fid = self._frame, self._frame_id
                # posta kutusundaki alıcı paketleri (sweep demosu) bu bağlantıda gönderilmez
                if (frame and len(frame[0]) == wired.REPORT_LEN
                        and (fid != sent_id or now - last_send >= KEEPALIVE)):
                    dev.send_frame(frame)
                    self._pkts += len(frame)
                    self._frames += 1
                    sent_id, last_send = fid, now
            # kablo çıkarıldı mı: akış yokken gönderme hatası olmaz, bekçinin listesine bakılır
            seen_at, paths = self._wired_scan
            if seen_at > connected_at and dev.path not in paths:
                raise LinkChange("kablolu klavye çıkarıldı")
            now = time.perf_counter()
            if now - last_stats >= STATS_EVERY:
                self._emit_stats(now, last_stats)
                last_stats = now
            if streaming:
                until = next_frame_at
            elif self._frame:
                until = last_send + KEEPALIVE
            else:
                until = now + 0.25
            if not self._jobs.empty():
                continue
            self._wait(until)

    def _loop(self, dev: Device) -> None:
        self._dev = dev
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
            if self._run_job(dev):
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

            # 4) istatistik; kablolu klavye takıldıysa ona geç (bekçinin listesi, burada liste çıkarılmaz)
            now = time.perf_counter()
            if now - last_stats >= STATS_EVERY:
                self._emit_stats(now, last_stats)
                last_stats = now
                if self._wired_waiting():
                    raise LinkChange("kablolu klavye takıldı")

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
