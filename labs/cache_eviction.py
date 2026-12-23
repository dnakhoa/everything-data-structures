"""Hit ratio of FIFO, LRU, LFU, SIEVE, S3-FIFO and Belady's optimum on four synthetic traces."""
import heapq
import random
from bisect import bisect_left
from collections import OrderedDict, defaultdict, deque
from itertools import accumulate


def fifo(trace, cap):
    q, have, hits = deque(), set(), 0
    for x in trace:
        if x in have:
            hits += 1
            continue
        if len(have) == cap:
            have.discard(q.popleft())
        q.append(x)
        have.add(x)
    return hits


def lru(trace, cap):
    d, hits = OrderedDict(), 0
    for x in trace:
        if x in d:
            hits += 1
            d.move_to_end(x)
            continue
        if len(d) == cap:
            d.popitem(last=False)
        d[x] = None
    return hits


def lfu(trace, cap):
    """In-cache LFU, ties broken by least recent use."""
    freq, groups, low, hits = {}, defaultdict(OrderedDict), 1, 0
    for x in trace:
        if x in freq:
            hits += 1
            f = freq[x]
            del groups[f][x]
            if not groups[f] and low == f:
                low += 1
            freq[x] = f + 1
            groups[f + 1][x] = None
            continue
        if len(freq) == cap:
            old, _ = groups[low].popitem(last=False)
            del freq[old]
        freq[x] = low = 1
        groups[1][x] = None
    return hits


def sieve(trace, cap):
    """One FIFO queue, one visited bit, one hand moving from old to new."""
    newer, older, seen = {}, {}, {}
    head = tail = hand = None
    hits = 0
    for x in trace:
        if x in seen:
            hits += 1
            seen[x] = True
            continue
        if len(seen) == cap:
            v = hand if hand is not None else tail
            while seen[v]:
                seen[v] = False
                v = newer[v] if newer[v] is not None else tail
            hand = newer[v]
            n, o = newer.pop(v), older.pop(v)
            if n is None:
                head = o
            else:
                older[n] = o
            if o is None:
                tail = n
            else:
                newer[o] = n
            del seen[v]
        newer[x], older[x], seen[x] = None, head, False
        if head is None:
            tail = x
        else:
            newer[head] = x
        head = x
    return hits


def s3fifo(trace, cap):
    """Small queue (10%), main queue (90%), and a ghost queue of recently evicted keys."""
    small_cap = max(1, cap // 10)
    main_cap = cap - small_cap
    small, main, freq = deque(), deque(), {}
    ghost, hits = OrderedDict(), 0

    def evict_main():
        while True:
            v = main.popleft()
            if freq[v] > 0:
                freq[v] -= 1
                main.append(v)
            else:
                del freq[v]
                return

    def evict_small():
        while small:
            v = small.popleft()
            if freq[v] > 1:
                freq[v] = 0
                main.append(v)
                if len(main) > main_cap:
                    evict_main()
                    return
            else:
                del freq[v]
                ghost[v] = None
                if len(ghost) > main_cap:
                    ghost.popitem(last=False)
                return

    for x in trace:
        if x in freq:
            hits += 1
            freq[x] = min(freq[x] + 1, 3)
            continue
        while len(freq) >= cap:
            if len(small) >= small_cap:
                evict_small()
            else:
                evict_main()
        if x in ghost:
            del ghost[x]
            main.append(x)
        else:
            small.append(x)
        freq[x] = 0
    return hits


def belady(trace, cap):
    """Evict whatever is needed furthest in the future. Unachievable online: the ceiling."""
    never = len(trace)
    nxt, last = [never] * len(trace), {}
    for i in range(len(trace) - 1, -1, -1):
        nxt[i] = last.get(trace[i], never)
        last[trace[i]] = i
    have, heap, hits = {}, [], 0
    for i, x in enumerate(trace):
        if x in have:
            hits += 1
        elif len(have) == cap:
            while True:
                t, v = heapq.heappop(heap)
                if have.get(v) == -t:
                    del have[v]
                    break
        have[x] = nxt[i]
        heapq.heappush(heap, (-nxt[i], x))
    return hits


def zipf(rng, items, n, alpha):
    cum = list(accumulate(1 / (i + 1) ** alpha for i in range(items)))
    return [bisect_left(cum, rng.random() * cum[-1]) for _ in range(n)]


def traces(n=400_000, items=50_000):
    base = zipf(random.Random(1), items, n, 1.0)
    yield "Zipf 1.0", base
    out, junk = [], 10 ** 9
    for i in range(0, n, 20_000):           # a 5,000-item one-off scan after every 15,000 requests
        out += base[i:i + 15_000]
        out += range(junk, junk + 5_000)
        junk += 5_000
    yield "Zipf + scans", out
    yield "Popularity shifts", [(x + (i // 50_000) * 7_919) % items for i, x in enumerate(base)]
    yield "Loop (1.2x cache)", None


POLICIES = [("FIFO", fifo), ("LRU", lru), ("LFU", lfu), ("SIEVE", sieve),
            ("S3-FIFO", s3fifo), ("Optimal", belady)]

if __name__ == "__main__":
    for cap in (500, 5_000):
        print("cache = %d items (%g%% of the catalogue)" % (cap, cap / 500))
        print("%-19s" % "trace" + "".join("%9s" % n for n, _ in POLICIES))
        for name, trace in traces():
            if trace is None:
                size = cap * 6 // 5
                trace = [i % size for i in range(200_000)]
            print("%-19s" % name + "".join("%8.1f%%" % (100 * f(trace, cap) / len(trace)) for _, f in POLICIES))
