"""How often a geohash-cell lookup misses the true nearest points, with and without the 8 neighbours."""
import heapq
import math
import random
from collections import defaultdict

LAT0, LNG0, SPAN_KM = -36.85, 174.76, 20.0
KM_LAT = 111.32
KM_LNG = KM_LAT * math.cos(math.radians(LAT0))


def cell(lat, lng, precision):
    """A geohash cell is a lat/lng grid square: 5 bits per character, longitude first."""
    bits = 5 * precision
    lng_bits, lat_bits = (bits + 1) // 2, bits // 2
    return int((lat + 90) / 180 * (1 << lat_bits)), int((lng + 180) / 360 * (1 << lng_bits))


def km(a, b):
    return math.hypot((a[0] - b[0]) * KM_LAT, (a[1] - b[1]) * KM_LNG)


def main(drivers=5_000, queries=2_000, k=5):
    rng = random.Random(1)

    def point(margin=0.0):
        r = SPAN_KM / 2 - margin
        return LAT0 + rng.uniform(-r, r) / KM_LAT, LNG0 + rng.uniform(-r, r) / KM_LNG
    pts = [point() for _ in range(drivers)]
    qs = [point(2.0) for _ in range(queries)]
    truth = [heapq.nsmallest(k, range(drivers), key=lambda i: km(q, pts[i])) for q in qs]
    print("%d drivers in a %d km square, %d queries, nearest %d" % (drivers, SPAN_KM, queries, k))
    for precision in (5, 6, 7):
        grid = defaultdict(list)
        for i, p in enumerate(pts):
            grid[cell(*p, precision)].append(i)
        for label, reach in (("own cell only", 0), ("own cell + 8 neighbours", 1)):
            wrong = found = scanned = 0
            for q, best in zip(qs, truth):
                r, c = cell(*q, precision)
                cand = [i for dr in range(-reach, reach + 1) for dc in range(-reach, reach + 1)
                        for i in grid.get((r + dr, c + dc), ())]
                scanned += len(cand)
                got = heapq.nsmallest(k, cand, key=lambda i: km(q, pts[i]))
                wrong += not got or got[0] != best[0]
                found += len(set(got) & set(best))
            print("  precision %d  %-24s nearest is wrong %5.1f%%   recall@%d %5.1f%%   %6.1f points checked"
                  % (precision, label, 100 * wrong / queries, k, 100 * found / (k * queries), scanned / queries))


if __name__ == "__main__":
    main()
