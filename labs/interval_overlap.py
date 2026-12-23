"""Finding overlapping time ranges: an index on start time against an interval tree."""
import bisect
import random

YEAR = 365 * 24 * 60          # minutes


def bookings(n, long_share, seed=1):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        s = rng.randrange(YEAR)
        length = rng.randrange(60 * 24 * 30, 60 * 24 * 90) if rng.random() < long_share else rng.randrange(15, 180)
        out.append((s, s + length))
    return sorted(out)


class IntervalTree:
    """Sorted by start; each node also stores the largest end in its subtree."""
    def __init__(self, items):
        self.items = items
        self.max_end = [0] * len(items)
        self._build(0, len(items))

    def _build(self, lo, hi):
        if lo >= hi:
            return -1
        mid = (lo + hi) // 2
        self.max_end[mid] = max(self.items[mid][1], self._build(lo, mid), self._build(mid + 1, hi))
        return self.max_end[mid]

    def overlapping(self, a, b):
        """All (start, end) with start < b and end > a, plus the number of nodes visited."""
        found, visited, stack = [], 0, [(0, len(self.items))]
        while stack:
            lo, hi = stack.pop()
            if lo >= hi:
                continue
            mid = (lo + hi) // 2
            visited += 1
            if self.max_end[mid] <= a:
                continue                    # nothing below ends late enough
            stack.append((lo, mid))
            s, e = self.items[mid]
            if s < b:
                if e > a:
                    found.append((s, e))
                stack.append((mid + 1, hi))
        return found, visited


if __name__ == "__main__":
    n, queries = 100_000, 500
    print("%d bookings in a year, one-hour queries, averages over %d queries" % (n, queries))
    print("  %-26s %8s %14s %18s %14s" % ("long bookings (30-90 days)", "matches", "start index", "start + max length", "interval tree"))
    for share in (0.0, 0.0001, 0.01):
        items = bookings(n, share)
        starts = [s for s, _ in items]
        longest = max(e - s for s, e in items)
        tree, rng = IntervalTree(items), random.Random(2)
        hit = scan = bounded = seen = 0
        for _ in range(queries):
            a = rng.randrange(YEAR)
            b = a + 60
            found, v = tree.overlapping(a, b)
            end = bisect.bisect_left(starts, b)
            scan += end
            bounded += end - bisect.bisect_left(starts, a - longest)
            hit, seen = hit + len(found), seen + v
            assert len(found) == sum(1 for s, e in items[:end] if e > a)
        print("  %-26s %8.0f %14.0f %18.0f %14.0f"
              % ("%g%%" % (share * 100), hit / queries, scan / queries, bounded / queries, seen / queries))
