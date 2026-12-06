# Chapter 9: Heaps and Priority Queues

## 9.1 The Heap Property

A binary heap is a complete binary tree satisfying the heap property (the binomial, Fibonacci and pairing heaps later in this chapter keep the heap property but drop the complete-binary-tree shape):

- **Max-heap**: Parent ≥ Children (root is maximum)
- **Min-heap**: Parent ≤ Children (root is minimum)

```
Max-Heap:
            90
           /  \
         80    70
        /  \   /  \
      50   40 60   30
      / \
    10   20

Min-Heap:
             10
           /    \
         20      30
        /  \    /  \
      50   40  60   70
```

## 9.2 Heap Array Representation

Heaps are typically stored in arrays due to their completeness:

```
Array representation of max-heap:
Index:    0   1   2   3   4   5   6   7   8
Array: [90 | 80 | 70 | 50 | 40 | 60 | 30 | 10 | 20]
         ↑
       Root

Parent(i)     = (i - 1) / 2
LeftChild(i)  = 2 * i + 1
RightChild(i) = 2 * i + 2
```

The complete tree property guarantees no "holes" in the array.

## 9.3 Heap Operations

### Maintaining the Heap Property: Heapify

Heapify restores the heap property at a node by "sifting down" larger children:

```c
void heapify(int arr[], int n, int i) {
    int largest = i;
    int left = 2 * i + 1;
    int right = 2 * i + 2;

    if (left < n && arr[left] > arr[largest])
        largest = left;
    if (right < n && arr[right] > arr[largest])
        largest = right;

    if (largest != i) {
        swap(&arr[i], &arr[largest]);
        heapify(arr, n, largest);
    }
}
```

```
Heapify at index 1 (value 15 violates the heap property):
Before:                After:
       90                    90
      /  \                  /  \
    [15]  70      →        50    70
    /  \                  /  \
  50   40               15    40
```

15 is smaller than its larger child 50, so they swap; 15 has no children left, so the sift-down stops.

### Building a Heap

Two approaches:
1. **Insert each element**: O(n log n)
2. **Heapify from bottom up**: O(n)

```c
void build_heap(int arr[], int n) {
    // Index of last non-leaf node = n/2 - 1
    for (int i = n/2 - 1; i >= 0; i--)
        heapify(arr, n, i);
}
```

Why O(n)? Most nodes are near leaves, requiring few swaps. A heap of n nodes has at most ⌈n / 2^(h+1)⌉ nodes at height h, and sifting one down costs O(h). The total is Σ_h (n / 2^(h+1)) · O(h) = O(n · Σ h / 2^h) = O(n), because Σ h / 2^h converges to 2. Inserting one at a time is slower because most nodes sit near the bottom and each insert may sift all the way up.

### Extract Maximum/Minimum

```c
int extract_max(int arr[], int *n) {
    if (*n <= 0) return -1;
    if (*n == 1) return arr[--(*n)];

    int max = arr[0];
    arr[0] = arr[--(*n)];
    heapify(arr, *n, 0);
    return max;
}
```

### Insert

```c
void insert(int arr[], int *n, int key) {
    int i = (*n)++;
    arr[i] = key;

    // Sift up
    while (i > 0 && arr[(i - 1) / 2] < arr[i]) {
        swap(&arr[i], &arr[(i - 1) / 2]);
        i = (i - 1) / 2;
    }
}
```

## 9.4 Heap Sort

Heap sort uses a heap to sort in O(n log n):

```c
void heap_sort(int arr[], int n) {
    // Build max heap
    build_heap(arr, n);

    // Extract elements
    for (int i = n - 1; i > 0; i--) {
        swap(&arr[0], &arr[i]);  // Move max to end
        heapify(arr, i, 0);      // Heapify reduced heap
    }
}
```

Properties:
- In-place: O(1) extra space
- Not stable (equal elements may change relative order)
- O(n log n) worst case
- Good for embedded systems (predictable, and no recursion once heapify is written as a loop; the version above is tail-recursive, so the conversion is mechanical)

## 9.5 Priority Queue Implementation

Heaps implement priority queues efficiently. Python's standard `heapq` module provides the sift-up and sift-down operations on a plain list (as a min-heap), so a priority queue is a thin wrapper:

```python
import heapq
import itertools

class PriorityQueue:
    """Pops the item with the smallest priority first."""

    def __init__(self):
        self.heap = []
        self.counter = itertools.count()  # Tie-breaker

    def push(self, item, priority):
        # The counter keeps equal priorities in FIFO order and stops
        # Python from ever comparing two items directly
        heapq.heappush(self.heap, (priority, next(self.counter), item))

    def pop(self):
        if not self.heap:
            return None
        return heapq.heappop(self.heap)[2]

    def peek(self):
        return self.heap[0][2] if self.heap else None
```

For a max-priority queue, push `-priority`. C++'s `std::priority_queue` is the opposite: a max-heap by default.

### d-ary Heaps

A d-ary heap gives each node d children instead of 2, stored in an array with children of i at d·i + 1 through d·i + d and parent at (i − 1) / d. The tree is shallower, height log_d n, which changes the costs:

- Insert and decrease-key sift up, comparing one parent per level: O(log_d n), faster than a binary heap.
- Extract-min sifts down, comparing d children per level: O(d · log_d n), slower.

So a larger d suits workloads with many more inserts and decrease-keys than extractions, such as Dijkstra's algorithm on dense graphs, where d ≈ E/V balances the two. In practice d = 4 is a common default even without that skew, because the four children of a node sit next to each other in memory, often in one cache line, and the shallower tree means fewer cache misses. Go's runtime, for example, keeps its timers in a 4-ary heap.

## 9.6 Binomial Heaps

Binomial heaps support efficient meld (merge) operations.

### Binomial Trees

A binomial tree B_k has:
- 2^k nodes
- Height k
- Made by linking two B_(k-1) trees: one root becomes the leftmost child of the other, so the root of B_k has children B_(k-1), B_(k-2), ..., B_0

```
B_0:  ○                 (1 node)

B_1:  ○                 (2 nodes)
      │
      ○

B_2:    ○               (4 nodes)
       / \
      ○   ○
      │
      ○

B_3:           ○                (8 nodes)
            /  │  \
           ○   ○   ○
          / \  │
         ○   ○ ○
         │
         ○
```

### Binomial Heap Structure

A binomial heap is a collection of binomial trees satisfying:
- Each binomial tree is a min-heap (or max-heap)
- At most one binomial tree of each order k
- Trees are stored in a root list by increasing order

```
Binomial Heap (7 nodes = 111 in binary, so one each of B_0, B_1, B_2):

Root list (increasing order):
  B_0      B_1      B_2
  ○3   →   ○1   →   ○2   → NULL
           │       /  \
           ○7     ○5   ○4
                  │
                  ○9
```

The trees present mirror the binary representation of n, just as merging two heaps mirrors binary addition with carries.

Operations:
- Insert: O(1) amortized, O(log n) worst case (create a new B_0 and merge, which can carry through every order)
- Extract-min: O(log n) (remove min, merge remaining trees)
- Meld: O(log n)
- Decrease-key: O(log n)

## 9.7 Fibonacci Heaps

Fibonacci heaps achieve O(1) amortized insert and decrease-key, making them ideal for algorithms like Dijkstra's.

### Structure

- Roots of trees form a circular doubly-linked list
- One pointer to minimum element
- Trees are heap-ordered but not necessarily binomial
- Lazy consolidation: don't immediately consolidate after deletions

```
Fibonacci Heap:

   ○20 ←── minimum
  /│\
 ○ ○ ○
 ││││
 ○ ○ ○ ○
    ...

Actual structure varies, no fixed binomial structure
```

### Amortized Analysis

Potential function: Φ = number of trees + 2 × marked nodes

| Operation | Actual | Amortized |
|-----------|--------|-----------|
| Insert | O(1) | O(1) |
| Union | O(1) | O(1) |
| Find-min | O(1) | O(1) |
| Extract-min | O(n) | O(log n) |
| Decrease-key | O(1 + c)* | O(1) |
| Delete | O(n) | O(log n) |

*c is the number of cascading cuts, which is unbounded by a constant in the worst case; the potential function pays for them. Extract-min's actual cost is linear in the number of trees in the root list, which lazy insertion can make O(n).

### Why "Fibonacci"?

The cascading-cut rule guarantees that a node of degree k roots a subtree of at least F(k+2) ≥ φ^k nodes, where F is the Fibonacci sequence and φ ≈ 1.618 is the golden ratio. That gives the name, and it bounds every node's degree by log_φ n ≈ 1.44 log₂ n, which is what keeps consolidation in extract-min O(log n) amortized.

## 9.8 Pairing Heaps

Pairing heaps (Fredman, Sedgewick, Sleator and Tarjan, 1986) are simpler than Fibonacci heaps with similar (often better) practical performance.

### Structure

- A single multiway tree with heap ordering (the root is the minimum)
- Each node keeps a list of its children
- No balance information stored

### Operations

Insert and meld are one `link`: compare two roots and make the larger one a child of the smaller. All the work is deferred to extract-min, which links the root's children in pairs from left to right, then folds the results together from right to left. That two-pass pairing is what gives the O(log n) amortized bound.

```python
class PairingNode:
    def __init__(self, value):
        self.value = value
        self.children = []

def link(a, b):
    # Return the root with the smaller value; the other becomes its child
    if a.value <= b.value:
        a.children.append(b)
        return a
    b.children.append(a)
    return b

def insert(root, value):
    node = PairingNode(value)
    return node if root is None else link(root, node)

def extract_min(root):
    # Returns (minimum value, new root)
    kids = root.children
    # Pass 1: link children in pairs, left to right
    pairs = []
    for i in range(0, len(kids) - 1, 2):
        pairs.append(link(kids[i], kids[i + 1]))
    if len(kids) % 2 == 1:
        pairs.append(kids[-1])
    # Pass 2: fold the pairs together, right to left
    new_root = None
    for p in reversed(pairs):
        new_root = p if new_root is None else link(p, new_root)
    return root.value, new_root
```

### Empirical Performance

Insert and meld are O(1), and extract-min is O(log n) amortized. The exact amortized cost of decrease-key is still open: it is known to be Ω(log log n) (Fredman, 1999) and o(log n) (Pettie, 2005). Despite that gap, pairing heaps:
- Perform as well as or better than Fibonacci heaps in practice
- Are much simpler to implement
- Are cache-friendly

## 9.9 Applications of Heaps

**Sorting**: Heap sort
**Priority queues**: Task scheduling, event simulation
**Graph algorithms**: Dijkstra's (with decrease-key), Prim's
**Data compression**: Huffman coding
**Operating systems**: Timer and event queues, CPU scheduling (the "heap" region used by malloc is unrelated: the name is a coincidence)
**Statistics**: Kth largest/smallest elements
**Stream processing**: Running median (a max-heap for the lower half and a min-heap for the upper half)
**Vector search**: HNSW, the graph index behind most vector databases, searches with two heaps: a min-heap of candidates still to explore, ordered by distance to the query, and a max-heap holding the best results found so far (a search-width parameter ef of them, at least k), whose top is the worst distance still in the result set and decides when to stop (see [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md))

### Top-k With a Bounded Heap

To find the k largest of n items, sorting costs O(n log n) and building a max-heap of all n then popping k times costs O(n + k log n) but needs all n items in memory. A min-heap of size k does it in one pass with O(k) memory: keep the k largest seen so far, and replace the smallest of them whenever a bigger item arrives.

```python
import heapq

def top_k(stream, k):
    heap = []  # Min-heap of the k largest items seen so far
    for x in stream:
        if len(heap) < k:
            heapq.heappush(heap, x)
        elif x > heap[0]:
            heapq.heapreplace(heap, x)  # Pop the smallest, push x
    return sorted(heap, reverse=True)
```

Each item costs O(log k), so the total is O(n log k), and it works on a stream too large to store. The heap's root is always the current k-th largest value, the admission threshold. This is the pattern behind "top 10 results", leaderboard snapshots, and the result set of every k-nearest-neighbor search. Python's `heapq.nlargest` implements it.

## 9.10 Historical Context

The heap was introduced by J.W.J. Williams in 1964 as part of heap sort. Robert Floyd's "Treesort 3" (1964) gave the bottom-up construction that builds a heap in O(n) time.

Binomial heaps were introduced by Vuillemin in 1978, providing efficient meld operations.

Fibonacci heaps were introduced by Fredman and Tarjan (presented in 1984, journal version 1987), improving the bounds for shortest paths and minimum spanning trees. Pairing heaps followed in 1986 as a simpler self-adjusting alternative.

---

## Where this connects

- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). Why Fibonacci heaps win on paper and lose in practice
- [Chapter 21: Algorithm Design Using Data Structures](../volume-3/ch21-algorithm-design-using-data-structures.md). The greedy algorithms that are built on this structure
