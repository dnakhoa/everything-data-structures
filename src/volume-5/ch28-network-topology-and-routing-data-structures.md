# Chapter 28: Network Topology and Routing Data Structures

## 28.1 Graph Representations for Networks

Network topology is fundamentally a graph problem. The choice of graph representation determines routing efficiency, memory usage, and update complexity.

### Adjacency Matrix vs Adjacency List

**Adjacency matrix** (O(V²) space):
```
  Router | A | B | C | D |
  -------|---|---|---|---|
     A   | 0 | 1 | 1 | 0 |
     B   | 1 | 0 | 0 | 1 |
     C   | 1 | 0 | 0 | 1 |
     D   | 0 | 1 | 1 | 0 |
```
- O(1) edge existence check
- O(V²) space even for sparse graphs
- Good for dense networks

**Adjacency list** (O(V + E) space):
```
A: B → 10, C → 5
B: A → 10, D → 3
C: A → 5, D → 7
D: B → 3, C → 7
```
- O(degree) neighbor enumeration
- Space proportional to actual edges
- Standard for network routing

### Compressed Representations for Large Networks

**CSR (Compressed Sparse Row)**: Store edges in three arrays:
- `offsets`: Starting position for each vertex's edges
- `edges`: Destination vertex IDs
- `weights`: Edge weights (optional)

**Routing tables** can use trie-like compression for hierarchical networks:
```
Hierarchical trie for routing:
           [root]
          /  |  \
        [A] [B] [C]
       /  \    /  \
    [A1][A2] [C1][C2]
```

## 28.2 Routing Table Structures

Routing tables map network prefixes to next hops. The data structure must support fast longest prefix match (LPM), the core operation of IP forwarding.

### Trie for Routing

Binary trie for IP addresses:
- Each level represents one bit
- 32 levels for IPv4, 128 for IPv6
- LPM: traverse bits until reaching longest matching prefix

**The cost is depth, not node count**: a binary trie only holds nodes on the paths to stored prefixes, so a million routes need at most a few tens of millions of nodes. The problem is that a lookup may take 32 (IPv4) or 128 (IPv6) dependent memory accesses, and most of the nodes on a path have a single child. Solution: **compressed tries (Radix Tree / Patricia Tree)**.

### Radix Tree (Patricia Tree)

Collapse unary nodes (nodes with only one child) to reduce depth:

```
Standard trie path: 0→1→1→1→1
Radix tree: [01111] - single node representing this path

Example: 192.168.0.0/16, 192.168.1.0/24, 192.168.128.0/17
          [192.168/16]
           /         \
  [192.168.1/24]  [192.168.128/17]
```

The /16 is itself a prefix of both longer routes, so it is their ancestor, not their sibling. A lookup for 192.168.1.7 walks down to the /24 and returns it as the longest match; a lookup for 192.168.2.7 falls off below the /16 and returns the /16, the last match seen on the way down.

Memory per prefix: O(1) nodes after compression, since each stored prefix adds at most one branching node.

### LC-Trie (Level Compressed Trie)

**Idea** (Nilsson and Karlsson, 1999): combine two compressions. *Path compression* removes unary nodes, as in a radix tree. *Level compression* replaces a complete (or nearly complete) subtrie of i levels with a single node holding an array of 2^i children, so one array index consumes i bits at once.

```
Top 8 levels nearly full: one node with 2^8 = 256 children
Each child: its own level-compressed subtrie, sized to its density
...
```

The Linux kernel's IPv4 forwarding table (`fib_trie`) is an LC-trie. The kernel's older per-flow route cache was removed in Linux 3.6 (2012), partly because it was an easy target for denial-of-service traffic. Cisco's CEF uses a related fixed-stride multibit trie, the "mtrie".

### Multi-bit Trie

Process multiple bits per step:
- 4-bit trie: Process 4 bits at a time (8 steps for IPv4 vs 32)
- 16-bit trie: Process 16 bits (2 steps for IPv4)

Trade-off: More memory (2^4 = 16 children per node) but faster lookup. A prefix whose length is not a multiple of the stride is expanded into several entries (a /6 in a 4-bit trie becomes four /8 entries); this is *controlled prefix expansion*.

## 28.3 Interior Routing: Link-State and Distance-Vector

Inside one network, routers compute paths themselves, and the two protocol families differ in which data structure each router keeps.

### Link-State (OSPF, IS-IS)

Every router floods a small record describing its own links and their costs. Each router collects all of them into a **link-state database**: a complete, identical copy of the network graph, stored as an adjacency list. It then runs **Dijkstra's algorithm** with itself as the source, producing a shortest-path tree, and installs the first hop toward each destination into its forwarding trie.

The structures are textbook ones: a graph, a binary-heap priority queue, and a tree. The engineering is in keeping them current. When one link changes, routers recompute, and modern implementations use incremental SPF to update only the affected part of the tree. Because every router holds the whole graph, convergence is fast and loops are short-lived, at the cost of O(V + E) memory per router and flooding traffic that limits a single area to a few hundred routers.

### Distance-Vector (RIP)

Each router keeps only a vector: for every destination, its best known cost and the neighbor to send through. Periodically it sends this vector to its neighbors, and each neighbor relaxes its own entries: cost via you = your cost + link cost. This is **Bellman-Ford**, distributed.

Memory is O(destinations), with no global graph. The weakness is *count-to-infinity*: after a failure, two routers can keep advertising the dead route to each other, raising the cost one step at a time. Split horizon, poison reverse, and RIP's cap of 15 hops limit the damage. BGP's path-vector design (below) is distance-vector with the full AS path attached, which is exactly what lets it reject loops.

### ECMP (Equal-Cost Multipath)

When several next hops share the lowest cost, the forwarding entry holds all of them, and the router picks one per packet by hashing the flow's 5-tuple (addresses, ports, protocol) modulo the number of paths. Hashing per flow, not per packet, keeps a TCP connection on one path and avoids reordering. The cost is the same as naive modulo hashing anywhere: when a path is added or removed, most flows move. *Resilient hashing* fixes this with a fixed table of buckets mapped to next hops, so a change only remaps the buckets of the affected path, the same idea as consistent hashing in [Chapter 27](ch27-distributed-data-structures.md).

## 28.4 BGP Routing Data Structures

Border Gateway Protocol (BGP) routes between Autonomous Systems (AS). BGP routing tables are massive: about 1 million IPv4 prefixes and over 200,000 IPv6 prefixes in the global table in 2025.

### BGP RIBs (Routing Information Bases)

A BGP router keeps three tables: **Adj-RIB-In** (every path each neighbor has advertised, before policy), **Loc-RIB** (the single best path per prefix, after policy and selection), and **Adj-RIB-Out** (what it will advertise to each neighbor). The best paths from Loc-RIB are installed into the forwarding trie. Each path is a multi-attributed record:
```
Prefix: 10.0.0.0/8
  └─ AS_PATH: [1239, 701, 80]
  └─ NEXT_HOP: 192.0.2.1
  └─ LOCAL_PREF: 100
  └─ MED: 50
  └─ ORIGIN: IGP
```

**Selection criteria** (in order):
1. Highest LOCAL_PREF
2. Shortest AS_PATH
3. Lowest ORIGIN (IGP < EGP < Incomplete)
4. Lowest MED
5. eBGP over iBGP
6. Lowest IGP metric to NEXT_HOP
7. Lowest router ID

This is the standard core of the list. Vendors add steps (Cisco checks a local *weight* first, and prefers locally originated routes and the oldest eBGP path), and by default MED is compared only between paths learned from the same neighboring AS.

### Path Vector Storage

AS_PATH is an ordered list of the ASes a route has crossed (the unordered AS_SET segment type exists but is deprecated). A router rejects any path that already contains its own AS number, which is how BGP avoids loops without a global view.

BGP runs no shortest-path search. Best-path selection is a per-prefix comparison: when an update arrives, the router compares the candidate paths for that one prefix in Adj-RIB-In using the ordered criteria above, writes the winner to Loc-RIB, and advertises it only if it changed. Dijkstra belongs to the link-state protocols of §28.3. The data-structure problem in BGP is volume: a full table times dozens of neighbors means tens of millions of path records, so implementations intern shared attribute sets and AS_PATHs (many prefixes share the same ones) and store each prefix's candidates as a short list hanging off a trie node.

## 28.5 Software-Defined Networking (SDN) Tables

OpenFlow switch tables store flow entries with wildcard matching:

### TCAM (Ternary Content-Addressable Memory)

Hardware structure for wildcard matching:
- 0 = match bit exactly
- 1 = match bit exactly
- * = don't care (wildcard)

**Priority**: A TCAM compares the key against every entry in parallel and returns the *lowest-addressed* match. Longest-prefix match therefore depends on storing entries sorted by prefix length, which makes inserts expensive (entries must be shifted). OpenFlow instead gives each entry an explicit `priority` field, and the highest-priority match wins.

```
Flow entry structure:
{
    match: {
        src_ip: 10.0.*.*,
        dst_ip: *.168.1.*,
        protocol: TCP,
        src_port: *,
        dst_port: 443
    },
    action: OUTPUT(port=3),
    priority: 100,
    stats: { packets: 1000, bytes: 50000 }
}
```

### Wildcard Compression

Multiple rules can be merged if they differ only on don't-care fields:
```
Rule 1: 10.0.0.0/8 with action A
Rule 2: 10.0.0.0/16 with action B
→ Cannot merge (Rule 2 is more specific)
```

## 28.6 Network Measurement Data Structures

### Count-Min Sketch

Estimate traffic flow frequencies:
```python
import hashlib


class CountMinSketch:
    def __init__(self, width, depth):
        self.width = width
        self.depth = depth
        self.table = [[0] * width for _ in range(depth)]

    def _index(self, item, row):
        # One independent-looking hash per row: salt the input with the row number
        data = f"{row}:{item}".encode()
        digest = hashlib.blake2b(data, digest_size=8).digest()
        return int.from_bytes(digest, "big") % self.width

    def add(self, item, count=1):
        for row in range(self.depth):
            self.table[row][self._index(item, row)] += count

    def estimate(self, item):
        return min(
            self.table[row][self._index(item, row)]
            for row in range(self.depth)
        )
```

**Accuracy**: With width w and depth d, error ≤ ε·N with probability 1-δ where w = e/ε, d = ln(1/δ).

### Heavy Hitter Detection

Identify the largest flows with a fixed number of counters (Space-Saving, Metwally, Agrawal, and El Abbadi, 2005):
```python
import heapq


class SpaceSaving:
    def __init__(self, k):
        self.k = k
        self.counters = {}  # flow_id -> count, at most k entries
        self.min_heap = []  # (count, flow_id); may hold stale entries

    def add(self, item):
        if item in self.counters:
            self.counters[item] += 1
            heapq.heappush(self.min_heap, (self.counters[item], item))
        elif len(self.counters) < self.k:
            self.counters[item] = 1
            heapq.heappush(self.min_heap, (1, item))
        else:
            # Skip stale heap entries until one matches a live counter
            while True:
                count, victim = heapq.heappop(self.min_heap)
                if self.counters.get(victim) == count:
                    break
            del self.counters[victim]
            # The newcomer inherits the evicted count, so its estimate
            # can exceed its true count by at most `count`
            self.counters[item] = count + 1
            heapq.heappush(self.min_heap, (count + 1, item))

    def top_k(self):
        return sorted(self.counters.items(), key=lambda x: -x[1])
```

Any flow with more than N/k of the N packets seen is guaranteed to hold a counter. The lazy heap keeps the code short but accumulates stale entries; the paper's Stream-Summary structure (a linked list of count buckets) makes every update O(1) in fixed memory.

## 28.7 Gossip Protocol Data Structures

Gossip-based systems use epidemic algorithms for dissemination. Each node periodically exchanges state with random peers.

### Anti-entropy

Periodic comparison and reconciliation:
```python
def anti_entropy(node, peer):
    # Exchange digests: key -> version, a summary of owned data
    local_digest = node.compute_digest()
    remote_digest = peer.compute_digest()

    # Synchronize every key whose versions differ
    for key in local_digest.keys() | remote_digest.keys():
        local_version = local_digest.get(key, 0)
        remote_version = remote_digest.get(key, 0)
        if local_version < remote_version:
            node.request(key, peer)
        elif local_version > remote_version:
            peer.request(key, node)
```

A flat digest is still O(keys) to send. Systems with large key ranges exchange a Merkle tree instead and descend only into subtrees whose hashes differ ([Chapter 27](ch27-distributed-data-structures.md)).

**Convergence time**: O(log N) rounds for O(N log N) messages total.

### Broadcast Trees

Gossip can be organized into spanning trees for efficiency:
```
Root node creates spanning tree across cluster
Messages flow down tree (log N depth)
Negative acknowledgments flow up for reliability
```

### SWIM Failure Detection

Heartbeating every node to every other node costs O(N²) messages per round. **SWIM** (Das, Gupta, and Motivala, DSN 2002) keeps the cost per node constant.

Each round, a node pings one randomly chosen member. If no ack arrives in time, it asks k other members to ping the target on its behalf (*ping-req*). Only if all of those fail is the target suspected. This indirect probe separates "the target is down" from "the path between us is congested", which cuts false positives sharply.

A suspected node is not removed at once. It is marked *suspect*, and the suspicion spreads; if the node hears it, it refutes it by gossiping an *alive* message with a higher incarnation number. Only a suspicion that outlives its timeout becomes *confirmed dead*.

Membership changes travel by **piggybacking**: every ping and ack carries a few recent updates, so dissemination costs no extra messages and reaches the whole cluster in O(log N) rounds. The data structures are small: a membership list of (node, state, incarnation number), and a bounded buffer of recent updates, each retransmitted about λ·log N times before it is dropped.

HashiCorp's memberlist library (used by Consul and Nomad) implements SWIM with extensions, while Cassandra solves the same problem differently, with gossiped heartbeats and a phi-accrual failure detector.

---

## Where this connects

- [Chapter 11: Graphs: Modeling Relationships](../volume-2/ch11-graphs-modeling-relationships.md). The graph fundamentals underneath routing
- [Chapter 13: String Data Structures](../volume-2/ch13-string-data-structures.md). The tries that routing tables actually are
