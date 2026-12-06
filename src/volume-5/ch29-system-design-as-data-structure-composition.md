# Chapter 29: System Design as Data Structure Composition

## 29.1 The Unifying Theory

System design is the art of composing data structures and algorithms to solve real-world problems at scale. Every complex system reduces to foundational building blocks.

**The System Design Equation**:
```
System = Data Structures + Concurrency Control + Replication + Consistency + APIs

Where:
- Data Structures: How information is organized
- Concurrency Control: Managing simultaneous access
- Replication: Duplicating data for reliability
- Consistency: Maintaining truth across copies
- APIs: The interface to the outside world
```

## 29.2 Key-Value Stores

Key-value stores are the simplest non-trivial data structure composition: a hash table extended with persistence and replication.

### Memcached Architecture

In-memory hash table with LRU eviction:
```
Client request:
1. Hash key → server selection (consistent hash)
2. Connect to server (TCP)
3. Send GET/SET command
4. Parse response
5. Return to client

Server internal:
- Hash table: O(1) lookup
- LRU chain: O(1) insertion/deletion
- Slab allocator: Reduce fragmentation
```

**Slab allocation**: Pre-allocate size classes that grow by a factor of 1.25 by default (96B, 120B, 152B, ... up to 1MB). Items are assigned to the smallest sufficient class. This reduces fragmentation but may waste space inside each chunk. Since version 1.5 the LRU is segmented into hot, warm, and cold lists per slab class, so a burst of one-time reads cannot flush the items that are read repeatedly.

### Redis Data Structures

Redis implements rich data types on top of key-value:
- **String**: Binary-safe value (bitmap operations available)
- **List**: A quicklist (a doubly linked list of compact listpack arrays), O(1) push/pop at both ends
- **Hash**: Field-value map, O(1) field operations
- **Set**: Hash set (no duplicates), O(1) membership
- **Sorted Set**: A skip list for score order plus a hash table for member lookup, O(log N) insert/range

Small hashes, sets, and sorted sets are stored as a flat listpack (or an intset, for small sets of integers) and converted to the full structure once they cross a size threshold: a linear scan over a few dozen contiguous entries beats a hash table on memory and often on speed.

**Persistence**: RDB (point-in-time snapshots) + AOF (append-only log). Trade-off: performance vs durability.

**Licensing**: in 2024 Redis moved from the BSD licence to source-available licences, and the Linux Foundation forked the last BSD release as **Valkey**. Redis 8 (2025) added AGPLv3 as an option. The data structures above are the same in both.

## 29.3 Message Queues as Persistent Queues

Message queues are persistent FIFO structures with durability and ordering guarantees.

### Apache Kafka Architecture

Log-structured storage with consumer groups:
```
Topic: a named set of partitions (no order across partitions)
    ↓ (partitioned)
Partition: ordered, immutable, sequential log on disk
    ↓ (replicated)
Leader + Followers (ISR - In-Sync Replicas)

Producer: batch writes to partition leader
Consumer: offset-based consumption; offsets committed to
          the internal __consumer_offsets topic
```

**Offset management**: Consumer tracks position in partition. Enables:
- **At-least-once**: Commit offset after processing
- **At-most-once**: Commit offset before processing
- **Exactly-once**: Transactional commits (Kafka transactions)

**Segment files**: Logs split into segments (~1GB). Index file maps offset → position. Enables efficient seeking.

**Metadata is a log too.** Kafka originally kept cluster metadata (which broker leads which partition) in ZooKeeper. KRaft replaced it with an internal metadata topic replicated by Raft among a few controller nodes, and Kafka 4.0 (2025) removed ZooKeeper entirely. The cluster's own state is now the same structure as the user data: an ordered, replicated log, with brokers replaying it to stay current.

**Tiered storage** (KIP-405, production-ready since Kafka 3.9 in 2024) keeps recent segments on broker disks and moves older ones to object storage such as S3. Because segments are immutable, moving one is a copy plus a metadata update, and retention can grow far beyond local disk.

### RabbitMQ

Queue-based with exchange routing:
```
Exchange (topic/direct/fanout)
    → Binding
    → Queue
    → Consumer

Persistence levels:
- Queue durable: Survive broker restart
- Message persistent: Written to disk
- Publisher confirms: Wait for replication acknowledgment
```

Replicated queues are **quorum queues**, which replicate each queue's log with Raft. The older classic mirrored queues were removed in RabbitMQ 4.0 (2024).

## 29.4 Database Storage Engines

Storage engines choose data structures for disk efficiency.

### B-Tree Storage (InnoDB, PostgreSQL)

B-trees optimized for disk with large block sizes. InnoDB stores each table *as* a B+ tree clustered on the primary key, in 16KB pages. PostgreSQL stores rows in an unordered heap file and keeps B-trees only for indexes, in 8KB pages.
```
Page structure (InnoDB):
- Page header (metadata, checksum)
- User data area
- Free space
- Slot directory (pointers to entries)

B-tree optimizations:
- Page directory for 2-level index
- Leaf page chaining for range scans
- Write-ahead log (WAL) for durability
- Buffer pool for caching
```

**Double-write buffer**: InnoDB writes to temporary area before final location. Prevents torn writes on crash.

### LSM-Tree Storage (LevelDB, RocksDB, Cassandra)

Log-Structured Merge trees optimize write throughput:
```
Write path:
1. Write to WAL (durability)
2. Insert into memtable (in-memory skip list)
3. When memtable fills, sort and write to L0 SSTable

Read path:
1. Check memtable
2. Check each SSTable newest first, skipping any whose
   Bloom filter says the key is absent
3. Within an SSTable, binary-search its sparse index

Compaction:
- L0 files are each sorted but overlap one another;
  L0 → L1 merges them into non-overlapping runs
- L1 → L2 and below: key-range partitioned, merge
- Leveled: LevelDB (2011), RocksDB's default
- Tiered: RocksDB "universal", Cassandra STCS
- Cassandra also offers LCS (leveled), TWCS (time
  windows) and, since 5.0, UCS (unified)
```

The Bloom filters are what make LSM reads tolerable: a point lookup for a missing key would otherwise touch every level ([Chapter 14](../volume-3/ch14-probabilistic-data-structures.md)).

**Trade-offs vs B-trees**:
- Writes: sequential I/O and no in-place page updates, so higher sustained write throughput on random-key workloads, although leveled compaction rewrites each byte several times (write amplification)
- Reads: Slower (check multiple structures)
- Space: obsolete versions and tombstones occupy space until compaction removes them; tiered compaction can temporarily need up to twice the live data

## 29.5 Load Balancing Algorithms

Load balancers distribute requests across backend servers. Each algorithm uses different data structures for state tracking.

### Round Robin

Simple rotation with no state:
```
Server list: [A, B, C]
Request 1 → A
Request 2 → B
Request 3 → C
Request 4 → A (wrap)
```

**Weighted round robin**: Servers with higher weight receive more requests.

### Least Connections

Track active connections per server:
```python
class LeastConnections:
    def __init__(self):
        self.connections = {}  # server -> count

    def add_server(self, server):
        self.connections[server] = 0

    def select(self):
        return min(self.connections, key=self.connections.get)

    def add_request(self, server):
        self.connections[server] += 1

    def remove_request(self, server):
        self.connections[server] -= 1
```

Long requests hold their connections open, so least-connections already adapts to varying request durations. Its problems are elsewhere: it ignores differences in server capacity, `select` scans every server (O(n), or O(log n) with a heap that must be updated on every change), and a newly added server with zero connections attracts a sudden flood. With many balancers, each sees only its own connections, so they all pile onto the same apparently idle server.

### Power of Two Choices

Pick two servers uniformly at random and send the request to the less loaded of the two:

```python
import random


def pick_two_choices(servers, load):
    a, b = random.sample(servers, 2)
    return a if load[a] <= load[b] else b
```

The result is one of the best-known in randomized algorithms (Azar, Broder, Karlin, and Upfal, 1994; Mitzenmacher, 2001). Placing n balls into n bins at random gives a maximum load of about log n / log log n. Choosing the lesser of *two* random bins drops it to about log log n, an exponential improvement, and more choices add only a constant factor beyond that.

For load balancing it is also robust to stale information. Least-connections with slightly old counts sends every request to the same "least loaded" server; random pairs spread the herd out. It needs no shared state and O(1) work per request, which is why Envoy, NGINX (`random two least_conn`), and HAProxy all offer it.

### Least Loaded with Load Scoring

Multi-metric scoring:
```python
def score_server(server):
    cpu_score = server.cpu_usage / 100
    mem_score = server.memory_usage / 100
    conn_score = server.active_connections / server.max_connections

    # Weighted combination
    return (0.4 * cpu_score + 0.3 * mem_score + 0.3 * conn_score)
```

### Consistent Hash for Load Balancing

Session affinity without a session table:
```
Key space: 0 to 2^32-1
Nodes placed at hash(node_ip) positions
Virtual nodes at hash(node_ip + ":replica" + i)
Request routed to first node clockwise from hash(session_id or client IP)
```

Hashing a per-request ID would scatter one user's requests everywhere; affinity comes from hashing something stable.

### Rendezvous and Maglev Hashing

**Rendezvous hashing** (highest random weight; Thaler and Ravishankar, 1998) drops the ring. Score every server against the key and take the highest:

```python
import hashlib


def rendezvous(key, servers):
    def score(server):
        data = f"{server}:{key}".encode()
        return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big")
    return max(servers, key=score)
```

Removing a server moves only the keys it owned, each to its own second-highest scorer, so the load spreads evenly with no virtual nodes. The cost is O(n) hashes per lookup, which is fine for tens of servers and a problem for thousands.

**Maglev hashing** (Eisenbud et al., NSDI 2016), from Google's software load balancer, trades a little disruption for O(1) lookups. Each backend derives its own permutation of the slots of a lookup table of prime size M (65,537 in the paper). Backends take turns claiming their next preferred empty slot until the table is full, so each owns almost exactly M/n slots. A packet is routed by `table[hash(5-tuple) % M]`: one hash and one array read. When a backend changes, the table is rebuilt and most slots keep their owner. Maglev also tracks existing connections, so the few flows whose slot moves are not broken mid-stream.

Neither variant considers load. Hot keys stay on one server, which is the problem bounded-load consistent hashing ([Chapter 27](ch27-distributed-data-structures.md)) addresses.

**LLM serving** adds a new reason for affinity: a model server that has already processed a conversation's earlier turns holds them in its prefix cache. Routers for LLM fleets hash the prompt prefix (or the conversation ID) so follow-up requests land where that cache is warm, and fall back to the least loaded server when the target is saturated ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

## 29.6 CDN and Caching Hierarchies

CDNs create multi-level caching hierarchies for content distribution.

### Cache Invalidation Strategies

**TTL-based expiration**:
```python
import time


def is_valid(cached_item, max_age):
    return time.time() - cached_item.timestamp < max_age
```

**Active invalidation**: Purge signals propagate through cache hierarchy.

**Probabilistic early expiration**: Reduce cache stampedes by letting a few callers recompute a value *before* it expires, more often as expiry approaches (XFetch, Vattani, Chierichetti, and Lowenstein, VLDB 2015):
```python
import math
import random
import time


def should_recompute(item, beta=1.0):
    # item.delta: how long the last recomputation took, in seconds
    # item.expiry: absolute expiry time, in time.time() seconds
    # -log(u) is exponentially distributed: usually small, occasionally large
    u = 1.0 - random.random()  # in (0, 1], so log(u) is defined
    return time.time() - item.delta * beta * math.log(u) >= item.expiry
```

Expensive values (large `delta`) start refreshing earlier; `beta` above 1 refreshes earlier still. Because the decision is random per caller, usually one caller refreshes while the rest keep serving the cached copy.

**Semantic caching** in LLM applications keys the cache by the *meaning* of a request: the prompt's embedding is looked up in a vector index, and a cached answer is reused if a previous prompt lies within a similarity threshold. It is the same cache with a nearest-neighbor lookup in place of a hash lookup, and the same correctness question as any cache key, here in fuzzier form: how similar is similar enough to serve the same answer ([Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)).

### LFU-DA (LFU with Dynamic Aging)

Plain LFU never forgets: an item that was popular last week outlives everything new. Dynamic aging (Arlitt et al., 2000) adds a cache-wide age L. An item's priority is its hit count plus the value of L when it was last touched, and each eviction raises L to the evicted priority, so items that stop being accessed are gradually overtaken by newer ones:
```python
import heapq


class LFUDA:
    def __init__(self, capacity):
        self.capacity = capacity
        self.age = 0        # L: priority of the most recent eviction
        self.hits = {}      # key -> hit count
        self.priority = {}  # key -> hits + age at last access
        self.heap = []      # (priority, key); may hold stale entries

    def access(self, key):
        """Record a hit or an insert. Returns the evicted key, or None."""
        evicted = None
        if key not in self.hits and len(self.hits) >= self.capacity:
            evicted = self._evict()
        self.hits[key] = self.hits.get(key, 0) + 1
        self.priority[key] = self.hits[key] + self.age
        heapq.heappush(self.heap, (self.priority[key], key))
        return evicted

    def _evict(self):
        while True:
            prio, key = heapq.heappop(self.heap)
            if self.priority.get(key) == prio:
                break
        self.age = prio
        del self.hits[key]
        del self.priority[key]
        return key
```

## 29.7 Rate Limiting Data Structures

Rate limiting controls request throughput.

### Token Bucket

```python
import time


class TokenBucket:
    def __init__(self, rate, capacity):
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self.last_update = time.monotonic()

    def allow(self, tokens=1):
        now = time.monotonic()
        elapsed = now - self.last_update
        self.tokens = min(
            self.capacity,
            self.tokens + elapsed * self.rate
        )
        self.last_update = now

        if self.tokens >= tokens:
            self.tokens -= tokens
            return True
        return False
```

**Token bucket vs Leaky bucket**: Token bucket allows burstiness up to capacity; leaky bucket outputs at constant rate.

The `tokens` argument matters more than it looks. LLM APIs limit tokens per minute as well as requests per minute, because one request may cost ten tokens or a hundred thousand. The same bucket works unchanged: a request withdraws its estimated token count, and the server corrects the balance once the real count is known ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

### Sliding Window Log

Exact rate limiting, at the cost of one timestamp per accepted request:
```python
import time
from collections import deque


class SlidingWindowLog:
    def __init__(self, window_size, max_requests):
        self.window_size = window_size
        self.max_requests = max_requests
        self.requests = deque()  # timestamps of accepted requests, oldest first

    def allow(self):
        now = time.monotonic()
        # Drop timestamps that have left the window
        while self.requests and now - self.requests[0] >= self.window_size:
            self.requests.popleft()

        if len(self.requests) < self.max_requests:
            self.requests.append(now)
            return True
        return False
```

### Sliding Window Counter

A **fixed window** keeps one counter per window and resets it at each boundary. It is cheap but lets through up to twice the limit across a boundary: a full quota just before it and another just after. The **sliding window counter** keeps two counters, for the current and previous fixed windows, and assumes the previous window's requests were spread evenly:

```
estimate = previous × (1 − elapsed / window) + current
```

where `elapsed` is the time since the current window began. Thirty seconds into a one-minute window, half of the previous window still counts.

```python
import time


class SlidingWindowCounter:
    def __init__(self, window_size, max_requests):
        self.window_size = window_size
        self.max_requests = max_requests
        self.window_start = time.monotonic()
        self.current = 0
        self.previous = 0

    def allow(self):
        now = time.monotonic()
        passed = int((now - self.window_start) // self.window_size)
        if passed >= 1:
            # If more than one window passed, the previous window was empty
            self.previous = self.current if passed == 1 else 0
            self.current = 0
            self.window_start += passed * self.window_size
        elapsed = now - self.window_start
        estimate = self.previous * (1 - elapsed / self.window_size) + self.current
        if estimate < self.max_requests:
            self.current += 1
            return True
        return False
```

Two integers per client instead of a log, and an error small enough in practice that Cloudflare described using this approximation for its rate limiting in 2017.

**Fixed window vs sliding counter vs sliding log**: memory grows from one counter, to two, to one entry per request, and accuracy grows with it.

## 29.8 An LLM Application as Composition

A question-answering assistant built on a large language model looks like a new kind of system. Taken apart, it is the thesis of this chapter again: familiar structures, composed, with one new query type. Follow one request through it.

**Ingestion.** Documents are split into chunks of a few hundred tokens, and each chunk is turned into an embedding: a vector of several hundred to a few thousand floats, placed so that chunks with similar meaning sit close together. The chunks go into an ordinary document store keyed by ID.

**Retrieval.** The question is embedded the same way and sent to a vector index, which finds the nearest chunk vectors. Exact search compares against every vector, so production systems use approximate nearest-neighbor structures: an HNSW graph in memory (a skip list generalized to a proximity graph), or inverted lists over cluster centroids with product-quantized vectors when the collection outgrows RAM ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)). Embeddings miss exact identifiers and rare terms, so most systems also run the question against a BM25 inverted index (§30.1) and merge the two ranked lists, commonly with reciprocal rank fusion. Metadata filters (tenant, date, permissions) are bitmaps or B-tree lookups applied before or during the search ([Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)).

**Structured knowledge.** Questions about relationships ("which suppliers share a parent company?") suit a knowledge graph better than similar text: entities and edges stored as an adjacency list or as indexed subject-predicate-object triples ([Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md)).

**Memory.** An agent that remembers earlier sessions keeps a recent-turns buffer (a bounded queue), a vector store of past exchanges, and a key-value store of durable facts, and decides what to promote and what to forget: cache eviction with a different cost model ([Chapter 36](../volume-6/ch36-agent-memory-as-data-structures.md)).

**Generation.** The model server is where the data structures are least visible and matter most. Each sequence keeps a **KV cache**, an append-only array of per-token attention state that grows with every generated token. PagedAttention stores it in fixed-size blocks behind a per-sequence block table, which is virtual memory's page table applied to GPU memory, with copy-on-write sharing between sequences. Prefix caching indexes cached blocks in a radix tree over token IDs, so requests sharing a system prompt reuse its work. A scheduler queue admits and evicts sequences on every step ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

Every component trades on a familiar axis: recall against latency in the index, freshness against rebuild cost (deletes in an HNSW graph are tombstones until a rebuild), and memory against recomputation in the KV cache. [Volume VI](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md) takes each piece in depth.

---

## Where this connects

- [Chapter 10: Multiway Search Trees and B-Trees](../volume-1/ch10-multiway-search-trees-and-b-trees.md). The B-trees inside every storage engine described here
- [Chapter 14: Probabilistic Data Structures](../volume-3/ch14-probabilistic-data-structures.md). The probabilistic structures these systems rely on
- [Chapter 34: Retrieval-Augmented Generation as Data Structure Composition](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md). The §29.8 pipeline, piece by piece
