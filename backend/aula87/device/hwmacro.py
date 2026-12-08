"""Makroları klavyenin hafızasına yazılacak biçime çevirir (`0x03`). Saf kod: donanıma dokunmaz. Biçim resmi
uygulamanın trafiğinden çözüldü (PROTOCOL.md, "`0x03` makro yazma").

Blok (küçük uçlu 16 bit, sonda 5A A5 yok):
  her makro için [konum][uzunluk], sonra makrolar art arda
  makro: [ad uzunluğu (byte)] [ad, UTF-16LE] [olay x 4 byte]
  olay:  [bayrak] [gecikme ms, büyük uçlu 16 bit] [HID kodu]
         bayrak 00 bas, 80 bırak; değiştirici tuşta (E0–E7) 10 / 90. Gecikme olaydan sonra beklenen süre.
Tuş tablosunda makroya bağlanan yuva `03 KP SN SR` (keytable.py): SR bu bloktaki sıra.

Aula87 makrosu klavyeye yazılabiliyorsa (`convert`) aynı davranır:
  - yalnız klavye sayfasındaki tuşlar (medya tuşu ve metin adımı yazılımda kalır: metin klavye düzeninden bağımsız
    yazılıyor, klavye ise yalnız tuş kodu gönderir)
  - kip "once" (SN = tekrar) ya da "hold" (basılı tuttukça). "toggle" yazılımda kalır: klavyenin karşılığı "başka
    tuşa basılana kadar", ikinci basışı beklemiyor.
  - bekleme önceki olayın gecikmesine eklenir; ilk olaydan önce bekleme olamaz
  - tap = bas, TAP_MS, bırak; olaylar arası en az GAP_MS (yazılım arada beklemiyor, klavye sıfır gecikmede olay
    kaçırabilir)
  - makronun bırakmadığı tuşlar sonunda bırakılır (yazılımdaki oynatıcı da bırakıyor)
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence

from .keytable import MOD_BITS, MOD_USAGE, USAGE

CMD_MACRO_WRITE = 0x03
FLAG_RELEASE = 0x80
FLAG_MODIFIER = 0x10
MODE_TIMES, MODE_UNTIL_ANY, MODE_HOLD = 0x01, 0x02, 0x04
TAP_MS = 10
GAP_MS = 10
MAX_DELAY = 0xFFFF
MAX_REPEAT = 0xFF
NAME_CHARS = 8
MAX_BLOCK = 512          # resmi uygulamanın en büyük bloğu 103 byte görüldü; klavyenin sınırı bilinmiyor, temkinli

Event = tuple[int, int, int]      # (bayrak, gecikme ms, HID kodu)


@dataclass(frozen=True)
class HwMacro:
    name: str
    mode: int
    count: int
    events: tuple[Event, ...]
    keys: frozenset[str]          # bastığı tuşlar (keytable.split zincir kuralı için)

    def body(self) -> bytes:
        name = self.name[:NAME_CHARS].encode("utf-16-le")
        return bytes((len(name),)) + name + b"".join(bytes((f, d >> 8, d & 0xFF, c)) for f, d, c in self.events)

    def slot(self, index: int) -> bytes:
        return bytes((3, self.mode, self.count, index))


def _code(key: str) -> tuple[int, int] | None:
    """(bayrak, HID kodu); klavye sayfasında değilse None."""
    if key in MOD_BITS:
        return FLAG_MODIFIER, MOD_USAGE[key]
    if key in USAGE:
        return 0, USAGE[key]
    return None


def why_not(spec: Mapping) -> str | None:
    """Makro klavyeye neden yazılamaz (arayüze); yazılabiliyorsa None."""
    try:
        convert(spec)
    except ValueError as e:
        return str(e)
    return None


def convert(spec: Mapping) -> HwMacro:
    """Aula87 makrosu ({"name", "mode", "repeat", "steps"}) -> klavye makrosu. Yazılamıyorsa ValueError (neden)."""
    mode = spec.get("mode", "once")
    if mode == "toggle":
        raise ValueError("aç/kapat kipi klavyede yok")
    if mode not in ("once", "hold"):
        raise ValueError("bilinmeyen kip")
    count = int(spec.get("repeat", 1)) if mode == "once" else 1
    if not 1 <= count <= MAX_REPEAT:
        raise ValueError("tekrar sayısı klavyeye sığmıyor")
    events: list[list[int]] = []      # [bayrak, HID kodu, ardından beklenen ms]
    keys: set[str] = set()
    held: list[str] = []

    def add(key: str, down: bool, wait: int = 0) -> None:
        flag, code = _code(key)
        events.append([flag | (0 if down else FLAG_RELEASE), code, wait])
        keys.add(key)
        if down and key not in held:
            held.append(key)
        elif not down and key in held:
            held.remove(key)

    for step in spec.get("steps", []):
        kind = step.get("t")
        if kind in ("tap", "down", "up"):
            if _code(step["key"]) is None:
                raise ValueError("medya tuşu var")
            if kind == "tap":
                add(step["key"], True, TAP_MS)
                add(step["key"], False)
            else:
                add(step["key"], kind == "down")
        elif kind == "wait":
            if not events:
                raise ValueError("ilk tuştan önce bekleme var")
            events[-1][2] += int(step.get("ms", 0))
        elif kind == "text":
            raise ValueError("metin adımı var")
        else:
            raise ValueError("bilinmeyen adım")
    for key in reversed(held):
        add(key, False)
    if not events:
        raise ValueError("makro boş")
    out: list[Event] = []
    for flag, code, wait in events:
        delay = max(wait, GAP_MS)
        if delay > MAX_DELAY:
            raise ValueError("bekleme çok uzun")
        out.append((flag, delay, code))
    hw = HwMacro(str(spec.get("name", "")), MODE_TIMES if mode == "once" else MODE_HOLD, count, tuple(out),
                 frozenset(keys))
    if 4 + len(hw.body()) > MAX_BLOCK:
        raise ValueError("makro klavyenin hafızasına sığmıyor")
    return hw


def encode(macros: Sequence[HwMacro]) -> bytes:
    """Makro bloğu (sıra = tuş tablosundaki SR)."""
    bodies = [m.body() for m in macros]
    pos = 4 * len(macros)
    head = bytearray()
    for b in bodies:
        head += pos.to_bytes(2, "little") + len(b).to_bytes(2, "little")
        pos += len(b)
    return bytes(head) + b"".join(bodies)


def plan(specs: Mapping[str, Mapping], wanted: Sequence[str]) -> tuple[bytes, dict[str, bytes]]:
    """Klavyeye yazılacak makrolar (id, sırayla): (blok, makro id -> tuş tablosu yuvası). Sığmayanlar ve
    çevrilemeyenler atlanır (yazılımda kalırlar)."""
    chosen: list[HwMacro] = []
    slots: dict[str, bytes] = {}
    for mid in wanted:
        if mid in slots or mid not in specs or len(chosen) >= 0xFF:
            continue
        try:
            m = convert(specs[mid])
        except ValueError:
            continue
        if len(encode(chosen + [m])) > MAX_BLOCK:
            continue
        slots[mid] = m.slot(len(chosen))
        chosen.append(m)
    return (encode(chosen) if chosen else b""), slots
