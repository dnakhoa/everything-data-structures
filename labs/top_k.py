"""Top-100 of a skewed stream: Space-Saving, and what merging per-shard top lists loses."""
import heapq
import random
from bisect import bisect_left
from collections import Counter
from itertools import accumulate


def zipf(n, items, alpha, seed=1):
    rng = random.Random(seed)
    cum = list(accumulate(1 / (i + 1) ** alpha for i in range(items)))
    return [bisect_left(cum, rng.random() * cum[-1]) for _ in range(n)]


def space_saving(stream, m):
    """At most m counters. Every estimate is >= the truth and over by at most n/m."""
    count, heap = {}, []
    for x in stream:
        if x in count:
            count[x] += 1
        elif len(count) < m:
            count[x] = 1
            heapq.heappush(heap, (1, x))
        else:
            while True:                         # refresh stale heap entries lazily
                c, y = heap[0]
                if count[y] == c:
                    break
                heapq.heapreplace(heap, (count[y], y))
            del count[y]
            count[x] = c + 1
            heapq.heapreplace(heap, (c + 1, x))
    return count


def report(label, est, truth, best):
    top = heapq.nlargest(100, est, key=est.get)
    err = max((est[x] - truth[x]) / truth[x] for x in top)
    print("  %-34s found %3d of 100   worst overcount %6.1f%%" % (label, len(set(top) & best), err * 100))


if __name__ == "__main__":
    for alpha in (1.1, 0.8):
        stream = zipf(500_000, 200_000, alpha)
        truth = Counter(stream)
        best = {x for x, _ in truth.most_common(100)}
        print("Zipf %.1f: %d events, %d distinct" % (alpha, len(stream), len(truth)))
        for m in (200, 1_000, 5_000):
            report("Space-Saving, %d counters" % m, space_saving(stream, m), truth, best)
        rng = random.Random(3)
        shards = [Counter() for _ in range(20)]
        for x in stream:
            shards[rng.randrange(20)][x] += 1
        for keep in (100, 500):
            merged = Counter()
            for s in shards:
                merged.update(dict(s.most_common(keep)))
            got = {x for x, _ in merged.most_common(100)}
            low = min(merged[x] / truth[x] for x in got)
            print("  %-34s found %3d of 100   worst undercount %5.1f%%"
                  % ("20 random shards, top %d each" % keep, len(got & best), (1 - low) * 100))
