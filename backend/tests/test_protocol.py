"""Protokol testleri. Beklenen paketler gerçek donanımda/kayıtta görülenlerdir (PROTOCOL.md)."""
from aula87.device import protocol as P


def h(s: str) -> list[int]:
    return list(bytes.fromhex(s))


def test_model_query_matches_capture():
    assert P.query(P.CMD_MODEL) == h("1305010000000000000000000000000000000019")


def test_settings_read_query_matches_capture():
    assert P.query(P.CMD_SETTINGS_READ) == h("1344010000000000000000000000000000000058")


def test_solid_red_matches_verified_packet():
    assert P.solid_packet((255, 0, 0)) == h("1388010023ff00000000000000000000000000be")


def test_keys_frame_matches_verified_packet():
    # ESC beyaz, WASD mavi: donanımda doğrulandı
    pkts = P.frame_packets([((255, 255, 255), [0]), ((0, 0, 255), [14, 9, 15, 21])])
    assert pkts == [h("138801001dffffff01000000ff040e090f1500f5")]


def test_openrgb_multipacket_example():
    # OpenRGB #5166: 001CE7 ile 6 tuş, sonra 009FFF ile 1 tuş -> 2 paket
    pkts = P.frame_packets([((0x00, 0x1C, 0xE7), [0x2B, 0x31, 0x26, 0x32, 0x27, 0x2D]),
                            ((0x00, 0x9F, 0xFF), [0x2C])], self_contained=False)
    assert pkts == [h("138802001e001ce7062b312632272d009fff016b"),
                    h("13880201112c") + [0] * 13 + [0xDB]]


def parse_items(chunk):
    """Bir paketin verisini kendi başına okur: [(rgb, [led...])]. Bölünmüş grup varsa hata verir."""
    out, i = [], 0
    while i < len(chunk):
        rgb, n = tuple(chunk[i:i + 3]), chunk[i + 3]
        leds = chunk[i + 4:i + 4 + n]
        assert len(leds) == n, "grup paket sınırında bölünmüş"
        out.append((rgb, leds))
        i += 4 + n
    return out


def test_self_contained_packets_never_split_groups():
    groups = [((i, 0, 255 - i), list(range(i * 7, i * 7 + 1 + i % 12))) for i in range(12)]
    pkts = P.frame_packets(groups, self_contained=True)
    seen = {}
    for p in pkts:
        assert p[4] & 0xF0 == 0x10 and (p[4] & 0x0F) <= 14
        for rgb, leds in parse_items(p[5:5 + (p[4] & 0x0F)]):
            for led in leds:
                seen[led] = rgb
    assert seen == {led: rgb for rgb, leds in groups for led in leds}
    assert all(p[2] == len(pkts) for p in pkts)


def parse_stream(pkts):
    """Klavye gibi oku: veri alanlarını uç uca ekle, tek akış olarak çöz. {led: rgb}, çelişki varsa hata."""
    stream = [b for p in pkts for b in p[5:5 + (p[4] & 0x0F)]]
    out, i = {}, 0
    while i < len(stream):
        rgb, n = tuple(stream[i:i + 3]), stream[i + 3]
        if n == 0 and rgb == (0, 0, 0):
            break
        leds = stream[i + 4:i + 4 + n]
        assert len(leds) == n
        for led in leds:
            assert out.get(led, rgb) == rgb, "aynı tuşa farklı renk"
            out[led] = rgb
        i += 4 + n
    return out


def test_fixed_packets_full_and_equivalent():
    import random
    rnd = random.Random(3)
    for trial in range(300):
        leds = list(range(87))
        rnd.shuffle(leds)
        k = rnd.randint(1, 16)
        groups = P.frame_groups({led: (rnd.randrange(1, 256), 0, k) if i % k else (9, 9, i % k + 1)
                                 for i, led in enumerate(leds[:rnd.randint(1, 87)])})
        need = -(-P.stream_bytes(groups) // 14)
        n = need + rnd.randint(0, 4)
        pkts = P.frame_packets(groups, fixed_packets=n)
        assert len(pkts) == n
        assert all(p[4] == 0x1E and p[2] == n for p in pkts)      # hepsi 14 byte dolu
        assert parse_stream(pkts) == {led: rgb for rgb, ls in groups for led in ls}


def random_groups(rnd, max_colors=16):
    leds = list(range(87))
    rnd.shuffle(leds)
    k = rnd.randint(1, max_colors)
    lit = leds[:rnd.randint(1, 87)]
    palette = [(rnd.randrange(1, 256), rnd.randrange(256), rnd.randrange(256)) for _ in range(k)]
    return P.frame_groups({led: palette[rnd.randrange(k)] for led in lit})


def test_aligned_packets_full_self_contained_and_equivalent():
    import random
    rnd = random.Random(5)
    for trial in range(400):
        groups = random_groups(rnd)
        pkts = P.aligned_packets(groups)
        assert len(pkts) == P.aligned_cost(groups)
        assert all(p[4] == 0x1E and p[2] == len(pkts) for p in pkts)    # hepsi 14 byte dolu
        for p in pkts:
            parse_items(p[5:19])                                       # grup paket sınırını geçmiyor
        assert parse_stream(pkts) == {led: rgb for rgb, ls in groups for led in ls}


def read_pairs(stream):
    """Klavye gibi sırayla oku, (renk, tuş) çiftlerini döndür; sınır dışına taşan grup da okunur."""
    out, i = [], 0
    while i + 4 <= len(stream):
        rgb, n = tuple(stream[i:i + 3]), stream[i + 3]
        out += [(rgb, led) for led in stream[i + 4:i + 4 + n]]
        i += 4 + n
    return out


def test_lost_packet_never_misparses_aligned_frame():
    """Klavye bir paketi kaçırınca iki olasılık: (a) tamponda o yuvada daha önceki bir karenin verisi kalır,
    (b) sonraki paketler kayar. Akış bütçe kadar paketlik bir ilk kareyle başlar (bütün yuvalar hizalı dolu).
    Hizalı karelerde okunan her (renk, tuş) çifti gerçek bir karenin verisi; düz akışta uydurma renkler çıkıyor."""
    import random
    rnd = random.Random(11)
    plain_garbage = 0
    for make, aligned in ((P.aligned_packets, True), (P.frame_packets, False)):
        first = random_groups(rnd)
        buf = [p[5:19] for p in (make(first, min_packets=11) if aligned else make(first))]
        buf += [[0] * 14] * (11 - len(buf))
        real = {(rgb, led) for rgb, ls in first for led in ls}
        for trial in range(300):
            cur = random_groups(rnd)
            real |= {(rgb, led) for rgb, ls in cur for led in ls}
            data = [p[5:19] for p in make(cur)]
            n = len(data)
            if n > 11:                         # motor bütçeyi (11 paket) aşan kare üretmez
                continue
            lost = rnd.randrange(n)
            # (a) yuva eski veriyle kalır
            stale = [data[i] if i != lost else buf[i] for i in range(n)]
            # (b) sonrakiler kayar
            shifted = data[:lost] + data[lost + 1:]
            for variant in (stale, shifted):
                pairs = read_pairs([x for ch in variant for x in ch])
                bad = [pr for pr in pairs if pr not in real and pr[0] != (0, 0, 0)]
                if aligned:
                    assert not bad, (trial, lost)
                else:
                    plain_garbage += bool(bad)
            for i in range(n):                 # klavyenin tamponu: kaybolan yuva eski kalır
                if i != lost:
                    buf[i] = data[i]
    assert plain_garbage > 20


def test_block_packets_split_and_trailer():
    data = bytes(126) + b"\x5a\xa5"
    pkts = P.block_packets(P.CMD_SETTINGS_WRITE, data)
    assert len(pkts) == 10
    assert all(p[2] == 10 for p in pkts)
    assert [p[3] for p in pkts] == list(range(10))
    assert pkts[0][4] == 14 and pkts[-1][4] == 2
    assert pkts[-1] == h("13040a09025aa5000000000000000000000000") + [0x2B]


def test_colors_block_last_packet_matches_capture():
    data = bytes(510) + b"\x5a\xa5"
    pkts = P.block_packets(P.CMD_COLORS_WRITE, bytes(504) + bytes(2) + b"\x5a\xa5" + bytes(4))
    assert len(pkts) == 37
    assert pkts[-1] == h("1309252408") + h("00005aa5") + [0] * 10 + [0x6C]
    assert len(data) == 512


def test_parse_model_reply():
    r = P.parse(h("130501000a03000000010b0100000000000000" + "33"))
    assert r is not None and r.cmd == P.CMD_MODEL
    assert P.model_id(r) == 0x0B


def test_parse_rejects_bad_checksum_and_strips_report_id():
    good = h("130a01000405640100000000000000000000008c")
    assert P.parse(good).cmd == P.CMD_STATUS
    assert P.parse([0x00] + good).cmd == P.CMD_STATUS
    bad = good[:-1] + [0x00]
    assert P.parse(bad) is None


def test_frame_groups_merges_colors_and_drops_black():
    groups = P.frame_groups({0: (0, 0, 255), 5: (0, 0, 255), 7: (0, 0, 0), 9: (255, 255, 255)})
    assert sorted(groups) == [((0, 0, 255), [0, 5]), ((255, 255, 255), [9])]


def test_frame_cost_and_budget():
    assert P.frame_cost(1, 87) == 7
    assert P.frame_cost(87, 87) == 32
    assert P.max_colors(11, 87) == 16
    assert P.frame_cost(P.max_colors(11, 87), 87) <= 11
