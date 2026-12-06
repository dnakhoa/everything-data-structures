# Chapter 24: Research-Grade Data Structures

## 24.1 Introduction to Research-Grade Structures

Research-grade data structures push the boundaries of what is theoretically possible. They achieve remarkable space-time tradeoffs, often approaching information-theoretic lower bounds. These structures are essential for large-scale systems, specialized applications, and pushing the frontier of computer science.

## 24.2 Succinct Data Structures

### Conceptual Foundation

Succinct data structures store information in space close to the theoretical minimum while supporting efficient operations.

**Space Bounds** (Z = the information-theoretic minimum number of bits):
- **Implicit:** Z + O(1) bits
- **Succinct:** Z + o(Z) bits
- **Compact:** O(Z) bits
- **Compressed:** bounded by the data's entropy instead of Z, for example nH_k + o(n log σ) bits for a text of length n over an alphabet of size σ

### Rank and Select

```python
class SuccinctBitVector:
    def __init__(self, bits):
        self.bits = bits
        self.n = len(bits)
        self._build_rank()

    def _build_rank(self):
        # rank_block[b] = number of 1s before block b (an exclusive prefix sum)
        self.rank_block = [0]
        for start in range(0, self.n, 64):
            self.rank_block.append(self.rank_block[-1] + sum(self.bits[start:start + 64]))

    def rank(self, i):
        """Count of 1s in bits[0..i], inclusive. bits is a list of 0/1."""
        block = i // 64
        return self.rank_block[block] + sum(self.bits[block * 64: i + 1])

    def select(self, k):
        """Position of the k-th 1 (k counted from 1). Assumes 1 <= k <= rank(n - 1)."""
        lo, hi = 0, self.n - 1
        while lo < hi:
            mid = (lo + hi) // 2
            if self.rank(mid) < k:
                lo = mid + 1
            else:
                hi = mid
        return lo
```

This sketch shows the idea, not the real thing. Storing a full counter per 64 bits doubles the space, the in-block count scans up to 64 entries, and `select` is a binary search costing O(log n) rank calls. Production bit vectors use two levels of counters (Jacobson's superblocks and blocks) plus a hardware popcount for O(1) rank in o(n) extra bits, and Clark's sampled directory for O(1) select.

## 24.3 Succinct Trees (LOUDS, BP, DFUDS)

### Balanced Parentheses (BP)

Tree → balanced parentheses string where "(" means enter node, ")" means exit.

```python
def find_close(bp, i):
    """Find matching ')' for '(' at i"""
    depth = 1
    while depth > 0:
        i += 1
        depth += 1 if bp[i] == '(' else -1
    return i

def find_open(bp, i):
    """Find matching '(' for ')' at i"""
    depth = 1
    while depth > 0:
        i -= 1
        depth += 1 if bp[i] == ')' else -1
    return i
```

These linear scans show the semantics. Succinct BP implementations answer both in O(log n), or O(1) with more machinery, using a range min-max tree over the excess (opens minus closes) sequence.

### LOUDS (Level-Order Unary Degree Sequence)

Level-order traversal with unary degree encoding. Each node: (degree times '(') + ')'.

| Operation | Complexity |
|-----------|------------|
| Root | O(1) |
| Parent | O(1), via rank and select |
| i-th child | O(1) |
| Degree | O(1) |
| Subtree size | Not supported efficiently; use BP or DFUDS, which give O(1) |

## 24.4 Wavelet Matrices

### Conceptual Foundation

Wavelet matrices (Claude, Navarro and Ordóñez, 2015) reorganize the wavelet tree into log σ bitmaps of n bits each, one per bit level, with rank/select on each. This drops the tree's pointers, whose O(σ log n) bits dominate for large alphabets, while keeping the O(log σ) query bounds, and it is faster in practice.

**Improvements over Wavelet Tree:**
- No separate child arrays
- Better bit-level packing
- Same query complexity

## 24.5 FM-Index

### Conceptual Foundation

The FM-Index (Ferragina-Manzini) is a compressed self-indexing text index using the Burrows-Wheeler Transform.

**Key Components:**
- BWT string
- Occurrence counts (compressed)
- Suffix array samples
- LF-mapping

```python
def bwt(s):
    """Burrows-Wheeler Transform"""
    s = s + '$'
    suffixes = sorted(range(len(s)), key=lambda i: s[i:])
    return ''.join(s[i-1] for i in suffixes), suffixes
```

(Sorting suffixes by slicing is O(n² log n), fine for illustration; real builds use SA-IS or a similar linear-time suffix-array algorithm.)

The BWT's last column L is a permutation of the text, and the first column F is just L sorted. Two small tables make it searchable: `C[c]`, the number of characters smaller than c, and `Occ(c, i)`, the number of c's in `L[:i]`. Together they give the **LF-mapping**: row i of the sorted rotations, stepped back one character, becomes row `C[L[i]] + Occ(L[i], i)`. Walking LF repeatedly reads the text backwards, which is why the text itself can be discarded.

**Backward search** uses the same tables to count a pattern P without decompressing. It keeps the range of suffix-array rows whose suffixes start with the part of P matched so far, and extends the match one character to the left per step:

```python
# Continues from the bwt() block above.
def fm_tables(L):
    """C and Occ for a BWT string L. Occ is a full table here; real
    FM-indexes sample it, or store L in a wavelet tree, to stay compressed."""
    alphabet = sorted(set(L))
    C, total = {}, 0
    for c in alphabet:
        C[c] = total
        total += L.count(c)
    occ = {c: [0] * (len(L) + 1) for c in alphabet}   # occ[c][i]: c's in L[:i]
    for i, ch in enumerate(L):
        for c in alphabet:
            occ[c][i + 1] = occ[c][i] + (1 if ch == c else 0)
    return C, occ

def lf(i, L, C, occ):
    """Row of the rotation that starts one character earlier than row i."""
    c = L[i]
    return C[c] + occ[c][i]

def backward_search(pattern, L, C, occ):
    """Return the suffix-array row range [lo, hi) of pattern's occurrences."""
    lo, hi = 0, len(L)
    for c in reversed(pattern):
        if c not in C:
            return 0, 0
        lo = C[c] + occ[c][lo]
        hi = C[c] + occ[c][hi]
        if lo >= hi:
            return 0, 0
    return lo, hi

L, sa = bwt("abracadabra")
C, occ = fm_tables(L)
lo, hi = backward_search("abra", L, C, occ)
print(hi - lo, sorted(sa[lo:hi]))   # 2 [0, 7]
```

Counting costs O(|P|) table lookups regardless of text length. Locating keeps only every k-th suffix-array entry and walks LF from each matching row until it hits a sampled one, O(k) steps per occurrence. Genome aligners such as BWA and Bowtie run exactly this loop.

The same structures now index LLM training data: infini-gram (Liu et al., 2024) answers n-gram counts over trillions of tokens with suffix arrays, and infini-gram mini (2025) switches to an FM-index to make the index far smaller than a suffix array over the same text.

## 24.6 Cache-Oblivious Data Structures

### Conceptual Foundation

Cache-oblivious structures achieve optimal performance without knowing cache size M or block size B. They work well across all memory hierarchy levels.

**Key Idea:** Optimal algorithms for all configurations simultaneously.

### van Emde Boas Layout

```
Tree layout recursively:
VEB layout of a complete binary tree with height h:
- If h = 1: the single node
- Otherwise: cut the tree at half its height
    1. lay out the top subtree (height about h/2) recursively
    2. then lay out each of the ~√N bottom subtrees (height about h/2)
       recursively, one after another
```

Every subtree at the recursion level whose size is near B lands in O(1) blocks, and a root-to-leaf path crosses O(log_B N) of them.

**Search Complexity:** O(log_B N) I/Os, optimal.

## 24.7 External Memory Data Structures

### External Memory Model

Parameters: B (block size), M (memory size), and, in the Vitter-Shriver parallel disk model, D (number of independent disks).

| Structure | I/O Complexity |
|-----------|----------------|
| B-Tree | O(log_B N) |
| Buffer Tree | O(1/B log_M/B N) amortized |
| LSM Tree | O(1/B log_M/B N) amortized write |

### Log-Structured Merge Trees

LSM trees (LevelDB, RocksDB, Cassandra) achieve write-optimized storage:

```
Levels: L0, L1, L2, ..., L_k
- Each level T times larger than previous
- Data flows: MemTable → L0 → L1 → ... → Lk
- Compaction merges sorted runs
```

## 24.8 Fully Persistent Data Structures

### Persistence Types

| Type | Read Old | Write Current | Write Old | Merge |
|------|----------|---------------|-----------|-------|
| Partial | Yes | Yes | No | No |
| Full | Yes | Yes | Yes | No |
| Confluent | Yes | Yes | Yes | Yes |

### Fat Nodes

Store modification logs at each node:

```python
class FatNode:
    def __init__(self, value):
        self.value = value
        self.mod_log = []  # (time, field, old, new)
        self.left = None
        self.right = None

    def write(self, field, new_value, time):
        self.mod_log.append((time, field, getattr(self, field), new_value))
        setattr(self, field, new_value)
```

## 24.9 Conflict-Free Replicated Data Types (CRDTs)

### Conceptual Foundation

CRDTs achieve eventual consistency in distributed systems without coordination. In the state-based form, replicas merge with a join that is commutative, associative, and idempotent, so they converge whatever the order or repetition of merges (see [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md)). Operation-based CRDTs instead require concurrent operations to commute, and rely on causal, exactly-once delivery.

### G-Counter (Grow-only)

```python
class GCounter:
    def __init__(self, node_id):
        self.node_id = node_id
        self.counts = {node_id: 0}

    def increment(self):
        self.counts[self.node_id] += 1

    def merge(self, other):
        for node, count in other.counts.items():
            self.counts[node] = max(self.counts.get(node, 0), count)

    def value(self):
        return sum(self.counts.values())
```

### Common CRDT Types

| CRDT | Operations | Semantics |
|------|------------|-----------|
| G-Set | Add | Grow-only |
| 2P-Set | Add, Remove | Remove-wins; a removed element can never be re-added |
| LWW-Register | Assign | Last-write-wins |
| OR-Set | Add with tag, Remove observed tags | Add-wins |

## 24.10 Dynamic Graph Algorithms

### Holm-de Lichtenberg-Thorup (HDT)

Fully dynamic connectivity (insert edge, delete edge, "are u and v connected?") in O(log² n) amortized per update and O(log n / log log n) per query (Holm, de Lichtenberg and Thorup, 2001).

The structure maintains a spanning forest, stored in Euler tour trees, and gives every edge a level from 0 up to log n. The invariant is that the components formed by edges of level at least i have at most n/2^i vertices. Deleting a non-tree edge is trivial. Deleting a tree edge splits a tree, and the algorithm searches for a replacement among non-tree edges of the smaller half, starting at the deleted edge's level and moving down; each edge it inspects and rejects is pushed up one level. An edge can rise only log n times, which pays for the searching. Inserting an edge just places it at level 0.

### Dynamic Shortest Paths

| Type | Best Known |
|------|------------|
| Decremental SSSP, unweighted | O(mn) total (Even and Shiloach, 1981) |
| Fully dynamic APSP | Õ(n²) amortized per update (Demetrescu and Italiano, 2004; Thorup, 2004) |
| (1+ε)-approx | Near-linear |

## 24.11 String B-Trees

B-trees optimized for string keys (Ferragina and Grossi, 1999), with a Patricia trie inside each node so comparisons do not re-read whole keys. For a pattern P:

| Operation | I/O Complexity |
|-----------|----------------|
| Search | O(\|P\|/B + log_B n) |
| Prefix search | O(\|P\|/B + log_B n + occ/B) |
| Range search | O(\|P\|/B + log_B n + occ/B) |

## 24.12 Fractional Cascading

Accelerate searches in layered structures:

```python
def fractional_cascading_search(layers, query):
    """Search in multiple layers with caching"""
    pos = binary_search(layers[0], query)
    for i in range(1, len(layers)):
        # Use cached bounds from previous level
        cached_lower = layers[i-1].get_cached_lower(pos)
        pos = bounded_search(layers[i], query, cached_lower)
    return pos
```

**Speedup:** searching one key in k sorted catalogs costs O(log n + k) instead of O(k log n) (Chazelle and Guibas, 1986). Each catalog is augmented with a fraction of the next one's entries and pointers into it, so after one binary search every later position is found in O(1).

## 24.13 Melding Data Structures

Combine data structures efficiently:

| Structure | Meld Complexity |
|-----------|----------------|
| Fibonacci heap | O(1) |
| Binomial heap | O(log n) |
| Leftist heap | O(log n) |
| Skew heap | O(log n) amortized |

## 24.14 Research Frontiers

### Emerging Areas

| Area | Recent result | Why it matters |
|------|---------------|----------------|
| Open addressing | Farach-Colton, Krapivin and Kuszmaul (2025) disproved Yao's 1985 conjecture that uniform probing is optimal among greedy schemes | A textbook hash-table bound stood for 40 years and was wrong |
| Shortest paths | Duan, Mao, Mao, Shu and Yin (2025): directed SSSP in O(m log^(2/3) n), below the sorting barrier | Dijkstra with a Fibonacci heap is no longer the end of the story |
| Graph algorithms via dynamic structures | Chen, Kyng, Liu, Peng, Probst Gutenberg and Sachdeva (2022): maximum flow in almost-linear time | The algorithm is a long sequence of queries to a dynamic data structure |
| Learned indexes | PGM-index and ALEX, built from piecewise-linear models rather than neural networks; production use in Bigtable | Model the key distribution, then search locally |
| Graph-based vector search | Indyk and Xu (2023) proved worst-case bounds for one DiskANN variant and showed other popular indexes can degrade to linear-time queries | HNSW and DiskANN are used everywhere with almost no theory behind them |

### Open Problems

1. **Dynamic connectivity in O(log n).** The lower bound is Ω(log n) per operation (Pătraşcu and Demaine, 2006). The best amortized bounds are O(log n (log log n)²) randomized (Huang, Huang, Kopelowitz, Pettie and Thorup, 2017) and O(log² n / log log n) deterministic (Wulff-Nilsen, 2013).
2. **Dynamic optimality.** Are splay trees within a constant factor of the best binary search tree on every access sequence? Sleator and Tarjan conjectured it in 1985; the best proven ratio is O(log log n), by Tango trees (Demaine et al., 2004).
3. **Pairing heaps.** The amortized cost of `decrease-key` lies between Ω(log log n) and O(2^(2√(log log n))), and nobody knows where.
4. **Shortest paths.** How far below O(m + n log n) can directed single-source shortest paths with real weights go?

Cache-oblivious sorting, sometimes listed here, is settled: funnelsort is optimal under the tall-cache assumption, and Brodal and Fagerberg (2003) proved the assumption necessary.

---

## Where this connects

- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). Where this research is heading next
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). The cache-oblivious model several of these depend on
