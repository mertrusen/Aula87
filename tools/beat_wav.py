"""Müzik modu testleri için ritimli ses dosyası üretir ve isterse çalar (sadece standart kütüphane + numpy).
python tools/beat_wav.py <çıktı.wav> [saniye] [--play]
"""
import sys
import wave

import numpy as np

out = sys.argv[1]
secs = float(sys.argv[2]) if len(sys.argv) > 2 and not sys.argv[2].startswith("-") else 40
SR = 44100
t = np.arange(int(SR * secs)) / SR
sig = np.zeros_like(t)
bpm = 120
beat = 60 / bpm
for k in range(int(secs / beat)):
    t0 = k * beat
    i0 = int(t0 * SR)
    n = int(0.25 * SR)
    tt = np.arange(n) / SR
    kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
    sig[i0:i0 + n] += kick[: len(sig) - i0] * (1.0 if k % 2 == 0 else 0.7)
    # hi-hat ara vuruşlar
    j0 = int((t0 + beat / 2) * SR)
    m = int(0.05 * SR)
    hat = np.random.default_rng(k).standard_normal(m) * np.exp(-np.arange(m) / SR * 80)
    sig[j0:j0 + m] += hat[: max(0, len(sig) - j0)] * 0.25
# yavaş değişen bir akor (orta frekanslar için)
sig += 0.15 * np.sin(2 * np.pi * 220 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 0.25 * t))
sig = sig / np.abs(sig).max() * 0.5
pcm = (sig * 32767).astype(np.int16)
with wave.open(out, "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(pcm.tobytes())
print(f"{out}: {secs:.0f} sn")
if "--play" in sys.argv:
    import winsound
    winsound.PlaySound(out, winsound.SND_FILENAME)
