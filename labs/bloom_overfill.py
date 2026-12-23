"""Bloom filter false positives: measured against the formula, then past capacity."""
import hashlib
import math


class Bloom:
    def __init__(self, capacity, bits_per_key):
        self.m = capacity * bits_per_key
        self.k = max(1, round(bits_per_key * math.log(2)))
        self.bits = bytearray(self.m // 8 + 1)

    def _at(self, key):
        d = hashlib.blake2b(key, digest_size=16).digest()
        a, b = int.from_bytes(d[:8], "big"), int.from_bytes(d[8:], "big") | 1
        return [(a + i * b) % self.m for i in range(self.k)]

    def add(self, key):
        for p in self._at(key):
            self.bits[p >> 3] |= 1 << (p & 7)

    def __contains__(self, key):
        return all(self.bits[p >> 3] >> (p & 7) & 1 for p in self._at(key))


def fp_rate(bloom, trials=200_000):
    return sum(b"absent-%d" % i in bloom for i in range(trials)) / trials


def formula(m, k, n):
    return (1 - math.exp(-k * n / m)) ** k


if __name__ == "__main__":
    n = 100_000
    print("At capacity (%d keys)" % n)
    for bpk in (8, 10, 12, 16):
        f = Bloom(n, bpk)
        for i in range(n):
            f.add(b"key-%d" % i)
        print("  %2d bits/key  k=%2d  measured %.3f%%  formula %.3f%%  %6.1f MB per 100M keys"
              % (bpk, f.k, 100 * fp_rate(f), 100 * formula(f.m, f.k, n), bpk * 1e8 / 8 / 1e6))
    print("Sized for %d keys at 10 bits/key, then overfilled" % n)
    f, added = Bloom(n, 10), 0
    for load in (1, 1.5, 2, 3, 5):
        while added < n * load:
            f.add(b"key-%d" % added)
            added += 1
        print("  %.1fx capacity  measured %5.1f%%  formula %5.1f%%"
              % (load, 100 * fp_rate(f, 50_000), 100 * formula(f.m, f.k, added)))
