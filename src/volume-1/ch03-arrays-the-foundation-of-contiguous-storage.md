# Chapter 3: Arrays: The Foundation of Contiguous Storage

## 3.1 The Array Concept

An array is a contiguous block of memory containing elements of identical type. This simplicity is its power: given the address of the first element and an index, we can compute the address of any element in constant time.

The address formula: address(arr[i]) = base_address + i × element_size

This direct addressing is why arrays provide O(1) indexed access. No traversal, no searching, the location is known.

## 3.2 One-Dimensional Arrays

The simplest array form stores elements in a single row:

```
Memory Layout for int array[5] = {10, 20, 30, 40, 50}:

Address:  0x1000  0x1004  0x1008  0x100C  0x1010
         ┌───────┬───────┬───────┬───────┬───────┐
Index:   │   0   │   1   │   2   │   3   │   4   │
         ├───────┼───────┼───────┼───────┼───────┤
Value:   │  10   │  20   │  30   │  40   │  50   │
         └───────┴───────┴───────┴───────┴───────┘
         ↑
       base_address = 0x1000
```

The power of this layout is cache prefetching. When you access arr[0], the CPU typically loads not just that element but a cache line (often 64 bytes). This means arr[1], arr[2], arr[3]... are likely already in cache. Sequential array access is extremely fast.

## 3.3 Multi-Dimensional Arrays

Multi-dimensional arrays store data in grid or higher-dimensional tensor form.

### Row-Major Order (C, C++, NumPy by default)

Elements stored row-by-row:

```
int matrix[3][4] = {
    {1, 2, 3, 4},
    {5, 6, 7, 8},
    {9, 10, 11, 12}
};

Address formula: address(matrix[i][j]) = base + (i × 4 + j) × element_size
```

### Column-Major Order (Fortran, MATLAB, R)

Elements stored column-by-column:

```
Address formula: address(matrix[i][j]) = base + (j × 3 + i) × element_size
```

### Arrays of Arrays (Jagged Arrays)

Instead of contiguous memory, each row/column is a separate array:

```cpp
vector<vector<int>> matrix(3);
for (int i = 0; i < 3; i++)
    matrix[i] = vector<int>(4);  // Each row independently allocated
```

This allows irregular shapes but loses cache locality and complicates memory management. A Python list of lists is this layout too, which is why numerical code uses NumPy arrays instead.

Row-major layout is also the shape of the simplest vector search index. A flat index, such as FAISS's `IndexFlatL2`, stores n embeddings of dimension d as one n × d row-major array of floats and answers a query by scanning every row in order. The scan is O(n·d), but it is perfectly sequential, so it runs at memory bandwidth and is the exact baseline every approximate index is measured against (see [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

## 3.4 Dynamic Arrays

A fixed-size array has its capacity set when it is created and can never grow. Dynamic arrays resize as needed.

### The Resize Strategy

When capacity is exhausted:
1. Allocate new, larger array (typically 2× current size)
2. Copy all elements to new array
3. Deallocate old array

```
Initial array (capacity 4):
┌────┬────┬────┬────┐
│ 1  │ 2  │ 3  │ 4  │
└────┴────┴────┴────┘

After inserting 5 (capacity exceeded):
┌────┬────┬────┬────┬────┬────┬────┬────┐
│ 1  │ 2  │ 3  │ 4  │ 5  │    │    │    │
└────┴────┴────┴────┴────┴────┴────┴────┘
      (old array, now freed)
```

### Amortized Analysis of Dynamic Arrays

With capacity doubling, starting from capacity 1, a copy happens only when an insert finds the array full:
- Insert 2: Copy 1 element
- Insert 3: Copy 2 elements
- Insert 5: Copy 4 elements
- Insert 9: Copy 8 elements
- ...
- Insert 2^k + 1: Copy 2^k elements

Total copies for n insertions:
1 + 2 + 4 + ... + 2^k where 2^k < n
≤ 2 × 2^k (geometric series)
< 2n

Amortized per insertion: (n writes + fewer than 2n copies) / n < 3 = O(1)

### Growth Factors and Shrinking

Doubling is not the only choice. Any constant growth factor r > 1 gives O(1) amortized appends, because the copies form a geometric series summing to about n/(r − 1). The factor trades wasted space against copy work:

| Implementation | Growth factor |
|----------------|---------------|
| CPython `list` | about 1.125× (plus a small constant) |
| Java `ArrayList` | 1.5× |
| MSVC `std::vector` | 1.5× |
| libstdc++ / libc++ `std::vector` | 2× |
| Go slices | 2× for small slices, easing toward 1.25× for large ones |

Factors below 2 have a practical benefit: with r < (1 + √5)/2 ≈ 1.618, the blocks freed by earlier resizes can eventually add up to enough space for the next one, so an allocator can reuse them.

Shrinking needs hysteresis. If an array halved its capacity whenever it fell to half full, alternating one push and one pop at the boundary would trigger a full copy every operation. The standard fix is to halve capacity only when the array falls to one quarter full. After any resize the array is exactly half full, so at least m/4 operations must happen before the next resize, and both push and pop stay O(1) amortized.

### Implementation in Various Languages

**C++ vector:**
```cpp
vector<int> v;
for (int i = 0; i < 1000; i++) {
    v.push_back(i);  // Amortized O(1)
}
```

**Python list:**
```python
lst = []
for i in range(1000):
    lst.append(i)  # Amortized O(1)
```

**Java ArrayList:**
```java
ArrayList<Integer> list = new ArrayList<>();
for (int i = 0; i < 1000; i++) {
    list.add(i);  // Amortized O(1)
}
```

**Go slices:**
```go
slice := make([]int, 0)
for i := 0; i < 1000; i++ {
    slice = append(slice, i)  // Amortized O(1)
}
```

## 3.5 Bit Arrays and Bitsets

When each element needs only one bit, bit arrays provide massive space savings.

### Operations on Bit Arrays

```c
// Set bit i to 1
bits[i / 8] |= (1 << (i % 8));

// Clear bit i to 0
bits[i / 8] &= ~(1 << (i % 8));

// Test bit i
if (bits[i / 8] & (1 << (i % 8))) { ... }
```

### Popular Bitset Implementations

| Language | Class/Type |
|----------|------------|
| C++ | `std::bitset<N>`, `dynamic_bitset` |
| Java | BitSet |
| Python | int (arbitrary precision bit operations) |
| C# | BitArray, BitVector32 |
| Scala | BitSet (uses Longs internally) |

### Applications of Bit Arrays

**Bloom Filters**: Multiple hash functions map elements to bits
**Sets**: Efficient set operations (union, intersection, difference)
**Sieve of Eratosthenes**: Finding primes
**Computer Graphics**: Pixel masks, sprites
**Networking**: IP packet filters, routing tables
**Database**: Bitmap indexes
**Vector Search**: Binary-quantized embeddings keep one bit per dimension. Two vectors are compared by XOR followed by popcount (Hamming distance), which is far cheaper than float arithmetic and is used as a fast first pass before re-ranking with full-precision vectors (see [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md))

## 3.6 Array Variants for Specific Purposes

### Circular Buffers

A circular buffer wraps around at the end, ideal for queues:

```
               rear           front
                 │              │
                 ▼              ▼
┌────┬────┬────┬────┬────┬────┬────┬────┐
│ 30 │ 40 │ 50 │ -- │ -- │ -- │ 10 │ 20 │
└────┴────┴────┴────┴────┴────┴────┴────┘
  0    1    2    3    4    5    6    7

Queue order: 10, 20, 30, 40, 50
front = 6 (oldest element), rear = 3 (next free slot)
```

Elegant implementation using modulo arithmetic:
- `enqueue`: write at rear, then rear = (rear + 1) % capacity
- `dequeue`: read at front, then front = (front + 1) % capacity

When front == rear the buffer could be either empty or full. Implementations break the tie by keeping a separate count, or by leaving one slot always empty so that "full" means (rear + 1) % capacity == front (the approach Chapter 5 uses).

### Difference Arrays

Store the difference between consecutive elements:

```
Original:     [10, 20, 25, 30, 35]
Difference:   [10, 10, 5, 5, 5]

Range update [1,3) += 3 (indices 1 and 2):
d[1] += 3, d[3] -= 3
Difference becomes: [10, 13, 5, 2, 5]
Original becomes:   [10, 23, 28, 30, 35]   (prefix sums of the difference array)
```

Range updates become O(1); original array reconstruction is O(n), by taking prefix sums.

### Prefix Sums

The inverse trick answers range-sum queries. Store P[0] = 0 and P[i + 1] = P[i] + A[i]. Then the sum of A[l..r) is P[r] − P[l], an O(1) query after an O(n) build. Prefix sums and difference arrays are inverses: taking prefix sums of a difference array recovers the original. The catch is that a single point update to A forces O(n) updates to P; Fenwick trees and segment trees ([Chapter 23](../volume-4/ch23-advanced-competitive-programming-data-structures.md)) balance the two at O(log n) each.

### Sparse Arrays

For arrays with mostly default values:
```c
struct SparseEntry {
    int index;
    value_type value;
};
vector<SparseEntry> sparse;
```

Only non-default values stored, with index for position.

## 3.7 Performance Characteristics

| Operation | Static Array | Dynamic Array | Bit Array |
|-----------|-------------|---------------|-----------|
| Random Access | O(1) | O(1) | O(1) |
| Sequential Scan | O(n) | O(n) | O(n/word_size) |
| Insert at End | O(1) if spare capacity, else impossible | O(1)* | n/a (fixed size) |
| Insert at Position | O(n) | O(n) | O(n/word_size) |
| Delete at Position | O(n) | O(n) | O(n/word_size) |
| Memory | Fixed | 1× to 2× of live data | 1 bit per element |
| Cache Efficiency | Excellent | Excellent | Good |

*Amortized

## 3.8 Real-World Applications

**Database Systems**: Column stores use columnar arrays for analytical queries
**Scientific Computing**: Dense matrix operations (BLAS, LAPACK)
**Image Processing**: Pixel arrays with convolution operations
**Signal Processing**: Sample buffers with circular buffer patterns
**Compilers**: Symbol tables using open addressing
**Networking**: Packet buffers, ring buffers in device drivers

## 3.9 Historical Context

The array concept predates electronic computers. In mathematics, matrices and vectors have been studied for centuries. The FORTRAN language (1957) introduced multi-dimensional arrays as a first-class concept, heavily influencing scientific computing.

The dynamic array (vector) concept emerged with languages supporting heap allocation. Array slicing appeared in languages such as PL/I and ALGOL 68 and became standard in Fortran 90, Ada and their successors. The "push" and "pop" terminology comes from the stacks of the 1950s and was already used for arrays in Perl (1987), before Ruby, Python and JavaScript adopted it.

---

## Where this connects

- [Chapter 4: Linked Lists: The Art of Distributed Storage](ch04-linked-lists-the-art-of-distributed-storage.md). The same sequence problem solved with pointers instead of contiguity
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). Why contiguous layout beats pointer-chasing by more than the asymptotics suggest
