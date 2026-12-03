"""0x88 kare gönderme hızını ölçer: tek paketlik ve çok paketlik kareler."""
import sys
import time

sys.path.insert(0, __file__.rsplit("\\", 2)[0])
import f87  # noqa: E402

dev = f87.open_cmd()
dev.set_nonblocking(1)


def bench(groups, n):
    pkts = f87.keys_packets(groups)
    t = time.perf_counter()
    for _ in range(n):
        for p in pkts:
            dev.write(p)
        while dev.read(64):
            pass
    dt = time.perf_counter() - t
    print(f"{len(pkts):2d} paket/kare: {n} kare {dt:.2f} sn -> {n / dt:6.1f} kare/sn, "
          f"{n * len(pkts) / dt:6.1f} paket/sn")


try:
    small = [(b"\xff\xff\xff", [0]), (b"\x00\x00\xff", [14, 9, 15, 21])]
    bench(small, 200)
    # 87 tuşun her biri ayrı renk: en kötü durum
    leds = [0, 1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24, 25,
            26, 27, 28, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 42, 43, 44, 45, 46, 48, 49, 50,
            51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 72, 73, 74,
            78, 79, 80, 81, 82, 83, 84, 85, 86, 89, 90, 91, 92, 94, 95, 96, 97, 98, 101]
    worst = [(bytes([0, 0, 40 + i * 2]), [k]) for i, k in enumerate(leds)]
    bench(worst, 40)
    bench(small, 1)
finally:
    dev.close()
