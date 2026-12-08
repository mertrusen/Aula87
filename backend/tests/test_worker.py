"""DeviceWorker ve Device aralıklama: donanımsız, sahte hidapi nesnesiyle."""
import threading
import time

from aula87.device import protocol as P
from aula87.device import worker as W
from aula87.device.transport import Device
from aula87.events import EventBus

MODEL_REPLY = P.packet(P.CMD_MODEL, [0x03, 0, 0, 0, 1, 0x0B, 1], length=0x0A)


class FakeHid:
    """hidapi gibi davranır. Model sorgusuna cevap verir.

    answer=False: klavye uykuda, hiçbir şeye cevap yok.
    overwrite=X: tek kutulu alıcı tamponu taklidi. Sorgudan sonra X sn dolmadan başka paket gelirse sorgu ezilir
    (cevap yok); X boyunca hat sessiz kalırsa cevap gelir.
    """

    def __init__(self, answer=True, overwrite=0.0):
        self.answer = answer
        self.overwrite = overwrite
        self.writes: list[tuple[float, list[int]]] = []
        self._inbox: list[list[int]] = []
        self._pending: float | None = None
        self._lock = threading.Lock()

    def write(self, pkt):
        now = time.perf_counter()
        with self._lock:
            self.writes.append((now, list(pkt)))
            if self._pending is not None and now - self._pending < self.overwrite:
                self._pending = None          # sorgu ezildi
            self._flush(now)
            if pkt[1] == P.CMD_MODEL and self.answer:
                if self.overwrite:
                    self._pending = now
                else:
                    self._inbox.append(list(MODEL_REPLY))
        return len(pkt)

    def _flush(self, now):
        if self._pending is not None and now - self._pending >= self.overwrite:
            self._pending = None
            self._inbox.append(list(MODEL_REPLY))

    def read(self, n, timeout_ms=0):
        with self._lock:
            self._flush(time.perf_counter())
            return self._inbox.pop(0) if self._inbox else []

    def close(self):
        pass


def exact_frame(n, color=1):
    """Tam n paketlik kare: 14n - 1 byte akış."""
    return P.frame_packets([((color, 0, 255), list(range(14 * n - 5)))])


class FakeSource:
    def __init__(self, n_packets=3, max_fps=30):
        self.active = True
        self.max_fps = max_fps
        self.n = n_packets
        self.calls = 0

    def packets(self):
        return self.n if isinstance(self.n, int) else self.n(self.calls)

    def next_frame(self, now):
        self.calls += 1
        return exact_frame(self.packets(), self.calls % 200 + 1)   # her kare farklı


def run_loop(worker, dev, seconds, between=None):
    t = threading.Thread(target=worker._loop, args=(dev,), daemon=True)
    t.start()
    if between:
        for wait, action in between:
            time.sleep(wait)
            action()
    time.sleep(seconds)
    worker.stop()
    t.join(2)
    assert not t.is_alive()


def frame_starts(fake):
    return [t for t, p in fake.writes if p[1] == P.CMD_LIVE and p[3] == 0]


def test_device_spaces_writes():
    fake = FakeHid()
    d = Device(dev=fake, min_gap=0.007)
    for _ in range(8):
        d.write(P.query(P.CMD_MODEL))
    gaps = [b[0] - a[0] for a, b in zip(fake.writes, fake.writes[1:])]
    assert min(gaps) >= 0.0069


class SlowHid(FakeHid):
    """Bazı yazmalar gecikir (thread GIL'i ya da işlemciyi kaybetmiş gibi). Paketin dongle'a varışı = yazmanın bitişi."""

    def __init__(self, delays):
        super().__init__()
        self.delays = delays          # yazma sırası -> gecikme (sn)
        self.arrivals: list[float] = []

    def write(self, pkt):
        d = self.delays.get(len(self.arrivals))
        if d:
            time.sleep(d)
        n = super().write(pkt)
        self.arrivals.append(time.perf_counter())
        return n


def test_delayed_write_does_not_squeeze_the_next_packet():
    # 3. yazma 5 ms gecikiyor: sadece başlangıçtan ölçülseydi 4. paket dongle'a ondan ~2 ms sonra varırdı
    fake = SlowHid({3: 0.005})
    d = Device(dev=fake, min_gap=0.007)
    for _ in range(8):
        d.write(P.query(P.CMD_MODEL))
    gaps = [b - a for a, b in zip(fake.arrivals, fake.arrivals[1:])]
    assert min(gaps) >= 0.0065, [round(g * 1000, 2) for g in gaps]
    assert d.delayed == 1
    # gecikmesiz yazmalar eski hızda: başlangıçtan başlangıca ~min_gap
    starts = [t for t, _ in fake.writes]
    assert starts[2] - starts[1] < 0.0095


def test_drain_skips_unparseable_reports():
    fake = FakeHid()
    fake._inbox = [[0xFF] * 20, list(MODEL_REPLY)]
    assert [r.cmd for r in Device(dev=fake).drain()] == [P.CMD_MODEL]


def test_worker_streams_paced_frames_from_source():
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.source = FakeSource(n_packets=3)
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.8)
    times = [t for t, p in fake.writes]
    gaps = [b - a for a, b in zip(times, times[1:])]
    assert min(gaps) >= 0.0069                      # klavyenin kaldırabileceğinden sık değil
    starts = frame_starts(fake)
    # 3 paketlik kare 21 ms sürer ama max_fps = 30 sınırı var: kareler ~33 ms arayla, düzenli
    assert 20 <= len(starts) <= 26
    iv = sorted(b - a for a, b in zip(starts, starts[1:]))
    assert abs(iv[len(iv) // 2] - 1 / 30) < 0.003
    # kareler bölünmeden gider: her kare 0..total-1 sırasıyla
    live = [p for t, p in fake.writes if p[1] == P.CMD_LIVE]
    for i in range(0, len(live) - 2, 3):
        assert [p[3] for p in live[i:i + 3]] == [0, 1, 2]


def test_frame_period_holds_longest_frame(monkeypatch):
    """2 ve 5 paketlik kareler karışık: aralık en uzun kareye göre sabit kalır (14/35 ms diye oynamaz)."""
    monkeypatch.setattr(W, "PROBE_EVERY_FRAMES", 10 ** 9)   # sorgu yok: sadece kare aralığı
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource(n_packets=lambda c: 5 if c % 2 == 0 else 2, max_fps=100)
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.8)
    starts = frame_starts(fake)
    iv = sorted(b - a for a, b in zip(starts, starts[1:]))[1:]   # ilk (2 paketlik) aralık hariç
    med = iv[len(iv) // 2]
    assert len(iv) > 10
    assert 5 * w.spacing <= med <= 5 * w.spacing + 0.004    # 5 paket x aralık (+ zamanlayıcı)
    assert iv[1] >= med - 0.003 and iv[-1] <= med + 0.003   # kısa kare sonrası aralık kısalmıyor


def test_period_holds_after_frames_shrink_until_scene_change(monkeypatch):
    """Kareler kısalınca aralık PERIOD_HOLD boyunca uzun kalır (ara ara hızlanıp yeniden yavaşlamasın); sahne değişince
    (reset_pacing) hemen yeni karelere iner."""
    monkeypatch.setattr(W, "PROBE_EVERY_FRAMES", 10 ** 9)   # sorgu yok: sadece kare aralığı
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    src = w.source = FakeSource(n_packets=5, max_fps=100)
    marks = {}

    def shrink():
        src.n = 2
        marks["shrink"] = time.perf_counter()

    def reset():
        w.reset_pacing()
        marks["reset"] = time.perf_counter()

    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.35, between=[(0.3, shrink), (0.35, reset)])
    starts = frame_starts(fake)

    def median_iv(a, b):
        s = [t for t in starts if a <= t <= b]
        iv = sorted(y - x for x, y in zip(s, s[1:]))
        return iv[len(iv) // 2], len(iv)

    held, n1 = median_iv(marks["shrink"] + 0.05, marks["reset"])
    fresh, n2 = median_iv(marks["reset"] + 0.05, starts[-1])
    assert n1 >= 5 and n2 >= 10
    assert 5 * w.spacing <= held <= 5 * w.spacing + 0.004     # kareler 2 paketlik ama aralık 5 paketlik kalır
    assert 2 * w.spacing <= fresh <= 2 * w.spacing + 0.004    # sahne değişti: 2 paket


def test_probe_rides_behind_every_third_frame():
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource(n_packets=3)
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.6)
    kinds = [p[1] for t, p in fake.writes]
    q = [i for i, k in enumerate(kinds) if k == P.CMD_MODEL]
    assert len(q) >= 4 and w.probes >= 4 and w.probes_lost == 0
    for i in q:                                   # sorgu, bir karenin son paketinin hemen arkasında
        assert fake.writes[i - 1][1][1] == P.CMD_LIVE and fake.writes[i - 1][1][3] == 2
    assert all(b - a == 3 * 3 + 1 for a, b in zip(q, q[1:]))   # 3 karede bir (3 x 3 paket + sorgu)


def test_probe_takes_free_slot_and_does_not_slow_frames():
    """5 ve 4 paketlik kareler: sorgu 4 paketlik karenin boş yuvasına girer, aralık 5 paket kalır (6'ya çıkmaz)."""
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource(n_packets=lambda c: 5 if c % 2 == 0 else 4, max_fps=100)
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.8)
    q = [i for i, (t, p) in enumerate(fake.writes) if p[1] == P.CMD_MODEL]
    assert len(q) >= 3 and w.probes_lost == 0
    assert all(fake.writes[i - 1][1][2] == 4 for i in q)        # hep 4 paketlik karenin arkasında
    starts = frame_starts(fake)
    iv = sorted(b - a for a, b in zip(starts, starts[1:]))[1:]
    med = iv[len(iv) // 2]
    assert 5 * w.spacing <= med <= 5 * w.spacing + 0.0015 and iv[-1] <= med + 0.002   # sorgulu kare uzatmıyor


def test_full_frames_still_get_probed():
    """Kareler hep dolu (boş yuva yok): sorgu yine de 2 x PROBE_EVERY_FRAMES karede bir gider."""
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource(n_packets=5, max_fps=100)
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.8)
    q = [i for i, (t, p) in enumerate(fake.writes) if p[1] == P.CMD_MODEL]
    assert len(q) >= 2 and w.probes_lost == 0
    assert all(b - a == 2 * W.PROBE_EVERY_FRAMES * 5 + 1 for a, b in zip(q, q[1:]))


def test_sleeping_keyboard_keeps_spacing_and_wake_is_noticed(monkeypatch):
    """Klavye uykudayken sorgular cevapsız: bu paket kaybı değil, aralık büyümemeli. Uyanınca fark edilmeli."""
    monkeypatch.setattr(W, "PROBE_ASLEEP_EVERY", 0.05)
    monkeypatch.setattr(W, "PROBE_TIMEOUT", 0.04)
    fake = FakeHid(answer=False)
    bus = EventBus()
    seen = []
    bus.subscribe("device.link", lambda t, d: seen.append(dict(d)))
    w = W.DeviceWorker(bus, spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource()
    checks = {}

    def asleep_check():
        checks["asleep"] = (w.awake, w.spacing, w.probes_lost, w.probes)
        fake.answer = True

    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.3, between=[(0.6, asleep_check)])
    awake, spacing, lost, probes = checks["asleep"]
    assert awake is False
    assert spacing == W.SPACING_MIN and lost <= 1   # uykuya geçişteki ilk cevapsız sorgu kayıp sayılabilir, o kadar
    assert w.awake is True and w.spacing == W.SPACING_MIN
    assert [d["awake"] for d in seen] == [False, True]


def test_lost_probes_with_awake_keyboard_widen_spacing(monkeypatch):
    """Sorgu, arkasından 8.5 ms dolmadan paket gelince eziliyor; temiz sorgu cevaplanıyor (klavye uyanık).
    Kareler art arda (boşluksuz). Aralık, sorgular sağ çıkana kadar büyür ve orada durur."""
    monkeypatch.setattr(W, "PROBE_TIMEOUT", 0.04)
    fake = FakeHid(overwrite=0.0085)
    bus = EventBus()
    seen = []
    bus.subscribe("device.link", lambda t, d: seen.append(dict(d)))
    w = W.DeviceWorker(bus, spacing=W.SPACING_MIN)
    w.awake = True
    w.source = FakeSource(n_packets=5, max_fps=100)
    dev = Device(dev=fake, min_gap=w.spacing)
    run_loop(w, dev, 3.0)          # kareler dolu: sorgu 6 karede bir (boş yuva yok), adımlar biraz sürer
    assert w.awake is True
    assert w.probes_lost >= 2
    # 7.5 ms'den başlayıp 8.5 ms'lik gerçek boşluğa en az bir adım büyür (zamanlayıcı geç uyanırsa 8 ms'de durabilir)
    assert 0.008 - 1e-9 <= w.spacing <= 0.0085 + 1e-9 and dev.min_gap == w.spacing
    assert seen[-1]["spacing_ms"] == round(w.spacing * 1000, 2)
    assert w.probes >= w.probes_lost + 3        # sonrasında sorgular sağ çıkıyor (aralık daha büyümedi)


def test_answered_probes_shrink_spacing_to_floor(monkeypatch):
    monkeypatch.setattr(W.LinkMonitor, "SHRINK_AFTER", 2)
    fake = FakeHid(answer=True)
    w = W.DeviceWorker(EventBus(), spacing=0.008)
    w.awake = True
    w.source = FakeSource()
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.8)
    assert w.probes_lost == 0
    assert abs(w.spacing - W.SPACING_MIN) < 1e-9


def test_link_monitor_rules():
    m = W.LinkMonitor(0.008)
    assert not m.result(True)                  # tek kayıp: bekle
    assert m.result(True) and m.spacing == 0.0085 and not m.window   # 40'ta 2: +0.5 ms, pencere sıfır
    for _ in range(5):
        m.result(False)
    m.result(True)
    m.result(True)
    assert m.spacing == 0.009
    m = W.LinkMonitor(0.008)
    for lost in (True, False, True, False):
        m.result(lost)                         # 2. kayıpta zaten +0.5
    assert m.spacing == 0.0085
    m = W.LinkMonitor(0.010)
    for _ in range(W.LinkMonitor.SHRINK_AFTER - 1):
        assert not m.result(False)
    assert m.result(False) and m.spacing == 0.0095
    m = W.LinkMonitor(W.SPACING_MAX)
    m.result(True)
    assert not m.result(True) and m.spacing == W.SPACING_MAX   # üst sınır


def test_link_monitor_settles_where_loss_is_low():
    """Gerçek ölçüme benzer kayıp eğrisi (7 ms %8, 10 ms %1.7, 12 ms %0.3): aralık kaybın düşük olduğu yere oturur,
    en üste kaçmaz ve oradan aşağı da düşmez."""
    import random
    rnd = random.Random(2)

    def p_loss(s):
        return max(0.0, 0.08 - (s - 0.007) * 26) if s < 0.010 else max(0.002, 0.017 - (s - 0.010) * 7)

    m = W.LinkMonitor(0.007)
    seen = []
    for i in range(20000):
        m.result(rnd.random() < p_loss(m.spacing))
        if i > 4000:
            seen.append(m.spacing)
    assert 0.0085 <= min(seen) and max(seen) <= 0.0125
    assert sum(s < 0.009 for s in seen) / len(seen) < 0.02      # kayıplı bölgeye nadiren iner
    lost = sum(p_loss(s) for s in seen) / len(seen)
    assert lost < 0.015


def test_static_frame_is_only_repeated_as_keepalive():
    fake = FakeHid()
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)

    class Static(FakeSource):
        def next_frame(self, now):
            self.calls += 1
            return P.frame_packets([((0, 0, 255), [1, 2, 3])])

    src = Static()
    w.source = src
    run_loop(w, Device(dev=fake, min_gap=w.spacing), 0.62)
    live = [p for t, p in fake.writes if p[1] == P.CMD_LIVE]
    assert src.calls > 10                 # kare her seferinde hesaplanıyor
    assert 3 <= len(live) <= 6            # ama sadece KEEPALIVE (0.15 sn) aralığıyla gönderiliyor


def test_set_floor_moves_link_and_open_device():
    """Akıcılık: paket aralığının alt sınırı değişir, açık bağlantı hemen yeni aralıkla yazar. Kayıp aralığı açar,
    sorunsuz akış yine sınıra indirir (altına değil)."""
    w = W.DeviceWorker(EventBus(), spacing=W.SPACING_MIN)

    class Dev:
        min_gap = W.SPACING_MIN

    w._dev = Dev()
    w.set_floor(0.0055)
    assert w.link.lo == 0.0055 and w.spacing == 0.0055 and w._dev.min_gap == 0.0055
    for _ in range(3):
        w.link.result(True)
    assert w.link.spacing > 0.0055
    for _ in range(W.LinkMonitor.SHRINK_AFTER * 10):
        w.link.result(False)
    assert w.link.spacing == 0.0055
    w.set_floor(0.0085)
    assert w.spacing == 0.0085 and w._dev.min_gap == 0.0085
    w.set_floor(0.001)                                   # saçma değer: güvenli sınıra çekilir
    assert w.spacing == 0.005
