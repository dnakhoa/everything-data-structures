"""Why averaging p99s is wrong, and what a mergeable sketch gives instead."""
import math
import random
from bisect import bisect_left
from collections import Counter


class DDSketch:
    """Log-spaced buckets: any quantile is within `alpha` relative error. Merge = add counts."""
    def __init__(self, alpha=0.01):
        self.gamma = (1 + alpha) / (1 - alpha)
        self.log_gamma = math.log(self.gamma)
        self.buckets, self.n = Counter(), 0

    def add(self, x):
        self.buckets[math.ceil(math.log(x) / self.log_gamma)] += 1
        self.n += 1

    def merge(self, other):
        self.buckets.update(other.buckets)
        self.n += other.n

    def quantile(self, q):
        rank, seen = q * (self.n - 1), 0
        for i in sorted(self.buckets):
            seen += self.buckets[i]
            if seen > rank:
                return 2 * self.gamma ** i / (self.gamma + 1)


def exact(values, q):
    s = sorted(values)
    return s[int(q * (len(s) - 1))]


BOUNDS = [5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000]   # Prometheus defaults, in ms


def histogram_quantile(values, q):
    """Fixed buckets with linear interpolation, as Prometheus classic histograms do."""
    counts = [0] * (len(BOUNDS) + 1)
    for v in values:
        counts[bisect_left(BOUNDS, v)] += 1
    rank, seen = q * len(values), 0
    for i, c in enumerate(counts[:-1]):
        if seen + c >= rank:
            low = BOUNDS[i - 1] if i else 0
            return low + (BOUNDS[i] - low) * (rank - seen) / c
        seen += c
    return BOUNDS[-1]


def servers(kind):
    rng = random.Random(5)
    for s in range(10):
        n, scale = 20_000, 20
        if kind == "one slow, low-traffic server" and s == 0:
            n, scale = 500, 400
        if kind == "one slow, busy server" and s == 0:
            n, scale = 60_000, 200
        yield [scale * math.exp(rng.gauss(0, 0.6)) for _ in range(n)]


if __name__ == "__main__":
    for kind in ("ten identical servers", "one slow, low-traffic server", "one slow, busy server"):
        fleet = list(servers(kind))
        every = [x for s in fleet for x in s]
        p99s = [exact(s, 0.99) for s in fleet]
        merged = DDSketch()
        for s in fleet:
            sk = DDSketch()
            for x in s:
                sk.add(x)
            merged.merge(sk)
        true = exact(every, 0.99)
        print("%s: true p99 = %.0f ms" % (kind, true))
        for label, v in (("average of p99s", sum(p99s) / len(p99s)),
                         ("traffic-weighted average", sum(p * len(s) for p, s in zip(p99s, fleet)) / len(every)),
                         ("max of p99s", max(p99s)),
                         ("default Prometheus buckets", histogram_quantile(every, 0.99)),
                         ("merged DDSketch (%d buckets)" % len(merged.buckets), merged.quantile(0.99))):
            print("  %-32s %6.0f ms  %+6.0f%%" % (label, v, 100 * (v - true) / true))
