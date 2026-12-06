# Chapter 33: Vector Indexes: Nearest Neighbor Search at Embedding Scale

## 33.1 From Documents to Points

An **embedding** is a fixed-length array of floats produced by a neural network, arranged so that inputs with similar meaning land near each other. A sentence about refund policy and a sentence about getting your money back become two 768-dimensional points a short distance apart, while a sentence about volcanoes lands far away. Once text, images or audio are points, "find things like this" becomes a geometric query: **k nearest neighbors (kNN)**.

The exact answer is easy to state and expensive to compute. Compare the query with every stored vector and keep the k closest. That is O(n·d) per query. At 10 million vectors of 768 float32 dimensions, it means reading about 30 GB and doing 7.7 billion multiply-adds for every single query: on the order of a second on one machine, far too slow for an interactive system and absurd at a billion vectors.

The obvious fix, a spatial tree, does not survive the dimensionality. [Chapter 15](../volume-3/ch15-spatial-and-geometric-data-structures.md) showed why a KD-tree degrades: its pruning test ("could the far side of this splitting plane hold something closer?") almost always answers yes once there are dozens of dimensions, because in high dimensions distances concentrate and nearly every cell is about as close as every other. At 768 dimensions a KD-tree visits essentially every leaf and loses to a plain scan, because the scan at least reads memory sequentially.

So every structure in this chapter gives up exactness. It returns *approximately* the k nearest neighbors and is judged by **recall**: the fraction of the true top k it actually found. [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md) surveyed the main families in one paragraph each. This chapter opens them up, and the punchline is that each one is a structure from earlier in the book wearing new clothes: clustering plus inverted lists, a lookup table, a skip list built from a graph, and a disk layout tuned for block reads.

## 33.2 Distance Metrics and Normalization

Three similarity functions cover almost every deployment:

| Metric | Formula | Notes |
|--------|---------|-------|
| L2 (Euclidean) | Σ(aᵢ − bᵢ)² | Usually the squared form; the square root does not change the order |
| Inner product | Σ aᵢbᵢ | Larger is more similar; not a true metric |
| Cosine | (a·b) / (‖a‖‖b‖) | Inner product of the normalized vectors |

The useful fact is that **for unit-length vectors all three produce the same ranking.** If ‖a‖ = ‖b‖ = 1, then ‖a − b‖² = 2 − 2(a·b), so minimizing L2 distance and maximizing inner product or cosine pick the same neighbors. The standard practice follows: normalize every vector once at ingestion and once per query, then use whichever operation the index computes fastest, usually inner product.

Without normalization, inner product search (maximum inner product search, MIPS) is a different and harder problem. Inner product violates the triangle inequality, and a long vector can be the "nearest" neighbor of almost everything, including points closer to something else. Some models are trained so that vector length carries meaning (popularity, confidence) and must not be normalized away. In that case use an index that supports MIPS directly, which is exactly the problem ScaNN's anisotropic quantization was designed for. Check which metric the embedding model was trained with; using the wrong one silently degrades results without raising any error.

## 33.3 The Flat Index: The Baseline Everything Is Measured Against

A **flat index** is an array of vectors and a linear scan with a bounded max-heap holding the best k seen so far ([Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md)). Build is O(n), query is O(n·d + n log k), memory is n·d·4 bytes, and recall is exactly 1.0.

Do not dismiss it. A flat index over 100,000 vectors answers in milliseconds with SIMD, has no parameters to tune, supports deletion trivially, and handles any filter by skipping rows. Below roughly a million vectors it is often the right production choice. Above that, it remains essential as the **ground truth** that every approximate index is measured against (section 33.10). Its structure is the contiguous array of [Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md), and its speed comes from the sequential access [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md) praised: it is bandwidth-bound, never latency-bound.

## 33.4 IVF: Clustering Plus Inverted Lists

The **inverted file index (IVF)** is the oldest idea here and the easiest to reason about. Run k-means on a sample of the data to find `nlist` centroids, called the **coarse quantizer**. Assign every vector to its nearest centroid and append it to that centroid's list. The result is exactly an inverted index ([Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md)), where the "terms" are cluster IDs and each posting list holds the vectors in that cluster.

```
Build:  centroids = kmeans(sample, nlist)
        for v in data: lists[nearest(centroids, v)].append(v)

Query:  probe = the nprobe centroids nearest to q      O(nlist · d)
        scan only those lists, keep top k in a heap     O(nprobe · n/nlist · d)
```

The tuning knob is **nprobe**, the number of lists scanned. With nprobe = 1 a query scans about 1/nlist of the data and misses any true neighbor that sits just across a cluster boundary, which is common because queries do not respect Voronoi cells. Raising nprobe recovers those neighbors at linear cost; nprobe = nlist is a flat scan with extra steps. A common rule of thumb sets nlist on the order of √n, so with n = 100 million, nlist ≈ 10,000 lists of 10,000 vectors each, and nprobe = 32 scans 0.3% of the data.

IVF's strengths are structural. Lists are contiguous arrays, so scanning them is sequential and SIMD-friendly. The memory overhead is one list ID per vector. Inserts are cheap (find nearest centroid, append), and deletes are easy. Its weaknesses: the centroids are trained once, so if the data distribution drifts the lists become unbalanced and recall falls until you retrain; and recall at a fixed nprobe is lower than a graph index at comparable cost.

## 33.5 Product Quantization and Asymmetric Distance

IVF reduces how many vectors a query touches. **Product quantization (PQ)** reduces how many bytes each one costs, and at a billion vectors bytes are the binding constraint.

Split each d-dimensional vector into m sub-vectors of d/m dimensions. Run k-means separately in each subspace with 256 centroids. Now replace each sub-vector by the one-byte index of its nearest centroid. A 768-dimensional float32 vector (3,072 bytes) with m = 96 becomes 96 bytes: a 32× reduction. The "product" in the name is that the effective codebook is the Cartesian product of the subspace codebooks, 256⁹⁶ possible reconstructions, from tables that store only 96 × 256 centroids.

The worked memory calculation for one billion 768-dimensional vectors:

| Representation | Bytes per vector | Total for 10⁹ vectors |
|----------------|------------------|-----------------------|
| float32 | 3,072 | 3.07 TB |
| float16 | 1,536 | 1.54 TB |
| int8 scalar quantization | 768 | 768 GB |
| PQ, m = 96, 8 bits | 96 | 96 GB |
| PQ, m = 48, 8 bits | 48 | 48 GB |

The codebooks themselves cost 96 × 256 × 8 dimensions × 4 bytes ≈ 786 KB, negligible. The difference between 3 TB, which needs a cluster, and 96 GB, which fits in one server's RAM, is the whole reason PQ exists.

The clever part is the query. **Asymmetric distance computation (ADC)** keeps the query at full precision and never decompresses the database vectors. For each subspace j, compute the distance from the query's j-th sub-vector to all 256 centroids once, giving an m × 256 lookup table. The approximate distance to any database vector is then m table lookups and additions, indexed by its code bytes:

```python
import random

def sqdist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))

def kmeans(points, k, iters=10, seed=0):
    rng = random.Random(seed)
    cents = rng.sample(points, k)
    for _ in range(iters):
        groups = [[] for _ in range(k)]
        for p in points:
            groups[min(range(k), key=lambda c: sqdist(p, cents[c]))].append(p)
        cents = [[sum(col) / len(g) for col in zip(*g)] if g else cents[i]
                 for i, g in enumerate(groups)]
    return cents

class ProductQuantizer:
    def __init__(self, dim, m, ksub=256, seed=0):
        assert dim % m == 0 and ksub <= 256
        self.m, self.ds, self.ksub, self.seed = m, dim // m, ksub, seed

    def _sub(self, v, j):
        return v[j * self.ds:(j + 1) * self.ds]

    def train(self, data):                 # k-means per subspace
        self.books = [kmeans([self._sub(v, j) for v in data], self.ksub,
                             seed=self.seed + j) for j in range(self.m)]

    def encode(self, v):                   # O(ksub * d): one byte per subspace
        return bytes(min(range(self.ksub),
                         key=lambda c: sqdist(self._sub(v, j), self.books[j][c]))
                     for j in range(self.m))

    def table(self, q):                    # O(ksub * d), once per query
        return [[sqdist(self._sub(q, j), c) for c in self.books[j]]
                for j in range(self.m)]

    def adc(self, tab, code):              # O(m): lookups only, no vector math
        return sum(tab[j][c] for j, c in enumerate(code))

rng = random.Random(1)
data = [[rng.gauss(0, 1) for _ in range(32)] for _ in range(500)]
pq = ProductQuantizer(dim=32, m=8, ksub=16)
pq.train(data)
codes = [pq.encode(v) for v in data]       # 8 bytes each instead of 128
tab = pq.table(data[0])
print(sorted(range(len(codes)), key=lambda i: pq.adc(tab, codes[i]))[:5])
```

Building the table costs the same as one full-precision distance per centroid, 256 × d operations, and is then amortized over millions of codes. At m = 96 the table holds 24,576 floats (96 KB), small enough to stay in L2 cache while the scan streams codes from memory. Production implementations go further, using 4-bit codes so that a 16-entry table fits in a SIMD register and lookups become shuffle instructions.

PQ is lossy, so its distances are estimates and its top k is noisy. The standard composition is **IVF-PQ**: IVF picks which lists to scan, PQ makes scanning them cheap, and a final **re-ranking** step reloads full-precision vectors for the best few hundred candidates (from RAM or SSD) to fix the order. PQ usually encodes the *residual* (vector minus its IVF centroid) rather than the raw vector, because residuals have smaller spread and quantize more accurately.

## 33.6 HNSW: A Skip List Made of Neighbors

<figure>
{{#include ../images/hnsw-layers.svg}}
<figcaption>HNSW search: long hops on sparse upper layers, then a local walk on the dense bottom layer.</figcaption>
</figure>

**Hierarchical Navigable Small World (HNSW)** graphs are the default index in most vector databases, and the clearest way to understand them is as two structures you already know, fused.

The first is a **proximity graph** ([Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md)): every vector is a node connected to a handful of near neighbors. To search, start anywhere and greedily move to whichever neighbor is closer to the query, stopping when no neighbor improves. On a well-built graph this walk converges on the query's neighborhood. Its weakness is that a walk from a random start takes many short hops to cross the space.

The second is a **skip list** ([Chapter 8](../volume-1/ch08-self-balancing-trees.md)), which solves exactly that problem for sorted lists by adding sparse express lanes. HNSW stacks proximity graphs the same way. Every node lives on layer 0. Each node is assigned a maximum layer at random:

```
level = floor(−ln(U) · mL)      U uniform in (0, 1],  mL = 1 / ln(M)
P(level ≥ l) = M^(−l)
```

With M = 16, one node in 16 reaches layer 1, one in 256 reaches layer 2, and so on, giving about log_M(n) layers, the same geometric distribution a skip list gets from coin flips. Because upper layers are sparse, their edges connect points that are far apart. A search enters at the top layer's single entry point, greedily walks until it reaches a local minimum, drops to the same node on the layer below, and continues. The upper layers move the search across the space in a few long hops; layer 0 does the precise local work.

Three parameters control the structure:

| Parameter | Controls | Typical | Tradeoff |
|-----------|----------|---------|----------|
| `M` | Neighbors per node (2M on layer 0) | 16 | Higher recall and memory; slower inserts |
| `efConstruction` | Candidate list size while inserting | 100 to 400 | Better graph, slower build |
| `efSearch` | Candidate list size while querying | 50 to 500 | The main recall versus latency knob |

The search within one layer is a best-first search with two heaps. A **min-heap of candidates** yields the closest unexpanded node. A **max-heap of results**, bounded to ef entries, keeps the best ef nodes found so far with the worst on top. The loop stops when the closest remaining candidate is farther than the worst result, because nothing reachable through it can improve the result set. On upper layers ef = 1, which is pure greedy descent. On layer 0 ef = efSearch, which lets the search keep exploring past local minima.

Insertion runs the same search for the new vector, then links it to M neighbors chosen by a **diversity heuristic**: take candidates in order of distance, but keep one only if it is closer to the new node than to any neighbor already kept. Without this, all M links can point into one tight cluster, and the graph loses the edges that bridge clusters. When linking back pushes an existing node over its degree cap, its neighbor list is re-pruned with the same heuristic.

```python
import heapq, math, random

def l2(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))

class HNSW:
    def __init__(self, M=8, ef_construction=64, seed=0):
        self.M, self.M0, self.efc = M, 2 * M, ef_construction
        self.mL = 1 / math.log(M)
        self.rng = random.Random(seed)
        self.vecs, self.links = [], []    # links[id][layer] -> neighbor ids
        self.deleted = set()              # tombstones
        self.entry, self.top = None, -1

    def _search_layer(self, q, entries, ef, layer):
        visited = set(entries)
        cand = [(l2(q, self.vecs[e]), e) for e in entries]
        heapq.heapify(cand)                           # min-heap: closest first
        best = [(-d, e) for d, e in cand]
        heapq.heapify(best)                           # max-heap: worst on top
        while cand:
            d, c = heapq.heappop(cand)
            if d > -best[0][0]:
                break                                 # nothing left can improve
            for n in self.links[c][layer]:
                if n not in visited:
                    visited.add(n)
                    dn = l2(q, self.vecs[n])
                    if len(best) < ef or dn < -best[0][0]:
                        heapq.heappush(cand, (dn, n))
                        heapq.heappush(best, (-dn, n))
                        if len(best) > ef:
                            heapq.heappop(best)
        return sorted((-d, e) for d, e in best)       # ascending distance

    def _select(self, cands, m):
        # Diversity heuristic: keep c only if it is closer to the base
        # point than to every neighbor already kept.
        kept = []
        for d, c in cands:
            if all(d < l2(self.vecs[c], self.vecs[k]) for k in kept):
                kept.append(c)
                if len(kept) == m:
                    break
        return kept

    def insert(self, vec):                # ~O(log n) layers, ef_construction work each
        nid, level = len(self.vecs), int(-math.log(1 - self.rng.random()) * self.mL)
        self.vecs.append(vec)
        self.links.append([[] for _ in range(level + 1)])
        if self.entry is None:
            self.entry, self.top = nid, level
            return nid
        ep = [self.entry]
        for layer in range(self.top, level, -1):      # greedy descent, ef = 1
            ep = [self._search_layer(vec, ep, 1, layer)[0][1]]
        for layer in range(min(level, self.top), -1, -1):
            found = self._search_layer(vec, ep, self.efc, layer)
            self.links[nid][layer] = self._select(found, self.M)
            cap = self.M0 if layer == 0 else self.M
            for n in self.links[nid][layer]:
                self.links[n][layer].append(nid)
                if len(self.links[n][layer]) > cap:   # re-prune the neighbor
                    v = self.vecs[n]
                    cs = sorted((l2(v, self.vecs[x]), x) for x in self.links[n][layer])
                    self.links[n][layer] = self._select(cs, cap)
            ep = [e for _, e in found]
        if level > self.top:
            self.entry, self.top = nid, level
        return nid

    def search(self, q, k=10, ef=50):     # ~O(log n) hops, ef bounds the beam
        if self.entry is None:
            return []
        ep = [self.entry]
        for layer in range(self.top, 0, -1):
            ep = [self._search_layer(q, ep, 1, layer)[0][1]]
        found = self._search_layer(q, ep, max(ef, k), 0)
        return [e for _, e in found if e not in self.deleted][:k]

    def delete(self, nid):                # O(1): still routes, never returned
        self.deleted.add(nid)

def recall_at_k(index, data, queries, k=10, ef=50):
    hits = 0
    for q in queries:
        truth = {i for _, i in heapq.nsmallest(k, ((l2(q, v), i) for i, v in enumerate(data)))}
        hits += len(truth & set(index.search(q, k, ef)))
    return hits / (k * len(queries))

if __name__ == "__main__":
    rng = random.Random(42)
    data = [[rng.gauss(0, 1) for _ in range(12)] for _ in range(1000)]
    index = HNSW(M=8, ef_construction=64)
    for v in data:
        index.insert(v)
    queries = [[rng.gauss(0, 1) for _ in range(12)] for _ in range(30)]
    for ef in (10, 40, 120):
        print("efSearch", ef, "recall@10", round(recall_at_k(index, data, queries, 10, ef), 3))
```

The printed recall climbs toward 1.0 as efSearch grows, which is the curve you tune in production. Complexity is empirical rather than guaranteed: search and insert behave like O(log n) hops with M·ef distance evaluations per layer, and memory is O(n·(d + M)). There is no worst-case bound; a pathological dataset can defeat any greedy graph walk.

**Deletion is the awkward part.** Removing a node outright breaks the paths that ran through it, and repairing its neighbors' links properly costs about as much as reinserting them. So libraries such as hnswlib mark deleted nodes with a **tombstone**, exactly as the `delete` method above does: the node still serves as a stepping stone during traversal but is filtered from results. Tombstones accumulate, wasting memory and pulling result sets below k when many of the best candidates are dead. The remedies are reusing tombstoned slots for new inserts or rebuilding the index periodically. This is the same compaction problem as an LSM tree, and [Chapter 34](ch34-retrieval-augmented-generation-as-data-structure-composition.md) shows vector databases solving it the same way.

The other cost is memory. HNSW needs random access to every vector during traversal, so all of them, plus about 2M four-byte links per node on layer 0, must sit in RAM. At a billion 768-dimensional vectors that is over 3 TB. HNSW over PQ codes reduces that, at a recall cost, but the honest summary is that HNSW is the best in-memory index and a poor fit for data that does not fit in memory.

## 33.7 Graphs on Disk: DiskANN and Vamana

Putting HNSW on an SSD naively fails for the reason [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md) predicts: every hop is a dependent random read of roughly 100 microseconds, and a search with hundreds of hops takes tens of milliseconds. **DiskANN** redesigns the graph around the block device.

Its graph, **Vamana**, is a single flat layer. The hierarchy is replaced by a pruning rule (RobustPrune) with a parameter α > 1, typically around 1.2, which keeps some longer edges that HNSW's heuristic would discard. Those long edges give the graph a small diameter, so a search needs few hops, and on disk the number of hops *is* the latency.

The layout matters as much as the graph:

- **On SSD**, each node's full-precision vector and its neighbor list are stored together in one fixed-size record aligned to the device's 4 KB read unit. One hop is one read that returns both the vector (for exact distance) and the edges (for the next step).
- **In RAM**, only PQ codes for every vector are kept, enough to estimate distances and decide which neighbors to fetch next.
- **Beam search** expands the W most promising nodes per round and issues their W reads in parallel, using the SSD's internal parallelism to hide latency.

The original paper reported indexing and serving a billion points (the SIFT1B benchmark) from a single workstation with 64 GB of RAM and an inexpensive SSD, at under 3 ms mean latency and 95% 1-recall@1, where in-memory indexes compressed to a similar footprint plateaued near 50%. The cost is build time and update complexity: the graph is built offline, and follow-up work was needed to support streaming inserts and deletes.

## 33.8 Cheaper Vectors: Scalar, Binary and Matryoshka Quantization

PQ is the most aggressive compression, but three simpler schemes are widely used, often as a first pass before re-ranking.

**Scalar quantization (int8)** maps each dimension's observed range linearly onto 256 levels. It gives 4× compression, distance computation stays a plain dot product on integers, and the recall loss is usually small. It is the safest first step when memory is tight.

**Binary quantization** keeps one bit per dimension: the sign. A 768-dimensional vector becomes 96 bytes (32×, the same size as PQ with m = 96 by coincidence), and distance becomes Hamming distance, an XOR followed by a population count, among the cheapest operations a CPU has. Quality depends heavily on the embedding model; some tolerate it well and others lose too much. The standard pattern is **oversample then rescore**: retrieve 4 to 10 times k candidates by Hamming distance, then re-rank them with full-precision or int8 vectors.

**Matryoshka truncation** is a property of how the model was trained rather than an index technique. Matryoshka Representation Learning trains embeddings so that every prefix is itself a usable embedding: the first 256 of 768 dimensions carry most of the information. Truncating (and re-normalizing) cuts memory and distance cost proportionally. It only works for models trained this way; truncating an ordinary embedding throws away information at random. It composes naturally into a **funnel**: search a short prefix to get candidates, then re-rank with the full vector.

All four (int8, binary, PQ, truncation) are the same bargain stated in [Chapter 14](../volume-3/ch14-probabilistic-data-structures.md): trade a bounded loss of accuracy for a large saving in space, then recover accuracy cheaply on a small candidate set.

## 33.9 Filtered Search

Real queries carry conditions: documents from this tenant, products in stock, articles after March. Combining a filter with ANN is harder than it looks, and the difficulty is structural. Let s be the **selectivity**, the fraction of vectors that pass the filter.

**Post-filtering** runs ANN for some k′ candidates and discards those that fail. To expect k survivors you need k′ ≈ k/s. At s = 50% that is cheap; at s = 0.1% a top-10 query must retrieve 10,000 candidates, far beyond any normal efSearch, and in practice returns too few results.

**Pre-filtering** computes the set of passing IDs first (from a bitmap or B-tree index), then searches only those. If the allowed set is small, a brute-force scan over it is both exact and cheap: O(s·n·d). If it is large, you want the ANN index, but restricted to the allowed set.

**Filtering inside a graph traversal** is where graphs break. If the search refuses to step onto nodes that fail the filter, it walks the *induced subgraph* of passing nodes, and for a selective filter that subgraph is not connected: passing nodes sit in islands with no surviving edges between them, and the greedy walk gets stuck in whichever island it enters first. Recall collapses with no error raised. The workarounds are all compromises: traverse failing nodes but never return them (correct but slow when most nodes fail), add extra edges per common filter value at build time (the approach of Filtered-DiskANN and of some vector databases), or estimate selectivity and switch to brute force over the allowed set below a threshold.

IVF degrades more gracefully: it scans whole lists and skips failing rows, so connectivity is not an issue, though a selective filter can still leave the probed lists with too few survivors. When a filter is always present and has few values (a tenant ID, a language), the robust answer is to **partition** by it and build a separate index per value, so the filter becomes routing rather than search. [Chapter 34](ch34-retrieval-augmented-generation-as-data-structure-composition.md) returns to this as a multi-tenancy decision.

## 33.10 Measuring Recall

Recall is defined against the flat index:

```
recall@k = |ANN top k  ∩  exact top k| / k
```

The `recall_at_k` function in section 33.6 is the whole procedure. Three practices make the number meaningful. Use **real queries**, or a held-out sample of the data, because recall on random vectors says little about recall on your distribution. **Sweep the knob** (efSearch, nprobe, rescoring depth) and plot recall against queries per second; an index is a curve, not a point, which is how the public ann-benchmarks comparisons present results. And **measure at production size and with production filters**, because recall at one million vectors does not predict recall at one hundred million, and unfiltered recall does not predict filtered recall.

Note what this recall does *not* measure: whether the nearest vectors are actually relevant. ANN recall compares against exact search in embedding space; whether that space reflects relevance is the embedding model's job. Chapter 34 separates these two kinds of recall carefully, because confusing them is a common way to optimize the wrong component.

## 33.11 Choosing an Index

| Index | Memory per 768-d vector | Build | Updates | Recall | Best for |
|-------|-------------------------|-------|---------|--------|----------|
| Flat | 3,072 B | O(n) | Trivial | Exact | Under ~1M vectors; ground truth; heavy filters |
| IVF-Flat | ~3,072 B | k-means | Easy | High with large nprobe | Large data, cheap inserts, filter-friendly |
| IVF-PQ | 48 to 96 B + rerank | k-means + codebooks | Easy; retrain on drift | Medium, high with rerank | Billion scale in RAM |
| HNSW | 3,072 B + ~2M links | O(n log n), slow | Inserts good, deletes via tombstones | Highest in memory | Latency-critical, fits in RAM |
| DiskANN | PQ codes in RAM, rest on SSD | Slow, offline | Harder | High | Billion scale on one node |
| Binary / int8 + rescore | 96 B / 768 B | O(n) | Trivial | Good after rescoring | Cheap first pass |

The decision rule is short. Fits in RAM and latency matters most: HNSW. Too big for RAM and one machine is required: DiskANN or IVF-PQ with rerank. Small, heavily filtered, or needing exact answers: flat. Unsure: start flat, measure, and move up only when the numbers force you to.

## 33.12 Historical Context

The inverted-list half of IVF comes from text retrieval, and its adoption for vectors traces to Josef Sivic and Andrew Zisserman's "Video Google" (ICCV 2003), which quantized image descriptors into "visual words" with k-means so that images could be retrieved with the inverted-file machinery of text search engines.

Hervé Jégou, Matthijs Douze and Cordelia Schmid introduced product quantization with asymmetric distance computation in "Product Quantization for Nearest Neighbor Search" (IEEE TPAMI, 2011), which also presented the IVF-plus-PQ composition. Jeff Johnson, Matthijs Douze and Hervé Jégou's "Billion-scale similarity search with GPUs" (arXiv, 2017) described the GPU implementation behind FAISS, the library from Facebook AI Research that made these indexes a standard tool.

Yury Malkov and Dmitry Yashunin posted HNSW to arXiv in 2016 and published it in IEEE TPAMI (online in 2018, in the April 2020 print issue), building on Malkov and colleagues' earlier single-layer navigable small world graphs and drawing the skip-list analogy explicitly. Suhas Jayaram Subramanya and colleagues at Microsoft Research presented DiskANN and the Vamana graph at NeurIPS 2019. Ruiqi Guo and colleagues at Google introduced ScaNN's anisotropic vector quantization at ICML 2020, a loss that penalizes quantization error parallel to the data point more than error orthogonal to it, because the parallel component is what distorts inner products. Matryoshka Representation Learning came from Aditya Kusupati and colleagues at NeurIPS 2022.

The arrival of large embedding models turned these from specialist research structures into infrastructure within a few years, a clean instance of [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md)'s observation that structures succeed when a workload shift creates a genuinely new query type.

---

## Where this connects

- [Chapter 15: Spatial and Geometric Data Structures](../volume-3/ch15-spatial-and-geometric-data-structures.md). Why KD-trees fail at embedding dimensionality
- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). The one-paragraph survey this chapter expands
- [Chapter 8: Self-Balancing Trees](../volume-1/ch08-self-balancing-trees.md). The skip list that HNSW's layers imitate
- [Chapter 9: Heaps and Priority Queues](../volume-1/ch09-heaps-and-priority-queues.md). The candidate min-heap and bounded result max-heap
- [Chapter 11: Graphs: Modeling Relationships](../volume-2/ch11-graphs-modeling-relationships.md). Proximity graphs and best-first traversal
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). Why DiskANN packs each node into one SSD block
- [Chapter 30: Advanced System Patterns and Case Studies](../volume-5/ch30-advanced-system-patterns-and-case-studies.md). The inverted index that IVF reuses
- [Chapter 34: Retrieval-Augmented Generation as Data Structure Composition](ch34-retrieval-augmented-generation-as-data-structure-composition.md). Where the vector index sits in a full retrieval system
- [Chapter 35: Knowledge Graphs as Data Structures](ch35-knowledge-graphs-as-data-structures.md). Explicit graphs of facts, as opposed to proximity graphs of vectors
- [Chapter 36: Agent Memory as Data Structures](ch36-agent-memory-as-data-structures.md). Vector indexes as one tier of an agent's memory
- [Chapter 37: Inside the Model Server](ch37-inside-the-model-server.md). The embedding and inference side that produces the vectors
