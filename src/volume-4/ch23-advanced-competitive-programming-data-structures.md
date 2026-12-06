# Chapter 23: Advanced Competitive Programming Data Structures

## 23.1 Introduction to Competitive Programming Data Structures

Competitive programming demands data structures that excel under specific constraints: fast operations, minimal memory, and elegant implementation. While the foundational structures covered earlier serve as building blocks, competitive programming has developed specialized structures optimized for algorithmic challenges.

This chapter covers structures essential for International Olympiad in Informatics (IOI), International Collegiate Programming Contest (ICPC), and Codeforces/Topcoder competitions. These structures often sacrifice generality or worst-case guarantees for practical performance and competitive implementation.

## 23.2 Segment Trees with Lazy Propagation

### Conceptual Foundation

A segment tree is a binary tree that represents an array segment, enabling efficient range queries and updates. Lazy propagation defers updates until necessary, dramatically improving performance for range modifications.

**Core Properties:**
- Represents array in binary tree form
- Each node stores aggregate of its segment (sum, min, max, etc.)
- Height: O(log n)
- Space: O(n) with 4n safe upper bound

### Mechanism: Range Query with Lazy Propagation

```python
class SegmentTree:
    def __init__(self, arr):
        self.n = len(arr)
        self.tree = [0] * (4 * self.n)
        self.lazy = [0] * (4 * self.n)
        self._build(1, 0, self.n - 1, arr)

    def _build(self, node, l, r, arr):
        if l == r:
            self.tree[node] = arr[l]
        else:
            mid = (l + r) // 2
            self._build(node * 2, l, mid, arr)
            self._build(node * 2 + 1, mid + 1, r, arr)
            self.tree[node] = self.tree[node * 2] + self.tree[node * 2 + 1]

    def _push(self, node, l, r):
        """Push lazy values to children"""
        if self.lazy[node] != 0:
            mid = (l + r) // 2
            # Apply to left child
            self.tree[node * 2] += self.lazy[node] * (mid - l + 1)
            self.lazy[node * 2] += self.lazy[node]
            # Apply to right child
            self.tree[node * 2 + 1] += self.lazy[node] * (r - mid)
            self.lazy[node * 2 + 1] += self.lazy[node]
            self.lazy[node] = 0

    def range_update(self, node, l, r, ql, qr, val):
        if ql <= l and r <= qr:
            self.tree[node] += val * (r - l + 1)
            self.lazy[node] += val
            return

        if r < ql or l > qr:
            return

        self._push(node, l, r)
        mid = (l + r) // 2
        self.range_update(node * 2, l, mid, ql, qr, val)
        self.range_update(node * 2 + 1, mid + 1, r, ql, qr, val)
        self.tree[node] = self.tree[node * 2] + self.tree[node * 2 + 1]

    def range_query(self, node, l, r, ql, qr):
        if ql <= l and r <= qr:
            return self.tree[node]

        if r < ql or l > qr:
            return 0

        self._push(node, l, r)
        mid = (l + r) // 2
        return (self.range_query(node * 2, l, mid, ql, qr) +
                self.range_query(node * 2 + 1, mid + 1, r, ql, qr))
```

### Complexity Analysis

| Operation | Time Complexity | Space |
|-----------|----------------|-------|
| Build | O(n) | O(n) |
| Range Query | O(log n) | - |
| Range Update | O(log n) | - |
| Point Query | O(log n) | - |
| Point Update | O(log n) | - |

### Advanced Variants

**Merge Sort Tree**: For k-th smallest queries, store sorted vectors at each node.

**Segment Tree Beats** (Ji Ruyi, 2016): supports range chmin and chmax updates (`a[i] = min(a[i], x)` over a range) together with range sums, which lazy propagation cannot do because the update's effect on a sum depends on how many elements exceed x. Each node stores its maximum, its strict second maximum, and the count of elements equal to the maximum. An update stops at a node when x ≥ max, applies a tag when second max < x < max (only the maximal elements change, and their count is known), and otherwise recurses. A potential argument bounds the total work at O((n + q) log n) for chmin with sums, and O((n + q) log² n) once range add is mixed in.

**Dynamic Segment Tree**: For values outside initial range, create nodes on demand.

## 23.3 Fenwick Trees (Binary Indexed Trees)

### Conceptual Foundation

A Fenwick tree, invented by Boris Ryabko in 1989 and popularized by Peter Fenwick, provides O(log n) prefix operations with minimal memory. It's simpler than segment trees for prefix-sum based queries.

**Key Insight:** Use binary representation to represent ranges as sums of power-of-two sized blocks.

### Mechanism

```python
class FenwickTree:
    def __init__(self, n):
        self.n = n
        self.bit = [0] * (n + 1)

    def add(self, idx, delta):
        """Add delta at position idx (1-indexed)"""
        while idx <= self.n:
            self.bit[idx] += delta
            idx += idx & (-idx)

    def prefix_sum(self, idx):
        """Sum of [1, idx]"""
        result = 0
        while idx > 0:
            result += self.bit[idx]
            idx -= idx & (-idx)
        return result

    def range_sum(self, l, r):
        """Sum of [l, r]"""
        return self.prefix_sum(r) - self.prefix_sum(l - 1)

    def find_kth(self, k):
        """Find smallest idx with prefix_sum >= k"""
        idx = 0
        bit_mask = 1 << (self.n.bit_length() - 1)
        while bit_mask:
            t_idx = idx + bit_mask
            if t_idx <= self.n and self.bit[t_idx] < k:
                idx = t_idx
                k -= self.bit[t_idx]
            bit_mask >>= 1
        return idx + 1
```

### 2D Fenwick Tree

```python
class BIT2D:
    def __init__(self, n, m):
        self.n, self.m = n, m
        self.bit = [[0] * (m + 1) for _ in range(n + 1)]

    def add(self, x, y, delta):
        i = x
        while i <= self.n:
            j = y
            while j <= self.m:
                self.bit[i][j] += delta
                j += j & (-j)
            i += i & (-i)

    def prefix_sum(self, x, y):
        result = 0
        i = x
        while i > 0:
            j = y
            while j > 0:
                result += self.bit[i][j]
                j -= j & (-j)
            i -= i & (-i)
        return result
```

## 23.4 Heavy-Light Decomposition

### Conceptual Foundation

Heavy-Light Decomposition (HLD), introduced by Sleator and Tarjan, decomposes a tree into chains of heavy edges laid out as contiguous segments of one array. Any path then crosses O(log n) chains, so a segment tree over that array answers path queries in O(log² n).

**Key Concepts:**
- Heavy edge: Edge to child with largest subtree
- Light edge: All other edges
- Heavy path: Path following heavy edges
- Decomposition ensures O(log n) chains per path

### Mechanism

```python
class HeavyLightDecomposition:
    def __init__(self, n, edges):
        self.n = n
        self.adj = [[] for _ in range(n)]
        for u, v in edges:
            self.adj[u].append(v)
            self.adj[v].append(u)

        self.parent = [-1] * n
        self.depth = [0] * n
        self.size = [0] * n
        self.heavy = [-1] * n
        self.head = [0] * n
        self.pos = [0] * n
        self.cur_pos = 0

        self._dfs(0)
        self._decompose(0, 0)

    def _dfs(self, v):
        self.size[v] = 1
        max_size = 0
        for u in self.adj[v]:
            if u != self.parent[v]:
                self.parent[u] = v
                self.depth[u] = self.depth[v] + 1
                self._dfs(u)
                self.size[v] += self.size[u]
                if self.size[u] > max_size:
                    max_size = self.size[u]
                    self.heavy[v] = u

    def _decompose(self, v, h):
        self.head[v] = h
        self.pos[v] = self.cur_pos
        self.cur_pos += 1
        if self.heavy[v] != -1:
            self._decompose(self.heavy[v], h)
        for u in self.adj[v]:
            if u != self.parent[v] and u != self.heavy[v]:
                self._decompose(u, u)

    def query_path(self, u, v, segtree):
        """Sum on path u-v. segtree is the SegmentTree above, built over the
        node values arranged so that index pos[x] holds x's value."""
        last = self.n - 1
        result = 0
        while self.head[u] != self.head[v]:
            if self.depth[self.head[u]] < self.depth[self.head[v]]:
                u, v = v, u
            head_u = self.head[u]
            result += segtree.range_query(1, 0, last, self.pos[head_u], self.pos[u])
            u = self.parent[head_u]
        # Same head
        if self.depth[u] > self.depth[v]:
            u, v = v, u
        result += segtree.range_query(1, 0, last, self.pos[u], self.pos[v])
        return result
```

### Applications

| Query Type | Complexity | Example |
|------------|------------|---------|
| Path sum | O(log² n) | Sum of node values on path |
| Path max | O(log² n) | Maximum on path |
| Path update | O(log² n) | Add value to all nodes on path |
| Subtree query | O(log n) | Query entire subtree |

## 23.5 Link-Cut Trees

### Conceptual Foundation

Link-cut trees, invented by Sleator and Tarjan in 1983, support dynamic forest operations: linking trees, cutting edges, and querying aggregates on paths, all in O(log n) amortized time.

**Operations:**
- **link(u, v)**: Connect u as child of v
- **cut(u, v)**: Remove the edge between u and v, if it exists
- **evert(u)**: Make u the root
- **path_query(u, v)**: Aggregate on u-v path

### Mechanism

```python
class LinkCutTree:
    class Node:
        def __init__(self, val):
            self.val = val
            self.left = None
            self.right = None
            self.parent = None
            self.rev = False
            self.sum = val

    def _push(self, x):
        if x and x.rev:
            x.left, x.right = x.right, x.left
            if x.left: x.left.rev ^= True
            if x.right: x.right.rev ^= True
            x.rev = False

    @staticmethod
    def _is_root(x):
        """True if x is the root of its splay tree. A splay root's parent
        pointer is a path-parent link: the parent does not list it as a child."""
        p = x.parent
        return p is None or (p.left is not x and p.right is not x)

    def _update(self, x):
        x.sum = x.val
        if x.left: x.sum += x.left.sum
        if x.right: x.sum += x.right.sum

    def _rotate(self, x):
        p = x.parent
        g = p.parent
        if not self._is_root(p):      # g is p's splay parent, not a path-parent
            if g.left is p:
                g.left = x
            else:
                g.right = x
        x.parent = g                  # x inherits p's splay or path-parent link
        if x is p.left:
            p.left = x.right
            if x.right: x.right.parent = p
            x.right = p
        else:
            p.right = x.left
            if x.left: x.left.parent = p
            x.left = p
        p.parent = x
        self._update(p)
        self._update(x)

    def _splay(self, x):
        # Push pending reversals from the splay root down to x. Stop at the
        # splay root: never cross a path-parent link.
        path = [x]
        while not self._is_root(path[-1]):
            path.append(path[-1].parent)
        for node in reversed(path):
            self._push(node)
        while not self._is_root(x):
            p = x.parent
            if not self._is_root(p):
                g = p.parent
                if (g.left is p) == (p.left is x):
                    self._rotate(p)   # zig-zig
                else:
                    self._rotate(x)   # zig-zag
            self._rotate(x)

    def access(self, x):
        last = None
        while x:
            self._splay(x)
            x.right = last
            self._update(x)
            last = x
            x = x.parent
        return last

    def make_root(self, x):
        self.access(x)
        self._splay(x)
        x.rev ^= True

    def link(self, x, y):
        """Add edge x-y. x and y must be in different trees."""
        self.make_root(x)
        x.parent = y

    def cut(self, x, y):
        """Remove edge x-y if it exists."""
        self.make_root(x)
        self.access(y)
        self._splay(y)
        # The x..y path is now y's left subtree. x and y are adjacent only if
        # x is y's left child with nothing between them (x has no right child).
        if y.left is x:
            self._push(x)
            if x.right is None:
                x.parent = None
                y.left = None
                self._update(y)

    def query_path(self, x, y):
        self.make_root(x)
        self.access(y)
        self._splay(y)
        return y.sum
```

## 23.6 Mo's Algorithm

### Conceptual Foundation

Mo's algorithm answers offline range queries in O((n + q)√n) by reordering queries to minimize pointer movement. It's particularly effective for queries with additive functions.

**Key Insight:** Sort queries by block of L, then by R for optimal pointer movement.

### Mechanism

```python
class MoSolver:
    def __init__(self, arr, queries):
        self.arr = arr
        self.queries = queries
        self.block_size = int(len(arr) ** 0.5)
        self.answers = [0] * len(queries)
        self._process()

    def _process(self):
        # Sort queries: block by L, then by R (alternating for optimization)
        self.queries.sort(key=lambda x: (
            x.l // self.block_size,
            x.r if (x.l // self.block_size) % 2 == 0 else -x.r
        ))

        cur_l, cur_r = 0, -1
        for q in self.queries:
            while cur_l > q.l:
                cur_l -= 1
                self._add(cur_l)
            while cur_r < q.r:
                cur_r += 1
                self._add(cur_r)
            while cur_l < q.l:
                self._remove(cur_l)
                cur_l += 1
            while cur_r > q.r:
                self._remove(cur_r)
                cur_r -= 1
            self.answers[q.idx] = self._get_answer()

    def _add(self, idx):
        # Update frequency and current answer
        pass

    def _remove(self, idx):
        # Update frequency and current answer
        pass

    def _get_answer(self):
        return 0
```

### Variants

**Mo's on Trees:** Use Euler tour to flatten tree into array.

**3D Mo's (Mo's with updates):** Add a time coordinate for point updates and sort by (block of L, block of R, time) with block size about n^(2/3), which gives O(n^(5/3)) total for n queries and updates.

**Mo's with Rollback:** For answers that support cheap insertion but not deletion (maximum, or connectivity through a DSU with rollback). For each block of left endpoints, reset to the block's right boundary, grow R monotonically, extend L leftward for each query, then roll back those left-side additions. The bound stays O((n + q)√n).

## 23.7 Suffix Automaton

### Conceptual Foundation

A suffix automaton (SAM) recognizes all substrings of a string in O(n) construction time, with at most 2n-1 states. It's a deterministic acyclic finite automaton.

**Properties:**
- Minimum DFA for all substrings
- Size ≤ 2n - 1
- Links form suffix links (longest proper suffix)

### Mechanism

```python
class SuffixAutomaton:
    def __init__(self):
        self.next = [dict()]  # state 0: initial
        self.link = [-1]
        self.len = [0]
        self.last = 0

    def extend(self, c):
        p = self.last
        cur = len(self.next)
        self.next.append(dict())
        self.len.append(self.len[p] + 1)
        self.link.append(0)

        while p >= 0 and c not in self.next[p]:
            self.next[p][c] = cur
            p = self.link[p]

        if p == -1:
            self.link[cur] = 0
        else:
            q = self.next[p][c]
            if self.len[p] + 1 == self.len[q]:
                self.link[cur] = q
            else:
                clone = len(self.next)
                self.next.append(self.next[q].copy())
                self.len.append(self.len[p] + 1)
                self.link.append(self.link[q])

                while p >= 0 and self.next[p].get(c) == q:
                    self.next[p][c] = clone
                    p = self.link[p]

                self.link[q] = self.link[cur] = clone

        self.last = cur
        return cur
```

### Applications

| Query | Complexity | Description |
|-------|------------|-------------|
| Substring check | O(m) | Follow transitions |
| Distinct substrings | O(n) | Sum(len[v] - len[link[v]]) |
| Longest common substring | O(n + m) | Build a SAM of one string, walk the other through it |
| Occurrences | O(m) | Follow transitions; read the endpos count, precomputed in O(n) over the suffix-link tree |

## 23.8 Palindromic Tree (Eertree)

### Conceptual Foundation

The Palindromic Tree, introduced by Mikhail Rubinchik and Arseny Shur (2015), stores all distinct palindromic substrings. It uses two root nodes: odd length (-1) and even length (0).

**Properties:**
- O(n) construction
- O(n) distinct palindromes maximum
- Each node represents a palindrome

### Mechanism

```python
class PalindromicTree:
    class Node:
        def __init__(self, length, pos):
            self.length = length
            self.pos = pos  # ending position
            self.next = {}
            self.link = 0

    def __init__(self, s):
        self.s = s
        self.nodes = [self.Node(-1, -1), self.Node(0, -1)]
        self.nodes[0].link = 0
        self.nodes[1].link = 0
        self.last = 1
        self.size = 2
        self.num_pal = 0

        for i, c in enumerate(s):
            self._add_char(i, c)

    def _add_char(self, pos, c):
        cur = self.last
        while True:
            cur_len = self.nodes[cur].length
            if pos - cur_len - 1 >= 0 and self.s[pos - cur_len - 1] == c:
                break
            cur = self.nodes[cur].link

        if c in self.nodes[cur].next:
            self.last = self.nodes[cur].next[c]
            return

        new_node = self.Node(self.nodes[cur].length + 2, pos)
        self.nodes.append(new_node)
        self.nodes[cur].next[c] = self.size
        self.size += 1

        if new_node.length == 1:
            new_node.link = 1
        else:
            tmp = self.nodes[cur].link
            while True:
                if pos - self.nodes[tmp].length - 1 >= 0 and \
                   self.s[pos - self.nodes[tmp].length - 1] == c:
                    break
                tmp = self.nodes[tmp].link
            new_node.link = self.nodes[tmp].next[c]

        self.last = self.size - 1
        self.num_pal += 1
```

## 23.9 Wavelet Trees

### Conceptual Foundation

Wavelet trees answer range quantile queries (k-th smallest) in O(log σ) where σ is alphabet size, using only O(n log σ) space. They recursively split the value range in half, recording at each level which elements went left.

**Key Operation:** K-th smallest in subarray [l, r]

### Mechanism

```python
class WaveletTree:
    def __init__(self, arr, lo, hi):
        self.lo = lo
        self.hi = hi
        self.b = []

        if lo >= hi or not arr:
            return

        mid = (lo + hi + 1) // 2
        self.c = lo

        left_arr = []
        right_arr = []

        for x in arr:
            if x < mid:
                left_arr.append(x)
            else:
                right_arr.append(x)
            self.b.append(len(left_arr))

        self.left = WaveletTree(left_arr, lo, mid - 1)
        self.right = WaveletTree(right_arr, mid, hi)

    def kth(self, l, r, k):
        """k-th smallest (1-indexed) among positions l..r (0-indexed, inclusive)."""
        if l > r:
            return None
        if self.lo == self.hi:
            return self.lo

        before = self.b[l - 1] if l > 0 else 0   # elements of [0, l) sent left
        in_left = self.b[r] - before             # elements of [l, r] sent left

        if k <= in_left:
            return self.left.kth(before, self.b[r] - 1, k)
        # Elements of [0, l) sent right: l - before. Of [0, r]: r + 1 - b[r].
        return self.right.kth(l - before, r - self.b[r], k - in_left)
```

## 23.10 Li Chao Trees

### Conceptual Foundation

Li Chao trees maintain dynamic line sets for point queries in O(log C) where C is coordinate range. They're ideal for online convex hull trick scenarios.

**Operations:**
- Add line (insert)
- Query minimum at point

### Mechanism

```python
class LiChaoNode:
    def __init__(self, line=None):
        self.line = line  # (m, b) for y = mx + b
        self.left = None
        self.right = None

class LiChaoTree:
    def __init__(self, x_left, x_right):
        self.x_left = x_left
        self.x_right = x_right
        self.root = None

    def f(self, line, x):
        return line[0] * x + line[1]

    def add_line(self, line):
        self.root = self._add_line(self.root, self.x_left, self.x_right, line)

    def _add_line(self, node, l, r, new_line):
        if not node:
            return LiChaoNode(new_line)

        mid = (l + r) // 2
        left_is_better = self.f(new_line, l) < self.f(node.line, l)
        mid_is_better = self.f(new_line, mid) < self.f(node.line, mid)

        if mid_is_better:
            node.line, new_line = new_line, node.line

        if r == l:
            return node

        if left_is_better != mid_is_better:
            node.left = self._add_line(node.left, l, mid, new_line)
        else:
            node.right = self._add_line(node.right, mid + 1, r, new_line)

        return node

    def query(self, x):
        return self._query(self.root, self.x_left, self.x_right, x)

    def _query(self, node, l, r, x):
        if not node:
            return float('inf')
        if l == r:
            return self.f(node.line, x)
        mid = (l + r) // 2
        if x <= mid:
            return min(self.f(node.line, x),
                      self._query(node.left, l, mid, x))
        else:
            return min(self.f(node.line, x),
                      self._query(node.right, mid + 1, r, x))
```

## 23.11 Sparse Tables

### Conceptual Foundation

Sparse tables answer static range queries in O(1) after O(n log n) preprocessing, but only for idempotent operations (min, max, gcd).

**Limitation:** Not for sum (not idempotent).

### Mechanism

```python
class SparseTable:
    def __init__(self, arr, op=min):
        self.op = op
        self.n = len(arr)
        self.log = [0] * (self.n + 1)
        for i in range(2, self.n + 1):
            self.log[i] = self.log[i // 2] + 1

        self.k = self.log[self.n] + 1
        self.st = [[0] * self.n for _ in range(self.k)]
        self.st[0] = arr[:]

        for k in range(1, self.k):
            for i in range(self.n - (1 << k) + 1):
                self.st[k][i] = op(self.st[k-1][i],
                                   self.st[k-1][i + (1 << (k-1))])

    def query(self, l, r):
        j = self.log[r - l + 1]
        return self.op(self.st[j][l], self.st[j][r - (1 << j) + 1])
```

## 23.12 Cartesian Trees

### Conceptual Foundation

A Cartesian tree maintains array order via inorder traversal while enforcing heap property. O(n) construction using monotonic stack.

**Properties:**
- Inorder traversal gives original array
- Heap property on values
- Unique when the values are distinct (with ties, fix a rule such as "leftmost minimum is the root"; the code below makes the leftmost of equal values the ancestor)

### Mechanism

```python
def build_cartesian(arr):
    n = len(arr)
    parent = [-1] * n
    left = [-1] * n
    right = [-1] * n

    stack = []
    for i in range(n):
        last = -1
        while stack and arr[stack[-1]] > arr[i]:
            last = stack.pop()

        if stack:
            right[stack[-1]] = i
            parent[i] = stack[-1]

        if last != -1:
            parent[last] = i
            left[i] = last

        stack.append(i)

    root = stack[0] if stack else -1
    return root, parent, left, right
```

## 23.13 Sqrt Decomposition

### Conceptual Foundation

Sqrt decomposition divides array into blocks of size √n, enabling O(√n) range queries. Simpler than segment trees but slower.

### Mechanism

```python
class SqrtDecomposition:
    def __init__(self, arr):
        self.arr = arr
        self.n = len(arr)
        self.block_size = int(self.n ** 0.5)
        self.n_blocks = (self.n + self.block_size - 1) // self.block_size
        self.block_sum = [0] * self.n_blocks
        self.block_min = [float('inf')] * self.n_blocks

        for i in range(self.n):
            b = i // self.block_size
            self.block_sum[b] += arr[i]
            self.block_min[b] = min(self.block_min[b], arr[i])

    def range_query(self, l, r):
        result = 0
        while l <= r:
            if l % self.block_size == 0 and l + self.block_size - 1 <= r:
                result += self.block_sum[l // self.block_size]
                l += self.block_size
            else:
                result += self.arr[l]
                l += 1
        return result
```

## 23.14 DSU with Rollback

### Conceptual Foundation

DSU with rollback supports undoing union operations, essential for offline queries and divide-and-conquer approaches.

The price is path compression. Compression rewrites parent pointers all along a find path, so undoing it would mean logging every rewrite. Without it, union by size alone keeps every tree at height O(log n), so `find` is O(log n) rather than O(α(n)). Each union changes exactly one parent pointer and one size, so it logs one record and is undone in O(1). The classic use is offline dynamic connectivity: place each edge on the O(log q) segment-tree nodes covering the time interval it exists, then walk the segment tree depth-first, applying unions on the way down and rolling them back on the way up, for O(q log q log n) total.

### Mechanism

```python
class DSU:
    def __init__(self, n):
        self.parent = list(range(n))
        self.size = [1] * n
        self.changes = []

    def find(self, x):
        while self.parent[x] != x:
            x = self.parent[x]
        return x

    def union(self, x, y):
        x = self.find(x)
        y = self.find(y)
        if x == y:
            self.changes.append((-1, -1, -1))
            return

        if self.size[x] < self.size[y]:
            x, y = y, x

        self.changes.append((y, self.parent[y], self.size[x]))
        self.parent[y] = x
        self.size[x] += self.size[y]

    def snapshot(self):
        return len(self.changes)

    def rollback(self, state):
        while len(self.changes) > state:
            y, parent_y, size_x = self.changes.pop()
            if y == -1:
                continue
            x = self.parent[y]
            self.size[x] = size_x
            self.parent[y] = parent_y
```

## 23.15 Binary Lifting and LCA

Binary lifting stores, for every node, its 2^j-th ancestor for each j. Any ancestor jump of k steps then decomposes into the set bits of k, and the lowest common ancestor (LCA) of two nodes falls out of two lifting passes: lift the deeper node to the other's depth, then lift both together as long as their ancestors differ. Preprocessing is O(n log n) time and space; each query is O(log n). Storing a min, max, or sum alongside each jump gives path aggregates on a static tree with no segment tree at all.

```python
class BinaryLiftingLCA:
    def __init__(self, n, edges, root=0):
        self.LOG = max(1, n.bit_length())
        adj = [[] for _ in range(n)]
        for u, v in edges:
            adj[u].append(v)
            adj[v].append(u)
        self.depth = [0] * n
        self.up = [[root] * n for _ in range(self.LOG)]  # up[j][v]: 2^j-th ancestor
        seen = [False] * n
        seen[root] = True
        stack = [root]
        while stack:                       # iterative DFS: no recursion limit
            v = stack.pop()
            for u in adj[v]:
                if not seen[u]:
                    seen[u] = True
                    self.depth[u] = self.depth[v] + 1
                    self.up[0][u] = v
                    stack.append(u)
        for j in range(1, self.LOG):
            prev, cur = self.up[j - 1], self.up[j]
            for v in range(n):
                cur[v] = prev[prev[v]]

    def lca(self, u, v):
        if self.depth[u] < self.depth[v]:
            u, v = v, u
        diff = self.depth[u] - self.depth[v]
        for j in range(self.LOG):          # lift u to v's depth
            if (diff >> j) & 1:
                u = self.up[j][u]
        if u == v:
            return u
        for j in range(self.LOG - 1, -1, -1):
            if self.up[j][u] != self.up[j][v]:
                u, v = self.up[j][u], self.up[j][v]
        return self.up[0][u]
```

When queries vastly outnumber nodes, the alternative is an Euler tour plus the sparse table of Section 23.11: LCA becomes a range-minimum query over depths, answered in O(1) after O(n log n) preprocessing.

## 23.16 Centroid Decomposition

A centroid of a tree is a vertex whose removal leaves no component with more than half the vertices; every tree has one. Remove it, recurse on each remaining component, and make each sub-centroid a child of the centroid that split it. The result is the **centroid tree**, of depth O(log n), built in O(n log n).

Its key property: for any two vertices u and v, the path between them passes through their LCA in the centroid tree. So a problem about all paths ("count pairs at distance at most k") becomes, for each centroid, a problem about paths through that one vertex, and each vertex takes part in only O(log n) such subproblems. Online queries work too: "distance to the nearest marked vertex" keeps one value per centroid ancestor and answers in O(log n) by scanning them.

```python
def centroid_decomposition(n, adj):
    """Return cparent: each vertex's parent in the centroid tree (-1 at the root)."""
    removed = [False] * n
    size = [0] * n
    cparent = [-1] * n

    def component(root):
        order, parent = [root], {root: -1}
        i = 0
        while i < len(order):              # BFS over the unremoved component
            v = order[i]
            i += 1
            for u in adj[v]:
                if not removed[u] and u != parent[v]:
                    parent[u] = v
                    order.append(u)
        for v in reversed(order):          # children before parents
            size[v] = 1 + sum(size[u] for u in adj[v]
                              if not removed[u] and u != parent[v])
        return order, parent

    stack = [(0, -1)]
    while stack:
        root, cpar = stack.pop()
        order, parent = component(root)
        half = len(order) // 2
        c = root
        while True:                        # walk toward the too-heavy child, if any
            heavy = next((u for u in adj[c] if not removed[u]
                          and u != parent[c] and size[u] > half), None)
            if heavy is None:
                break
            c = heavy
        removed[c] = True
        cparent[c] = cpar
        for u in adj[c]:
            if not removed[u]:
                stack.append((u, c))
    return cparent
```

## 23.17 Implicit Treap

An implicit treap is a treap keyed by *position* instead of by value: a node's index is the size of everything to its left, computed from subtree sizes on the way down, so no key is ever stored. Two operations do all the work. `split(t, k)` cuts off the first k elements, and `merge(a, b)` concatenates two treaps, both in O(log n) expected time. Insert at a position, delete a range, move a block, and reverse a range are all a split or two followed by merges. It is the competitive programmer's rope: a sequence with O(log n) edits anywhere, and lazy tags (here, reversal) work exactly as in a segment tree.

```python
import random

class ImplicitTreap:
    class Node:
        __slots__ = ("val", "prio", "size", "left", "right", "rev")

        def __init__(self, val):
            self.val, self.prio, self.size = val, random.random(), 1
            self.left = self.right = None
            self.rev = False

    def __init__(self):
        self.root = None

    @staticmethod
    def _size(t):
        return t.size if t else 0

    def _push(self, t):
        if t and t.rev:
            t.left, t.right = t.right, t.left
            for c in (t.left, t.right):
                if c:
                    c.rev ^= True
            t.rev = False

    def _pull(self, t):
        t.size = 1 + self._size(t.left) + self._size(t.right)

    def _split(self, t, k):
        """Return (first k elements, the rest)."""
        if t is None:
            return None, None
        self._push(t)
        if self._size(t.left) < k:
            a, b = self._split(t.right, k - self._size(t.left) - 1)
            t.right = a
            self._pull(t)
            return t, b
        a, b = self._split(t.left, k)
        t.left = b
        self._pull(t)
        return a, t

    def _merge(self, a, b):
        if a is None or b is None:
            return a or b
        if a.prio > b.prio:
            self._push(a)
            a.right = self._merge(a.right, b)
            self._pull(a)
            return a
        self._push(b)
        b.left = self._merge(a, b.left)
        self._pull(b)
        return b

    def insert(self, pos, val):
        a, b = self._split(self.root, pos)
        self.root = self._merge(self._merge(a, self.Node(val)), b)

    def reverse(self, l, r):
        """Reverse positions l..r (0-indexed, inclusive)."""
        a, b = self._split(self.root, l)
        m, c = self._split(b, r - l + 1)
        if m:
            m.rev ^= True
        self.root = self._merge(self._merge(a, m), c)
```

## 23.18 Persistent Segment Tree

A persistent segment tree keeps every version. An update copies only the O(log n) nodes on the root-to-leaf path it changes and shares everything else with the previous version (path copying, from [Chapter 17](../volume-3/ch17-persistent-data-structures.md)), so q updates cost O(q log n) extra space and each version keeps its own root.

The classic use is the k-th smallest value in a subarray. Compress the values to 0..m-1 and build version i as a count tree over the first i elements. The counts for subarray [l, r] are version r+1 minus version l, node by node, so one descent finds the k-th smallest in O(log m). It answers the same question as the wavelet tree of Section 23.9, online, and is often easier to write under contest pressure.

```python
class PersistentSegTree:
    """Counts over values 0..m-1. Version i holds counts of the first i values pushed."""

    def __init__(self, m):
        self.m = m
        self.left, self.right, self.cnt = [0], [0], [0]  # node 0: shared empty tree
        self.roots = [0]

    def _insert(self, node, lo, hi, v):
        new = len(self.cnt)                 # copy this node of the path
        self.left.append(self.left[node])
        self.right.append(self.right[node])
        self.cnt.append(self.cnt[node] + 1)
        if lo < hi:
            mid = (lo + hi) // 2
            if v <= mid:
                self.left[new] = self._insert(self.left[node], lo, mid, v)
            else:
                self.right[new] = self._insert(self.right[node], mid + 1, hi, v)
        return new

    def push_value(self, v):
        self.roots.append(self._insert(self.roots[-1], 0, self.m - 1, v))

    def kth(self, l, r, k):
        """k-th smallest (1-indexed) among elements l..r (0-indexed, inclusive)."""
        a, b = self.roots[l], self.roots[r + 1]
        lo, hi = 0, self.m - 1
        while lo < hi:
            mid = (lo + hi) // 2
            in_left = self.cnt[self.left[b]] - self.cnt[self.left[a]]
            if k <= in_left:
                a, b, hi = self.left[a], self.left[b], mid
            else:
                k -= in_left
                a, b, lo = self.right[a], self.right[b], mid + 1
        return lo
```

## 23.19 Manacher's Algorithm

Manacher's algorithm (1975) finds the longest palindrome centred at every position in O(n) total, where expanding around each centre naively costs O(n²). Insert a separator between characters so that even- and odd-length palindromes both have a single centre. Then keep the rightmost palindrome found so far: a new centre inside it starts from the radius of its mirror image, which is already known, and only expands past the right edge. The right edge only moves forward, so the total expansion is linear. The palindromic tree of Section 23.8 counts *distinct* palindromes; Manacher is the simpler tool when you only need maximal ones.

```python
def longest_palindrome(s):
    """Manacher. p[i] is the palindrome radius at i in t = '#a#b#...#',
    which equals that palindrome's length in s."""
    t = "#" + "#".join(s) + "#"
    n = len(t)
    p = [0] * n
    center = right = 0                    # palindrome reaching furthest right
    for i in range(n):
        if i < right:
            p[i] = min(right - i, p[2 * center - i])   # start from the mirror
        while (i - p[i] - 1 >= 0 and i + p[i] + 1 < n
               and t[i - p[i] - 1] == t[i + p[i] + 1]):
            p[i] += 1
        if i + p[i] > right:
            center, right = i, i + p[i]
    best = max(range(n), key=p.__getitem__)
    start = (best - p[best]) // 2
    return s[start:start + p[best]]
```

---

## Where this connects

- [Chapter 21: Algorithm Design Using Data Structures](../volume-3/ch21-algorithm-design-using-data-structures.md). The paradigms these structures accelerate
- [Chapter 25: Complete Selection Guide and Complexity Reference](ch25-complete-selection-guide-and-complexity-reference.md). The selection matrix for picking among them
