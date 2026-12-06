# Chapter 27: Distributed Data Structures

## 27.1 The Philosophy of Distributed Data

In single-machine computing, data structures operate on shared memory with uniform access times. Distributed computing shatters this model: data spans machines, networks have latency, and failures are not exceptions but expectations. Every distributed data structure must answer a fundamental question: how do we maintain the illusion of a single coherent data structure across a cluster of unreliable machines?

**The CAP Theorem** provides the theoretical foundation. In partitioned systems, you must choose between **Consistency** (linearizability: every read sees the latest completed write) and **Availability** (every request to a non-failed node receives a non-error response). You cannot have both during network partitions. This trade-off shapes every distributed data structure.

**PACELC** extends CAP: if there is a partition (P), the system must choose between Availability (A) and Consistency (C). Else (E), even without partitions, the system must choose between Latency (L) and Consistency (C). A Dynamo-style system chooses L over C; a Bigtable-style system chooses C over L.

## 27.2 Distributed Hash Tables (DHT)

A DHT extends the hash table concept across a cluster. The key insight: map both data items and nodes onto the same hash space, creating a self-organizing overlay network.

### Chord Protocol

Chord assigns each node and key an m-bit identifier using consistent hashing. Each node maintains a **finger table** of size O(log N), allowing lookups in O(log N) hops.

```
Identifier calculation:
node_id = hash(node_ip)
key_id = hash(key)

Successor operation:
successor(id) = first node whose id >= id in the identifier circle
```

**Finger table construction**: The i-th entry of node n contains the successor of (n + 2^(i-1)) mod 2^m, for i = 1..m. This enables exponential jumps across the identifier space.

**Join operation**: A new node asks a known node to find its successor, then updates predecessor's finger table and notifies its successor to adjust.

**Stabilization**: Periodically, nodes verify their successor's predecessor and fix finger table entries to maintain correctness despite churn.

### Kademlia

Kademlia uses a XOR metric for distance, enabling more efficient lookups. The key properties:

**XOR Distance**: d(a,b) = a ⊕ b. This distance is symmetric and satisfies the triangle inequality, enabling simpler routing.

**k-buckets**: Each node keeps one k-bucket per bit of prefix length, each holding up to k contacts ordered by when they were last seen. A newly seen contact replaces the least-recently-seen one only if that one fails to answer a ping, so long-lived nodes stay in routing tables.

**Lookup algorithm**: Start with the closest node from own buckets. Parallel query α closest nodes at each step (typically α = 3). Terminate when no node in the queried set is closer than current best.

**Republishing**: Keys are republished periodically with longer expiration times. Original publishers become responsible for refreshing, preventing orphaned keys.

### Apache Cassandra's Partitioner

Cassandra uses consistent hashing with virtual nodes (vnodes). Each node owns multiple token ranges, enabling:

- **Load balancing**: Fine-grained distribution across heterogeneous hardware
- **Easier cluster expansion**: New nodes claim portions of existing ranges

**The Murmur3 partitioner** hashes keys to 64-bit tokens. The ring divides this space into contiguous ownership zones. Hashing destroys key order, so adjacent keys land on unrelated nodes and range scans over the partition key are not possible. Cassandra 4.0 lowered the default `num_tokens` from 256 to 16, relying on a token allocation algorithm rather than sheer numbers to keep ownership even.

## 27.3 Consistent Hashing

<figure>
{{#include ../images/consistent-hashing.svg}}
<figcaption>Why removing a node remaps 1/n of the keys instead of nearly all of them.</figcaption>
</figure>

Traditional hashing maps N items to K servers with N/K average load. But adding or removing servers requires rehashing almost all items. Consistent hashing minimizes disruption.

### Basic Algorithm

1. Map both servers and keys to points on a circular hash space (0 to 2^32-1)
2. Each key is assigned to the nearest server in the clockwise direction
3. Virtual nodes (replicas) distribute load more evenly

**Problem**: Uneven distribution when nodes join/leave. Solution: introduce virtual nodes (100-200 per physical node), creating finer-grained ownership.

```
Server placement:
server_i = hash("server_" + i + "_replica_1")
server_i = hash("server_" + i + "_replica_2")
...
server_i = hash("server_" + i + "_replica_v")

Key placement:
key_assigned_to = first server with server_token >= key_token,
                  wrapping around to the smallest token
```

### Consistent Hashing with Bounded Load

Mirrokni, Thorup, and Zadimoghaddam (SODA 2018) added a load cap to consistent hashing:

1. With m keys (or active requests) and n servers, each server has capacity ⌈(1+ε)·m/n⌉
2. A key goes to the first server clockwise that still has spare capacity
3. No server ever exceeds (1+ε) times the average load, and adding or removing a server still moves few keys

Google Cloud Pub/Sub and HAProxy use this variant. It matters most for hot keys, which plain consistent hashing pins to a single node no matter how loaded it is.

## 27.4 Distributed Snapshots and State Machine Replication

Replicating state across machines requires capturing consistent global states despite concurrent operations.

### Chandy-Lamport Algorithm

Designed to record a global snapshot without stopping the system. Channels must be FIFO.

1. **Initiator** records its own state, then sends a marker on all outgoing channels
2. When a process receives its *first* marker, on channel C:
   - Record local state
   - Record channel C as empty
   - Send a marker on all outgoing channels
   - Start recording messages arriving on every other incoming channel
3. When a process receives a later marker on channel C', it stops recording C'; the messages recorded on C' are that channel's state
4. The snapshot is complete when every process has received a marker on every incoming channel

**Consistency guarantee**: The recorded states form a consistent cut: no message appears as received in the snapshot unless its send is also recorded. The processes did not record at the same instant or the same logical time; the cut is consistent anyway.

### State Machine Replication

A deterministic state machine, combined with replicated logs of identical commands, guarantees consistent replicas. Key requirements:

- **Determinism**: Same initial state + same operations = same final state
- **Atomicity**: No partial command execution
- **Ordering**: Total order across all replicas

**Paxos** and **Raft** are consensus protocols that implement replicated logs. Raft's key innovation: decomposing consensus into leader election, log replication, and safety.

```
Raft Log Entry:
{
    term: number,        // When entry was created
    index: number,       // Position in log
    command: object     // State machine command
}
```

## 27.5 CRDTs in Distributed Systems

Conflict-free Replicated Data Types (CRDTs) enable eventual consistency without coordination. They guarantee convergence regardless of operation order.

There are two families. **State-based** (convergent) CRDTs ship their whole state and merge it with a join that is commutative, associative, and idempotent, so duplicated or reordered messages are harmless. **Operation-based** (commutative) CRDTs ship individual operations instead; these must commute when concurrent, and the network must deliver each one exactly once in causal order. Op-based messages are smaller; state-based ones survive a sloppier network. Delta-CRDTs, which ship only the recently changed part of the state, sit between the two.

### State-based CRDTs (Convergent CRDTs)

Operations are applied locally and the entire state is merged using a join operation:

**G-Counter (Grow-only Counter)**:
```python
class GCounter:
    def __init__(self):
        self.state = {}  # node_id -> count

    def increment(self, node_id):
        self.state[node_id] = self.state.get(node_id, 0) + 1

    def merge(self, other):
        for node_id, count in other.state.items():
            self.state[node_id] = max(self.state.get(node_id, 0), count)

    def value(self):
        return sum(self.state.values())
```

**LWW-Register (Last-Write-Wins Register)**:
```python
class LWWRegister:
    def __init__(self, node_id):
        self.node_id = node_id
        self.value = None
        # (timestamp, writer id): equal timestamps are broken by writer id,
        # so every replica picks the same winner
        self.stamp = (0, node_id)

    def set(self, value, timestamp):
        stamp = (timestamp, self.node_id)
        if stamp > self.stamp:
            self.value = value
            self.stamp = stamp

    def merge(self, other):
        if other.stamp > self.stamp:
            self.value = other.value
            self.stamp = other.stamp
```

Without the tiebreak, two writes carrying the same timestamp would leave each replica keeping its own value forever.

**OR-Set (Observed-Remove Set)**:
```python
from uuid import uuid4


class ORSet:
    def __init__(self):
        self.elements = {}       # tag -> value, for live adds
        self.tombstones = set()  # tags whose add has been removed

    def add(self, value):
        tag = uuid4()
        self.elements[tag] = value
        return tag

    def remove(self, value):
        # Remove only the adds this replica has observed
        for tag, v in list(self.elements.items()):
            if v == value:
                self.tombstones.add(tag)
                del self.elements[tag]

    def contains(self, value):
        return value in self.elements.values()

    def merge(self, other):
        self.tombstones |= other.tombstones
        for tag, v in other.elements.items():
            if tag not in self.tombstones:
                self.elements[tag] = v
        for tag in self.tombstones:
            self.elements.pop(tag, None)
```

A concurrent add carries a fresh tag the remover never saw, so add wins over a concurrent remove. The tombstone set only grows; production implementations replace it with version vectors so it can be garbage-collected.

### Sequence CRDTs

Collaborative text needs an ordered list, which is harder: two users inserting at "position 5" at once must end up with the same order everywhere. Sequence CRDTs stop using positions. Every inserted character gets a unique, immutable identifier (typically a replica ID plus a counter), and an insert is recorded as "after element X".

**RGA** (Replicated Growable Array) stores the elements as a linked list keyed by those identifiers. Concurrent inserts after the same element are ordered by comparing their identifiers, so every replica sorts them identically. A delete only marks the element as a tombstone, because later inserts may still refer to it as their anchor.

**Yjs** and **Automerge** are the production descendants. Yjs uses a similar list-of-items design (YATA) and merges runs of consecutive characters typed by one user into a single item, which cuts the per-character metadata dramatically on typical documents, where most text is typed in runs. Automerge implements a JSON document CRDT (Kleppmann and Beresford, 2017) with an RGA-style list inside, and stores its history in a compressed columnar format. Both show the same pattern: the algorithm was settled early, and the hard engineering was the representation.

## 27.6 Distributed Consensus Mechanisms

Consensus is the problem of getting distributed nodes to agree on a value. FLP impossibility proves deterministic consensus is impossible with even one faulty process in asynchronous systems. Real systems relax requirements.

### Raft Consensus

Raft's three roles: **Leader**, **Follower**, **Candidate**. Term numbers provide logical clocks.

**Leader election**:
1. A follower that hears nothing from a leader before its election timeout expires becomes a candidate and increments its term
2. Candidate votes for self, requests votes from others
3. If majority votes, become leader
4. Election timeout randomized to prevent split votes

**Log replication**:
1. Client sends command to leader
2. Leader appends to local log, replicates to followers in parallel
3. Once a majority store an entry from the leader's current term, the leader advances its commit index (earlier entries commit with it) and applies the entry to its state machine
4. Commit index propagates with AppendEntries

**Safety**: If a log entry has committed in a term, every future leader's log contains it. Two rules enforce this. A node votes only for a candidate whose log is at least as up to date as its own (higher last term, or same last term and at least as long). And a leader never commits an entry from an earlier term by counting replicas; such entries commit only indirectly, beneath an entry from its own term.

### Multi-Paxos

Optimized Paxos for replicated state machines:
- One stable leader runs Phase 1 (Prepare/Promise) once, covering all future log slots
- Promises report every accepted entry, not a single value, so the new leader can finish what its predecessor started
- While the leader stays stable, later slots skip Phase 1 entirely; Phase 2 (Accept) always runs, and one round trip to a majority commits each entry

## 27.7 Quorum Systems

Quorums define the minimum number of nodes required for read/write operations.

**Strict quorum**: Read and write quorums must overlap (R + W > N)

**Quorum construction**:
- **Majority quorum**: R = W = ⌊N/2⌋ + 1 (tolerates ⌈N/2⌉ − 1 failures, e.g. 2 of 5)
- **Sloppy quorum**: Write to the first N *healthy* nodes on the key's preference list, skipping failed ones, and leave a hint so the stand-in hands the data back later (hinted handoff). Availability goes up, but R + W > N no longer guarantees that a read overlaps the latest write
- **Hierarchical quorum**: Tree structure reduces coordination

**Version vectors** track object versions across replicas:
```python
class VersionVector:
    def __init__(self):
        self.versions = {}  # node_id -> counter

    def increment(self, node_id):
        self.versions[node_id] = self.versions.get(node_id, 0) + 1

    def merge(self, other):
        for node_id, version in other.versions.items():
            self.versions[node_id] = max(
                self.versions.get(node_id, 0),
                version
            )

    def happens_before(self, other):
        # True if every entry in self <= other, and at least one is <.
        # Check the union of keys: an entry only self has counts too.
        keys = self.versions.keys() | other.versions.keys()
        return all(
            self.versions.get(k, 0) <= other.versions.get(k, 0)
            for k in keys
        ) and any(
            self.versions.get(k, 0) < other.versions.get(k, 0)
            for k in keys
        )
```

## 27.8 Clocks, Leases, and Anti-Entropy

### Logical Clocks

Physical clocks drift, so distributed systems order events with counters instead.

A **Lamport clock** is one integer per process. Increment it before each event, attach it to every message, and on receipt set it to max(local, received) + 1. If event a happened before event b, then L(a) < L(b). The converse fails: a smaller timestamp does not mean "happened before", so Lamport clocks give a total order but cannot detect concurrency.

A **vector clock** fixes that with one counter per process. A process increments its own entry on each event, and a receiver takes the element-wise maximum, then increments its own entry. Now a happened before b exactly when V(a) ≤ V(b) in every entry and differs in at least one; if neither dominates, the events were concurrent. That is the `happens_before` test above, and it is what Dynamo uses to keep conflicting cart versions (Chapter 31). The cost is O(n) space per timestamp, which is why systems tag versions per replica (version vectors) rather than per client.

A **hybrid logical clock** (HLC, Kulkarni et al., 2014) pairs the physical time with a small logical counter. It stays within the clock-skew bound of real time, so timestamps are meaningful to humans and usable for snapshot reads, yet like a Lamport clock it never goes backwards and respects causality. CockroachDB and YugabyteDB use HLCs where Spanner uses TrueTime.

### Merkle Trees for Anti-Entropy

Replicas drift through dropped writes and failed hints. Comparing every key costs O(n) transfer. Instead, each replica hashes its key range into a **Merkle tree**: leaves hash buckets of keys, and each parent hashes its children. Two replicas compare roots; if they match, they are done. Otherwise they recurse only into children whose hashes differ, so a few differences cost O(log n) hash exchanges plus the differing keys. Dynamo, Riak, and Cassandra's repair all use this. Cassandra builds its trees during repair rather than maintaining them continuously, trading repair-time CPU for zero write-path overhead.

### Leases

A **lease** is a lock with an expiry time. The holder may act alone (serve reads locally, act as leader) until the lease runs out; if it crashes, everyone else waits out the expiry instead of detecting the failure. Leases let a Raft or Paxos leader serve linearizable reads without a quorum round trip, because no other leader can exist while its lease is valid.

The catch is time. A lease is only safe if clock *rate* drift is bounded and the holder stops acting a safety margin before expiry. A process paused by garbage collection can wake up believing it still holds an expired lease, so the resource it protects should also check a **fencing token**: a number that increases with every new lease and rejects requests carrying an old one. Chubby, etcd, and Spanner's Paxos leaders all rely on leases.

---

## Where this connects

- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). CRDTs in the broader context of emerging structures
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). The persistence ideas that underpin versioned replicas
