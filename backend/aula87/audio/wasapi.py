"""WASAPI loopback: varsayılan hoparlöre giden sesi okur (ctypes ile COM, ek paket yok).

Mikrofon değil, bilgisayarın çaldığı ses (müzik, video). Paylaşımlı mod: başka programları etkilemez, sesi
değiştirmez. Ses çalmıyorken Windows paket göndermez; okuyan taraf bunu sessizlik sayar.
"""
from __future__ import annotations

import ctypes
import uuid
from ctypes import wintypes as W

import numpy as np

CLSCTX_ALL = 23
COINIT_MULTITHREADED = 0
E_RENDER, E_CONSOLE = 0, 0
SHAREMODE_SHARED = 0
STREAMFLAGS_LOOPBACK = 0x00020000
BUFFERFLAGS_SILENT = 0x2
BUFFER_100NS = 1_000_000            # 100 ms paylaşımlı arabellek
WAVE_FORMAT_PCM, WAVE_FORMAT_FLOAT, WAVE_FORMAT_EXTENSIBLE = 1, 3, 0xFFFE
SUBTYPE_FLOAT = uuid.UUID("00000003-0000-0010-8000-00aa00389b71")
SUBTYPE_PCM = uuid.UUID("00000001-0000-0010-8000-00aa00389b71")


class GUID(ctypes.Structure):
    _fields_ = [("Data1", W.DWORD), ("Data2", W.WORD), ("Data3", W.WORD), ("Data4", ctypes.c_ubyte * 8)]

    @classmethod
    def of(cls, text: str) -> "GUID":
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


CLSID_MMDeviceEnumerator = GUID.of("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = GUID.of("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IAudioClient = GUID.of("1CB9AD4C-DBFA-4C32-B178-C2F568A703B2")
IID_IAudioCaptureClient = GUID.of("C8ADBD64-E71E-48A0-A4DE-185C395CD317")


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [("wFormatTag", W.WORD), ("nChannels", W.WORD), ("nSamplesPerSec", W.DWORD),
                ("nAvgBytesPerSec", W.DWORD), ("nBlockAlign", W.WORD), ("wBitsPerSample", W.WORD),
                ("cbSize", W.WORD)]


class Com:
    """Bir COM arayüz işaretçisi: vtable sırasıyla yöntem çağrısı. HRESULT hatası OSError olur."""

    def __init__(self, ptr: ctypes.c_void_p):
        self.ptr = ptr

    def call(self, index: int, argtypes: tuple, *args):
        vtbl = ctypes.cast(self.ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        fn = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)(vtbl[index])
        return fn(self.ptr, *args)

    def release(self) -> None:
        if self.ptr:
            vtbl = ctypes.cast(self.ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            ctypes.WINFUNCTYPE(W.ULONG, ctypes.c_void_p)(vtbl[2])(self.ptr)
            self.ptr = None


class Loopback:
    """Açıkken read() son gelen sesi tek kanal (float32, -1..1) olarak verir. Kapatmak için close()."""

    def __init__(self):
        self._ole = ctypes.windll.ole32
        hr = self._ole.CoInitializeEx(None, COINIT_MULTITHREADED)
        self._uninit = hr in (0, 1)              # S_OK, S_FALSE: bu thread'de bizim açtığımız
        self._objs: list[Com] = []
        try:
            self._open()
        except Exception:
            self.close()
            raise

    def _open(self) -> None:
        ole = self._ole
        p = ctypes.c_void_p()
        hr = ole.CoCreateInstance(ctypes.byref(CLSID_MMDeviceEnumerator), None, CLSCTX_ALL,
                                  ctypes.byref(IID_IMMDeviceEnumerator), ctypes.byref(p))
        if hr != 0:
            raise OSError(f"ses aygıtları okunamadı (0x{hr & 0xFFFFFFFF:08X})")
        enum = self._keep(p)
        dev_p = ctypes.c_void_p()
        # IMMDeviceEnumerator::GetDefaultAudioEndpoint (4)
        enum.call(4, (ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)), E_RENDER, E_CONSOLE,
                  ctypes.byref(dev_p))
        dev = self._keep(dev_p)
        client_p = ctypes.c_void_p()
        # IMMDevice::Activate (3)
        dev.call(3, (ctypes.POINTER(GUID), W.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)),
                 ctypes.byref(IID_IAudioClient), CLSCTX_ALL, None, ctypes.byref(client_p))
        self._client = client = self._keep(client_p)
        fmt_p = ctypes.POINTER(WAVEFORMATEX)()
        # IAudioClient::GetMixFormat (8)
        client.call(8, (ctypes.POINTER(ctypes.POINTER(WAVEFORMATEX)),), ctypes.byref(fmt_p))
        try:
            fmt = fmt_p.contents
            self.rate = int(fmt.nSamplesPerSec)
            self.channels = int(fmt.nChannels)
            self._block = int(fmt.nBlockAlign)
            bits = int(fmt.wBitsPerSample)
            tag = int(fmt.wFormatTag)
            if tag == WAVE_FORMAT_EXTENSIBLE and fmt.cbSize >= 22:
                raw = ctypes.string_at(ctypes.addressof(fmt) + 24, 16)
                sub = uuid.UUID(bytes_le=raw)
                tag = WAVE_FORMAT_FLOAT if sub == SUBTYPE_FLOAT else WAVE_FORMAT_PCM if sub == SUBTYPE_PCM else 0
            if tag == WAVE_FORMAT_FLOAT and bits == 32:
                self._dtype, self._scale = np.float32, 1.0
            elif tag == WAVE_FORMAT_PCM and bits == 16:
                self._dtype, self._scale = np.int16, 1 / 32768
            elif tag == WAVE_FORMAT_PCM and bits == 32:
                self._dtype, self._scale = np.int32, 1 / 2147483648
            else:
                raise OSError(f"desteklenmeyen ses biçimi (etiket {tag}, {bits} bit)")
            # IAudioClient::Initialize (3)
            client.call(3, (ctypes.c_int, W.DWORD, ctypes.c_longlong, ctypes.c_longlong, ctypes.POINTER(WAVEFORMATEX),
                            ctypes.c_void_p),
                        SHAREMODE_SHARED, STREAMFLAGS_LOOPBACK, BUFFER_100NS, 0, fmt_p, None)
        finally:
            ole.CoTaskMemFree(fmt_p)
        cap_p = ctypes.c_void_p()
        # IAudioClient::GetService (14)
        client.call(14, (ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)), ctypes.byref(IID_IAudioCaptureClient),
                    ctypes.byref(cap_p))
        self._capture = self._keep(cap_p)
        client.call(10, ())                       # IAudioClient::Start (10)
        self._started = True

    def _keep(self, p: ctypes.c_void_p) -> Com:
        obj = Com(p)
        self._objs.append(obj)
        return obj

    def read(self) -> np.ndarray:
        """Bekleyen bütün paketler, tek kanal. Paket yoksa boş dizi (ses çalmıyor)."""
        cap = self._capture
        out: list[np.ndarray] = []
        size = W.UINT()
        data = ctypes.POINTER(ctypes.c_ubyte)()
        frames = W.UINT()
        flags = W.DWORD()
        while True:
            cap.call(5, (ctypes.POINTER(W.UINT),), ctypes.byref(size))           # GetNextPacketSize
            if not size.value:
                break
            cap.call(3, (ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)), ctypes.POINTER(W.UINT),  # GetBuffer
                         ctypes.POINTER(W.DWORD), ctypes.c_void_p, ctypes.c_void_p),
                     ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), None, None)
            n = frames.value
            try:
                if flags.value & BUFFERFLAGS_SILENT or not n:
                    out.append(np.zeros(n, dtype=np.float32))
                else:
                    raw = np.frombuffer(ctypes.string_at(data, n * self._block), dtype=self._dtype)
                    pcm = raw.reshape(n, self.channels).astype(np.float32) * np.float32(self._scale)
                    out.append(pcm.mean(axis=1))
            finally:
                cap.call(4, (W.UINT,), n)                                         # ReleaseBuffer
        return np.concatenate(out) if out else np.zeros(0, dtype=np.float32)

    def close(self) -> None:
        if getattr(self, "_started", False):
            try:
                self._client.call(11, ())             # IAudioClient::Stop (11)
            except OSError:
                pass
            self._started = False
        for obj in reversed(self._objs):
            try:
                obj.release()
            except OSError:
                pass
        self._objs.clear()
        if self._uninit:
            self._ole.CoUninitialize()
            self._uninit = False
