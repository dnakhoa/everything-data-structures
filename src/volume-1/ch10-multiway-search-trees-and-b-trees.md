# Chapter 10: Multiway Search Trees and B-Trees

## 10.1 Beyond Binary: The Need for Multiway Trees

Binary trees require O(log n) levels, which means O(log n) disk accesses for large trees stored on disk. If each level requires a disk read, this is still costly.

B-trees solve this by allowing more than two children per node:

```
Binary tree for 1 million keys:
Height ≈ 20 (with good balance)
Disk accesses for search: 20

B-tree with 1000 children per node:
Height ≈ 3
Disk accesses for search: 3
```

This dramatic reduction in height makes B-trees ideal for disk-based storage.

## 10.2 B-Tree Definition

A B-tree of order m satisfies:

1. Every node has at most m children
2. Every internal node (except root) has at least ⌈m/2⌉ children
3. The root has at least 2 children (unless it's a leaf)
4. A node with k children contains k-1 keys
5. All leaves appear at the same depth

**Height bound.** Let t = ⌈m/2⌉, the minimum number of children of an internal non-root node. The root has at least 2 children, so level 1 has at least 2 nodes, level 2 at least 2t, and level h at least 2t^(h−1). Each non-root node holds at least t − 1 keys, so a tree of height h holds n ≥ 1 + 2(t^h − 1) keys, which gives:

h ≤ log_t((n + 1) / 2)

With m = 1000 (t = 500) and a billion keys, h ≤ 3: four levels, and the top two usually stay cached in memory.

```
B-tree of order 5 (max 4 keys, 5 children):
        ┌───────────────┐
        │ 20 │ 40 │ 60 │
        └───────────────┘
       /    │    │    \
   [0-20) [20-40) [40-60) [60+)
```

## 10.3 B-Tree Operations

<figure>
{{#include ../images/btree-split.svg}}
<figcaption>A node split. The median rises to the parent, keeping every leaf at equal depth.</figcaption>
</figure>

### Search

Similar to BST but with linear search within nodes:

```python
def btree_search(node, key):
    i = 0
    while i < len(node.keys) and key > node.keys[i]:
        i += 1

    if i < len(node.keys) and key == node.keys[i]:
        return (node, i)  # Found

    if node.is_leaf:
        return None  # Not found

    return btree_search(node.children[i], key)
```

### Insert

1. Find leaf where key belongs
2. Insert key (split if node is full)

This top-down version splits every full node it meets on the way down, so a parent always has room for the median that a split pushes up. It needs MAX_KEYS = 2t − 1 (odd) for some minimum degree t, an order m = 2t tree, so that a full node has a single median key. Splitting the root is the only way the tree grows taller, which is why all leaves stay at the same depth.

```python
def btree_insert(root, key):
    if len(root.keys) == MAX_KEYS:
        # Split root: the only operation that adds a level
        root = split_root(root)
    _insert(root, key)
    return root  # Caller must keep the (possibly new) root

def _insert(node, key):
    i = 0
    while i < len(node.keys) and key > node.keys[i]:
        i += 1

    if node.is_leaf:
        node.keys.insert(i, key)
    else:
        if len(node.children[i].keys) == MAX_KEYS:
            split_child(node, i)
            if key > node.keys[i]:
                i += 1
        _insert(node.children[i], key)
```

### Splitting Nodes

When a node is full, split it:

```
Full node with 5 keys (MAX_KEYS for t = 3):
    ┌─────────────────┐
    │10│20│30│40│50│  ← Split into:
    └─────────────────┘
           ↓
    ┌───────┐   ┌───────┐
    │10│20│  │  │40│50│  (two nodes)
    └───┴───┘   └───┴───┘
           │
       ┌───┴───┐
       │  30   │  ← Median key goes up
       └───────┘
```

### Deletion

Deletion must keep every non-root node at least half full (at least ⌈m/2⌉ − 1 keys). It always removes a key from a leaf:

1. **Find the key.** If it is in an internal node, replace it with its inorder predecessor (the largest key in the subtree to its left) or successor, which always sits in a leaf, and delete that key from the leaf instead.
2. **If the leaf still has enough keys, stop.**
3. **Borrow.** If an adjacent sibling has a key to spare, rotate through the parent: the separating key in the parent moves down into the deficient node, and the sibling's nearest key moves up to replace it.
4. **Merge.** Otherwise both siblings are at the minimum. Combine the deficient node, the separating parent key and the sibling into one node, which is at most full. The parent has lost a key and may now be deficient itself, so repeat steps 2 to 4 one level up.
5. **Shrink.** If the merges reach the root and leave it with no keys, its single child becomes the new root and the tree loses a level.

```
Delete 20 (order 5, minimum 2 keys per non-root node):

        [30]                          [40]
       /    \        borrow          /    \
  [10 20]  [40 50 60]   →       [10 30]  [50 60]
```

The leaf [10 20] would drop to one key, so 30 comes down from the parent and 40 moves up from the sibling. Deletion, like insertion, touches O(h) = O(log_t n) nodes. Production systems often relax step 4: PostgreSQL, for example, does not merge B-tree pages as they become partly empty, and reclaims a page only once it is completely empty.

## 10.4 B+ Trees

B+ trees are optimized for range queries, common in databases.

### Differences from B-trees

1. Only leaves store data/values; internal nodes store only keys
2. Leaves are linked (usually doubly-linked)
3. Internal nodes are routing nodes: their keys are copies used only to choose a child, and every real key also appears in a leaf

```
B+ Tree (internal node):
          ┌────┬────┬────┐
          │ 20 │ 40 │ 60 │
          └────┴────┴────┘
         /     │    │     \
    keys < 20  │    │    keys ≥ 60
          20 ≤ k < 40   40 ≤ k < 60

Leaves (linked for range queries), one per child:
[10 15] → [25 30 35] → [40 50] → [60 70] → NULL
```

A range scan for 25 ≤ k ≤ 50 descends once to the leaf holding 25, then follows leaf links rightward until it passes 50, never revisiting internal nodes.

Advantages:
- More keys fit in internal nodes (higher fan-out, shallower)
- Leaves linked for efficient range scans
- All data at same depth (predictable I/O)

## 10.5 B* Trees

B* trees (described by Knuth in 1973) modify B-trees to keep nodes at least 2/3 full:
- Redistribute keys into a sibling with room before splitting
- Split only when a node and its sibling are both full, turning two full nodes into three nodes that are each about 2/3 full
- More space-efficient than B-trees

## 10.6 2-3 Trees and 2-3-4 Trees

2-3 trees are B-trees of order 3:
- 2-node: 1 key, 2 children
- 3-node: 2 keys, 3 children

```
2-node:          3-node:
    ┌───┐         ┌───────┐
    │ 5 │        │ 5 │ 8 │
    └─┬─┘         └───┬─┘
      │               /│\
```

2-3-4 trees are B-trees of order 4: they add a 4-node with 3 keys and 4 children. Inserting into a 4-node splits it, sending the middle key up, exactly as in Section 10.3.

These are conceptual foundations for understanding B-trees and for implementing in-memory balanced trees. A red-black tree is a binary encoding of a 2-3-4 tree, with red links joining the keys of one multiway node; Chapter 8 shows the mapping and how each red-black case corresponds to a split, borrow or merge here.

## 10.7 Real-World Applications

**Database Systems**:
- MySQL (InnoDB): B+ trees
- PostgreSQL: the default index type is a Lehman and Yao B-link tree, a B+ tree with right-sibling links for concurrent access; GiST, GIN, BRIN, SP-GiST and hash indexes cover other access patterns
- Oracle: B+ trees, B* trees
- SQL Server: B+ trees

**File Systems**:
- NTFS (Windows): B+ trees for directory indexes
- HFS+ (macOS before 2017): B-trees; APFS, its successor, also stores its metadata in B-trees
- ext4 (Linux): HTree, a fixed-depth hashed B-tree variant, for large directories; extent trees for file block maps
- ReiserFS: a B+ tree variant

**Knowledge Graphs**:
- RDF triple stores index each (subject, predicate, object) triple several times, once per useful key order (SPO, POS, OSP), so that any pattern with a known subject, predicate or object becomes a range scan. Apache Jena's TDB keeps each of these orderings in its own B+ tree (see [Chapter 35: Knowledge Graphs as Data Structures](../volume-6/ch35-knowledge-graphs-as-data-structures.md))

Not every key-value store uses B-trees: LevelDB, RocksDB and Cassandra are LSM trees (Section 10.9), built from an in-memory sorted structure and immutable sorted files on disk.

## 10.8 Performance Characteristics

| Aspect | Binary Tree | B-Tree (m=100) | B+ Tree |
|--------|-------------|----------------|---------|
| Height (1M keys) | ~20 | ~3 | ~3 |
| Disk accesses | 20 | 3 | 3 |
| Node size | Small | Block size | Block size |
| Range scan | Inefficient | Efficient | Most efficient |
| Fan-out | 2 | ~50-200 | ~50-200 |

## 10.9 Variations and Extensions

**B+-tree variants**:
- B*-tree: Higher utilization
- B+-tree with bulk loading
- Prefix B-trees: Compress keys

**LSM Trees** (Log-Structured Merge):
- Write-optimized alternative
- Used in Cassandra, RocksDB, LevelDB
- Components: memtable (in-memory), SSTables (disk)

**R-tree** (Guttman, 1984):
- A B-tree-like structure over rectangles: each internal entry stores the bounding box of its subtree
- For multi-dimensional range and nearest-neighbor queries
- Used in geographic databases (PostGIS spatial indexes are R-trees built on PostgreSQL's GiST framework)

## 10.10 Historical Context

B-trees were introduced by Rudolf Bayer and Edward McCreight in 1970 at Boeing Scientific Research Laboratories ("Organization and Maintenance of Large Ordered Indices", published in Acta Informatica in 1972). The authors never settled what the "B" stands for; McCreight later listed "balanced," "Bayer" and "Boeing" among the candidates, and others have suggested "broad" or "bushy."

The B+ tree variant appeared in the early 1970s, optimized for databases.

Douglas Comer's 1979 survey "The Ubiquitous B-Tree" (ACM Computing Surveys) showed how B-trees, and B+ trees in particular, had come to dominate database indexing.

---

## Where this connects

- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). The external-memory model that explains why B-trees exist
- [Chapter 14: Probabilistic Data Structures](../volume-3/ch14-probabilistic-data-structures.md). The Bloom filters that make LSM-tree reads viable
