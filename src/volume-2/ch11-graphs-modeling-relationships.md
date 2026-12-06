# Chapter 11: Graphs: Modeling Relationships

## 11.1 Graph Fundamentals

A graph G = (V, E) consists of:
- V: A set of vertices (also called nodes)
- E: A set of edges connecting pairs of vertices

```
Graph Example:
V = {A, B, C, D, E}
E = {(A,B), (A,C), (B,D), (C,D), (D,E)}

      A
     / \
    B   C
     \ /
      D
      │
      E
```

Every structure so far has had a shape imposed on it: a list is a line, a tree has one root and no cycles. A graph imposes nothing. Any vertex may connect to any other, which is why graphs model the things that refuse to be hierarchical: road networks, social networks, dependencies, the web. The price of that generality is that the algorithms have to cope with cycles, disconnected pieces, and wildly uneven degrees.

## 11.2 Graph Types

**Directed vs. Undirected:**
- Undirected: Edges have no direction (relationships are symmetric)
- Directed: Edges have direction (A → B ≠ B → A)

**Weighted vs. Unweighted:**
- Weighted: Edges have weights (distances, costs)
- Unweighted: All edges equal weight 1

**Simple vs. Multi:**
- Simple: No loops, no parallel edges
- Multi: Parallel edges allowed

**Cyclic vs. Acyclic:**
- Cyclic: Contains cycles
- Acyclic: No cycles (DAGs if directed)

**Bipartite:** The vertices split into two sets with every edge running between the sets, never within one: users and the products they bought, jobs and the machines that can run them.

**Sparse vs. Dense:** A graph with E close to V² is dense; one with E closer to V is sparse. Almost every real graph is sparse. A social network with a billion users does not have a billion friends per user, and that fact decides the representation.

## 11.3 Graph Representations

### Adjacency Matrix

A V×V matrix where matrix[i][j] indicates edge presence:

```c
// For weighted graph
int adj[V][V];
// adj[i][j] = weight if edge exists, INF otherwise
// (for an unweighted graph, 1 if the edge exists, 0 otherwise)
```

```
Undirected Graph (the example above without E):
     A  B  C  D
   ┌──────────────
 A │ 0  1  1  0
 B │ 1  0  0  1
 C │ 1  0  0  1
 D │ 0  1  1  0

Space: O(V²)
```

**Pros**: O(1) edge queries, simple
**Cons**: O(V²) space even for sparse graphs

### Adjacency List

Store neighbors in linked lists or arrays:

```c
struct Node {
    int vertex;
    struct Node *next;
};

struct Graph {
    int V;
    struct Node **adj;
};
```

```
Adjacency List:
A → [B] → [C] → NULL
B → [A] → [D] → NULL
C → [A] → [D] → NULL
D → [B] → [C] → [E] → NULL
E → [D] → NULL

Space: O(V + E)
```

**Pros**: O(V + E) space, good for sparse graphs
**Cons**: Edge lookup is O(degree)

In Python the natural form is a dictionary of lists, `{"A": ["B", "C"], ...}`, or of `(neighbor, weight)` pairs for a weighted graph. That is the form every algorithm in this chapter takes.

### Edge List

The simplest representation of all: a plain list of `(u, v)` or `(u, v, weight)` tuples. It is useless for "who are u's neighbors?" (that costs O(E)) but it is exactly what Kruskal's algorithm and Bellman-Ford want, since both just sweep over every edge. It is also how graphs are usually stored in files and passed between systems.

### Compressed Sparse Row (CSR)

For a large graph that does not change, the adjacency list's per-vertex lists and pointers are wasted space. **CSR** concatenates all the neighbor lists into one array, `targets`, and keeps a second array, `offsets`, where vertex u's neighbors are `targets[offsets[u]:offsets[u + 1]]`:

```python
def to_csr(n, edges):
    """Vertices 0..n-1, edges: list of (u, v). Returns (offsets, targets)."""
    offsets = [0] * (n + 1)
    for u, _ in edges:
        offsets[u + 1] += 1
    for i in range(n):
        offsets[i + 1] += offsets[i]       # prefix sums: where each vertex starts
    targets = [0] * len(edges)
    fill = offsets[:-1]                    # next free position for each vertex
    for u, v in edges:
        targets[fill[u]] = v
        fill[u] += 1
    return offsets, targets

offsets, targets = to_csr(4, [(0, 1), (0, 2), (1, 3), (2, 3)])
# offsets == [0, 2, 3, 4, 4], targets == [1, 2, 3, 3]
# neighbors of 0: targets[0:2] == [1, 2]
```

Two flat integer arrays, V + 1 + E entries, no pointers. Scanning a vertex's neighbors is a contiguous read, which is what the cache wants ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md)). SciPy's `sparse.csgraph` routines run on CSR matrices, and graph-analytics engines and graph neural network libraries store graphs as CSR or as its edge-list cousin, COO.

| | Adjacency matrix | Adjacency list | Edge list | CSR |
|---|---|---|---|---|
| Space | O(V²) | O(V + E) | O(E) | O(V + E), smallest constant |
| Is (u, v) an edge? | O(1) | O(deg u) | O(E) | O(log deg u) if sorted |
| Neighbors of u | O(V) | O(deg u) | O(E) | O(deg u), contiguous |
| Add an edge | O(1) | O(1) | O(1) | O(V + E) rebuild |
| Best for | Dense graphs, Floyd-Warshall | General use, changing graphs | Kruskal, Bellman-Ford, files | Large static graphs, analytics |

## 11.4 Graph Traversal

### Breadth-First Search (BFS)

BFS explores vertices in order of distance from source:

```python
from collections import deque

def bfs(graph, start):
    visited = {start}
    queue = deque([start])

    while queue:
        vertex = queue.popleft()
        print(vertex)

        for neighbor in graph[vertex]:
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(neighbor)
```

Properties:
- Uses queue (FIFO)
- Produces shortest path in unweighted graphs
- Time: O(V + E)
- Space: O(V)

### Depth-First Search (DFS)

DFS explores deeply before backtracking:

```python
def dfs_recursive(graph, vertex, visited=None):
    if visited is None:
        visited = set()

    visited.add(vertex)
    print(vertex)

    for neighbor in graph[vertex]:
        if neighbor not in visited:
            dfs_recursive(graph, neighbor, visited)

def dfs_iterative(graph, start):
    visited = set()
    stack = [start]

    while stack:
        vertex = stack.pop()
        if vertex not in visited:
            visited.add(vertex)
            print(vertex)
            stack.extend(graph[vertex])
```

Properties:
- Uses stack (LIFO) or recursion
- Produces discovery/exploration order
- Time: O(V + E)
- Space: O(V) for the recursive version; O(E) for the iterative version as written, since a vertex can be pushed once per incoming edge

Two practical notes. The iterative version visits neighbors in the reverse of their listed order, because the stack pops the last one pushed. And Python's default recursion limit is 1,000 frames, so the recursive version, and every recursive algorithm below, needs an explicit stack or `sys.setrecursionlimit` on deep graphs.

### Cycle Detection with DFS Colours

DFS gives each vertex one of three states: **white** (not yet seen), **grey** (on the current path, still being explored), and **black** (finished). In a directed graph, meeting a grey vertex means you have found an edge back to an ancestor on the current path: a cycle.

```python
WHITE, GRAY, BLACK = 0, 1, 2

def has_cycle(graph):
    """Directed graph {v: [successors]}. True if it contains a cycle."""
    color = {v: WHITE for v in graph}

    def visit(u):
        color[u] = GRAY                    # on the current DFS path
        for v in graph[u]:
            if color[v] == GRAY:           # back edge to an ancestor
                return True
            if color[v] == WHITE and visit(v):
                return True
        color[u] = BLACK                   # every path from u explored
        return False

    return any(color[v] == WHITE and visit(v) for v in graph)
```

Black vertices are safe to meet: they were fully explored and led to no cycle. Two colours are not enough, because a vertex reachable along two different paths (a diamond) would look like a cycle. In an *undirected* graph the test is simpler: any edge to an already-visited vertex other than the one you just came from closes a cycle.

### Bipartiteness

A graph is bipartite exactly when its vertices can be coloured with two colours so that every edge joins different colours, which is the same as having no odd-length cycle. BFS checks it directly: colour the start 0, its neighbors 1, their neighbors 0, and report failure if an edge ever joins two vertices of the same colour.

```python
from collections import deque

def two_color(graph):
    """Undirected graph. Returns {v: 0 or 1} if bipartite, else None."""
    side = {}
    for s in graph:                        # every component, not just one
        if s in side:
            continue
        side[s] = 0
        queue = deque([s])
        while queue:
            u = queue.popleft()
            for v in graph[u]:
                if v not in side:
                    side[v] = 1 - side[u]
                    queue.append(v)
                elif side[v] == side[u]:
                    return None            # an odd cycle
    return side
```

It runs in O(V + E), and it is the precondition for the matching algorithms in Section 11.10.

## 11.5 Topological Sort

Topological sort orders vertices of a DAG so all edges go forward. Kahn's algorithm repeatedly removes a vertex with no remaining incoming edges:

```python
from collections import deque

def topological_sort(graph):
    """graph: {v: [successors]}. Kahn's algorithm, O(V + E)."""
    in_degree = {v: 0 for v in graph}
    for v in graph:
        for u in graph[v]:
            in_degree[u] += 1

    queue = deque(v for v in graph if in_degree[v] == 0)
    result = []

    while queue:
        v = queue.popleft()
        result.append(v)
        for u in graph[v]:
            in_degree[u] -= 1
            if in_degree[u] == 0:
                queue.append(u)

    if len(result) != len(graph):
        raise ValueError("graph has a cycle; no topological order exists")
    return result
```

The final check is not decoration. If the graph has a cycle, the vertices on it never reach in-degree zero, and without the check the function silently returns a partial order. A `deque` matters too: `list.pop(0)` is O(n), which would make the whole sort O(V²). The DFS alternative is equally standard: run DFS and output vertices in *reverse* order of finishing.

Applications:
- Build systems (make)
- Course scheduling
- Task dependencies
- Assembly instructions
- Spreadsheet recalculation

The same idea drives deep learning. Automatic differentiation in PyTorch and JAX records the computation as a DAG of operations, and backpropagation visits that graph in reverse topological order, so every node's gradient is complete before it is passed further back.

## 11.6 Strongly Connected Components

In a directed graph, two vertices are **strongly connected** if each can reach the other. The **strongly connected components** (SCCs) are the maximal groups of mutually reachable vertices. Collapse each SCC to a single vertex and what remains is always a DAG (the *condensation*), which is often the real object of interest: a package manager's dependency cycles are the SCCs with more than one member, and 2-SAT is solved by checking whether a variable and its negation share an SCC.

Kosaraju's algorithm is two DFS passes. The first records vertices in order of finishing time. The second runs on the *reversed* graph, starting from vertices in decreasing finishing time; each search it starts collects exactly one SCC.

```python
def kosaraju(graph):
    """Directed graph {v: [successors]}. Returns a list of SCCs."""
    order, seen = [], set()

    def dfs(u):
        seen.add(u)
        for v in graph[u]:
            if v not in seen:
                dfs(v)
        order.append(u)                    # postorder: u is finished

    for v in graph:
        if v not in seen:
            dfs(v)

    reverse = {v: [] for v in graph}
    for u in graph:
        for v in graph[u]:
            reverse[v].append(u)

    components, assigned = [], set()
    for u in reversed(order):              # decreasing finish time
        if u in assigned:
            continue
        component, stack = [], [u]
        assigned.add(u)
        while stack:
            x = stack.pop()
            component.append(x)
            for y in reverse[x]:
                if y not in assigned:
                    assigned.add(y)
                    stack.append(y)
        components.append(component)
    return components
```

Both passes are O(V + E). **Tarjan's algorithm** (1972) finds the same components in a single DFS by tracking, for each vertex, the earliest-discovered vertex reachable from its subtree (its "low-link"); a vertex whose low-link is itself is the root of an SCC. It is what most libraries implement, but Kosaraju's is easier to get right.

## 11.7 Union-Find (Disjoint Set Union)

Union-find maintains a partition of elements into disjoint sets under two operations: `find(x)` names the set containing x, and `union(x, y)` merges two sets. It answers "are these two connected yet?" as edges arrive, which is exactly what Kruskal's algorithm needs.

```python
class UnionFind:
    def __init__(self, n):
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x):
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])  # Path compression
        return self.parent[x]

    def union(self, x, y):
        px, py = self.find(x), self.find(y)
        if px == py:
            return False

        if self.rank[px] < self.rank[py]:
            px, py = py, px
        self.parent[py] = px
        if self.rank[px] == self.rank[py]:
            self.rank[px] += 1
        return True
```

Time: O(α(n)) amortized (inverse Ackermann, effectively constant)

Beyond Kruskal, union-find is the standard tool for any "merge things that turn out to be the same" problem: connected components of a graph that only grows, percolation simulations, and entity resolution, where records discovered to name the same person or company are merged into one entity ([Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md)).

## 11.8 Minimum Spanning Trees

A spanning tree of a connected graph connects all V vertices using exactly V − 1 edges and no cycles. A **minimum spanning tree** (MST) is a spanning tree with the least total edge weight. Both classic algorithms are greedy, and both are correct for the same reason (the *cut property*): for any division of the vertices into two groups, the cheapest edge crossing between them belongs to some MST.

### Kruskal's Algorithm

Greedy edge-by-edge, cheapest first, skipping any edge that would close a cycle:

```python
def kruskal(n, edges):
    """Vertices 0..n-1, edges: list of (w, u, v).
    Returns MST edges as (u, v, w); a spanning forest if disconnected."""
    uf = UnionFind(n)                      # from Section 11.7
    mst = []

    for w, u, v in sorted(edges):
        if uf.union(u, v):                 # False if already connected
            mst.append((u, v, w))
            if len(mst) == n - 1:
                break

    return mst
```

Time: O(E log E) or O(E log V)

### Prim's Algorithm

Grow MST from a vertex:

```python
import heapq

def prim(graph, start):
    """graph: {u: [(v, w)]}, undirected (each edge listed both ways).
    Returns the MST edges of start's component as (u, v, w)."""
    visited = {start}
    mst = []
    heap = [(w, start, v) for v, w in graph[start]]
    heapq.heapify(heap)

    while heap and len(visited) < len(graph):
        w, u, v = heapq.heappop(heap)
        if v in visited:
            continue

        visited.add(v)
        mst.append((u, v, w))

        for v2, w2 in graph[v]:
            if v2 not in visited:
                heapq.heappush(heap, (w2, v, v2))

    return mst
```

Time: O(E log V) with binary heap

## 11.9 Shortest Paths

Which algorithm to use depends on two facts about the graph: whether it has cycles, and whether any weights are negative.

| Graph | Algorithm | Time |
|-------|-----------|------|
| Unweighted | BFS | O(V + E) |
| Non-negative weights | Dijkstra | O((V + E) log V) |
| Non-negative weights, good distance estimate | A* | At most Dijkstra's, usually far less |
| Negative weights allowed | Bellman-Ford | O(V·E) |
| DAG, any weights | Relax in topological order | O(V + E) |
| All pairs | Floyd-Warshall | O(V³) |

### Single-Source: Dijkstra's Algorithm

For non-negative weights:

```python
import heapq

def dijkstra(graph, source):
    dist = {v: float('inf') for v in graph}
    dist[source] = 0
    pq = [(0, source)]

    while pq:
        d, u = heapq.heappop(pq)
        if d > dist[u]:
            continue

        for v, w in graph[u]:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                heapq.heappush(pq, (dist[v], v))

    return dist
```

Time: O((V + E) log V)

The `if d > dist[u]: continue` line is "lazy deletion". Python's `heapq` has no decrease-key operation, so instead of updating a vertex's priority the code pushes a new entry and skips stale ones when they surface. With a Fibonacci heap, which supports decrease-key in O(1) amortized time, Dijkstra runs in O(E + V log V), the best known bound for general graphs (Fredman and Tarjan, 1984). In practice the binary heap with lazy deletion is usually faster because of its far smaller constants; see [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md).

Dijkstra is wrong with negative edges, not merely slow. It finalizes a vertex the first time it is popped, on the assumption that no later path can be cheaper, and a negative edge breaks that assumption.

The pattern of "pop the most promising vertex from a priority queue, then examine its neighbors" is also how HNSW, the standard vector-search index, answers queries: a greedy best-first walk over a proximity graph, ordered by distance to the query vector instead of distance from a source. See [Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md).

### Goal-Directed: A*

When you want the path to one specific target, Dijkstra wastes effort expanding in every direction. **A\*** (Hart, Nilsson, and Raphael, 1968) orders the queue by g(v) + h(v): the known cost from the start plus a *heuristic* estimate of the cost remaining to the goal.

```python
import heapq

def a_star(graph, start, goal, h):
    """graph: {u: [(v, w)]} with w >= 0. h(v) estimates the cost from v to
    goal and must never overestimate it. Returns the shortest cost, or None."""
    g = {start: 0}
    pq = [(h(start), start)]

    while pq:
        f, u = heapq.heappop(pq)
        if f > g[u] + h(u):
            continue                       # stale entry
        if u == goal:
            return g[u]
        for v, w in graph[u]:
            if g[u] + w < g.get(v, float('inf')):
                g[v] = g[u] + w
                heapq.heappush(pq, (g[v] + h(v), v))
    return None
```

The result is optimal as long as h is **admissible**: it never overestimates the true remaining cost. Straight-line distance is admissible on a road map, since no road is shorter than a straight line; Manhattan distance is admissible on a grid with four-way moves. With h = 0, A* is exactly Dijkstra. The better the estimate, the fewer vertices A* expands, which is why it is the default in games and robotics. (Continental road routing goes further still, with preprocessing schemes such as contraction hierarchies.)

### Negative Weights: Bellman-Ford

Bellman-Ford drops Dijkstra's greedy finalization and simply relaxes every edge, V − 1 times:

```python
def bellman_ford(vertices, edges, source):
    """edges: list of (u, v, w); weights may be negative.
    Returns {vertex: distance}; raises ValueError on a reachable negative cycle."""
    dist = {v: float('inf') for v in vertices}
    dist[source] = 0

    for _ in range(len(dist) - 1):
        changed = False
        for u, v, w in edges:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
                changed = True
        if not changed:
            break                          # converged early

    for u, v, w in edges:                  # one more pass: anything still improving?
        if dist[u] + w < dist[v]:
            raise ValueError("negative cycle reachable from source")
    return dist
```

V − 1 rounds suffice because a shortest path that is simple has at most V − 1 edges, and round i fixes every shortest path of i edges. If a V-th round can still improve something, there is no shortest path at all: a **negative cycle** lets you loop forever and drive the cost down without limit. That detection is useful in its own right. Take the edge weight for each currency exchange to be −log(rate), and a negative cycle is an arbitrage opportunity. The distance-vector routing protocols (RIP) are a distributed Bellman-Ford, each router relaxing its neighbors' advertised distances ([Chapter 28](../volume-5/ch28-network-topology-and-routing-data-structures.md)).

### Shortest Paths in a DAG

If the graph has no cycles, there is a faster way that also tolerates negative weights: process vertices in topological order and relax each one's outgoing edges once. By the time a vertex is processed, every edge into it has already been relaxed.

```python
def dag_shortest_paths(graph, source):
    """graph: {u: [(v, w)]}, a DAG. Negative weights are fine. O(V + E)."""
    order = topological_sort({u: [v for v, _ in graph[u]] for u in graph})  # Section 11.5
    dist = {v: float('inf') for v in graph}
    dist[source] = 0
    for u in order:
        if dist[u] == float('inf'):
            continue                       # not reachable from source
        for v, w in graph[u]:
            if dist[u] + w < dist[v]:
                dist[v] = dist[u] + w
    return dist
```

Negate every weight and the same code finds *longest* paths, which in a DAG is the **critical path**: the chain of tasks that determines how long a whole project takes.

### All-Pairs: Floyd-Warshall

Dynamic programming for all pairs:

```python
def floyd_warshall(graph):
    """graph: list where graph[u] is a list of (v, w), vertices 0..n-1."""
    n = len(graph)
    dist = [[float('inf')] * n for _ in range(n)]

    for i in range(n):
        dist[i][i] = 0
    for u in range(n):
        for v, w in graph[u]:
            dist[u][v] = min(dist[u][v], w)   # keep the cheapest parallel edge

    for k in range(n):
        for i in range(n):
            for j in range(n):
                dist[i][j] = min(dist[i][j], dist[i][k] + dist[k][j])

    return dist
```

Time: O(V³), Space: O(V²)

After round k, `dist[i][j]` is the shortest path using only vertices 0..k as intermediate stops. Negative edges are allowed; a negative cycle shows up as a negative entry on the diagonal.

## 11.10 Maximum Flow and Bipartite Matching

Treat each edge as a pipe with a capacity. How much can flow from a source s to a sink t? The **Ford-Fulkerson** method answers by repeatedly finding an *augmenting path* from s to t with spare capacity and pushing as much as it allows. The key device is the **residual graph**: pushing flow along u → v adds the same amount of capacity on v → u, so a later path can cancel an earlier, poor choice. **Edmonds-Karp** (1972) always picks the augmenting path with the fewest edges, found by BFS, which bounds the running time at O(V·E²) regardless of the capacities.

```python
from collections import deque

def max_flow(capacity, s, t):
    """capacity: {u: {v: c}}. Returns the value of a maximum s-t flow."""
    residual = {u: dict(nbrs) for u, nbrs in capacity.items()}
    for u in capacity:                     # every edge needs a reverse residual edge
        for v in capacity[u]:
            residual.setdefault(v, {}).setdefault(u, 0)

    flow = 0
    while True:
        parent = {s: None}
        queue = deque([s])
        while queue and t not in parent:   # BFS: shortest augmenting path
            u = queue.popleft()
            for v, c in residual[u].items():
                if c > 0 and v not in parent:
                    parent[v] = u
                    queue.append(v)
        if t not in parent:
            return flow                    # no augmenting path: flow is maximum

        bottleneck, v = float('inf'), t
        while parent[v] is not None:
            bottleneck = min(bottleneck, residual[parent[v]][v])
            v = parent[v]
        v = t
        while parent[v] is not None:
            u = parent[v]
            residual[u][v] -= bottleneck
            residual[v][u] += bottleneck
            v = u
        flow += bottleneck
```

The **max-flow min-cut theorem** says the maximum flow equals the capacity of the cheapest set of edges whose removal disconnects s from t. When the loop ends, the vertices still reachable from s in the residual graph form one side of that minimum cut. Min cuts power image segmentation (pixels as vertices, foreground versus background as the cut) and network reliability analysis.

**Bipartite matching** is max flow in disguise. To pair workers with jobs they can do, add a source with a capacity-1 edge to every worker, a capacity-1 edge from each worker to each job they qualify for, and a capacity-1 edge from every job to a sink. The maximum flow is the size of the largest matching, and the saturated worker-to-job edges are the pairs.

```python
def max_matching(left, right, edges):
    """Size of a maximum matching; edges are (u, v) with u in left, v in right."""
    S, T = ("source",), ("sink",)          # tuples cannot collide with ("L", u)
    cap = {S: {("L", u): 1 for u in left}}
    for u in left:
        cap[("L", u)] = {}
    for u, v in edges:
        cap[("L", u)][("R", v)] = 1
    for v in right:
        cap[("R", v)] = {T: 1}
    return max_flow(cap, S, T)
```

Dedicated algorithms are faster: Hopcroft-Karp finds a maximum bipartite matching in O(E√V), and the Hungarian algorithm solves the weighted version, where each pairing has a cost.

## 11.11 PageRank

PageRank (Brin and Page, 1998) ranks the vertices of a directed graph by importance, on the principle that a page is important if important pages link to it. Picture a random surfer who, at every step, follows a random outgoing link with probability d (the *damping factor*, conventionally 0.85) and otherwise jumps to a page chosen uniformly at random. A page's rank is the long-run fraction of time the surfer spends there.

```python
def pagerank(graph, d=0.85, iterations=50):
    """graph: {page: [pages it links to]}. Returns {page: rank}, summing to 1."""
    n = len(graph)
    rank = {p: 1 / n for p in graph}
    for _ in range(iterations):
        new = {p: (1 - d) / n for p in graph}
        for p, links in graph.items():
            if links:
                share = d * rank[p] / len(links)
                for q in links:
                    new[q] += share
            else:                          # dangling page: spread its rank evenly
                for q in graph:
                    new[q] += d * rank[p] / n
        rank = new
    return rank
```

This is power iteration: each round costs O(V + E), and the ranks converge to the stationary distribution of the surfer's random walk. The random jump is what guarantees convergence, since without it the surfer could be trapped in a cluster of pages that link only to each other. The same computation, under names like "eigenvector centrality", ranks people in social networks, papers in citation graphs, and entities in knowledge graphs.

## 11.12 Property Graphs and Graph Databases

The graphs in this chapter carry at most a weight per edge. Production graph data is richer. A **property graph** gives every vertex and edge a type label and a set of key-value properties: a `Person` node with `name` and `born`, a `WORKS_AT` edge with `since`. Graph databases such as Neo4j store this model with *index-free adjacency*, meaning each node record points directly at its relationship records, so following an edge is a pointer hop rather than an index lookup, and query languages such as Cypher (and the ISO standard GQL, published in 2024) express traversals as patterns. The alternative model, RDF, stores everything as (subject, predicate, object) triples queried with SPARQL.

These are the structures behind **knowledge graphs**, which are now a common companion to large language models. GraphRAG-style retrieval extracts entities and relationships from documents into a graph, groups them with community detection, and retrieves along edges to answer questions that need several connected facts, and some agent-memory systems store what an agent has learned as a graph of facts with timestamps. See [Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md) and [Chapter 36](../volume-6/ch36-agent-memory-as-data-structures.md).

## 11.13 Applications

**Social Networks**: Friend suggestions, degrees of separation
**GPS/Maps**: Shortest routes, point-to-point navigation
**Internet**: Routing protocols (link-state, distance-vector)
**Web**: PageRank, web crawling
**Biology**: Protein interaction networks, evolutionary trees
**Finance**: Transaction graphs, fraud detection
**Recommendation Systems**: Collaborative filtering
**Machine Learning**: Computation graphs for autodiff, graph neural networks, vector search indexes

## 11.14 Historical Context

Graph theory begins with Leonhard Euler's 1736 proof that no walk crosses each of Königsberg's seven bridges exactly once. The algorithms arrived with computers. Edsger Dijkstra designed his shortest-path algorithm in 1956 and published it in 1959; Joseph Kruskal published his MST algorithm in 1956 and Robert Prim his in 1957, though Vojtěch Jarník had described Prim's version in 1930. Lester Ford and Richard Bellman developed Bellman-Ford in the late 1950s, and Robert Floyd and Stephen Warshall published the all-pairs algorithm in 1962.

Ford and Fulkerson introduced augmenting paths in 1956; Edmonds and Karp bounded them in 1972, two years after Yefim Dinitz's independent and faster method. Hart, Nilsson, and Raphael introduced A* in 1968 for the Shakey robot at SRI. Robert Tarjan's 1972 paper on depth-first search gave linear-time algorithms for strongly connected components and biconnectivity and established DFS as a fundamental tool. Hopcroft and Karp's matching algorithm followed in 1973, and Brin and Page described PageRank in 1998.

---

## Where this connects

- [Chapter 21: Algorithm Design Using Data Structures](../volume-3/ch21-algorithm-design-using-data-structures.md). The greedy and DP paradigms behind these algorithms
- [Chapter 28: Network Topology and Routing Data Structures](../volume-5/ch28-network-topology-and-routing-data-structures.md). The same graph structures applied to network routing
- [Chapter 33: Vector Indexes](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). HNSW: nearest-neighbor search as a walk over a graph
- [Chapter 35: Knowledge Graphs as Data Structures](../volume-6/ch35-knowledge-graphs-as-data-structures.md). Property graphs and triples at the heart of retrieval systems
