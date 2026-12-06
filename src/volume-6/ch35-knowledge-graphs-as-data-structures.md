# Chapter 35: Knowledge Graphs as Data Structures

## 35.1 What a Knowledge Graph Is

Strip away the marketing and a knowledge graph is two things: a **directed, labeled multigraph**, and **a set of indexes over it** that make certain questions cheap. Nodes are entities (a person, a city, a drug). Edges carry a label naming the relationship (`born_in`, `treats`, `acquired`). It is a multigraph because two nodes can be joined by several edges with different labels: Ada can have both `worked_with` and `corresponded_with` edges to Babbage.

Everything in [Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md) applies unchanged. What sets a knowledge graph apart is the workload: thousands of edge types and questions like "which drugs approved after 2015 target a protein that interacts with BRCA1?" That question is a pattern with three bound terms and two variables, and answering it fast is a matter of having the right sorted copies of the edge set.

So the useful definition is operational:

```
Knowledge graph = labeled multigraph
                + dictionary (strings <-> integer IDs)
                + permutation indexes over edges (for pattern matching)
                + adjacency structure (for traversal)
                + optional: text/vector index over node descriptions
```

The rest of this chapter takes those parts one at a time.

## 35.2 Two Data Models: RDF Triples and Property Graphs

There are two mainstream ways to shape the data, and the difference is a data-structure difference, not just a syntax one.

**RDF** reduces everything to **triples**: (subject, predicate, object). Subjects and predicates are IRIs (globally unique identifiers that look like URLs); objects are IRIs or literals such as strings and numbers. An attribute is just another triple: `(ada, birth_year, 1815)`. There is no separate notion of a node's properties. The graph *is* the set of triples, which makes the storage problem very clean: one table with three columns.

The cost of that uniformity shows up when you want to say something *about* an edge. "Ada worked with Babbage from 1833 to 1852, according to source X" needs the edge itself to be a thing with attributes. Classic RDF handles this by reification (minting a node for the statement and hanging four or more triples off it) or by named graphs (a fourth column, giving quads). Both work, and both multiply storage.

**Labeled property graphs** (Neo4j, and the query languages Cypher and the ISO standard GQL) give nodes and edges each a label and a key-value map of properties. An edge with a start date is one record with a property, not a cluster of triples. The storage problem is less uniform (nodes, edges, and property maps are different record types) but closer to how application data is shaped.

| | RDF triple store | Labeled property graph |
|---|---|---|
| Atomic unit | Triple (s, p, o) | Node record, edge record, property map |
| Attributes on edges | Reification or quads | Native |
| Identity | Global IRIs, built for merging datasets | Local IDs |
| Query language | SPARQL | Cypher, GQL |
| Natural storage | Sorted permutation indexes | Adjacency records with pointers |
| Strength | Integrating data from many sources | Traversal-heavy application queries |

Neither model is more powerful; each can encode the other. The choice decides which index structures are natural, which is the subject of the next two sections.

## 35.3 The Triple Store and Its Permutation Indexes

<figure>
{{#include ../images/triple-indexes.svg}}
<figcaption>The same four triples sorted three ways. Each query pattern becomes a contiguous range in whichever order puts its bound terms first.</figcaption>
</figure>

A query against a triple store is a **pattern**: a triple where any position may be a variable. With three positions each bound or free, there are eight patterns:

```
(s p o)  (s p ?)  (s ? o)  (? p o)
(s ? ?)  (? p ?)  (? ? o)  (? ? ?)
```

Store the triples once, sorted by subject, and `(s ? ?)` is a binary search followed by a scan. But `(? p o)`, "who was born in London?", is a full scan, because the matching triples are scattered throughout an order that sorted on the wrong column. This is the same problem as a composite database index: an index on (a, b, c) answers prefixes of (a, b, c) and nothing else.

The fix is to **store the triples more than once, in different orders**. Three orders are enough to make every pattern a prefix lookup:

| Pattern | Index | Bound prefix |
|---|---|---|
| (s p o), (s p ?), (s ? ?) | SPO | s, or s p, or s p o |
| (? p o), (? p ?) | POS | p, or p o |
| (s ? o), (? ? o) | OSP | o, or o s |
| (? ? ?) | any | none (full scan) |

**The Hexastore** (Weiss, Karras, and Bernstein, VLDB 2008) took the idea to its conclusion and stored all six orderings: SPO, SOP, PSO, POS, OSP, OPS. Three orders already answer every pattern, so why six? Because of **result order**. Pattern `(s ? ?)` against SPO returns results sorted by predicate. If the next step of the query joins on the object, you want them sorted by object, which SOP gives you directly. With all six orders, every pattern's results can come out sorted on whichever free variable the next join needs, and joins between patterns become linear merges of sorted lists (Section 35.6) rather than hash joins or sorts. RDF-3X, another research engine of the same period, also kept all six orders and compressed them heavily.

Here is a compact in-memory triple store. It keeps three indexes as nested hash maps (index, then first term, then second term, then a set of third terms), encodes strings to integers through a dictionary (Section 35.4), and routes each pattern to the index whose prefix matches its bound terms.

```python
from collections import defaultdict


class Dictionary:
    """Term <-> dense integer ID: a hash map one way, an array the other."""

    def __init__(self):
        self.ids = {}       # term -> id, O(1) expected
        self.terms = []     # id -> term, O(1)

    def encode(self, term):
        if term not in self.ids:
            self.ids[term] = len(self.terms)
            self.terms.append(term)
        return self.ids[term]

    def decode(self, i):
        return self.terms[i]


def _index():
    return defaultdict(lambda: defaultdict(set))


class TripleStore:
    def __init__(self):
        self.dict = Dictionary()
        self.spo, self.pos, self.osp = _index(), _index(), _index()

    def add(self, s, p, o):                  # O(1) expected, three index writes
        s, p, o = (self.dict.encode(t) for t in (s, p, o))
        self.spo[s][p].add(o)
        self.pos[p][o].add(s)
        self.osp[o][s].add(p)

    @staticmethod
    def _scan(index, a=None, b=None):
        """Yield (x, y, z) rows under an optional bound prefix (a) or (a, b)."""
        firsts = index.items() if a is None else [(a, index.get(a, {}))]
        for x, inner in firsts:
            seconds = inner.items() if b is None else [(b, inner.get(b, ()))]
            for y, thirds in seconds:
                for z in thirds:
                    yield x, y, z

    def match(self, s=None, p=None, o=None):
        """None is a wildcard. Uses the index whose prefix is the bound terms."""
        ids = []
        for term in (s, p, o):
            if term is None:
                ids.append(None)
            elif term in self.dict.ids:
                ids.append(self.dict.ids[term])
            else:
                return                           # unknown term: nothing matches
        s, p, o = ids
        if s is not None and p is not None and o is not None:
            rows = [(s, p, o)] if o in self.spo.get(s, {}).get(p, ()) else []
        elif s is not None and o is not None:    # (s ? o) -> OSP, prefix (o, s)
            rows = ((y, z, x) for x, y, z in self._scan(self.osp, o, s))
        elif s is not None:                      # (s ? ?), (s p ?) -> SPO
            rows = self._scan(self.spo, s, p)
        elif p is not None:                      # (? p ?), (? p o) -> POS
            rows = ((z, x, y) for x, y, z in self._scan(self.pos, p, o))
        elif o is not None:                      # (? ? o) -> OSP, prefix (o)
            rows = ((y, z, x) for x, y, z in self._scan(self.osp, o))
        else:                                    # (? ? ?) -> full scan
            rows = self._scan(self.spo)
        for row in rows:
            yield tuple(self.dict.decode(i) for i in row)


kg = TripleStore()
for triple in [("ada", "born_in", "london"),
               ("babbage", "born_in", "london"),
               ("ada", "worked_with", "babbage"),
               ("london", "located_in", "england")]:
    kg.add(*triple)

print(sorted(kg.match(p="born_in", o="london")))  # POS: ada, babbage
print(sorted(kg.match(s="ada")))                   # SPO: both of ada's edges
print(sorted(kg.match(o="london")))                # OSP: same two triples
print(list(kg.match(s="ada", o="babbage")))        # OSP: the worked_with edge
```

**Complexity.** `add` is O(1) expected and writes three entries. Every bound pattern is O(1 + k) expected for k results, because each level is a hash map. A disk-based store replaces the hash maps with sorted arrays or B+ trees of integer triples ([Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md)), making each pattern O(log n + k) with the bonus that results arrive sorted. The full scan is O(n).

**The space and time tradeoff** is direct. Three indexes store every triple three times; six would store it six times, but the Hexastore shares each innermost list between two orders (SPO and PSO share their object lists, for example), so its authors put the worst case at five times the size of a single triples table. Compression narrows the gap considerably, because in a sorted run of integer triples consecutive rows share their leading IDs, so delta encoding stores mostly small numbers. Writes pay the full multiplier: one inserted fact is three or six index updates, which is why read-mostly stores (published datasets, analytics) use the full permutation set and write-heavy systems use fewer indexes or an LSM tree to absorb the amplification ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md)).

## 35.4 Dictionary Encoding

IRIs are long. `http://www.wikidata.org/entity/Q7259` is 36 bytes, and the same IRI appears in thousands of triples across several indexes. Every serious triple store therefore keeps a **dictionary**: each distinct term gets a dense integer ID, and the indexes store only integers.

The dictionary is two structures, exactly as in the `Dictionary` class above:

- A **hash map** from term to ID for encoding ([Chapter 12](../volume-2/ch12-hash-tables.md)). Used when loading data and when a query names a constant.
- An **array** from ID to term for decoding. Because IDs are dense, decoding is a single indexed load.

Triples become fixed-width records (three 4-byte or 8-byte integers) that pack densely into pages, and every comparison and join compares integers rather than strings. Decoding happens once, at the end, for result rows only. The cost is that for billions of terms the dictionary is itself a large structure that must stay mostly in memory. Range queries on literals ("born after 1800") also suffer, since IDs assigned in insertion order do not sort like the values they stand for; stores typically inline small numbers and dates directly in the ID, using a tag bit, to keep them comparable.

## 35.5 Native Graph Storage: Pointers, Sorted Keys, and CSR

Permutation indexes answer *patterns*. Traversal ("start here, follow edges five hops out") wants something more direct. There are three standard answers.

**Index-free adjacency** is the design Neo4j popularized. Nodes and relationships live in files of fixed-size records, so record number *i* sits at byte offset *i* times the record size, and a record ID is effectively a pointer. A node record holds the ID of its first relationship. Each relationship record holds its start and end nodes plus next and previous pointers in *both* endpoints' relationship chains: every node's edges form a doubly linked list threaded through the relationship file ([Chapter 4](../volume-1/ch04-linked-lists-the-art-of-distributed-storage.md)). Following an edge is pointer chasing with no index lookup, so the cost of a hop does not grow with the size of the graph.

The weaknesses are those of linked lists. Each hop is a random access, which is fast in memory and slow on disk. A **supernode** (a celebrity, or the node for "United States") has a chain of millions of edges, and finding its `born_in` edges means walking all of them; Neo4j later added per-type grouping of relationships for dense nodes to address this. And pointer-based records are hard to partition across machines, because an edge pointer is only meaningful within one store.

**Adjacency in a sorted key-value store** takes the opposite approach. Each edge becomes a key such as `(src, edge_type, dst)` in a B-tree or LSM tree, and the neighbors of `src` along `edge_type` are a prefix range scan: O(log n) to seek, then sequential reads. Facebook's TAO (USENIX ATC 2013) is the well-known example of this shape: association lists keyed by (object ID, association type), kept in time order, served from cache over a sharded relational store. Many distributed graph databases do the same over Cassandra, HBase, or RocksDB.

| | Index-free adjacency | Sorted key-value adjacency |
|---|---|---|
| Cost per hop | O(1) pointer follow | O(log n) seek |
| Edges of one type on a dense node | Walk the whole chain (unless grouped) | Prefix scan touches only that type |
| Sharding | Hard: pointers are local | Natural: partition by key |
| Write path | In-place pointer updates | Appends (with an LSM tree) |
| Wins when | Deep traversals on one machine, data in RAM | Huge graphs, many machines, skewed degrees |

The O(log n) per hop is less of a penalty than it sounds, because B-tree upper levels stay cached and a seek is often one or two page reads. At large scale the network hop between shards dominates both designs.

**CSR (compressed sparse row)** is the third option, and the right one for analytics. Two arrays: `targets`, holding every edge's destination grouped by source, and `offsets`, where the neighbors of node *v* are `targets[offsets[v]:offsets[v+1]]`. That is the adjacency list of Chapter 11 flattened into contiguous memory: O(V + E) space, no pointers, neighbor iteration at memory bandwidth. Its weakness is that it is effectively immutable; inserting one edge shifts everything after it. Graph analytics systems (PageRank, community detection, centrality) therefore build a CSR snapshot from the live store, compute on it, and throw it away. The code in the next section builds one.

## 35.6 Queries as Data-Structure Operations

A graph query language looks declarative, but each construct compiles to a structure from earlier in this book.

**Pattern matching is joins over sorted posting lists.** The SPARQL query

```
SELECT ?x WHERE { ?x :born_in :london . ?x :field :mathematics . }
```

is two patterns sharing a variable. Each pattern is a range in POS, and because POS sorts by (p, o, s), each range yields its subject IDs already sorted. Intersecting two sorted lists is the merge step of merge sort, the same operation a search engine runs on posting lists ([Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md)):

```python
def intersect(a, b):
    """Intersect two sorted ID lists in O(len(a) + len(b))."""
    i = j = 0
    out = []
    while i < len(a) and j < len(b):
        if a[i] == b[j]:
            out.append(a[i])
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return out


born_in_london = [3, 8, 15, 21, 40, 77]   # POS range (born_in, london)
field_math = [8, 21, 22, 90]              # POS range (field, mathematics)
print(intersect(born_in_london, field_math))   # [8, 21]
```

When one list is far shorter, galloping (exponential search into the longer list) brings the cost down to O(a log(b/a)). The query planner's job is choosing the join order: start with the most selective pattern so intermediate results stay small, using statistics about how many triples each predicate has. For cyclic patterns such as triangles, any sequence of pairwise joins can build intermediate results much larger than the final answer; worst-case optimal join algorithms such as Leapfrog Triejoin avoid this by intersecting all the relevant sorted lists for one variable at a time, and they rely on exactly the permutation indexes of Section 35.3.

**Multi-hop traversal is BFS with a visited set.** "Everything within two hops of Ada" is [Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md)'s breadth-first search, stopped at depth k. The visited set matters more in a knowledge graph than in a textbook graph, because real knowledge graphs are dense with cycles (`located_in` and `contains` point opposite ways), and without it a three-hop query revisits nodes exponentially often. Here it is over a CSR:

```python
from collections import deque


def build_csr(n, edges):
    """Edge list -> (offsets, targets). O(V + E) time and space."""
    offsets = [0] * (n + 1)
    for u, _ in edges:
        offsets[u + 1] += 1
    for v in range(n):
        offsets[v + 1] += offsets[v]
    targets = [0] * len(edges)
    fill = offsets[:-1]                      # next free slot per source
    for u, v in edges:
        targets[fill[u]] = v
        fill[u] += 1
    return offsets, targets


def k_hop(offsets, targets, start, k):
    """Nodes within k hops of start, with distances. O(V + E) worst case."""
    dist = {start: 0}                        # doubles as the visited set
    queue = deque([start])
    while queue:
        u = queue.popleft()
        if dist[u] == k:
            continue
        for v in targets[offsets[u]:offsets[u + 1]]:
            if v not in dist:
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist


offsets, targets = build_csr(5, [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4)])
print(k_hop(offsets, targets, 0, 2))         # {0: 0, 1: 1, 2: 1, 3: 2}
```

The practical danger is fan-out, not asymptotics. Two hops from a node of degree 1,000 whose neighbors also have degree 1,000 is a million nodes. Production systems cap fan-out per hop, filter by edge type at every step (which favors the sorted-key layout), or run **bidirectional BFS** when both endpoints are known: two searches of depth k/2 meeting in the middle touch roughly the square root of what one search of depth k would.

**Shortest paths** are BFS on unweighted edges and Dijkstra's algorithm on weighted ones, both from Chapter 11. The common knowledge-graph form is "how are these two entities connected?", answered by bidirectional BFS, with the path returned as an explanation.

## 35.7 Entity Resolution as Union-Find

Data arrives with duplicates. "Ada Lovelace," "Augusta Ada King," and "A. Lovelace" in three sources are one person, and a graph that treats them as three nodes splits her edges three ways and answers questions wrongly. **Entity resolution** merges them, and its core is the union-find structure from [Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md), the same one Kruskal's algorithm uses in [Chapter 21](../volume-3/ch21-algorithm-design-using-data-structures.md).

The pipeline has three stages. **Blocking** generates candidate pairs cheaply, since comparing all n² mentions is impossible: group by a normalized name key, or use MinHash with locality-sensitive hashing to find near-duplicate descriptions ([Chapter 14](../volume-3/ch14-probabilistic-data-structures.md)). **Matching** decides each candidate pair, with rules, a trained classifier, or a language model. **Clustering** takes every "same entity" decision and computes connected components, which is exactly what union-find does incrementally:

```python
class EntityResolver:
    """Union-find over mention strings: near O(1) amortized per operation."""

    def __init__(self):
        self.parent, self.size = {}, {}

    def find(self, x):
        self.parent.setdefault(x, x)
        self.size.setdefault(x, 1)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:            # path compression
            self.parent[x], x = root, self.parent[x]
        return root

    def same(self, a, b):                        # matcher says a and b co-refer
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:        # union by size
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]


er = EntityResolver()
er.same("Ada Lovelace", "Augusta Ada King")
er.same("A. Lovelace", "Ada Lovelace")
er.same("Charles Babbage", "C. Babbage")
print(er.find("A. Lovelace") == er.find("Augusta Ada King"))   # True
print(er.find("A. Lovelace") == er.find("C. Babbage"))         # False
```

Each root becomes the canonical entity; every mention's edges are rewritten to point at it (in a dictionary-encoded store, this is a remapping of IDs).

The honest weakness is **transitivity**. Union-find assumes "same as" is transitive, and matchers are not perfect. If A matches B with 0.9 confidence and B matches C with 0.9, union-find merges A and C even if they are plainly different, and one bad match can chain two large clusters into one. Union-find also cannot split a set once merged. Two mitigations are standard: keep the pairwise match edges (not just the merged result) so clusters can be recomputed with a stricter threshold, and use a rollback-capable variant ([Chapter 23](../volume-4/ch23-advanced-competitive-programming-data-structures.md)) when merges need to be undone in order.

## 35.8 Building Knowledge Graphs from Text with LLMs

Hand-curated knowledge graphs are accurate and expensive. Language models made a cheaper path practical: split documents into chunks, prompt the model to emit (subject, predicate, object) triples from each chunk, and load the result. The data structures involved are the ones above, but the failure modes are new.

- **Predicate drift.** One chunk yields `works_at`, another `employed_by`, a third `is_an_employee_of`. Without normalization the POS index holds three predicates that mean one thing, and pattern queries miss two-thirds of the facts. Fixes are a fixed schema given in the prompt, or a post-pass that clusters predicate strings (by embedding similarity) and maps each cluster to a canonical predicate.
- **Entity duplication.** Every chunk names entities slightly differently. This is Section 35.7 at scale: exact duplicates collapse in the dictionary for free, near-duplicates need blocking plus matching plus union-find.
- **Hallucinated edges.** The model may emit a plausible relationship the text never states. The defense is **provenance**: store the source chunk ID with each triple (the fourth column of a quad store, or an edge property), so every answer can cite its evidence and bad extractions can be found and removed by source.
- **Cost.** Extraction is one or more model calls per chunk, so building the graph costs far more than embedding the same corpus for a vector index. It is paid once, at indexing time.

## 35.9 GraphRAG: A Tree of Communities over a Graph

Retrieval-augmented generation over a vector index ([Chapter 34](ch34-retrieval-augmented-generation-as-data-structure-composition.md)) retrieves the chunks most similar to a question. That works for "what does the contract say about termination?" and fails for "what are the main themes across these ten thousand documents?", because no single chunk is similar to a question about the whole corpus.

Microsoft's GraphRAG (Edge et al., 2024) addresses this with a structure worth describing precisely: **a tree built over a graph**.

1. **Extract** entities and relationships from every chunk with a language model (Section 35.8), producing a knowledge graph.
2. **Partition** the graph into communities with the **Leiden algorithm**, applied hierarchically: the whole graph splits into communities, each of those splits into sub-communities, and so on down to small groups of closely related entities. Leiden is a refinement of the Louvain method; it greedily moves nodes between communities to increase modularity (the density of edges inside communities compared with what chance would give) and guarantees, unlike Louvain, that every community is internally connected.
3. **Summarize** bottom-up. Each leaf community gets a model-written summary of its entities and relationships; each parent community is summarized from its children's summaries.

The result is a hierarchy, a tree whose leaves are groups of graph nodes and whose internal nodes are progressively coarser summaries. Structurally, it is the same idea as an R-tree's bounding boxes ([Chapter 15](../volume-3/ch15-spatial-and-geometric-data-structures.md)) or a B-tree's separator keys: each internal node is a compact description of everything below it, so a query can work at the level of detail it needs.

Two query modes use it differently:

- **Local search** answers questions about specific entities. Match the question to entities (typically through a vector index over entity descriptions), then expand to their graph neighborhood: neighboring entities, relationships, the source chunks, and the summaries of the communities they belong to. This is traversal from an entry point.
- **Global search** answers questions about the whole corpus. Pick a level of the community tree, send each community summary at that level to the model in parallel to produce a partial answer (map), then combine the partial answers into one (reduce). This is a map-reduce over one level of the tree, and the level chosen trades cost against detail.

The tradeoff is front-loaded cost. Indexing requires model calls for every chunk and every community, and the graph must be rebuilt or incrementally repaired as documents change; a vector index needs only an embedding per chunk. GraphRAG earns that cost on corpus-level, "sensemaking" questions and adds little for lookups that vector retrieval already handles.

## 35.10 Time: Temporal and Bitemporal Facts

"The CEO of Twitter is Jack Dorsey" was true, then false. A knowledge graph that stores bare triples can only hold the current belief, and overwriting a triple destroys the history that questions like "who ran the company in 2019?" need.

The fix is to attach a **validity interval** to each fact: `(company, ceo, person, valid_from, valid_to)`. Wikidata does this with qualifiers on statements (start time, end time). Two time axes matter in practice, and systems that keep both are called **bitemporal**:

- **Valid time**: when the fact was true in the world.
- **Transaction time**: when the system recorded it. A correction learned today about something true in 2019 has valid time 2019 and transaction time today.

With both axes, the store can answer "what did we believe on March 1 about who was CEO in 2019?", which is what audits and reproducible model evaluations need. Records are never updated in place; a correction closes the old record's transaction interval and adds a new one, which is the persistent-structure discipline of [Chapter 17](../volume-3/ch17-persistent-data-structures.md).

The query "which facts were valid at time t?" is a **stabbing query** on intervals. The structure for it is an **interval tree**: a balanced BST ([Chapter 8](../volume-1/ch08-self-balancing-trees.md)) keyed on interval start, with each node augmented by the maximum end point in its subtree, so a search can skip any subtree whose maximum end is before t. It finds one matching interval in O(log n) and reports all k in O(min(n, k log n)); the centered interval tree, a different layout, reaches O(log n + k). This book does not build one; the segment tree of [Chapter 23](../volume-4/ch23-advanced-competitive-programming-data-structures.md) answers the same queries when the interval end points come from a known, fixed set. For the common narrower case of one attribute's history ("CEO over time"), a list of versions sorted by start time plus binary search is enough.

## 35.11 When a Knowledge Graph Beats a Vector Index, and When It Does Not

A vector index ([Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)) and a knowledge graph answer different questions, and most production systems that use one end up wanting the other.

**The graph wins when the question has structure.**

- **Multi-hop questions.** "Which suppliers of our suppliers are in sanctioned countries?" is two joins and a filter. Embedding similarity has no notion of following an edge twice.
- **Exhaustive and aggregate questions.** "List all" and "how many" need every match, not the top-k most similar. A pattern query is complete; nearest-neighbor search is approximate and truncated by design.
- **Exact constraints.** Dates, quantities, identifiers. "Approved after 2015" is a range predicate, and embeddings blur numbers.
- **Explanations.** A path through the graph is a human-readable reason.

**The vector index wins when the question is fuzzy and the data is text.**

- **Paraphrase and similarity.** "Complaints about slow refunds" matches text that never uses those words.
- **No schema, no extraction.** A vector index can be built over any corpus in one embedding pass. A graph needs extraction, normalization, and entity resolution, each lossy.
- **Long-tail detail.** Extraction keeps what fits the schema and drops the rest; the original chunk keeps everything.

The common composition uses both: a vector index finds entry entities or chunks, and the graph expands from them along typed edges. That is GraphRAG's local search, and the general pattern of this volume.

## 35.12 Historical Context

The computational line starts with **semantic networks** in the 1960s, notably M. Ross Quillian's work on semantic memory, which modeled word meaning as nodes connected by labeled associative links. Frame systems and description logics later added structure and formal semantics.

The Semantic Web effort gave the idea a standard data model. **RDF** became a W3C Recommendation in 1999, with a revised RDF 1.1 in 2014, and **SPARQL**, its query language, became a W3C Recommendation in 2008, followed by SPARQL 1.1 in 2013. The triple store research of the same period, including the Hexastore and RDF-3X, worked out the permutation-index and dictionary-encoding designs described in this chapter.

The phrase "knowledge graph" entered general use when **Google** announced its Knowledge Graph in 2012, describing the shift from matching strings to recognizing things. The same year **Wikidata** launched as a collaboratively edited knowledge base, and it has since become one of the largest openly available knowledge graphs. Property graph databases grew alongside, and ISO published GQL as a standard property-graph query language in 2024. GraphRAG and LLM-based extraction are the most recent layer, but the structures underneath are the hash maps, sorted arrays, B-trees, and union-find of earlier volumes.

## Exercises

Difficulty: ★ check your understanding · ★★ apply it · ★★★ stretch.

**35.1 ★ Route the pattern.** A store keeps the three indexes SPO, POS and OSP of §35.3. For each pattern, name the index and the bound prefix: (a) (?x, born_in, london), (b) (ada, ?p, babbage), (c) (?s, ?p, london), (d) (ada, born_in, ?o), (e) (?s, born_in, ?o), (f) (ada, ?p, ?o). Then: in a Hexastore, which order returns (e) sorted by subject, ready for a merge join on ?s?

<details>
<summary>Solution</summary>

| Pattern | Index | Bound prefix |
|---------|-------|--------------|
| (a) (?x, born_in, london) | POS | (born_in, london) |
| (b) (ada, ?p, babbage) | OSP | (babbage, ada) |
| (c) (?s, ?p, london) | OSP | (london) |
| (d) (ada, born_in, ?o) | SPO | (ada, born_in) |
| (e) (?s, born_in, ?o) | POS | (born_in) |
| (f) (ada, ?p, ?o) | SPO | (ada) |

POS answers (e) sorted by object, then subject. To get it sorted by subject you need **PSO**, one of the three extra orders the Hexastore keeps for exactly this reason.

</details>

**35.2 ★ What the permutations cost.** A triple store holds 1 billion triples over 300 million distinct terms, with 4-byte IDs. (a) How large is one index of fixed-width triple records, and how large are three and six, before compression? (b) What did the Hexastore's sharing bring its worst case down to? (c) What changes with 8-byte IDs? (d) If terms average 60 bytes, how large is the string side of the dictionary alone?

<details>
<summary>Solution</summary>

(a) One record is 3 × 4 = 12 bytes, so one index is 12 GB. Three indexes take **36 GB** and six take **72 GB**.

(b) Sharing each innermost list between two orders gives a worst case of five times the triples table: about **60 GB**.

(c) Every figure doubles: 24 GB per index, 72 GB for three. You need 8-byte IDs once the dictionary passes about 4.3 billion terms (2³²).

(d) 300 × 10⁶ × 60 bytes = **18 GB** of strings, before the term-to-ID hash map and the ID-to-offset array. That is the same order as the indexes themselves, which is why §35.4 says the dictionary is a large structure in its own right.

</details>

**35.3 ★★ Join two patterns.** The query `?x :born_in :london . ?x :field :mathematics .` reads two POS ranges, whose subject IDs come out sorted: A = [2, 5, 9, 14, 21, 30, 41] and B = [5, 14, 15, 41, 50]. (a) Run `intersect` from §35.6 by hand. What does it return, and how many loop iterations does it take? (b) If A had 1,000 entries and B 1,000,000, estimate the steps for the linear merge and for galloping.

<details>
<summary>Solution</summary>

(a) Comparing a[i] with b[j] each iteration:

| a[i] | b[j] | Action |
|------|------|--------|
| 2 | 5 | advance i |
| 5 | 5 | output 5 |
| 9 | 14 | advance i |
| 14 | 14 | output 14 |
| 21 | 15 | advance j |
| 21 | 41 | advance i |
| 30 | 41 | advance i |
| 41 | 41 | output 41 |

It returns **[5, 14, 41]** after **8 iterations**, and then i has run off the end of A.

(b) The merge costs up to |A| + |B| ≈ **1,001,000** steps. Galloping costs about |A| × log₂(|B| / |A|) = 1,000 × log₂ 1,000 ≈ **10,000** steps, about 100 times fewer. The query planner should start from the shorter list.

</details>

**35.4 ★ Trace union-find.** Using the `EntityResolver` of §35.7, run `same("A", "B")`, `same("C", "D")`, `same("A", "C")`, `same("E", "F")`, `same("D", "F")`. (a) Give the final `parent` of every mention and the size of each root. (b) The last call came from a match scored 0.6, the others from matches above 0.9. Can union-find undo it? What should the system have kept?

<details>
<summary>Solution</summary>

(a) Ties in size keep the first argument's root:

1. `same(A, B)`: parent[B] = A, size[A] = 2.
2. `same(C, D)`: parent[D] = C, size[C] = 2.
3. `same(A, C)`: sizes are equal, so parent[C] = A and size[A] = 4.
4. `same(E, F)`: parent[F] = E, size[E] = 2.
5. `same(D, F)`: `find(D)` walks D → C → A and compresses, setting parent[D] = A. `find(F)` = E. Since 4 ≥ 2, parent[E] = A and size[A] = 6.

Final: parent = {A: A, B: A, C: A, D: A, E: A, F: E}, with one root, A, of size 6. F still points at E; it will be compressed the next time someone calls `find(F)`.

(b) **No.** Union-find has no split, and path compression has already rewritten D's parent. The system should keep the **pairwise match edges with their scores**. Recomputing connected components with a threshold of 0.7 drops the 0.6 edge and gives {A, B, C, D} and {E, F}. Alternatively, a rollback-capable union-find (Chapter 23) can undo merges in reverse order.

</details>

**35.5 ★★ Why search from both ends.** Every entity in a graph has about 50 neighbors, and you want a path between two entities that are 6 hops apart. (a) Roughly how many nodes does a one-directional BFS from one end expand? (b) How many do two BFS searches of depth 3, meeting in the middle, expand? (c) One path runs through the node "United States", with 10 million edges. What happens to both estimates?

<details>
<summary>Solution</summary>

(a) 50 + 50² + ... + 50⁶ ≈ 50⁶ × 50/49 ≈ **1.6 × 10¹⁰** nodes.

(b) Each side expands 50 + 2,500 + 125,000 = 127,550, so **255,100** in total: about 62,500 times fewer. That is the "square root" of §35.6: 50³ is √(50⁶).

(c) Expanding that one node costs 10 million on its own, more than both bidirectional searches combined, and every node beyond it multiplies the count. Branching-factor estimates assume no hubs. In practice you cap fan-out per hop, filter by edge type before expanding (the sorted-key layout scans only the wanted type), or refuse to expand known supernodes.

</details>

**35.6 ★★ A bitemporal query.** A store keeps four records about the CEO of company X. Each has a valid interval (when it was true) and a transaction interval (when the store believed it); "now" means still open.

| Record | Fact | Valid | Transaction |
|--------|------|-------|-------------|
| r1 | Alice | [2010, 2016) | [2010, 2023) |
| r2 | Bob | [2016, 2021) | [2016, 2023) |
| r3 | Bob | [2017, 2021) | [2023, now) |
| r4 | Alice | [2010, 2017) | [2023, now) |

In 2023 the company discovered that Bob actually started in 2017, and the store recorded the correction without deleting anything. (a) Who was CEO in mid-2016, according to what the store believes today? (b) What did the store believe in 2020 about mid-2016? (c) Which two stabbing queries answer (b)?

<details>
<summary>Solution</summary>

(a) Today's beliefs are the records whose transaction interval is still open: r3 and r4. Mid-2016 falls in r4's valid interval [2010, 2017): **Alice**.

(b) The records the store held in 2020 are those whose transaction interval contains 2020: r1 and r2. Mid-2016 is not in r1's valid interval [2010, 2016), but it is in r2's [2016, 2021): **Bob**. An audit of a report written in 2020 needs exactly this answer, and an overwrite-in-place store could not give it.

(c) First stab the transaction axis at t = 2020, then stab the survivors' valid axis at mid-2016. With many records, each axis gets its own interval index (§35.10), or one two-dimensional structure.

</details>

**35.7 ★★★ What a community tree costs.** A GraphRAG index is built over 10,000 chunks. Leiden produces a three-level hierarchy: 20 top-level communities, 400 middle communities, and 5,000 leaf communities, each with exactly one parent. (a) How many model calls does indexing take (one per chunk for extraction, one per community summary)? (b) How many calls does one global-search query make at the middle level, and at the top level? (c) A new document adds 10 chunks whose entities fall in 3 leaf communities. In the worst case, how many calls does the update take? What structure from earlier in the book does this update path resemble?

<details>
<summary>Solution</summary>

(a) 10,000 extractions + 5,000 + 400 + 20 summaries = **15,420 calls**. A vector index over the same corpus needs 10,000 embedding calls, which are far cheaper than generation calls, and no summaries.

(b) Global search is a map over one level plus a reduce: **401 calls** at the middle level (400 maps and 1 reduce) and **21** at the top level. The level is a cost-against-detail dial, about 19 times cheaper at the top.

(c) Re-extract 10 chunks, then re-summarize every community on the path from each touched leaf to the root: 3 leaves, at most 3 middle parents, and at most 3 top-level ancestors. That is at most 10 + 9 = **19 calls**, fewer if the leaves share ancestors. Repairing a leaf and then each ancestor's summary is the same path-to-root update as a B-tree, or a segment tree after a point update: cost proportional to the depth, not the size. (Real systems also have to decide when changes are large enough to rerun Leiden, which can move entities between communities.)

</details>

---

## Where this connects

- [Chapter 11: Graphs, Modeling Relationships](../volume-2/ch11-graphs-modeling-relationships.md). Adjacency lists, BFS, shortest paths, and union-find, used here unchanged
- [Chapter 12: Hash Tables](../volume-2/ch12-hash-tables.md). The term-to-ID half of dictionary encoding
- [Chapter 10: Multiway Search Trees and B-Trees](../volume-1/ch10-multiway-search-trees-and-b-trees.md). How on-disk permutation indexes and edge keys are stored
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). LSM trees for absorbing write amplification across several indexes
- [Chapter 30: Advanced System Patterns and Case Studies](../volume-5/ch30-advanced-system-patterns-and-case-studies.md). Posting lists and their intersection, the same join as a SPARQL pattern
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). Never-overwrite records for bitemporal facts
- [Chapter 33: Vector Indexes](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). The structure a knowledge graph is most often paired with
- [Chapter 34: Retrieval-Augmented Generation as Data Structure Composition](ch34-retrieval-augmented-generation-as-data-structure-composition.md). Where GraphRAG fits among retrieval designs
- [Chapter 36: Agent Memory as Data Structures](ch36-agent-memory-as-data-structures.md). Knowledge graphs as one form of an agent's semantic memory
