# How Do I Check Whether I Have Seen an Item Before, Without Storing Every Item?

**Short answer:** use a Bloom filter. At 10 bits per item it answers "definitely new" or "probably seen", with about 0.8% false positives, so 100 million items fit in 125 MB. It never misses an item it has seen. Size it for the largest count you expect: filled to twice its capacity, the same filter gives 14% false positives, and at five times, 80%.

| Structure | Memory for 100M items | Wrong answers | Can delete | Choose it when |
|---|---|---|---|---|
| Hash set of 16-byte hashes | 3 GB or more | None in practice | Yes | It fits; simplest and exact |
| Roaring bitmap | At most 12.5 MB per 100M of ID range | None | Yes | Items are integers in a dense range |
| Bloom filter, 10 bits | 125 MB | 0.8% false "seen" | No | A false "seen" is harmless or can be checked |
| Cuckoo filter, 12 to 13 bits | About 160 MB | About 0.2% false "seen" | Yes | You need deletes |
| Unique index in a database | On disk | None | Yes | The answer must be exact and durable |

## Which error can you live with?

A Bloom filter's only error is calling a new item "seen". That decides whether you may use one:

- **Skipping a crawl, a recommendation or a cache fill:** a false "seen" loses one item in a hundred. Use the filter alone.
- **Avoiding a slow lookup:** use the filter in front of the exact store. "Definitely new" skips the lookup, and "probably seen" checks. LSM-trees do this on every read.
- **Payments, orders, messages that must not be lost:** the filter alone would silently drop real work. Use a unique key in the database, with the filter at most in front of it.

## Measured: false positives by size

| Bits per item | Hash functions | Measured | Formula | Memory per 100M items |
|---|---|---|---|---|
| 8 | 6 | 2.15% | 2.16% | 100 MB |
| 10 | 7 | 0.83% | 0.82% | 125 MB |
| 12 | 8 | 0.30% | 0.31% | 150 MB |
| 16 | 11 | 0.05% | 0.05% | 200 MB |

And what happens when a 10-bit filter receives more items than it was sized for:

| Load | False positives |
|---|---|
| 1× capacity | 0.9% |
| 1.5× | 5.1% |
| 2× | 13.9% |
| 3× | 40.1% |
| 5× | 80.5% |

Nothing fails loudly. No error is raised and no memory grows; the filter just starts saying "seen" to almost everything. Export the number of items added as a metric and alert at 100% of capacity. Reproduce both tables with [`labs/bloom_overfill.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/bloom_overfill.py).

## Implementation

```python
import hashlib, math

class BloomFilter:
    def __init__(self, capacity, false_positive_rate=0.01):
        bits_per_item = -math.log(false_positive_rate) / math.log(2) ** 2     # 9.6 for 1%
        self.m = math.ceil(capacity * bits_per_item)
        self.k = max(1, round(bits_per_item * math.log(2)))
        self.bits = bytearray(self.m // 8 + 1)

    def _positions(self, item: bytes):
        d = hashlib.blake2b(item, digest_size=16).digest()
        a, b = int.from_bytes(d[:8], "big"), int.from_bytes(d[8:], "big") | 1
        return ((a + i * b) % self.m for i in range(self.k))     # k positions from one hash

    def add(self, item: bytes):
        for p in self._positions(item):
            self.bits[p >> 3] |= 1 << (p & 7)

    def __contains__(self, item: bytes):
        return all(self.bits[p >> 3] >> (p & 7) & 1 for p in self._positions(item))
```

`capacity` is a promise you have to keep. If you cannot, use a scalable filter that adds a larger layer when the current one fills; Redis's `BF.RESERVE` does this unless you pass `NONSCALING`.

## Forgetting old items

Most deduplication needs a window: "not seen in the last 24 hours". A Bloom filter cannot delete, so keep two. Write to the current one, check both, and every 24 hours drop the older and start a new one. Items are then remembered for between 24 and 48 hours, at twice the memory.

## If you only need the count

"How many different users visited?" does not need membership at all. HyperLogLog answers it within about 0.81% in 12 KB, whatever the count.

## Sources and further reading

- Bloom, "Space/Time Trade-offs in Hash Coding with Allowable Errors" (1970)
- Fan, Andersen, Kaminsky and Mitzenmacher, "Cuckoo Filter: Practically Better Than Bloom" (2014)
- [Redis Bloom filter](https://redis.io/docs/latest/develop/data-types/probabilistic/bloom-filter/)
- [Chapter 14](../volume-3/ch14-probabilistic-data-structures.md), for the derivation, cuckoo, xor and ribbon filters, and HyperLogLog
- Related: [How do I find the top K items in a stream?](top-k-items-in-a-stream.md)

*Facts checked December 2026.*
