"""Dongle'ı bulup komut kanalını açar. HID'ye dokunan tek yer (M1'de DeviceWorker bunu kullanır)."""
from __future__ import annotations

import time
from collections import deque

import hid

from . import protocol as P

VID, PID = 0x3554, 0xFA09
USAGE_PAGE = 0xFF02

# Klavye gelen paketleri tek tek, ~6 ms'de bir işliyor. Daha sık gelen paket bir öncekinin üstüne yazılıp kayboluyor
# (tools/loss_probe2.py: 5 ms'de %20, 5.5 ms'de %5.6, 6 ms ve üstünde %0 kayıp). Resmi uygulama 12 ms kullanıyor.
# Bütün yazmalar (kare, sorgu, blok) bu aralığa uyar; aralık başlangıçtan başlangıca ölçülür, ayrıca bitişten de
# (bkz. Device.write). 7.5 ms: sleep_until geç uyanırken "7 ms" gerçekte ~7.9 ms'ydi ve kayıpsızdı; tam zamanında
# uyanınca 7 ms'de %3-5 kayıp ölçüldü (2026-12-04, ağır akış). 7.5 ayar = gerçekte ~8 ms (USB çerçevesi beklemesiyle).
MIN_GAP = 0.0075
PURE_WINDOW = 32          # gecikmesiz yazma süresi: son bu kadar yazmanın en kısası


# time.sleep (Python 3.11+, Windows'ta yüksek çözünürlüklü zamanlayıcı) her beklemede ~0.5-1 ms geç uyanıyor: 7 ms'lik
# paket aralığında ~%10 boşa süre (ölçülen paket süresi 8 ms ayarda 8.9 ms'ydi). O kadar erken kalkılır, kalan kısa
# süre döngüyle beklenir. Pay ölçülen geç kalmaya göre ayarlanır; döngü genelde 0.3 ms'yi geçmez.
_early = 0.0008
EARLY_MARGIN = 0.00015


def sleep_until(t: float) -> None:
    """perf_counter zamanına kadar bekler: time.sleep'in geç kalma payı kadar erken kalkar, kalanı döngüyle bekler."""
    global _early
    d = t - time.perf_counter() - _early - EARLY_MARGIN
    if d > 0:
        t0 = time.perf_counter()
        time.sleep(d)
        late = time.perf_counter() - t0 - d
        _early += 0.05 * (min(max(late, 0.0), 0.002) - _early)
    while time.perf_counter() < t:
        pass


class NotFound(RuntimeError):
    pass


def find_path() -> bytes:
    for d in hid.enumerate(VID, PID):
        if d["usage_page"] == USAGE_PAGE:
            return d["path"]
    raise NotFound(f"{VID:04X}:{PID:04X} komut kanalı (0x{USAGE_PAGE:04X}) bulunamadı")


class Device:
    """İnce sarmalayıcı: yaz (aralıklı), oku, blok yaz (echo bekleyerek), ayar oku.

    min_gap: iki paketin dongle'a varışları arasındaki en kısa süre (sn), bkz. write. 0 = sınırsız (sadece ölçüm
    araçları için).
    dev: testlerde sahte hidapi nesnesi verilebilir.
    """
    kind = "dongle"

    def __init__(self, path: bytes | None = None, min_gap: float = MIN_GAP, dev=None):
        if dev is None:
            dev = hid.device()
            dev.open_path(path or find_path())
            # hidapi'de read(n, 0) "sonsuza kadar bekle" demek; nonblocking modda anında döner.
            # read(n, >0) zaman aşımını her iki modda da uygular.
            dev.set_nonblocking(1)
        self.dev = dev
        self.min_gap = min_gap
        self._last_write = 0.0            # son yazmanın başladığı an
        self._last_done = 0.0             # son yazmanın bittiği an (paket dongle'da)
        self._durations: deque[float] = deque(maxlen=PURE_WINDOW)
        self._pure = 0.0                  # gecikmesiz yazma süresi
        self.writes = 0
        self.delayed = 0                  # gecikmiş yazma yüzünden ayrıca beklenen yazmalar

    @property
    def last_write(self) -> float:
        """Son yazmanın başladığı an (perf_counter)."""
        return self._last_write

    def close(self) -> None:
        self.dev.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def write(self, pkt: list[int]) -> None:
        """Paketler arasında en az min_gap. Aralık iki yerden ölçülür:
        - önceki yazmanın başından: min_gap,
        - bitişinden: min_gap - gecikmesiz yazma süresi.
        Normalde ikisi aynı ana düşer. Ama yazma gecikirse (thread zaman damgasından sonra GIL'i ya da işlemciyi
        kaybetti; paket dongle'a geç vardı) sadece başlangıçtan ölçmek sonraki paketi ona çok yaklaştırır ve klavye
        öncekini kaybeder. Arayüz açılırken ölçüldü: başsız demoda kayıp %0, pencere açılışında aralık 14 ms'ye çıktı.
        """
        if self.min_gap > 0:
            by_start = self._last_write + self.min_gap
            by_done = self._last_done + self.min_gap - self._pure
            if by_done > by_start + 0.0005:
                self.delayed += 1
            sleep_until(max(by_start, by_done))
        start = time.perf_counter()
        n = self.dev.write(pkt)
        done = time.perf_counter()
        self._last_write, self._last_done = start, done
        self._durations.append(done - start)
        self._pure = min(self._durations)
        self.writes += 1
        if n is None or n <= 0:
            raise IOError(f"yazma başarısız ({n})")

    def read(self, timeout_ms: int = 50) -> P.Reply | None:
        r = self.dev.read(64, timeout_ms)
        return P.parse(r) if r else None

    def drain(self) -> list[P.Reply]:
        """Bekleyen bütün raporları okur; çözülemeyenleri atlar (aramayı kesmez)."""
        out = []
        for _ in range(256):
            raw = self.dev.read(64, 0)
            if not raw:
                break
            r = P.parse(raw)
            if r is not None:
                out.append(r)
        return out

    def wait_for(self, cmd: int, index: int | None = None, timeout: float = 0.5) -> P.Reply | None:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r = self.read(20)
            if r and r.cmd == cmd and (index is None or r.index == index):
                return r
        return None

    def model_id(self) -> int | None:
        self.write(P.query(P.CMD_MODEL))
        r = self.wait_for(P.CMD_MODEL)
        return P.model_id(r) if r else None

    def read_settings(self) -> bytes:
        self.write(P.query(P.CMD_SETTINGS_READ))
        parts: dict[int, bytes] = {}
        total = None
        end = time.monotonic() + 1.0
        while time.monotonic() < end and (total is None or len(parts) < total):
            r = self.read(20)
            if r and r.cmd == P.CMD_SETTINGS_READ:
                total = r.total
                parts[r.index] = r.payload
        if total is None:
            raise IOError("ayar bloğu okunamadı")
        return P.assemble(parts, total)

    def write_block(self, cmd: int, data: bytes, retries: int = 1, mode: int = 0) -> None:
        for p in P.block_packets(cmd, data, mode):
            for attempt in range(retries + 1):
                self.write(p)
                if self.wait_for(cmd, p[3]):
                    break
            else:
                raise IOError(f"0x{cmd:02X} paket {p[3]}: onay gelmedi")

    def send_frame(self, packets: list[list[int]]) -> float:
        """Paketleri aralıkla yazar. İlk yazmanın anını döndürür (son yazmanınki: last_write)."""
        first = None
        for p in packets:
            self.write(p)
            if first is None:
                first = self._last_write
        return first if first is not None else time.perf_counter()
