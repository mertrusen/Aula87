"""AULA F87 (2.4 GHz dongle) paket protokolü. Saf kod: donanıma dokunmaz, test edilebilir.

Paket (20 byte): [0]=0x13 [1]=komut [2]=toplam paket [3]=paket no [4]=uzunluk/mod
                 [5..18]=veri (14 byte) [19]=byte 0..18 toplamı & 0xFF
Ayrıntılar ve doğrulama geçmişi: PROTOCOL.md
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

HEADER = 0x13
PACKET_LEN = 20
CHUNK = 14

CMD_MODEL = 0x05        # model ID sor (salt okuma)
CMD_HANDSHAKE = 0x07    # resmi uygulamanın ilk komutu
CMD_SETTINGS_WRITE = 0x04
CMD_SETTINGS_READ = 0x44
CMD_COLORS_WRITE = 0x09
CMD_KEYS_WRITE = 0x02   # Self-define tuş renkleri: 128 LED x RGB, LED sırasıyla (kalıcı)
CMD_STATUS = 0x0A       # klavyeden kendiliğinden gelen durum paketi
CMD_LIVE = 0x88         # canlı ışık (kalıcı değil)

LIVE_SOLID = 0x20       # 0x88 mod: tüm klavye tek renk
LIVE_KEYS = 0x10        # 0x88 mod: tuş tuş renk (gönderilmeyen tuşlar söner)

RGB = tuple[int, int, int]


def checksum(first19: Sequence[int]) -> int:
    return sum(first19) & 0xFF


def packet(cmd: int, payload: bytes | Sequence[int] = b"", length: int | None = None,
           total: int = 1, index: int = 0) -> list[int]:
    """Tek bir 20 byte'lık paket. length verilmezse veri uzunluğu yazılır."""
    data = list(payload)
    if len(data) > CHUNK:
        raise ValueError(f"veri {len(data)} byte, en fazla {CHUNK}")
    if length is None:
        length = len(data)
    p = [HEADER, cmd, total, index, length] + data
    p += [0] * (19 - len(p))
    p.append(checksum(p))
    return p


def query(cmd: int) -> list[int]:
    """Verisiz tek paketlik komut (model ID, el sıkışma, ayar okuma)."""
    return packet(cmd)


def block_packets(cmd: int, data: bytes, mode: int = 0) -> list[list[int]]:
    """Çok paketli blok yazma (0x04 ayar, 0x09 renk, 0x01 tuş haritası, 0x03 makro, 0x02 tuş renkleri). Her paketin
    uzunluk byte'ı kendi veri uzunluğu; üst yarısı `mode` (tuş haritasında katman: 0 Default, 1 FN1, 2 FN2)."""
    if not 0 <= mode <= 0x0F:
        raise ValueError(f"geçersiz mod: {mode}")
    chunks = [data[i:i + CHUNK] for i in range(0, len(data), CHUNK)]
    return [packet(cmd, ch, length=mode << 4 | len(ch), total=len(chunks), index=i) for i, ch in enumerate(chunks)]


def solid_packet(rgb: RGB) -> list[int]:
    return packet(CMD_LIVE, bytes(rgb), length=LIVE_SOLID | 3)


Group = tuple[RGB, Sequence[int]]


def frame_groups(colors: Mapping[int, RGB]) -> list[Group]:
    """LED -> renk eşlemesini aynı renkteki tuş gruplarına çevirir; siyah tuşlar atlanır (zaten söner)."""
    by_color: dict[RGB, list[int]] = {}
    for led, rgb in colors.items():
        if rgb != (0, 0, 0):
            by_color.setdefault(tuple(rgb), []).append(led)
    return [(rgb, sorted(leds)) for rgb, leds in by_color.items()]


MAX_KEYS_PER_ITEM = CHUNK - 4  # bir pakete sığan tek grup parçası: R G B adet + 10 tuş


def _items(groups: Iterable[Group], max_keys: int = MAX_KEYS_PER_ITEM) -> list[list[int]]:
    """Grupları en fazla max_keys tuşluk parçalara böler: [R, G, B, adet, led...]."""
    items = []
    for rgb, leds in groups:
        leds = list(leds)
        for i in range(0, len(leds), max_keys):
            part = leds[i:i + max_keys]
            items.append(list(rgb) + [len(part)] + part)
    return items


def _pad_stream(items: list[list[int]], target: int) -> list[int]:
    """Akışı tam `target` byte'a zararsız tekrarla doldurur: mevcut gruplardan tuşlar aynı renkle yeniden yazılır.
    Bir öğe en az 5 byte (R G B adet + 1 tuş) olduğundan 1-4 byte'lık artık son öğeye tuş eklenerek kapatılır."""
    stream = [b for it in items for b in it]
    if not items or len(stream) >= target:
        return stream
    # tekrar edilecek (renk, tuş) havuzu
    pool = [(it[:3], led) for it in items for led in it[4:4 + it[3]]]
    pi = 0

    def take(n):
        nonlocal pi
        rgb = pool[pi % len(pool)][0]
        leds = []
        while len(leds) < n:
            c, led = pool[pi % len(pool)]
            if c == rgb:
                leds.append(led)
            pi += 1
        return rgb, leds

    rem = target - len(stream)
    if 1 <= rem <= 4:
        # son öğeyi kendi tuşlarının tekrarıyla uzat
        last = items[-1]
        extra = (last[4:4 + last[3]] * 4)[:rem]
        start = len(stream) - len(last)
        last = last[:3] + [last[3] + rem] + last[4:] + extra
        return stream[:start] + last
    while rem > 0:
        if rem <= MAX_KEYS_PER_ITEM + 4:
            n = rem - 4
        else:
            n = min(MAX_KEYS_PER_ITEM, rem - 4 - 5)  # kalan en az 5 byte olsun
        rgb, leds = take(n)
        stream += list(rgb) + [n] + leds
        rem = target - len(stream)
    return stream


def frame_packets(groups: Iterable[Group], self_contained: bool = False,
                  fixed_packets: int | None = None) -> list[list[int]]:
    """0x88 mod 0x10 kare paketleri. Veri akışı: R G B adet led... (gruplar art arda).

    Klavye paketlerin 14 byte'lık veri alanlarını uç uca ekleyip tek akış gibi okuyor; uzunluk alanına bakmıyor.
    - varsayılan: resmi uygulamanın biçimi. Akış düzce kesilir, bütün paketler dolu, sadece sonuncusu kısa ve
      sonu sıfırla biter (sıfırlar "adet 0" olarak okunup zararsız). En az paket tutan biçim ama tek paket kaybı
      karenin geri kalanını kaydırır; motor bunun yerine aligned_packets kullanır.
    - self_contained=True: grup bölünmez ama ara paketlerin sonunda boşluk kalır; klavye boşluğu bir sonraki
      paketin başıyla birleştirip yanlış okuyor. KULLANMA (sadece karşılaştırma testleri için).
    - fixed_packets=N: kare tam N dolu paket, boşluk zararsız tekrarla doldurulur. Paket kaybının asıl sebep
      olduğu anlaşılmadan önce denendi; artık gerekmiyor, karşılaştırma için duruyor. Akış N paketi aşarsa ValueError.
    Titremenin asıl sebebi paketlerin çok sık gönderilmesiydi (bkz. transport.MIN_GAP, PROTOCOL.md)."""
    if fixed_packets:
        target = fixed_packets * CHUNK
        stream = _pad_stream(_items(groups, 255), target)
        if len(stream) > target:
            raise ValueError(f"kare {len(stream)} byte, {fixed_packets} pakete sığmıyor")
        stream += [0] * (target - len(stream))
        chunks = [stream[i:i + CHUNK] for i in range(0, target, CHUNK)]
    elif self_contained:
        chunks: list[list[int]] = []
        for item in _items(groups):
            for ch in chunks:
                if len(ch) + len(item) <= CHUNK:
                    ch += item
                    break
            else:
                chunks.append(list(item))
        chunks = chunks or [[]]
    else:
        stream = [b for item in _items(groups, 255) for b in item]
        chunks = [stream[i:i + CHUNK] for i in range(0, len(stream), CHUNK)] or [[]]
    return [packet(CMD_LIVE, ch, length=LIVE_KEYS | len(ch), total=len(chunks), index=i)
            for i, ch in enumerate(chunks)]


def _aligned_bins(groups: Iterable[Group]) -> list[list[tuple[RGB, list[int]]]]:
    """Grupları paketlere yerleştirir: bir paket ya tek grup (en fazla 10 tuş) ya da toplam en fazla 6 tuşlu iki grup.
    (4 byte başlık + tuşlar = 14 byte; üç grup sığmaz.)"""
    chunks: list[tuple[RGB, list[int]]] = []
    for rgb, leds in groups:
        leds = list(leds)
        for i in range(0, len(leds), MAX_KEYS_PER_ITEM):
            chunks.append((tuple(rgb), leds[i:i + MAX_KEYS_PER_ITEM]))
    bins = [[c] for c in chunks if len(c[1]) == MAX_KEYS_PER_ITEM]
    rest = sorted((c for c in chunks if len(c[1]) < MAX_KEYS_PER_ITEM), key=lambda c: -len(c[1]))
    used = [False] * len(rest)
    pair_keys = CHUNK - 8
    for i, c in enumerate(rest):
        if used[i]:
            continue
        used[i] = True
        b = [c]
        if len(c[1]) < pair_keys:
            for j in range(i + 1, len(rest)):     # azalan sırada: sığan en büyük eş
                if not used[j] and len(rest[j][1]) <= pair_keys - len(c[1]):
                    used[j] = True
                    b.append(rest[j])
                    break
        bins.append(b)
    return bins


def aligned_cost(groups: Iterable[Group]) -> int:
    """aligned_packets'in kaç paket tutacağı (paketleri kurmadan)."""
    return max(1, len(_aligned_bins(groups)))


def aligned_packets(groups: Iterable[Group], min_packets: int = 0) -> list[list[int]]:
    """Kayba dayanıklı kare: her paket tam 14 byte ve sadece bütün gruplardan oluşur, grup paket sınırını geçmez.
    Boşluk, paketteki tuşların aynı renkle tekrarıyla dolar (zararsız). Bir paket kaybolursa klavyenin okuduğu
    akış kaymaz; sadece o paketin tuşları o karede eski haliyle kalır. Düz akışta ise kayıp, karenin geri kalanını
    yanlış okutup bütün klavyede "flaş" yapıyordu.

    min_packets: kare en az bu kadar pakete, paketlerin tekrarıyla tamamlanır (zararsız). Akışın ilk karesinde
    kullanılır: klavyenin tamponundaki bütün yuvalar hizalı veriyle dolsun, sonradan kaybolan bir paketin yerinde
    kalan eski veri de hizalı olsun."""
    chunks = []
    for b in _aligned_bins(groups):
        if len(b) == 1:
            rgb, ks = b[0]
            ks = (ks * MAX_KEYS_PER_ITEM)[:MAX_KEYS_PER_ITEM]
            data = list(rgb) + [len(ks)] + ks
        else:
            (r1, k1), (r2, k2) = b
            need = CHUNK - 8 - len(k1) - len(k2)
            k1 = k1 + (k1 * CHUNK)[:need]
            data = list(r1) + [len(k1)] + k1 + list(r2) + [len(k2)] + k2
        assert len(data) == CHUNK
        chunks.append(data)
    if not chunks:
        return [solid_packet((0, 0, 0))]
    n = len(chunks)
    chunks += [chunks[i % n] for i in range(max(0, min_packets - n))]
    return [packet(CMD_LIVE, ch, length=LIVE_KEYS | len(ch), total=len(chunks), index=i)
            for i, ch in enumerate(chunks)]


def stream_bytes(groups: Iterable[Group]) -> int:
    """Kare akışının doldurmasız uzunluğu (fixed_packets bütçesine sığıyor mu bakmak için)."""
    return sum(len(it) for it in _items(groups, 255))


def frame_cost(n_colors: int, n_lit_keys: int) -> int:
    """Bir karenin kaç paket tutacağı."""
    return max(1, -(-(4 * n_colors + n_lit_keys) // CHUNK))


def max_colors(packets: int, n_lit_keys: int) -> int:
    """Verilen paket bütçesine sığan en fazla renk sayısı."""
    return max(1, (CHUNK * packets - n_lit_keys) // 4)


@dataclass(frozen=True)
class Reply:
    cmd: int
    total: int
    index: int
    length: int
    data: bytes
    raw: bytes

    @property
    def payload(self) -> bytes:
        return self.data[:self.length]


def parse(report: Sequence[int]) -> Reply | None:
    """Gelen raporu çözer. Başında report ID (0x00) olabilir. Checksum tutmazsa None."""
    r = bytes(report)
    if len(r) >= PACKET_LEN + 1 and r[0] != HEADER and r[1] == HEADER:
        r = r[1:]
    if len(r) < PACKET_LEN or r[0] != HEADER:
        return None
    r = r[:PACKET_LEN]
    if checksum(r[:19]) != r[19]:
        return None
    return Reply(cmd=r[1], total=r[2], index=r[3], length=r[4], data=r[5:19], raw=r)


def model_id(reply: Reply) -> int | None:
    """0x05 cevabından model ID (F87 = 0x0B, F99 = 0xA4, F75 = 0xCD)."""
    if reply.cmd != CMD_MODEL:
        return None
    return reply.data[5]


def assemble(parts: Mapping[int, bytes], total: int) -> bytes:
    missing = [i for i in range(total) if i not in parts]
    if missing:
        raise ValueError(f"eksik paketler: {missing}")
    return b"".join(parts[i] for i in range(total))
