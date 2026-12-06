# Chapter 30: Advanced System Patterns

## 30.1 Search Infrastructure: Inverted Index

Full-text search engines use inverted indexes for efficient keyword lookups.

### Inverted Index Structure

```
Document collection:
Doc1: "data structures are fundamental"
Doc2: "data structures enable efficient algorithms"

Forward index (doc → terms):
Doc1 → ["data", "structures", "are", "fundamental"]
Doc2 → ["data", "structures", "enable", "efficient", "algorithms"]

Inverted index (term → docs):
"data"      → [Doc1, Doc2]
"structures"→ [Doc1, Doc2]
"are"       → [Doc1]
"fundamental" → [Doc1]
"enable"    → [Doc2]
"efficient" → [Doc2]
"algorithms"→ [Doc2]
```

**Posting list**: Each term points to a sorted list of document IDs.

### BM25 Scoring

Probabilistic relevance ranking:
```
Score(D, Q) = Σ IDF(qi) × (tf × (k1 + 1)) / (tf + k1 × (1 - b + b × |D|/avgdl))

Where:
- qi = the i-th query term
- tf = frequency of qi in document D
- |D| = document length
- avgdl = average document length
- k1 = term frequency saturation (typically 1.2-2.0)
- b = length normalization (typically 0.75)
- N = number of documents, n = number of documents containing qi
- IDF = log((N - n + 0.5) / (n + 0.5))
```

The classic IDF goes negative for a term in more than half the documents. Lucene (and so Elasticsearch and OpenSearch) uses log(1 + (N - n + 0.5) / (n + 0.5)), which stays positive.

### Sharded Indexes

**Sharding by document**: Different shards contain different documents. Parallel query all shards, merge results.

**Sharding by term**: Each shard owns a range of terms and their full posting lists. Every query term is sent to the shard that owns it, and a multi-term query must ship posting lists between shards to intersect them. Problem: hot terms cause imbalance, and multi-term queries pay network cost. Almost every production engine shards by document for these reasons.

## 30.2 Recommendation System Data Structures

### Collaborative Filtering with Matrix Factorization

User-item matrix decomposition:
```
R ≈ U × V^T

R: m×n user-item rating matrix
U: m×k user latent factors
V: n×k item latent factors
k: latent dimension (typical 50-200)
```

**Alternating Least Squares (ALS)**:
```python
def als(R, k, iterations, reg=0.1):
    """`reg` is the L2 regularization weight, spelled `lambda` in the papers,
    which is a reserved word in Python."""
    m, n = R.shape
    U = random(m, k)
    V = random(n, k)
    I = identity(k)

    for _ in range(iterations):
        # Fix U, solve for V
        for j in range(n):
            users = R[:, j].nonzero()
            V[j] = solve(
                U[users].T @ U[users] + reg * I,
                U[users].T @ R[users, j]
            )
        # Fix V, solve for U
        for i in range(m):
            items = R[i, :].nonzero()
            U[i] = solve(
                V[items].T @ V[items] + reg * I,
                V[items].T @ R[i, items].T
            )
    return U, V
```

### Approximate Nearest Neighbors

Vector search for embedding similarity:
```python
import math
import random


class HNSW:
    def __init__(self, m=16, ef_construction=200):
        self.m = m
        self.ef_construction = ef_construction
        self.level_mult = 1 / math.log(m)  # mL in the paper
        self.layers = []         # layers[l]: node_id -> list of neighbor ids
        self.vectors = {}        # node_id -> vector
        self.entry_point = None  # a node on the top layer

    def random_level(self):
        # Geometric: each layer holds about 1/m of the nodes of the layer below
        return int(-math.log(1.0 - random.random()) * self.level_mult)

    def insert(self, node_id, vector):
        self.vectors[node_id] = vector
        level = self.random_level()
        top = len(self.layers) - 1  # -1 while the graph is empty
        while len(self.layers) <= level:
            self.layers.append({})
        nearest = self.entry_point
        # Phase 1: greedy descent (ef = 1) through the layers above `level`
        for layer in range(top, level, -1):
            nearest = self._search_layer(vector, nearest, 1, layer)[0]
        # Phase 2: wider search, then link, on every layer the node joins
        for layer in range(min(level, top), -1, -1):
            candidates = self._search_layer(
                vector, nearest, self.ef_construction, layer)
            self._connect(node_id, candidates[:self.m], layer)
            nearest = candidates[0]
        for layer in range(level + 1):
            self.layers[layer].setdefault(node_id, [])
        if level > top:
            self.entry_point = node_id

    def _search_layer(self, vector, entry, ef, layer):
        """Best-first search from entry; returns up to ef ids, nearest first."""
        raise NotImplementedError  # see Chapter 33

    def _connect(self, node_id, neighbors, layer):
        """Add links both ways, pruning each neighbor list to m entries."""
        raise NotImplementedError  # see Chapter 33
```

The upper layers act like the express lanes of a skip list: a greedy walk crosses most of the space in a few long hops, and only the bottom layer, which holds every node, is searched widely.

**ANN index families**: graphs (HNSW; DiskANN's Vamana graph for SSD-resident data), inverted files over cluster centroids (IVF), and compressed vectors (product quantization), usually combined, as in IVF-PQ. FAISS and ScaNN are libraries that implement several of these. Trade-offs: query speed vs recall vs memory. HNSW is the most common retrieval layer in retrieval-augmented generation systems; [Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md) covers these structures in depth.

## 30.3 Time Series Databases

Time series data requires specialized structures for append-heavy workloads and time-range queries.

### Columnar Storage with Time Partitioning

```
Partitioning scheme:
/data/year=2024/month=01/day=15/hour=12/
    segment_000.parquet
    segment_001.parquet
    segment_002.parquet

Within segment (columnar):
| timestamp | cpu | memory | disk_io |
| 1705312800 | 45 | 32 | 1200 |
| 1705312801 | 47 | 31 | 1150 |
```

**Benefits**:
- Columnar: Efficient aggregation (only read needed columns)
- Time partitioning: Prune irrelevant partitions
- Segment size: Balance between query efficiency and write buffering

### Downsampling and Aggregation

**Retention tiers (rollups)**: Raw data → Downsampled → Long-term retention
```
Raw (second precision) → 1 hour rollup → 1 day rollup → 1 month rollup
Retention: 1 week         6 months        2 years          forever
```

**Aggregation algorithms**:
- **LTTB**: Largest Triangle Three Buckets for visual fidelity
- **Quantile sketches** (t-digest, DDSketch, KLL): approximate percentiles in small, mergeable summaries. Min, max, sum, and count are exact and merge trivially; percentiles need a sketch

## 30.4 Event Sourcing and CQRS

Event sourcing stores state as a sequence of events rather than current state.

### Event Store Structure

```python
class EventStore:
    def __init__(self):
        self.streams = {}  # aggregate_id -> [event]

    def append(self, aggregate_id, event):
        self.streams.setdefault(aggregate_id, []).append(event)

    def get_stream(self, aggregate_id, from_version=0):
        return self.streams.get(aggregate_id, [])[from_version:]

    def rebuild_state(self, aggregate_id):
        state = {}
        for event in self.get_stream(aggregate_id):
            state = apply_event(state, event)
        return state
```

**Benefits**: Complete audit trail, temporal queries, easy replay for debugging.

**Challenges**: Event schema evolution, eventual consistency, query complexity.

### CQRS (Command Query Responsibility Segregation)

Separate read and write models:
```
Command side (write):
- Handle commands (not queries)
- Aggregate events into state
- Publish to event bus

Query side (read):
- Maintain read models optimized for specific queries
- Subscribe to events for projection updates
- Materialized views for fast access
```

## 30.5 Sharding Patterns

Horizontal partitioning across multiple databases.

### Fixed Hash Slots

```
Slot ownership (a small table, changed only by rebalancing):
Physical Node A → slots 0-5460
Physical Node B → slots 5461-10922
Physical Node C → slots 10923-16383

Shard calculation:
slot  = hash(key) % NUM_SLOTS     (fixed forever, e.g. 16384)
owner = slot_table[slot]
```

This is Redis Cluster's scheme (16,384 slots, CRC16 of the key). It is a cousin of the consistent hash ring with virtual nodes: the modulus never changes, so a key's slot never changes, and adding a node means moving some whole slots to it and updating the slot table.

**Rebalancing**: Adding one node to n moves about 1/(n+1) of the keys, the minimum needed to give it a fair share. That holds for slots and for virtual nodes alike; having more slots or virtual nodes per node makes the shares more even, but does not change how many keys move.

### Tiering by Access Temperature

```
Hot data (top 1% of access):
- Replicated 3-5x across nodes
- Stored in memory or fast SSDs

Warm data (next 19%):
- Partitioned across cluster
- Standard replication factor (3)

Cold data (bottom 80%):
- Archived to cheaper storage
- Reduced replication (2)
- Accessed rarely
```

## 30.6 Consistency Patterns in Practice

### Saga Pattern for Distributed Transactions

Choreography vs orchestration:
```
Choreography (event-driven):
OrderCreated → InventoryReserve → PaymentCapture → OrderConfirmed
            ↓              ↓              ↓
         (rollback)     (rollback)     (rollback)

Orchestration (centralized):
Saga Orchestrator:
  1. Send ReserveInventory
  2. Receive InventoryReserved
  3. Send CapturePayment
  4. Receive PaymentCaptured
  5. Send ConfirmOrder
  (On failure, send compensating transactions)
```

### Two-Phase Commit (2PC)

Distributed transaction protocol:
```
Phase 1 - Prepare:
1. Coordinator asks all participants to prepare
2. Participants vote Yes/No (locks resources)
3. If all Yes, proceed to commit; otherwise abort

Phase 2 - Commit:
1. Coordinator sends commit to all participants
2. Participants apply changes, release locks
3. Coordinator confirms completion
```

**Problems**: Blocking, coordinator failure, latency.

## 30.7 Observability Data Structures

### Distributed Tracing

Span graph for request flow:
```python
import time


class Span:
    def __init__(self, name, trace_id, span_id, parent_id=None):
        self.name = name
        self.trace_id = trace_id
        self.span_id = span_id
        self.parent_id = parent_id
        self.start_ns = time.time_ns()  # wall clock, comparable across hosts
        self.end_ns = None
        self.attributes = {}  # key-value metadata
        self.events = []      # timestamped annotations within the span

    def finish(self):
        self.end_ns = time.time_ns()

    def duration_ms(self):
        return (self.end_ns - self.start_ns) / 1_000_000
```

The field names follow OpenTelemetry, which has replaced OpenTracing (archived in 2022) and OpenCensus as the standard tracing model.

**Trace assembly**: Child spans attached to parents via span_id/parent_id. Hierarchical tree represents causal relationship.

### Metric Aggregation

Time-series aggregation with downsampling:
```
Raw metrics (every 10s):
[23, 25, 22, 28, 24, ...]

1-minute rollup:
avg: 24.4, max: 28, min: 22, p50: 24, p95: 27, p99: 28

1-hour rollup:
avg: 24.1, max: 45 (spike during incident), p99: 38
```

Averages roll up if you keep sum and count, and max of maxes is exact. Percentiles do not roll up: the hourly p99 is not the average, or the maximum, of sixty per-minute p99s. To report correct percentiles over any window, store a histogram or a mergeable quantile sketch per interval and merge those.

**Cardinality management**: High-cardinality labels (user IDs, request IDs) must be aggregated before storage.

---

## Where this connects

- [Chapter 29: System Design as Data Structure Composition](ch29-system-design-as-data-structure-composition.md). The component structures these patterns compose
- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). The vector-search structures behind modern recommendation
- [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). HNSW, IVF, and product quantization in depth
