# Which Cache Eviction Policy Should I Use: LRU, LFU, SIEVE or S3-FIFO?

**Short answer:** S3-FIFO is the best default if you are writing or choosing a cache today: on seven of the eight tests below it was the best online policy or within one point of it, and it never collapsed. LRU is the safe choice when popularity shifts quickly and the cache is large. Avoid plain LFU unless popularity never changes: in the shifting workload it had less than half of LRU's hit ratio at the small cache size.

| Policy | On a hit | Survives one-off scans | Adapts to new favourites | Memory beyond the data |
|---|---|---|---|---|
| FIFO | Nothing | No | Yes, slowly | One queue |
| LRU | Move to front (needs a lock) | No | Fastest | Two pointers per item |
| LFU, no aging | Update a count | Yes | No | Count and list per item |
| SIEVE | Set one bit | Partly | Slowly when the cache is large | One bit and one queue |
| S3-FIFO | Bump a 2-bit counter | Yes | Yes | Three queues and a list of evicted keys |

## Measured: hit ratios on four workloads

400,000 requests over a 50,000-item catalogue (the loop trace is 200,000 requests). "Optimal" is Belady's algorithm, which sees the future and sets the ceiling.

**Cache holds 1% of the catalogue (500 items)**

| Workload | FIFO | LRU | LFU | SIEVE | S3-FIFO | Optimal |
|---|---|---|---|---|---|---|
| Zipf-distributed popularity | 43.2% | 47.5% | 56.8% | 57.3% | 57.3% | 64.3% |
| Zipf plus one-off scans | 32.2% | 35.3% | 42.5% | 42.6% | 43.0% | 48.1% |
| Popularity shifts every 50,000 requests | 43.1% | 47.4% | 19.3% | 50.8% | 55.4% | 63.6% |
| Loop 1.2 times the cache size | 0.0% | 0.0% | 0.0% | 0.0% | 69.7% | 83.1% |

**Cache holds 10% of the catalogue (5,000 items)**

| Workload | FIFO | LRU | LFU | SIEVE | S3-FIFO | Optimal |
|---|---|---|---|---|---|---|
| Zipf-distributed popularity | 68.0% | 71.8% | 75.9% | 75.9% | 76.1% | 83.1% |
| Zipf plus one-off scans | 47.7% | 48.1% | 56.2% | 56.2% | 55.4% | 62.0% |
| Popularity shifts every 50,000 requests | 67.2% | 70.1% | 46.8% | 62.3% | 68.0% | 80.1% |
| Loop 1.2 times the cache size | 0.0% | 0.0% | 0.0% | 0.0% | 67.4% | 81.0% |

What the tables say that a complexity chart does not:

- **LRU's classic failure is the loop.** Reading 6,000 items in order through a 5,000-item cache gives LRU a hit ratio of exactly zero, because each item is evicted just before it is needed. Full table scans and nightly jobs do this.
- **SIEVE matches or beats LRU on stable popularity and loses to it, 62% to 70%, when popularity shifts and the cache is large.** Items that were popular keep their visited bit until the hand comes round.
- **The gap between policies is widest for small caches.** At 1% of the catalogue, S3-FIFO gains ten points over LRU; at 10% it gains four.

These are synthetic traces. Replay your own access log before deciding: [`labs/cache_eviction.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/cache_eviction.py) contains all six policies, and `trace` can be any list of keys.

## SIEVE in thirty lines

One queue, one bit per item, and a hand that sweeps from old to new:

```python
class Sieve:
    """New items join at the end. A hit only sets a bit, so reads need no reordering."""
    def __init__(self, capacity):
        self.capacity, self.data, self.visited = capacity, {}, {}
        self.order, self.hand = [], 0            # a list keeps the example short; use a linked list

    def get(self, key):
        if key not in self.data:
            return None
        self.visited[key] = True
        return self.data[key]

    def put(self, key, value):
        if key not in self.data:
            if len(self.data) >= self.capacity:
                self._evict()
            self.order.append(key)
            self.visited[key] = False
        self.data[key] = value

    def _evict(self):
        while True:
            self.hand %= len(self.order)
            key = self.order[self.hand]
            if not self.visited[key]:
                break
            self.visited[key] = False            # second chance
            self.hand += 1
        self.order.pop(self.hand)                # O(n) here, O(1) with a linked list
        if self.hand == len(self.order):
            self.hand = 0                        # past the newest: start again at the oldest
        del self.data[key], self.visited[key]
```

Unlike CLOCK, SIEVE leaves survivors where they are instead of moving them, so new items and proven ones separate by position.

## What existing caches give you

- **Redis:** `allkeys-lru` and `allkeys-lfu` sample a few keys and evict the worst of the sample, which approximates the policy without a list. Its LFU counters decay over time, so it avoids the collapse shown above.
- **Caffeine (Java):** Window TinyLFU, a small LRU window in front of a frequency filter. It is a strong default, and there is no reason to replace it.
- **`functools.lru_cache` (Python):** plain LRU, so a loop slightly larger than `maxsize` gives you nothing. Raise `maxsize` above the loop, or do not cache.

Before changing the policy, check two cheaper fixes: a larger cache, and keeping scans and batch jobs out of the cache altogether.

## Sources and further reading

- Yang et al., ["FIFO Queues Are All You Need for Cache Eviction"](https://s3fifo.com/) (SOSP 2023)
- Zhang et al., ["SIEVE Is Simpler than LRU"](https://www.usenix.org/conference/nsdi24/presentation/zhang-yazhuo) (NSDI 2024); the authors note that [SIEVE is not scan-resistant](https://cachemon.github.io/SIEVE-website/blog/2023/12/17/sieve-is-simpler-than-lru/)
- [Redis key eviction](https://redis.io/docs/latest/develop/reference/eviction/) and [Caffeine on efficiency](https://github.com/ben-manes/caffeine/wiki/Efficiency)
- [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md), for LFU, ARC, CLOCK and GreedyDual in detail; [Chapter 12](../volume-2/ch12-hash-tables.md), for building an LRU cache

*Facts and versions checked December 2026.*
