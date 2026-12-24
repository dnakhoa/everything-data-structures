# Appendix C: Glossary

## Complexity and Analysis

**ADT (Abstract Data Type)**: A data type defined by its operations, not implementation. A stack is an ADT; an array-backed stack is an implementation.

**Amortized**: Average cost over a sequence of operations, where occasional expensive operations are paid for by many cheap ones. A dynamic array append is O(1) amortized because the O(n) resize happens rarely enough to average out. Distinct from *average case*, which is about input distribution rather than operation sequences.

**Asymptotic**: Describing behavior as input size grows without bound. Says nothing about small inputs, which is why an O(n log n) algorithm can lose to an O(n²) one at n = 50.

**Big-O**: An upper bound on growth. Θ is a tight bound and Ω a lower bound; most practical writing uses O loosely to mean Θ.

**Expected**: Average over the structure's own random choices, not over inputs. A skip list is O(log n) expected regardless of input, because the randomness is internal.

**Inverse Ackermann α(n)**: A function growing so slowly it is below 5 for any n that could physically exist. The bound on union-find with path compression.

**Time / Space Complexity**: How running time or memory grows with input size.

**Word RAM**: A cost model in which memory holds w-bit words and arithmetic and bitwise operations on a word cost O(1). It is the model in which integer structures such as van Emde Boas trees beat the O(log n) comparison bound.

**Worst case**: The maximum over all inputs, including adversarial ones. The bound that matters when input is untrusted.

## Structural Terms

**2-3-4 Tree**: A balanced search tree whose nodes hold one, two or three keys. A red-black tree is a binary encoding of one: each black node together with its red children is one 2-3-4 node.

**Augmented Tree**: A tree whose nodes store extra summary data about their subtrees (sizes, sums, maximums) that is kept correct through inserts, deletes and rotations. Order-statistic trees and interval trees are examples.

**Balanced Tree**: A tree whose subtree heights differ by at most a constant factor, guaranteeing O(log n) height.

**Bulk Loading**: Building a B-tree or B+ tree bottom-up from sorted data instead of by repeated insertion. Much faster, and it lets you choose how full each node is.

**Cursor**: A position indicator within a data structure.

**Decrease-Key**: The priority-queue operation that lowers an existing element's priority. A binary heap needs a position map (an indexed heap) to find the element first.

**Degenerate Tree**: A tree that has degraded to essentially a linked list, the worst case for an unbalanced BST.

**Double Black**: The bookkeeping state in red-black tree deletion when removing a black node leaves one path short of a black node. The four repair cases correspond to borrowing from or merging with a sibling in the 2-3-4 view.

**Fan-out**: The number of children a node can have. High fan-out is what makes B-trees shallow.

**Fill Factor**: How full a B-tree's nodes are allowed or chosen to be. Sorted inserts leave nodes about half full; bulk loading can pack them completely.

**Heap Property**: Every parent compares greater (max-heap) or less (min-heap) than its children. Note this is a *weaker* invariant than sorted order.

**Invariant**: A property that must hold before and after every operation. Writing invariants as runnable assertions is the most effective way to catch structural bugs near their cause.

**Leaf**: A node with no children.

**Left-Leaning Red-Black Tree**: A red-black variant (Sedgewick, 2008) in which red links may only lean left, corresponding to 2-3 trees and shortening insertion code considerably.

**Minimum Degree (t)**: The B-tree parameter that bounds node size: every node except the root holds between t − 1 and 2t − 1 keys.

**Order Statistic**: The k-th smallest element of a set. A BST augmented with subtree sizes answers select (k-th smallest) and rank (position of a key) in O(height).

**Predecessor / Successor**: The largest key smaller than x, and the smallest key larger than x. The core query of ordered sets, and the problem van Emde Boas trees solve for integer keys.

**Rope**: A balanced tree whose leaves hold chunks of text, giving O(log n) insert, delete and indexing anywhere in a large string. Used by several text editors.

**Sentinel**: A dummy node that removes special cases (an empty-list check, a null-pointer test) by guaranteeing a node always exists.

**Serialization**: Writing a structure to a flat sequence (bytes, text) from which it can be rebuilt. A binary tree needs either null markers or two traversals to be rebuilt exactly.

**Tombstone**: A marker left in place of a deleted entry so that probe sequences in an open-addressed hash table are not broken. In LSM trees and CRDTs, a deletion record that must outlive older copies of the data until compaction or garbage collection can safely drop both.

**van Emde Boas Tree**: A recursive structure for integer keys below u that splits each key into high and low halves, answering predecessor and successor queries in O(log log u).

## Hashing

**Collision**: When two distinct keys hash to the same index. Unavoidable whenever the key space exceeds the table size.

**Control Byte**: In a Swiss table, one byte of metadata per slot recording empty, deleted, or full plus 7 bits of the key's hash. A lookup compares a whole group of control bytes at once before touching any keys.

**Hash Flooding**: A denial-of-service attack that sends many keys known to collide, turning a hash table's O(1) operations into O(n). Defended against with seeded, keyed hash functions such as SipHash.

**Load Factor (α)**: Ratio of stored elements to capacity. Open addressing degrades sharply above ~0.7; chaining tolerates α > 1.

**Open Addressing**: Resolving collisions by probing for another slot within the table itself, rather than chaining externally.

**Perfect Hashing**: A collision-free hash for a known, fixed key set. *Minimal* perfect hashing maps n keys onto exactly n slots.

**Probe Sequence Length (PSL)**: How far an entry in an open-addressed table sits from its home slot. Robin Hood hashing keeps PSLs even by letting an inserted key take the slot of any entry closer to home.

**Robin Hood Hashing**: Linear probing where an inserted key displaces any entry with a shorter probe sequence length. Average cost is unchanged, but the variance and the cost of misses drop sharply.

**SipHash**: A fast keyed hash function designed to resist hash flooding. The default string hash in Python, Ruby and Rust.

**Swiss Table**: An open-addressing hash table that stores a control byte per slot and probes 16-slot groups with SIMD instructions. Abseil's flat_hash_map, Rust's HashMap and Go's maps since 1.24 use the design.

**Universal Hashing**: Choosing a hash function at random from a family, so that no fixed input is reliably bad. The defense against collision-flooding attacks.

## Memory and Storage

**Arena (Bump Allocator)**: An allocator that hands out memory by advancing a pointer through a large block and frees everything at once. O(1) allocation, no per-object free; used by compilers and per-request memory pools.

**Bit-Packing**: Storing a block of small integers in exactly as many bits each as the largest needs. With delta encoding, the basis of posting-list compression in search engines.

**Boundary Tag**: A size-and-status field stored at both ends of a heap block, so the allocator can find and merge a free neighbour in O(1) when a block is freed.

**Buddy Allocator**: An allocator that splits memory into power-of-two blocks and merges a freed block with its "buddy", found by flipping one address bit. The Linux page allocator uses it.

**Cache Line**: The unit of transfer between memory and cache, typically 64 bytes. Reading one byte costs the same as reading its whole line.

**Cache-Oblivious**: Achieving optimal I/O performance without knowing the block size, by being well-organized at every scale simultaneously.

**External Memory Model**: A cost model counting block transfers rather than operations. Predicts real disk performance where the RAM model does not.

**Fragmentation**: Memory that is free but unusable. *Internal* fragmentation is wasted space inside allocated blocks (rounding up); *external* fragmentation is free space split into pieces too small to satisfy a request.

**Gap Buffer**: A text buffer that keeps one contiguous gap at the cursor, so typing is O(1) but moving the cursor far away costs a large copy. Used by Emacs.

**Locality**: The tendency of an access pattern to touch nearby addresses. Sequential access has good locality; pointer chasing has none.

**LSM Tree (Log-Structured Merge)**: A write-optimized structure that buffers writes in memory and flushes them as sorted immutable runs, converting random writes to sequential ones.

**Page**: The unit of transfer between memory and disk, typically 4KB.

**Piece Table**: A text representation made of an append-only original buffer, an append-only add buffer, and a list of pieces pointing into them. Edits never move text, and undo is cheap.

**Segment (search index)**: An immutable chunk of an inverted index. New documents create new segments, deletions are marked in a bitset, and background merges combine segments, much like LSM-tree compaction.

**Size Class**: One of a fixed set of block sizes an allocator rounds requests up to, each with its own free list. The basis of jemalloc, tcmalloc and glibc's bins.

**Slab Allocator**: An allocator that keeps caches of same-sized, pre-initialized objects carved from pages. Introduced by Bonwick in 1994; Linux's SLUB is a descendant.

**Varint (Variable-Byte Encoding)**: Encoding an integer in 7-bit groups, one per byte, with the high bit marking that more bytes follow. Small numbers take one byte.

**Write Amplification**: The ratio of bytes actually written to storage versus bytes logically written by the application.

## Persistence and Concurrency

**ABA Problem**: A compare-and-swap succeeds because a pointer's value is unchanged, even though the state it refers to has changed and changed back. Defended against with tagged pointers or hazard pointers.

**Banker's Queue**: Okasaki's persistent queue, which keeps amortized O(1) operations even when old versions are reused by scheduling the expensive list reversal lazily and memoizing it.

**CAS (Compare-and-Swap)**: An atomic hardware instruction that sets a memory location to a new value only if it currently holds an expected one. The universal primitive for lock-free programming.

**Copy-on-Write**: Sharing data until a write occurs, at which point the written portion is duplicated.

**Fat Node**: A persistence technique that stores every historical value of a field, stamped with its version, inside the node itself. Updates cost O(1) space; reads pay a search over the stamps.

**Finger Tree**: A persistent sequence with amortized O(1) access at both ends and O(log n) split and concatenation. Annotating it with a monoid yields indexed sequences, priority queues and interval trees from one structure.

**Linearizability**: Every operation appears to take effect instantaneously at some moment between its call and return, consistent with real time. The standard correctness condition for concurrent objects, and notable for composing.

**Lock-Free**: Guaranteeing that *some* thread always makes progress. Weaker than **wait-free**, which guarantees *every* thread finishes in bounded steps.

**MVCC (Multi-Version Concurrency Control)**: Keeping multiple versions of each row so readers see a consistent snapshot without blocking writers. Partial persistence, applied to databases.

**Path Copying**: Achieving persistence by duplicating only the nodes on the path from root to the modification point, O(log n) per update in a balanced tree.

**Persistent**: Preserving previous versions after modification. *Partial* persistence allows querying old versions; *full* allows updating them; *confluent* allows merging them. Unrelated to durable storage.

**Persistent Vector**: A persistent array stored as a wide trie (typically 32-way) indexed by groups of bits of the position. Updates copy one root-to-leaf path, O(log₃₂ n). Used by Clojure and Scala.

**Structural Sharing**: Reusing unchanged subtrees between versions of an immutable structure. What makes persistence affordable.

## Distributed Systems

**Admission Policy**: A cache's rule for whether a new item should enter at all, rather than which item to evict. W-TinyLFU admits a newcomer only if it is estimated to be more popular than the victim.

**CAP Theorem**: During a network partition, a distributed system must sacrifice either consistency or availability. See [Appendix D](appendix-d-network-and-system-design-quick-reference.md) for why "CA" is not a third option.

**Consistent Hashing**: Mapping keys and nodes onto a ring so that adding or removing a node remaps only ~1/n of keys, rather than nearly all of them.

**CRDT (Conflict-Free Replicated Data Type)**: A structure whose replicas converge without coordination. State-based CRDTs merge with a commutative, associative, idempotent join; operation-based CRDTs require concurrent operations to commute and causal, exactly-once delivery.

**DHT (Distributed Hash Table)**: A hash table partitioned across many machines, with a routing protocol for locating the responsible node.

**ECMP (Equal-Cost Multipath)**: Spreading traffic across several equally good next hops by hashing each flow's header fields, so that packets of one flow stay on one path and are not reordered.

**Eventual Consistency**: A guarantee that replicas converge given no further updates, with no bound on when.

**Fractional Indexing**: Storing a user-defined order as string sort keys, where moving an item writes one new key that sorts between its neighbours' keys. No other row changes. See [the Problem Guide](../problems/store-drag-and-drop-order.md).

**Happens-Before**: The causal order of events in a distributed system: a precedes b if they are on the same process in that order, or a message chain connects them. Events not ordered either way are concurrent.

**Hybrid Logical Clock (HLC)**: A timestamp that stays close to physical time but, like a Lamport clock, never violates causality. Used by CockroachDB.

**Lamport Clock**: A per-process counter incremented on each event and advanced past any timestamp received in a message. If a happens before b then L(a) < L(b), but not conversely.

**Maglev Hashing**: Google's consistent hashing scheme for load balancers: each backend fills a prime-sized lookup table in its own permutation order, giving near-perfect balance and little remapping when a backend changes.

**Merkle Tree**: A tree of hashes where each node hashes its children, allowing two large datasets to be compared (and their differences located) in logarithmic work.

**Power of Two Choices**: Sending each request to the less loaded of two randomly chosen servers. Cuts the maximum load from Θ(log n / log log n) to Θ(log log n) and avoids the herding that "least loaded" suffers with stale data.

**Quorum**: A subset of replicas that must acknowledge an operation. Overlapping read and write quorums (R + W > N) mean every read sees at least one replica holding the latest acknowledged write, but only with strict (not sloppy) quorums, and the overlap alone does not make the system linearizable.

**Rendezvous Hashing**: Assigning a key to the server with the highest hash score for that key (also called highest random weight). Removing a server moves only its own keys. See [the Problem Guide](../problems/shard-keys-across-servers.md).

**S3-FIFO**: A cache eviction policy built from three FIFO queues: a small one for new keys, a main one for keys requested again, and a ghost queue that remembers recently evicted keys. See [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md).

**Scan Resistance**: A cache policy's ability to survive a one-off sequential scan without evicting its genuinely popular items. LRU has none; LFU, ARC and W-TinyLFU do.

**Covering Index**: An index that contains every column a query needs, so the table need not be read. See [the Problem Guide](../problems/why-is-my-index-not-used.md).

**Keyset Pagination**: Fetching the next page by asking for rows after the last one shown, instead of counting past earlier rows with `OFFSET`. Also called cursor or seek pagination. See [the Problem Guide](../problems/offset-vs-keyset-pagination.md).

**Sequence CRDT**: A replicated list or text that gives every element a unique, ordered identifier so concurrent inserts and deletes converge. RGA, used in Automerge, is one example.

**SIEVE**: A cache eviction policy with one FIFO queue, one visited bit per entry and a moving hand. Like CLOCK, except that surviving entries keep their position. See [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md).

**Skip Scan**: Using a multicolumn B-tree without a condition on its first column, by searching once for each value of that column. In PostgreSQL since version 18. See [the Problem Guide](../problems/why-is-my-index-not-used.md).

**Timing Wheel**: A circular array of buckets, one per clock tick, that adds and cancels timers in O(1). Hierarchical wheels cover long delays with few buckets. See [the Problem Guide](../problems/millions-of-timers.md).

**Trigram Index**: An inverted index from every run of three characters to the rows containing it, used for substring search. See [the Problem Guide](../problems/fast-substring-search.md).

**UUIDv7**: A 128-bit identifier whose first 48 bits are a millisecond timestamp, so new values sort after old ones and fill B-tree pages in order. See [the Problem Guide](../problems/uuidv4-vs-uuidv7-primary-key.md).

**Vector Clock**: A per-replica counter vector that distinguishes causally-ordered updates from genuinely concurrent ones.

## Probabilistic and Compressed

**Bloom Filter**: A bit array with k hash functions giving approximate membership: false positives are possible, false negatives are not.

**Count-Min Sketch**: A fixed-size frequency estimator over a stream, which overestimates but never underestimates.

**HyperLogLog**: A cardinality estimator using the maximum leading-zero count of hashes, giving about 0.81% standard error in 12 KB (16,384 registers) regardless of set size.

**Rank / Select**: The two primitives underlying succinct structures. `rank(i)` counts 1-bits before position i; `select(k)` finds the position of the k-th 1-bit.

**Roaring Bitmap**: A compressed bitmap that splits 32-bit values into 65,536 chunks and stores each chunk as a sorted array, a plain bitmap or a list of runs, whichever is smallest. Used by Lucene, Druid, ClickHouse and many others.

**Succinct**: Using space within a lower-order term of the information-theoretic minimum, while still supporting queries *without decompressing*.

## Spatial and String

**Border**: A string that is both a proper prefix and a suffix of another. The prefix function (KMP's failure function) records the longest border of each prefix of a pattern.

**Controlled Prefix Expansion**: Rewriting routing prefixes whose length is not a multiple of a trie's stride into several longer prefixes that are, so a multibit trie can consume several address bits per memory access.

**Inverted Index**: A map from each term to its posting list, the sorted list of documents containing it. The core structure of full-text search.

**LCP Array**: Longest Common Prefix between each pair of adjacent suffixes in a suffix array. Together they encode a suffix tree implicitly.

**Longest-Prefix Match**: The IP routing lookup: among all table prefixes matching an address, choose the longest, because it is the most specific route.

**MBR (Minimum Bounding Rectangle)**: The smallest axis-aligned rectangle enclosing a set of objects. The key type in an R-tree, and overlap between sibling MBRs is what degrades R-tree queries.

**Posting List**: The sorted list of document IDs (plus frequencies or positions) for one term in an inverted index. Stored as compressed gaps between consecutive IDs.

**Rolling Hash**: A hash of a sliding window that can be updated in O(1) as the window moves one character. The basis of Rabin-Karp matching and of content-defined chunking in rsync and backup tools.

**Space-Filling Curve**: A mapping from multi-dimensional coordinates to one dimension that mostly preserves locality, Z-order and Hilbert being the common ones. The basis of geohashing.

**Suffix Array**: The sorted list of a string's suffix starting positions. Suffix-tree power at about 4 bytes per character rather than 20.

**Trie**: A tree keyed by character position, where lookup costs O(key length) independent of how many keys are stored.

**Z-Array**: For each position i of a string, the length of the longest substring starting at i that matches a prefix of the string. Computed in O(n) and used for pattern matching.

## Graphs

**Adjacency List / Matrix**: The two standard graph representations. A list stores each vertex's neighbours (O(V + E) space); a matrix stores a V × V table of edges (O(V²) space, O(1) edge test).

**Back Edge**: In a DFS, an edge to an ancestor still on the recursion stack. A directed graph has a cycle exactly when DFS finds one.

**Bipartite**: A graph whose vertices split into two sides with every edge crossing between them. Equivalent to having no odd-length cycle.

**CSR (Compressed Sparse Row)**: A static graph layout of two arrays, the concatenated neighbour lists and an offset per vertex. Compact and cache-friendly; adding an edge means rebuilding.

**Cut Property**: For any split of a graph's vertices into two groups, the lightest edge crossing the split belongs to some minimum spanning tree. The reason Kruskal's and Prim's greedy choices are safe.

**DAG (Directed Acyclic Graph)**: A directed graph with no cycles. Exactly the graphs that have a topological order.

**Negative Cycle**: A cycle whose edge weights sum to less than zero. Shortest paths through it are undefined; Bellman-Ford detects one.

**Relaxation**: Updating a vertex's tentative distance with dist[v] = min(dist[v], dist[u] + w(u, v)). Every shortest-path algorithm is a strategy for which edges to relax in which order.

**Strongly Connected Component (SCC)**: A maximal set of vertices in a directed graph that can all reach one another. Collapsing each SCC to one vertex always leaves a DAG.

**Topological Order**: An ordering of a DAG's vertices in which every edge points forward. Used for build systems, scheduling and dependency resolution.

## Techniques

**Binary Search on the Answer**: Binary searching over candidate answers rather than over an array, using a yes/no test that is monotone in the answer (for example, "can everything ship in d days with capacity c?").

**Fast and Slow Pointers**: Walking two pointers through a sequence at different speeds. Finds the middle of a linked list in one pass, and detects cycles (Floyd's algorithm).

**Half-Open Interval**: A range written [lo, hi) that includes lo and excludes hi. Using it consistently is the easiest way to write a correct binary search.

**Lazy Deletion**: Leaving stale entries in a structure and skipping them when they surface, instead of removing them immediately. The usual way to get decrease-key behaviour from Python's heapq.

**Lower Bound / Upper Bound**: In a sorted array, the first position whose value is ≥ x and the first whose value is > x. Python's bisect_left and bisect_right.

**Monotonic Stack**: A stack kept in increasing or decreasing order by popping everything that would break the order before each push. Finds the next greater or smaller element for every position in O(n) total.

**Prefix Sum**: An array whose i-th entry is the sum of the first i input values, making any range sum a single subtraction. The inverse of a difference array.

**Sliding Window**: Maintaining an answer over a contiguous window as one end advances, so each element enters and leaves once and the whole scan is O(n).

**Two Pointers**: Moving two indices through a sorted array (often from both ends) so that each step rules out a candidate, giving O(n) instead of O(n²).

## AI Systems

**ANN (Approximate Nearest Neighbor) search**: Finding vectors close to a query without comparing against all of them, trading a little recall for orders of magnitude in speed ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**BM25**: The standard lexical relevance score over an inverted index, combining term frequency with saturation, inverse document frequency, and document-length normalization ([Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)).

**BPE (Byte-Pair Encoding)**: A tokenizer that starts from bytes or characters and repeatedly merges the most frequent adjacent pair into a new token, giving a fixed vocabulary of subword units ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

**Checkpoint**: A model's weights serialized to disk, typically as a header that maps each tensor name to its type, shape and byte range, followed by one flat buffer of numbers ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**Chunk**: A passage of a document, typically a few hundred tokens, embedded and indexed as the unit of retrieval ([Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)).

**Context Window**: The maximum number of tokens a model can attend to in one request, which bounds how much retrieved text and memory can be supplied at once ([Chapter 36](../volume-6/ch36-agent-memory-as-data-structures.md)).

**Embedding**: A fixed-length vector of floats produced by a model so that items with similar meaning lie close together under a distance such as cosine ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**GraphRAG**: Retrieval-augmented generation over a knowledge graph built from the corpus, often with community summaries, so answers can draw on relationships rather than single passages ([Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md)).

**HNSW (Hierarchical Navigable Small World)**: A layered proximity graph for ANN search; sparse upper layers act like skip-list express lanes over a dense bottom layer ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**IVF (Inverted File Index)**: An ANN index that clusters vectors around centroids and searches only the lists of the few centroids nearest the query ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**KV Cache**: The per-sequence store of attention keys and values for every token processed so far, kept so each new token does not recompute the whole prefix ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

**LoRA (Low-Rank Adaptation)**: Fine-tuning that freezes a weight matrix and learns a small low-rank overlay added to it, so one base model can carry many cheap adapters ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**Open-Weight Model**: A model whose trained weights are published as files that anyone can download and run, usually without the training data or code needed to rebuild them ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**PagedAttention**: Storing the KV cache in fixed-size blocks mapped through a per-sequence block table, virtual memory's page table applied to GPU memory ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

**Prefix Cache**: Reuse of KV-cache blocks across requests that share a token prefix, such as a system prompt, typically indexed by a radix tree over token IDs ([Chapter 37](../volume-6/ch37-inside-the-model-server.md)).

**Product Quantization (PQ)**: Compressing a vector by splitting it into sub-vectors and replacing each with the ID of its nearest centroid in a small per-subspace codebook ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**Quantization (of weights)**: Storing model weights in fewer bits, usually as blocks of small integers with one scale per block, to cut memory and speed up memory-bound inference ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**Recall@k**: The fraction of the true k nearest neighbors (or relevant documents) that appear in the k results returned; the accuracy measure for ANN indexes ([Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)).

**RRF (Reciprocal Rank Fusion)**: Merging ranked lists by summing 1/(k + rank) for each item across lists, with k typically 60; needs ranks only, not comparable scores ([Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)).

**Safetensors**: A checkpoint format made of an 8-byte header length, a JSON offset table and a flat byte buffer, which can be memory-mapped and contains no executable code ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**Task Vector**: The element-wise difference between a fine-tuned model's weights and its base model's, which can be added to or subtracted from models with the same layout ([Chapter 38](../volume-6/ch38-the-model-is-a-data-structure.md)).

**Triple Store**: A database of subject-predicate-object facts, usually indexed under several permutations of the three fields so any pattern is a range scan ([Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md)).
