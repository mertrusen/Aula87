"""Ses ölçer: hoparlöre giden sesin bant seviyeleri, ses yüksekliği ve bas vuruşları.

AudioMeter tembeldir: ilk read() çağrısında yakalamayı açar, 3 sn kimse okumazsa kapatır. Yani sese tepki veren bir
katman kullanılmıyorsa hiçbir şey çalışmaz (CPU ve bellek maliyeti sıfır).

Seviyeler kendini ayarlar (AGC): kısık sesle de, yüksek sesle de efekt dolu görünür. Bantlar logaritmik (40 Hz ...
16 kHz); tizler müzikte doğal olarak zayıf olduğundan oktav başına +3 dB eğim eklenir.

Önizlemeler (küçük resim, efekt kartları) gerçek sesi değil SyntheticMeter'ı kullanır: 120 bpm'lik, belirli bir
"müzik" (aynı t, aynı kare).
"""
from __future__ import annotations

import logging
import math
import threading
import time
from dataclasses import dataclass

import numpy as np

log = logging.getLogger(__name__)

BANDS = 16
FFT = 2048
LOW_HZ, HIGH_HZ = 40.0, 16000.0
TILT_DB_PER_OCT = 3.0
POLL = 0.01               # yakalama aralığı (sn)
ANALYZE = 1 / 60          # analiz aralığı (sn)
IDLE_STOP = 3.0           # bu kadar okunmazsa yakalama kapanır
RETRY = 5.0               # açılamazsa bu kadar sonra yeniden dene
REOPEN_SILENT = 5.0       # bu kadar sessizlikte varsayılan aygıt değişmiş olabilir: yeniden aç
MIN_REF = 2e-3            # AGC tabanı: sessizlikte gürültü büyütülmesin
REF_FALL = 0.35           # AGC başvurusunun saniyedeki düşüşü (oran, 1 = hiç)
ATTACK, RELEASE = 0.65, 6.0   # bant seviyesi: yükselişte karışım payı, düşüşte saniyede düşüş (seviye/sn)


@dataclass(frozen=True)
class AudioFrame:
    levels: np.ndarray      # [BANDS] 0..1, bastan tize
    energy: float           # genel ses yüksekliği 0..1
    bass: float             # bas (≈40–160 Hz) 0..1
    beats: int              # şimdiye kadar algılanan bas vuruşu sayısı (yeni vuruş: sayı arttı)


SILENT = AudioFrame(np.zeros(BANDS, dtype=np.float32), 0.0, 0.0, 0)


def band_edges(rate: int, n: int = FFT, bands: int = BANDS) -> list[tuple[int, int]]:
    """Her bandın FFT kutu aralığı [a, b) (her bant en az bir kutu)."""
    hz = np.geomspace(LOW_HZ, min(HIGH_HZ, rate / 2 * 0.95), bands + 1)
    bins = np.clip(np.round(hz * n / rate).astype(int), 1, n // 2)
    out = []
    for i in range(bands):
        a = int(bins[i])
        b = max(int(bins[i + 1]), a + 1)
        out.append((a, b))
    return out


_WINDOWS: dict[int, np.ndarray] = {}


def analyze(samples: np.ndarray, rate: int) -> np.ndarray:
    """Son FFT örneğinin bant büyüklükleri (eğim düzeltmeli, ham ölçek)."""
    n = len(samples)
    win = _WINDOWS.get(n)
    if win is None:
        win = _WINDOWS[n] = np.hanning(n).astype(np.float32)
    spec = np.abs(np.fft.rfft(samples * win)) * (2.0 / win.sum())
    out = np.empty(BANDS, dtype=np.float32)
    for i, (a, b) in enumerate(band_edges(rate, n)):
        out[i] = math.sqrt(float(np.mean(spec[a:b] ** 2)))
    centers = np.geomspace(LOW_HZ, min(HIGH_HZ, rate / 2 * 0.95), BANDS + 1)
    centers = np.sqrt(centers[:-1] * centers[1:])
    tilt = (centers / 1000.0) ** (TILT_DB_PER_OCT / 6.02)
    return (out * tilt).astype(np.float32)


class Levels:
    """Ham bant büyüklüklerinden 0..1 seviyeler: AGC, hızlı yükseliş / yumuşak düşüş, bas vuruşu algılama."""

    def __init__(self):
        self.ref = MIN_REF
        self.levels = np.zeros(BANDS, dtype=np.float32)
        self.energy = 0.0
        self.bass = 0.0
        self.beats = 0
        self._bass_avg = 0.0
        self._last_beat = -1.0

    def push(self, mags: np.ndarray, dt: float, now: float) -> None:
        peak = float(mags.max()) if len(mags) else 0.0
        self.ref = max(MIN_REF, peak, self.ref * REF_FALL ** dt)
        target = np.clip(mags / np.float32(self.ref), 0.0, 1.0) ** np.float32(0.7)
        up = target > self.levels
        fall = np.maximum(self.levels - np.float32(RELEASE * dt), target)
        self.levels = np.where(up, self.levels + (target - self.levels) * np.float32(ATTACK), fall).astype(np.float32)
        self.energy = float(np.sqrt(np.mean(self.levels ** 2)))
        bass = float(self.levels[:3].mean())
        self.bass = bass
        # vuruş: bas, son yarım saniyenin ortalamasından belirgin yüksek ve öncekinden en az 0,22 sn sonra
        self._bass_avg += (bass - self._bass_avg) * min(1.0, dt / 0.5)
        if bass > 0.35 and bass > self._bass_avg * 1.35 and now - self._last_beat > 0.22:
            self.beats += 1
            self._last_beat = now

    def frame(self) -> AudioFrame:
        return AudioFrame(self.levels.copy(), self.energy, self.bass, self.beats)


class AudioMeter:
    """Gerçek ses (WASAPI loopback). Her yerden read() ile okunur; yakalama kendi thread'inde."""

    def __init__(self, opener=None):
        self._opener = opener            # testler için: () -> {read(), close(), rate}
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._frame = SILENT
        self._last_read = 0.0
        self._retry_at = 0.0
        self.error: str | None = None

    @property
    def running(self) -> bool:
        t = self._thread
        return t is not None and t.is_alive()

    def read(self, t: float | None = None) -> AudioFrame:
        now = time.monotonic()
        self._last_read = now
        if not self.running and now >= self._retry_at:
            with self._lock:
                if not self.running:
                    self._thread = threading.Thread(target=self._run, name="audio", daemon=True)
                    self._thread.start()
        return self._frame

    def _open(self):
        if self._opener is not None:
            return self._opener()
        from .wasapi import Loopback
        return Loopback()

    def _run(self) -> None:
        try:
            src = self._open()
        except Exception as e:
            self.error = str(e)
            self._retry_at = time.monotonic() + RETRY
            log.warning("ses yakalanamadı: %s", e)
            return
        self.error = None
        log.info("ses yakalama açıldı (%s Hz)", getattr(src, "rate", "?"))
        rate = int(getattr(src, "rate", 48000))
        ring = np.zeros(FFT, dtype=np.float32)
        lv = Levels()
        last = time.monotonic()
        heard = last
        try:
            while True:
                now = time.monotonic()
                if now - self._last_read > IDLE_STOP:
                    break
                chunk = src.read()
                if len(chunk):
                    heard = now
                    if len(chunk) >= FFT:
                        ring[:] = chunk[-FFT:]
                    else:
                        ring = np.roll(ring, -len(chunk))
                        ring[-len(chunk):] = chunk
                elif now - heard > 0.1:
                    ring[:] = 0.0                   # ses çalmıyor: Windows paket göndermiyor
                if now - heard > REOPEN_SILENT and self._opener is None:
                    # uzun sessizlik: kullanıcı başka hoparlöre geçmiş olabilir, varsayılan aygıtla yeniden aç
                    src.close()
                    src = self._open()
                    rate = int(getattr(src, "rate", rate))
                    heard = now
                if now - last >= ANALYZE:
                    lv.push(analyze(ring, rate), now - last, now)
                    last = now
                    self._frame = lv.frame()
                time.sleep(POLL)
        except Exception as e:
            self.error = str(e)
            self._retry_at = time.monotonic() + 1.0
            log.warning("ses yakalama durdu: %s", e)
        finally:
            try:
                src.close()
            except Exception:
                pass
            self._frame = SILENT
            log.info("ses yakalama kapandı")


class SyntheticMeter:
    """Önizleme için belirli bir "müzik": 120 bpm bas vuruşu, ara sesler, sekizlik zil. Aynı t -> aynı kare."""

    BPM = 120.0

    def read(self, t: float | None = None) -> AudioFrame:
        t = float(t or 0.0)
        beat = t * self.BPM / 60.0
        k = math.floor(beat)
        ph = beat - k
        kick = math.exp(-ph * 6.0)
        hat = math.exp(-((beat * 2) % 1.0) * 10.0)
        x = np.linspace(0.0, 1.0, BANDS, dtype=np.float32)
        # yavaşça kayan orta bölge (melodi) + vuruşta bas, sekizlikte tiz
        mid = 0.45 + 0.25 * np.sin(2 * np.pi * (x * 1.7 - t * 0.35)) * np.sin(2 * np.pi * (x * 0.6 + t * 0.21))
        lv = (np.exp(-x * 7.0) * kick * 0.95 + np.exp(-((x - 0.5) / 0.28) ** 2) * mid
              + np.exp(-((x - 0.9) / 0.12) ** 2) * hat * 0.6)
        lv = np.clip(lv, 0.0, 1.0).astype(np.float32)
        return AudioFrame(lv, float(np.sqrt(np.mean(lv ** 2))), float(lv[:3].mean()), int(k))
