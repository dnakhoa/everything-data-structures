# How Should I Assign Keys to Servers: Modulo, Consistent Hashing or Rendezvous?

**Short answer:** do not use `hash(key) % N`: adding an eleventh server moves 91% of the keys, where the ideal is 9%. For up to roughly a hundred servers use rendezvous hashing, which is a few lines long, needs no tuning, and is almost perfectly balanced. Use a hash ring with at least 100 virtual nodes per server for larger or weighted clusters. Use jump hash only when servers are numbered and you never remove one from the middle.

| Scheme | Lookup | State | Remove any server | Weights |
|---|---|---|---|---|
| `hash % N` | O(1) | N | Moves almost everything | No |
| Rendezvous (highest random weight) | O(N) | Server list | Yes | Yes |
| Hash ring with virtual nodes | O(log(N × V)) | N × V points | Yes | Yes, by number of virtual nodes |
| Jump hash | O(log N) | None | Last one only | No |
| Fixed slots with a lookup table | O(1) | The slot table | Yes, you choose what moves | Yes |

## Measured: balance and movement

Ten servers, then an eleventh joins. The ideal is to move 9.1% of the keys. Ring figures are averages over many random rings, because any single ring can be lucky or unlucky.

| Scheme | Busiest server, relative to the mean | Worst ring seen | Keys moved |
|---|---|---|---|
| `hash % N` | 1.01× | | 90.8% |
| Rendezvous | 1.03× | | 9.1% |
| Jump hash | 1.02× | | 9.0% |
| Ring, 1 point per server | 2.95× | 5.92× | 8.8% |
| Ring, 10 virtual nodes | 1.56× | 2.13× | 8.9% |
| Ring, 100 virtual nodes | 1.17× | 1.38× | 9.2% |
| Ring, 1,000 virtual nodes | 1.08× | 1.10× | 9.1% |

The surprise is how unbalanced a plain ring is. With one point per server the busiest of ten holds about three times its share on average, and nearly six times in the worst ring here. The imbalance shrinks only with the square root of the number of virtual nodes, so going from 100 to 1,000 costs ten times the memory for a modest gain.

Reproduce it with [`labs/sharding.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/sharding.py).

## Rendezvous hashing

Give every server a score for the key, and the highest score wins. When a server leaves, only its own keys move, spread evenly over the rest:

```python
import hashlib

def score(server: str, key: str) -> int:
    data = f"{server}\x00{key}".encode()
    return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big")

def owner(key: str, servers: list[str]) -> str:
    return max(servers, key=lambda s: score(s, key))

def replicas(key: str, servers: list[str], n: int) -> list[str]:
    return sorted(servers, key=lambda s: score(s, key), reverse=True)[:n]
```

Replicas come free: take the top n scores. On a ring you have to walk forward and skip virtual nodes that belong to a server you already picked.

Use a stable hash. Python's built-in `hash()` is randomized per process for strings, so two processes would disagree about where a key lives.

## Fixed slots: what many databases do

Redis Cluster hashes every key to one of 16,384 slots and keeps a table saying which server owns each slot. Keys never change slot; only the table changes. You decide which slots move, how fast, and can place a busy slot on its own server. If you are designing a stateful store rather than a cache, start here. Choose the number of slots generously, because changing it later means rehashing everything.

## What none of them solve

**Hot keys.** Every scheme here balances the number of *keys*. If one key receives 20% of the traffic, its server receives 20% of the traffic. Cache that key in the clients, or split it into `key#0` to `key#9` and combine on read. Consistent hashing with bounded loads caps how far any server can exceed the average by passing the overflow to the next one, which works for caches and stateless work but not for the only copy of a record.

## Sources and further reading

- Karger et al., "Consistent Hashing and Random Trees" (STOC 1997)
- Thaler and Ravishankar, "Using Name-Based Mappings to Increase Hit Rates" (1998), on rendezvous hashing
- Lamping and Veach, ["A Fast, Minimal Memory, Consistent Hash Algorithm"](https://arxiv.org/abs/1406.2294) (2014), on jump hash
- [Chapter 27](../volume-5/ch27-distributed-data-structures.md), for rings, replication and bounded loads in depth

*Facts checked December 2026.*
