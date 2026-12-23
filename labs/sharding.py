"""Assigning keys to servers: modulo, ring with virtual nodes, rendezvous and jump hashing."""
import bisect
import hashlib
from collections import Counter


def h(*parts):
    return int.from_bytes(hashlib.blake2b(repr(parts).encode(), digest_size=8).digest(), "big")


def ring(nodes, vnodes, seed=0):
    points = sorted((h("node", seed, n, v), n) for n in range(nodes) for v in range(vnodes))
    at = [p for p, _ in points]
    return lambda kh: points[bisect.bisect(at, kh) % len(points)][1]


def rendezvous(nodes):
    salts = [h("salt", n) for n in range(nodes)]

    def mix(x):                                      # 64-bit finalizer (splitmix64)
        x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9 & 0xFFFFFFFFFFFFFFFF
        x = (x ^ (x >> 27)) * 0x94D049BB133111EB & 0xFFFFFFFFFFFFFFFF
        return x ^ (x >> 31)
    return lambda kh: max(range(nodes), key=lambda n: mix(kh ^ salts[n]))


def jump(nodes):
    def place(key):
        b, j = -1, 0
        while j < nodes:
            b = j
            key = (key * 2862933555777941757 + 1) & 0xFFFFFFFFFFFFFFFF
            j = int((b + 1) * ((1 << 31) / ((key >> 33) + 1)))
        return b
    return place


def trial(make, keys):
    """Busiest server's load over the mean, and the share of keys moved by an 11th server."""
    a, b = make(10), make(11)
    before = [a(k) for k in keys]
    moved = sum(x != b(k) for x, k in zip(before, keys)) / len(keys)
    return max(Counter(before).values()) / (len(keys) / 10), moved


if __name__ == "__main__":
    keys = [h("key", i) for i in range(50_000)]
    print("%d keys, 10 servers, then an 11th joins (ideal move: %.1f%%)" % (len(keys), 100 / 11))
    for name, make in (("hash mod N", lambda n: (lambda kh: kh % n)), ("rendezvous", rendezvous), ("jump hash", jump)):
        load, moved = trial(make, keys)
        print("  %-18s busiest server %.2fx the mean   keys moved %5.1f%%" % (name, load, moved * 100))
    for v, rings in ((1, 60), (10, 60), (100, 40), (1_000, 10)):       # a ring's balance is luck: average many
        runs = [trial(lambda n: ring(n, v, seed), keys[:20_000]) for seed in range(rings)]
        loads = [r[0] for r in runs]
        print("  ring, %4d vnodes  busiest server %.2fx the mean (worst ring %.2fx)   keys moved %5.1f%% (worst ring %.1f%%)"
              % (v, sum(loads) / rings, max(loads), 100 * sum(r[1] for r in runs) / rings, 100 * max(r[1] for r in runs)))
