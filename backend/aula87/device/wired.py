"""Kablolu bağlantı (USB kablosu). Klavye kabloyla bağlanınca alıcıdan ayrı bir cihaz olarak görünür: VID 258A
PID 010C (Sinowealth), protokolü de alıcınınkinden farklı.

Kaynak: OpenRGB MR 3062 ("Sinowealth 010C", AULA F99/F75 kablolu). F87'de doğrulanma durumu: PROTOCOL.md.
- Kanal: interface 1, usage page 0xFF00, usage 0x0001. Feature report, report ID 0x06, 520 byte (ID dahil).
- Tanıma (salt okuma): `06 82 01 00 01 00 06` gönderilir, aynı rapor geri okunur. [8..13] = Psd (resmi uygulamanın
  KB.ini'sindeki `Psd` satırı), [13] = model ID.
- Tuş tuş renk: [1]=0x08 [4]=0x01 [6..7]=0x017A (378 = 126 LED × 3), renk [8 + 3·LED] = R G B. Bütün klavye tek
  raporda: renk sınırı yok, paket kaybı yok. Rapor kesilince klavye kendi efektine dönmüyor, tuşlar sönük kalıyor:
  ayar bloğu aynen yeniden yazılınca döner (`HardwareEffects.resume`, PROTOCOL.md).
- Kalıcı bloklar (resmi uygulamanın kablolu USB kaydı, 2026-12-08): tuş haritası, makro, ayar ve renk blokları
  alıcıdakiyle byte byte aynı, yalnız zarf farklı. Bütün blok tek raporda: [1] kablolu komut, [4] 0x01, [6..7] veri
  uzunluğu (küçük uçlu), veri [8]'den, gerisi sıfır. Alıcının komutu -> kablonun komutu: 0x01 tuş haritası -> 0x03,
  0x03 makro -> 0x05, 0x04 ayar yazma -> 0x04, 0x09 renk bloğu -> 0x0A. Ayar okuma 0x84 (alıcıda 0x44): rapor
  gönderilir, cevap aynı rapordan okunur ([8..135] blok). Onay yok (resmi uygulama da beklemiyor).
- Kablolu karşılığı görülmeyenler (Kendi deseni 0x02, FN1/FN2 katmanları) gönderilmez: Unsupported.

Güvenlik: aynı VID/PID başka klavyelerde de kullanılıyor, yanlış rapor Sinowealth klavyeleri bozabilir ya da
yükleyici moduna sokabilir. Bu yüzden cihaza bir şey göndermeden önce rapor biçimi okunur (feature raporu 520 byte
ve ID 6 olmalı); tanıma cevabındaki model F87 ailesinden değilse başka hiçbir şey gönderilmez.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import time
from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np

from .models import MODELS
from .transport import sleep_until

log = logging.getLogger(__name__)

VID, PID = 0x258A, 0x010C
INTERFACE = 1
USAGE_PAGE, USAGE = 0xFF00, 0x0001
REPORT_ID = 0x06
REPORT_LEN = 520
CMD_READ = 0x82
CMD_LEDS = 0x08
LED_SLOTS = 126            # [6..7] uzunluk alanı: 126 × 3 = 378 byte
DATA_OFFSET = 8
PSD = slice(8, 14)            # tanıma cevabında Psd; son byte'ı model ID (models.MODELS: yalnız bunlara yazılır)
BLOCK_CMDS = {0x01: 0x03, 0x03: 0x05, 0x04: 0x04, 0x09: 0x0A}     # alıcının blok komutu -> kablonun
CMD_SETTINGS_READ = 0x84
SETTINGS_LEN = 128
MAX_BLOCK = REPORT_LEN - 8         # 512: tuş haritası ve renk bloğu tam bu boyda
SEND_GAP = 0.001           # OpenRGB her rapordan sonra 1 ms bekliyor
REPLY_WAIT = 0.01          # tanıma sorusundan sonra cevap raporunu okumadan önce


class Unsupported(RuntimeError):
    """Bu bağlantıda karşılığı olmayan işlem (ör. kablolu modda donanım efekti yazma). Bağlantı hatası değil."""


# ---- raporlar (saf kod) -------------------------------------------------------------------------------
def probe_report() -> bytes:
    r = bytearray(REPORT_LEN)
    r[:7] = bytes((REPORT_ID, CMD_READ, 0x01, 0x00, 0x01, 0x00, 0x06))
    return bytes(r)


def parse_probe(reply: Sequence[int] | None) -> bytes | None:
    """Tanıma cevabından Psd (6 byte). Cevap bu soruya değilse None."""
    if not reply:
        return None
    r = bytes(reply)
    if len(r) < PSD.stop or r[0] != REPORT_ID or r[1] != CMD_READ:
        return None
    return r[PSD]


def block_report(cmd: int, data: bytes) -> bytes:
    """Alıcının blok komutuyla (0x01, 0x03, 0x04, 0x09) verilen bloğun kablolu raporu."""
    wcmd = BLOCK_CMDS.get(cmd)
    if wcmd is None:
        raise Unsupported(f"0x{cmd:02X} bloğunun kablolu karşılığı bilinmiyor")
    if len(data) > MAX_BLOCK:
        raise ValueError(f"blok {len(data)} byte, kabloda en çok {MAX_BLOCK}")
    r = bytearray(REPORT_LEN)
    r[:DATA_OFFSET] = bytes((REPORT_ID, wcmd, 0x00, 0x00, 0x01, 0x00, len(data) & 0xFF, len(data) >> 8))
    r[DATA_OFFSET:DATA_OFFSET + len(data)] = data
    return bytes(r)


def settings_read_report() -> bytes:
    r = bytearray(REPORT_LEN)
    r[:DATA_OFFSET] = bytes((REPORT_ID, CMD_SETTINGS_READ, 0x00, 0x00, 0x01, 0x00, SETTINGS_LEN, 0x00))
    return bytes(r)


def parse_settings(reply: Sequence[int] | None) -> bytes | None:
    """Ayar okuma cevabından 128 byte'lık blok. Cevap bu soruya değilse None."""
    if not reply:
        return None
    r = bytes(reply)
    if len(r) < DATA_OFFSET + SETTINGS_LEN or r[0] != REPORT_ID or r[1] != CMD_SETTINGS_READ:
        return None
    return r[DATA_OFFSET:DATA_OFFSET + SETTINGS_LEN]


def _header() -> np.ndarray:
    r = np.zeros(REPORT_LEN, dtype=np.uint8)
    n = LED_SLOTS * 3
    r[0], r[1], r[4], r[6], r[7] = REPORT_ID, CMD_LEDS, 0x01, n & 0xFF, n >> 8
    return r


def direct_report(colors: Mapping[int, Sequence[int]]) -> bytes:
    """LED -> (R, G, B): bütün klavyenin anlık karesi. Verilmeyen LED'ler söner."""
    r = _header()
    for led, rgb in colors.items():
        if not 0 <= led < LED_SLOTS:
            raise ValueError(f"LED {led}, 0-{LED_SLOTS - 1} olmalı")
        r[DATA_OFFSET + 3 * led:DATA_OFFSET + 3 * led + 3] = rgb
    return r.tobytes()


class ReportBuilder:
    """Motor için hızlı yol: tuş sırasındaki uint8 [N,3] kareden rapor (tuş -> LED eşlemesi bir kez kurulur)."""

    def __init__(self, leds: Sequence[int]):
        leds = np.asarray(leds, dtype=np.intp)
        if len(leds) and (leds.min() < 0 or leds.max() >= LED_SLOTS):
            raise ValueError(f"LED numaraları 0-{LED_SLOTS - 1} olmalı")
        self._idx = DATA_OFFSET + 3 * leds[:, None] + np.arange(3)
        self._base = _header()

    def __call__(self, u8: np.ndarray) -> bytes:
        r = self._base.copy()
        r[self._idx] = u8
        return r.tobytes()


# ---- cihazı bulma (salt okuma) -------------------------------------------------------------------------
@dataclass(frozen=True)
class Caps:
    input: int
    output: int
    feature: int
    feature_ids: frozenset[int]

    @property
    def ok(self) -> bool:
        """Bu protokolün raporu: feature 520 byte, ID 6."""
        return self.feature == REPORT_LEN and REPORT_ID in self.feature_ids


def candidates() -> list[dict]:
    """Takılı kablolu klavyelerin komut kanalları (hidapi enumerate kaydı). Cihaz yokken ~0.5 ms."""
    import hid
    return [d for d in hid.enumerate(VID, PID)
            if d["interface_number"] == INTERFACE and d["usage_page"] == USAGE_PAGE and d["usage"] == USAGE]


if sys.platform == "win32":
    from ctypes import wintypes as _W

    class _HIDP_CAPS(ctypes.Structure):
        _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort),
                    ("InputReportByteLength", ctypes.c_ushort), ("OutputReportByteLength", ctypes.c_ushort),
                    ("FeatureReportByteLength", ctypes.c_ushort), ("Reserved", ctypes.c_ushort * 17),
                    ("NumberLinkCollectionNodes", ctypes.c_ushort),
                    ("NumberInputButtonCaps", ctypes.c_ushort), ("NumberInputValueCaps", ctypes.c_ushort),
                    ("NumberInputDataIndices", ctypes.c_ushort),
                    ("NumberOutputButtonCaps", ctypes.c_ushort), ("NumberOutputValueCaps", ctypes.c_ushort),
                    ("NumberOutputDataIndices", ctypes.c_ushort),
                    ("NumberFeatureButtonCaps", ctypes.c_ushort), ("NumberFeatureValueCaps", ctypes.c_ushort),
                    ("NumberFeatureDataIndices", ctypes.c_ushort)]

    _CAPS_SIZE = 72                 # HIDP_BUTTON_CAPS ve HIDP_VALUE_CAPS: ikisi de 72 byte, ReportID 2. byte'ta
    _HIDP_FEATURE = 2
    _HIDP_OK = 0x00110000
    _OPEN_EXISTING = 3
    _SHARE = 0x1 | 0x2              # FILE_SHARE_READ | FILE_SHARE_WRITE
    _INVALID = _W.HANDLE(-1).value

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _hid = ctypes.WinDLL("hid")
    _k32.CreateFileW.argtypes = [_W.LPCWSTR, _W.DWORD, _W.DWORD, ctypes.c_void_p, _W.DWORD, _W.DWORD, _W.HANDLE]
    _k32.CreateFileW.restype = _W.HANDLE
    _k32.CloseHandle.argtypes = [_W.HANDLE]
    _hid.HidD_GetPreparsedData.argtypes = [_W.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
    _hid.HidD_GetPreparsedData.restype = _W.BOOLEAN
    _hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    _hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_HIDP_CAPS)]
    _hid.HidP_GetCaps.restype = ctypes.c_long
    for _fn in (_hid.HidP_GetButtonCaps, _hid.HidP_GetValueCaps):
        _fn.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(ctypes.c_ushort), ctypes.c_void_p]
        _fn.restype = ctypes.c_long


def report_caps(path: bytes | str) -> Caps | None:
    """Koleksiyonun rapor uzunlukları ve feature report ID'leri. Cihazı erişim hakkı istemeden açar, hiçbir şey
    göndermez (Windows HID API: HidP_GetCaps). Okunamazsa None."""
    if sys.platform != "win32":
        return None
    name = path.decode() if isinstance(path, bytes) else path
    h = _k32.CreateFileW(name, 0, _SHARE, None, _OPEN_EXISTING, 0, None)
    if not h or h == _INVALID:
        return None
    try:
        pp = ctypes.c_void_p()
        if not _hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
            return None
        try:
            caps = _HIDP_CAPS()
            if _hid.HidP_GetCaps(pp, ctypes.byref(caps)) != _HIDP_OK:
                return None
            ids: set[int] = set()
            for fn, n in ((_hid.HidP_GetButtonCaps, caps.NumberFeatureButtonCaps),
                          (_hid.HidP_GetValueCaps, caps.NumberFeatureValueCaps)):
                if not n:
                    continue
                buf = (ctypes.c_ubyte * (_CAPS_SIZE * n))()
                got = ctypes.c_ushort(n)
                if fn(_HIDP_FEATURE, buf, ctypes.byref(got), pp) == _HIDP_OK:
                    ids.update(buf[_CAPS_SIZE * i + 2] for i in range(got.value))
            return Caps(caps.InputReportByteLength, caps.OutputReportByteLength, caps.FeatureReportByteLength,
                        frozenset(ids))
        finally:
            _hid.HidD_FreePreparsedData(pp)
    finally:
        _k32.CloseHandle(h)


def open_verified() -> tuple["WiredDevice", bytes] | None:
    """Araçlar için: takılı kablolu F87'yi açar. Önce rapor biçimi okunur (salt okuma), sonra yalnız tanıma sorusu
    gider; model F87 ailesinden değilse kapatılır. (cihaz, Psd) ya da None."""
    for d in candidates():
        caps = report_caps(d["path"])
        if not caps or not caps.ok:
            continue
        dev = WiredDevice(d["path"])
        try:
            psd = dev.psd()
        except OSError:
            dev.close()
            continue
        if psd[5] in MODELS:
            return dev, psd
        dev.close()
    return None


# ---- cihaz ---------------------------------------------------------------------------------------------
class WiredDevice:
    """Kablolu klavyenin komut kanalı. DeviceWorker'ın alıcı için kullandığı Device ile aynı yüzü taşır; karşılığı
    olmayan işlemler (alıcı paketleri, Kendi deseni, FN katmanları) Unsupported verir.

    dev: testlerde sahte hidapi nesnesi verilebilir.
    """
    kind = "wired"

    def __init__(self, path: bytes | None = None, dev=None):
        if dev is None:
            import hid
            dev = hid.device()
            dev.open_path(path)
            dev.set_nonblocking(1)
        self.dev = dev
        self.path = path
        self.min_gap = SEND_GAP
        self._last_write = 0.0
        self.send_time = 0.0              # son raporun gönderilme süresi (ölçüm)
        self.writes = 0
        self.delayed = 0

    @property
    def last_write(self) -> float:
        return self._last_write

    def close(self) -> None:
        self.dev.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _send(self, report: bytes | Sequence[int]) -> None:
        if len(report) != REPORT_LEN or report[0] != REPORT_ID:
            raise ValueError("kablolu rapor 520 byte olmalı ve 0x06 ile başlamalı")
        if self.min_gap > 0:
            sleep_until(self._last_write + self.min_gap)
        start = time.perf_counter()
        n = self.dev.send_feature_report(bytes(report))
        self._last_write = start
        self.send_time = time.perf_counter() - start
        self.writes += 1
        if n is None or n < 0:
            raise IOError(f"rapor gönderilemedi ({n})")

    def psd(self) -> bytes:
        """Tanıma sorusu (salt okuma). Cevap gelmezse IOError."""
        self._send(probe_report())
        for _ in range(3):
            time.sleep(REPLY_WAIT)
            psd = parse_probe(self.dev.get_feature_report(REPORT_ID, REPORT_LEN))
            if psd is not None:
                return psd
        raise IOError("kablolu klavye tanıma sorusuna cevap vermedi")

    def model_id(self) -> int | None:
        return self.psd()[5]

    def send_frame(self, reports: list) -> float:
        """Raporları sırayla gönderir. İlk gönderimin anını döndürür."""
        first = None
        for r in reports:
            self._send(r)
            if first is None:
                first = self._last_write
        return first if first is not None else time.perf_counter()

    def drain(self) -> list:
        return []

    def write(self, pkt) -> None:
        raise Unsupported("alıcı paketleri kablolu bağlantıda gönderilmez")

    def read_settings(self) -> bytes:
        """Ayar bloğu (128 byte). Cevap gelmezse IOError."""
        self._send(settings_read_report())
        for _ in range(3):
            time.sleep(REPLY_WAIT)
            data = parse_settings(self.dev.get_feature_report(REPORT_ID, REPORT_LEN))
            if data is not None:
                return data
        raise IOError("kablolu klavye ayar bloğunu göndermedi")

    def write_block(self, cmd: int, data: bytes, retries: int = 1, mode: int = 0) -> None:
        """Alıcının blok komutuyla yazma (aynı blok, kablolu zarf). Onay yok: rapor gittiyse yazılmıştır."""
        if mode:
            raise Unsupported("kabloda yalnız Default katman yazılır (FN katmanlarının kablolu biçimi görülmedi)")
        self._send(block_report(cmd, data))
