# Chapter 34: Retrieval-Augmented Generation as Data Structure Composition

## 34.1 The Composition

A language model knows only what was in its training data, and it cannot cite where it learned anything. **Retrieval-augmented generation (RAG)** fixes both by looking things up first: given a question, retrieve a few relevant passages from a corpus and place them in the model's prompt, so the answer is grounded in text the system can point to.

"Look things up" hides an entire storage engine. In the style of [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md):

```
RAG = Chunk store          (array of spans with source offsets)
    + Inverted index       (term → posting list, scored by BM25)
    + Vector index         (HNSW or IVF-PQ over chunk embeddings)
    + Metadata bitmaps     (field=value → set of chunk IDs: filters, ACLs, tenants)
    + Rank fusion          (merge two ranked lists: Reciprocal Rank Fusion)
    + Bounded top-k heap   (the reranker's budget)
    + Segment log          (memtable + immutable segments + tombstones + compaction)
    + Semantic cache       (approximate-key lookup of past answers)
```

A query flows through them in a fixed order:

```
question ─┬─► inverted index ──► top 100 lexical ─┐
          └─► vector index ────► top 100 semantic ┴─► RRF ─► filter bitmap
                                                              │
         answer ◄── LLM ◄── top 5 chunks + offsets ◄── rerank (top-k heap)
```

None of these structures is new. The inverted index is from [Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md), the vector index from [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md), the heap from [Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md), the segment log from [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). What this chapter adds is how they fit together, and the claim that nearly every RAG failure can be traced to one specific structure in this list.

## 34.2 Chunking: Segmentation with Offsets

Documents are too long to embed whole (embedding models have input limits, and one vector cannot represent fifty pages) and too long to place whole in a prompt. So they are cut into **chunks**, typically a few hundred tokens each, often overlapping so that a sentence split by a boundary appears intact in at least one chunk.

The data structure point is that a chunk is not a string. It is a **span**: a document ID plus start and end offsets into the source text. The text is derived from the span, never the other way round. This is what makes citations possible. When the model's answer draws on chunk 7f3a, the system must be able to say "page 12, paragraph 3" and highlight the exact passage; a chunk stored only as loose text cannot be mapped back reliably once documents are edited or contain repeated phrases.

```python
import hashlib

def chunk(doc_id, text, size=200, overlap=40):
    """Overlapping windows of about `size` chars, cut at spaces.
    Returns (chunk_id, doc_id, start, end): text[start:end] is the source span.
    O(len(text)) apart from hashing."""
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = text.rfind(" ", start + size // 2, end)   # prefer a word boundary
            end = cut if cut != -1 else end
        span = text[start:end]
        cid = hashlib.sha1(f"{doc_id}|{start}|{end}|{span}".encode()).hexdigest()[:12]
        chunks.append((cid, doc_id, start, end))
        if end == len(text):
            break
        start = max(end - overlap, start + 1)               # overlap, always advance
        nxt = text.find(" ", start, end)
        start = nxt + 1 if nxt != -1 else start             # snap to a word start
    return chunks

text = ("Refunds are available within 30 days of purchase. Items must be unused. "
        "Digital goods are not refundable once downloaded. Contact support to start "
        "a return, and keep your receipt, because the order number is required. ") * 2
for cid, doc, s, e in chunk("policy.md", text)[:3]:
    print(cid, doc, s, e, repr(text[s:e][:40]))
```

The chunk ID is a hash of the document, offsets and content. That choice makes ingestion **idempotent**: re-ingesting an unchanged document produces the same IDs, so an upsert changes nothing. An edited document produces new IDs for the changed spans, and the old IDs become deletions. Random UUIDs would turn every re-ingestion into a full duplicate.

Fixed windows are the baseline. Better splitters follow the document's own structure (headings, paragraphs, table rows, function bodies), because a boundary in the middle of a table or a numbered procedure separates a fact from the condition that qualifies it. A common refinement, sometimes called **parent-document retrieval**, indexes small chunks for precise matching but returns the larger enclosing section to the model. That is a two-level hierarchy of spans, a tree of intervals over the source text, and it only works because chunks are offsets rather than copies.

## 34.3 The Inverted Index and BM25

Vector search finds passages that *mean* the same thing as the question. It is weak at passages that contain the same *rare token*: an error code like `E1047`, a product SKU, a person's surname, a function name. Embedding models compress those into the same neighborhood as many similar-looking strings. Lexical search is the opposite: exact on tokens, blind to paraphrase. Production RAG systems run both.

[Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md) gave the BM25 formula. Here it is as a working index. Each term maps to a **posting list** of (chunk ID, term frequency) pairs; the index also stores each chunk's length for normalization.

```python
import heapq, math, re
from collections import Counter, defaultdict

def tokenize(text):
    return re.findall(r"[a-z0-9]+", text.lower())

class BM25Index:
    def __init__(self, k1=1.2, b=0.75):
        self.k1, self.b = k1, b
        self.postings = defaultdict(list)   # term -> [(doc_id, tf)] in insertion order
        self.doc_len = {}                   # doc_id -> length in tokens
        self.total_len = 0

    def add(self, doc_id, text):            # O(tokens in the document)
        toks = tokenize(text)
        self.doc_len[doc_id] = len(toks)
        self.total_len += len(toks)
        for term, tf in Counter(toks).items():
            self.postings[term].append((doc_id, tf))

    def idf(self, term):                    # Lucene's variant: never negative
        n, df = len(self.doc_len), len(self.postings.get(term, ()))
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def search(self, query, k=10):          # O(sum of posting lengths + D log k)
        avgdl = self.total_len / max(len(self.doc_len), 1)
        scores = defaultdict(float)
        for term in set(tokenize(query)):
            idf = self.idf(term)
            for doc_id, tf in self.postings.get(term, ()):
                norm = 1 - self.b + self.b * self.doc_len[doc_id] / avgdl
                scores[doc_id] += idf * tf * (self.k1 + 1) / (tf + self.k1 * norm)
        return heapq.nlargest(k, scores.items(), key=lambda kv: kv[1])

index = BM25Index()
index.add("c1", "Error E1047 means the payment gateway timed out.")
index.add("c2", "Payments can fail for many reasons, including timeouts.")
index.add("c3", "To reset your password, open account settings.")
print(index.search("what does E1047 mean"))
```

Each part of the formula is a structural decision. **Document frequency** (the posting list's length) drives IDF, so a term in every chunk contributes almost nothing and a term in one chunk dominates; that is why `E1047` wins above. The **k1** term saturates term frequency, so the tenth occurrence of a word adds far less than the first. The **b** term normalizes by length, so a long chunk does not win merely by containing more words. Lucene uses the `log(1 + ...)` form of IDF shown here because the classic form goes negative for terms in more than half the documents.

The query cost is the sum of the posting-list lengths for the query's terms, which is why stop words are expensive and rare terms are cheap. Real engines keep posting lists sorted by ID, delta-encode the gaps and pack them into compressed blocks ([Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md)'s contiguity again), and use dynamic pruning algorithms such as WAND and block-max WAND that skip postings which provably cannot reach the current top k.

## 34.4 Hybrid Retrieval and Reciprocal Rank Fusion

Two retrievers produce two ranked lists, and they must become one. The tempting approach, adding the scores, fails because the scores are incomparable: BM25 scores are unbounded and depend on corpus statistics, cosine similarities sit in a narrow band near the top of [−1, 1], and both shift whenever the corpus changes. Normalizing them helps, but the normalization constants are themselves unstable.

**Reciprocal Rank Fusion (RRF)** discards scores and uses only ranks. A document's fused score is the sum over lists of 1/(k + rank), with k = 60 as in the original paper:

```python
import heapq
from collections import defaultdict

def rrf(rankings, k=60, top=10):
    """rankings: lists of doc ids, best first. O(total entries + D log top)."""
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            scores[doc] += 1.0 / (k + rank)
    return heapq.nlargest(top, scores.items(), key=lambda kv: kv[1])

lexical = ["c1", "c4", "c7", "c2"]
semantic = ["c4", "c9", "c1", "c3"]
print(rrf([lexical, semantic]))   # c4 and c1, found by both, rise to the top
```

The constant k flattens the curve: with k = 60, rank 1 scores 1/61 and rank 10 scores 1/70, so being found by both retrievers matters more than being first in one. RRF needs no training, no score calibration, and works with any number of retrievers. The structure is a hash map from document ID to accumulated score, followed by a bounded heap. Its cost is that it ignores score margins: a retriever that is extremely confident counts the same as one that barely ranked the document. When labeled data exists, a learned fusion or a reranker (section 34.6) can do better; RRF is the robust default.

## 34.5 Metadata Filtering with Bitmaps

Almost every production query carries a filter: this user's permitted documents, this product line, documents newer than a date. Filters are set membership, and the standard structure for set membership over dense integer IDs is the **bitmap**: one bit per chunk, set if the chunk has the attribute. Combining filters is bitwise: AND for "and", OR for "or", AND NOT for exclusion, each processing 64 chunks per machine instruction.

```python
from collections import defaultdict

class BitmapIndex:
    """(field, value) -> bitset over integer chunk ids. Python ints serve as bit arrays."""
    def __init__(self):
        self.bits = defaultdict(int)

    def add(self, cid, **attrs):             # O(number of attributes)
        for field, value in attrs.items():
            self.bits[(field, value)] |= 1 << cid

    def match(self, **attrs):                # one AND per condition: O(n / 64) words each
        result = -1                           # all ones: no condition yet
        for field, value in attrs.items():
            result &= self.bits.get((field, value), 0)
        return result

def keep_allowed(candidates, allowed):       # O(len(candidates)) bit tests
    return [c for c in candidates if (allowed >> c) & 1]

meta = BitmapIndex()
meta.add(0, tenant="acme", lang="en")
meta.add(1, tenant="acme", lang="de")
meta.add(2, tenant="globex", lang="en")
meta.add(3, tenant="acme", lang="en")
allowed = meta.match(tenant="acme", lang="en")
print(keep_allowed([2, 3, 1, 0], allowed))   # [3, 0]
```

(A real bitmap tests one bit in O(1); Python's shift copies the integer, which is fine for illustration.)

Uncompressed bitmaps waste space when sets are sparse: a tenant owning 1,000 of 100 million chunks would cost 12.5 MB for 1,000 set bits. **Roaring bitmaps** fix this by adapting the representation per region. A 32-bit ID is split into a high 16 bits, which select a container, and a low 16 bits stored inside it. A container holding at most 4,096 values is a sorted array of 16-bit integers; above that it becomes a 65,536-bit (8 KB) bitmap, the crossover being exactly where the array would reach 8 KB. A third container type stores runs of consecutive IDs. Intersection chooses an algorithm per container pair: merging or galloping for two arrays, word-wise AND for two bitmaps, probing for one of each. Lucene, Apache Druid and Apache Spark all use Roaring, and it is the natural filter structure for a vector database. It is a close relative of the compressed and succinct structures in [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md).

Where the bitmap meets the vector index is where filtering gets hard. [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md#339-filtered-search) explained why: post-filtering an ANN result needs k/s candidates at selectivity s, and restricting a graph traversal to allowed nodes can disconnect the graph. The bitmap makes the *test* cheap; it does nothing about the *connectivity*.

## 34.6 Reranking as a Bounded Top-k Problem

The first-stage retrievers are fast because they score each chunk independently of the query's full meaning: BM25 counts tokens, and a bi-encoder compares two vectors computed separately. A **cross-encoder** reranker reads the question and the chunk together and judges relevance far more accurately, but it is a full model forward pass per pair, thousands of times slower than a dot product.

So reranking is a budgeted top-k problem: score only the first B fused candidates (B is typically 50 to 200), and keep the best k (typically 3 to 10) for the prompt. The structure is the bounded min-heap from [Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md), whose root is the weakest survivor and the bar every new candidate must clear:

```python
import heapq

def rerank(query, candidates, score, budget=50, k=5):
    """Expensive-score the first `budget` candidates, keep the best k.
    O(budget * cost(score) + budget * log k) time, O(k) extra space."""
    heap = []                                    # min-heap: worst survivor on top
    for doc in candidates[:budget]:
        s = score(query, doc)
        if len(heap) < k:
            heapq.heappush(heap, (s, doc))
        elif s > heap[0][0]:
            heapq.heapreplace(heap, (s, doc))
    return [doc for s, doc in sorted(heap, reverse=True)]

def overlap_score(query, doc):                   # stand-in for a cross-encoder
    q = set(query.lower().split())
    return len(q & set(doc.lower().split())) / (len(q) or 1)

docs = ["refunds take 30 days", "shipping is free", "refunds need a receipt",
        "returns and refunds policy", "gift cards"]
print(rerank("how do refunds work", docs, overlap_score, budget=4, k=2))
```

The budget is the dial between quality and latency. A true answer at fused rank 80 is invisible to a reranker with B = 50, so the budget must be set from measured recall of the first stage (section 34.10), not guessed. The final k is bounded by the model's context and by attention: more chunks are not free, because irrelevant passages in the prompt can distract the model.

**Between the two: late interaction.** A bi-encoder squeezes a chunk into one vector; a cross-encoder must run the model again for every candidate. ColBERT (Khattab and Zaharia, SIGIR 2020) sits between them. It stores one small vector **per token**, computed at ingestion, and scores a chunk by taking each query token's best match among the chunk's tokens and adding up those maxima:

```
MaxSim(q, c) = Σ over query tokens i of  max over chunk tokens j of  (qᵢ · cⱼ)
```

The model runs once per query, and the rest is dot products: 32 query tokens against a 200-token chunk is 6,400 of them, on vectors that were ready in advance. The bill arrives as storage. At 128 dimensions and 2 bytes per value, that chunk needs 200 × 128 × 2 = 51,200 bytes, about 17 times a single 768-dimensional float32 vector. ColBERTv2 (Santhanam et al., NAACL 2022) cut the footprint 6 to 10 times by storing each token vector as its nearest centroid plus a compressed residual, which is the IVF-and-residual idea of [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md) applied to tokens.

## 34.7 The Ingestion Path: Memtable, Segments, Tombstones

Documents change. A support corpus gains articles daily, policies are revised, and deleted content must stop appearing in answers. The vector index from Chapter 33 is hostile to this: HNSW inserts are expensive, deletes become tombstones, and IVF's centroids drift. The solution vector databases converged on is the one LSM-tree storage engines found decades ago ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md), [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md)): **never modify an index in place.**

```
write ──► WAL ──► memtable (small, mutable, searched by flat scan)
                     │  full
                     ▼
               seal ──► immutable segment + its own HNSW / IVF index
                                  │  many small segments, many tombstones
                                  ▼
                           compaction ──► larger segment, garbage dropped, index rebuilt

query ──► memtable + every segment, skip tombstoned ──► merge top-k (heap)
```

New and updated chunks go into the **memtable**, which is small enough to search exactly with a flat scan. When it fills, it is **sealed** into an immutable segment, and only then is an ANN index built over it, once, with no future modifications to support. A **delete** writes a tombstone: a bit in the segment's deletion bitmap or an entry in a live-version map. An **update** is a delete plus an insert. A query searches the memtable and every segment, discards tombstoned hits, and merges the per-segment results with a heap. **Compaction** periodically merges small segments into large ones, drops dead records, and rebuilds the index, which is where HNSW's tombstone problem from Chapter 33 is actually resolved.

Lucene works this way, and since it gained HNSW vector search it builds one graph per segment, so Elasticsearch and OpenSearch inherit the design. Here is the skeleton:

```python
import heapq

def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))

class SegmentedVectorStore:
    def __init__(self, memtable_limit=1000):
        self.seq = 0
        self.memtable = {}         # vid -> (seq, vec): mutable, flat-scanned
        self.segments = []         # sealed {vid: (seq, vec)}; real systems index each
        self.live = {}             # vid -> seq of its current version; absent = deleted
        self.limit = memtable_limit

    def upsert(self, vid, vec):    # O(1); any older copy becomes garbage
        self.seq += 1
        self.memtable[vid] = (self.seq, vec)
        self.live[vid] = self.seq
        if len(self.memtable) >= self.limit:
            self.segments.append(self.memtable)    # seal: never mutated again
            self.memtable = {}

    def delete(self, vid):         # O(1): a tombstone, not an in-place removal
        self.live.pop(vid, None)

    def _visible(self, vid, seq):
        return self.live.get(vid) == seq

    def search(self, q, k=5):      # here O(records * d); real: ANN per segment, then merge
        hits = ((dist(q, vec), vid)
                for part in [self.memtable] + self.segments
                for vid, (seq, vec) in part.items() if self._visible(vid, seq))
        return [vid for _, vid in heapq.nsmallest(k, hits)]

    def compact(self):             # O(records): merge segments, drop garbage
        merged = {vid: rec for part in self.segments
                  for vid, rec in part.items() if self._visible(vid, rec[0])}
        self.segments = [merged] if merged else []

store = SegmentedVectorStore(memtable_limit=2)
store.upsert("a", [0.0, 0.0])
store.upsert("b", [1.0, 1.0])                # memtable full: sealed as segment 0
store.upsert("c", [5.0, 5.0])
store.upsert("a", [9.0, 9.0])                # update: segment 0's "a" is now garbage
store.delete("b")
print(store.search([0.0, 0.0], k=3))         # ['c', 'a']
store.compact()
```

The costs are the familiar LSM ones. Reads fan out across segments, so many small segments make queries slow until compaction catches up. Tombstoned records still consume memory and still occupy graph slots. And compaction rebuilds ANN indexes, which is CPU-heavy and competes with queries; scheduling it is an operational concern in every vector database.

## 34.8 Semantic Caching: Approximate-Key Lookup

LLM calls are slow and expensive, so caching answers is attractive. An exact cache is a hash table ([Chapter 12](../volume-2/ch12-hash-tables.md)) keyed by the normalized question, and it rarely hits, because users phrase the same question many ways. A **semantic cache** keys by the question's embedding instead: on a new question, find the nearest cached question and, if similarity exceeds a threshold, return its stored answer.

Structurally this is no longer a hash table. It is a nearest-neighbor index with a threshold, a small instance of Chapter 33. (A locality-sensitive hash such as SimHash can make it a hash lookup again, bucketing similar vectors together, at the cost of missing neighbors that fall across bucket boundaries.)

The risk is the error direction, the question [Chapter 14](../volume-3/ch14-probabilistic-data-structures.md) taught to ask first. A cache miss costs one LLM call. A false hit returns a confident, wrong answer. "How do I cancel my order?" and "How do I cancel my subscription?" can be very close in embedding space and need different answers; so can questions differing only in a negation, a number, or a product name. The threshold trades hit rate against false hits, and since a false hit is so much more expensive, it must be set conservatively and measured on real query pairs.

Two further hazards are structural. The cache key must include everything the answer depends on: tenant, user permissions, language. Otherwise one tenant's answer is served to another, a leak that no filter downstream can catch, because the cache sits upstream of retrieval. And cached answers go stale when their sources change, so each entry should record the chunk IDs it was built from, giving a reverse index from chunk to cache entries that a delete or update can use for invalidation. A time-to-live alone is a guess.

## 34.9 Freshness and Multi-Tenant Isolation

Both are usually discussed as product requirements. Both are decided by data structure choices.

**Freshness** is the delay between a write and its visibility, and in the segmented design it is the memtable's flush or refresh interval. Elasticsearch, for example, makes new documents searchable on a periodic refresh, one second by default. A larger memtable means fewer, larger segments and better ANN indexes but a slower flat scan of the memtable on every query; a smaller one means fresher sealed indexes and more compaction. A system that must answer about a document seconds after upload needs the memtable searched on every query, not just the sealed segments. Freshness also includes the cache: a document can be fresh in the index and stale in a cached answer.

**Multi-tenant isolation** comes in three structural shapes:

| Design | Structure | Strength | Weakness |
|--------|-----------|----------|----------|
| Index per tenant | Separate segments and ANN index per tenant | Hard isolation; no filter on the hot path; deleting a tenant is dropping files | Overhead per tenant; thousands of tiny indexes |
| Shared index + tenant bitmap | One ANN index, tenant ID as a filter | Efficient for many small tenants | Filter-then-ANN recall collapse; leaks are one missing filter away |
| Hybrid | Large tenants get their own index; small ones share | Matches real size distributions | Two code paths; tenants migrate as they grow |

The shared design's failure is subtle. A tenant holding 0.01% of a shared HNSW graph is a selectivity-0.0001 filter on every one of its queries, exactly the regime where Chapter 33 showed graph traversal breaking down. Small tenants get much worse recall than large ones, with no error to reveal it. Partitioning by tenant turns the filter into routing, which is why per-tenant namespaces or partitions are so common in vector databases. For small tenants, a flat scan of their own chunks is often both exact and fast.

## 34.10 Evaluation: Two Different Recalls

A RAG system can fail in retrieval (the right chunk was never found) or in generation (it was found and the model misused it). These need separate measurements, because fixing the wrong one wastes effort.

**Retriever recall@k** uses a labeled set of questions, each with the chunks a human judged relevant, and asks what fraction of the relevant chunks appear in the top k. Related metrics are MRR (mean reciprocal rank of the first relevant chunk) and nDCG (which rewards placing relevant chunks higher). Measure at each stage: after lexical retrieval, after dense retrieval, after fusion, after filtering, after reranking. The stage where relevant chunks disappear is the stage to fix.

This is a different quantity from the ANN recall of [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md#3310-measuring-recall). ANN recall compares the index to exact search in embedding space; retriever recall compares the whole pipeline to human relevance. An HNSW index at 0.99 ANN recall can sit inside a retriever at 0.6 relevance recall because the embedding model or the chunking is wrong, and no amount of efSearch tuning will fix that.

**Answer quality** is measured on the final output: is it correct, and is every claim supported by the cited chunks (faithfulness)? Grading is done by humans or by a model acting as judge, with the usual caveats about judge reliability. The diagnostic matrix is simple: low retriever recall means fix chunking, embeddings, hybrid retrieval or filters; high retriever recall with poor answers means fix the prompt, the number of chunks, or the model.

## 34.11 Failure Modes Traced to a Structure

| Symptom | Structure at fault | Fix |
|---------|-------------------|-----|
| Answer omits a condition or cites half a table | Chunk boundaries | Structure-aware splitting; overlap; parent-document retrieval |
| Citation highlights the wrong passage | Chunk ID without stable offsets, or offsets from an old version | Content-addressed IDs; spans tied to a document version |
| Exact identifiers (error codes, SKUs, names) not found | Vector index alone | Add the inverted index; fuse with RRF |
| Deleted document still quoted | Tombstone not applied in one path (a segment, a replica, the cache) | Check liveness in every read path; invalidate cache by chunk ID |
| Updated policy answered with the old text | Stale segment or unflushed memtable not searched; cached answer | Search the memtable; reverse index from chunks to cache entries |
| Filtered or small-tenant queries return few or poor results | Filter-then-ANN on a graph index | Pre-filter and flat scan for selective filters; partition by tenant |
| One tenant sees another's content | Post-filtering, or a cache key without the tenant | Partition; tenant in every cache key; filter before ranking |
| Latency climbs after a bulk delete or reindex | Too many tombstones and small segments | Compaction; tune merge policy |
| Good chunk exists but never reaches the model | Reranker budget smaller than the chunk's first-stage rank | Raise B based on measured stage recall |

The pattern is the book's thesis applied once more: when a system misbehaves, ask which structure's invariant was violated, and the fix usually follows directly.

## 34.12 Historical Context

The inverted index is far older than computers. Medieval scholars compiled concordances of the Bible in the thirteenth century, mapping each word to every place it occurs: posting lists on parchment. Hans Peter Luhn's keyword-in-context indexes at IBM around 1960 and Gerard Salton's SMART system in the 1960s brought the idea to machines, along with the term-weighting experiments that made ranked retrieval, rather than plain Boolean matching, the norm. Justin Zobel and Alistair Moffat's survey "Inverted Files for Text Search Engines" (ACM Computing Surveys, 2006) is the standard account of the engineering. Doug Cutting wrote Lucene in the late 1990s, and it became the inverted index under Solr, Elasticsearch and OpenSearch.

Karen Spärck Jones introduced inverse document frequency in 1972, and Stephen Robertson and Spärck Jones developed the probabilistic relevance weighting behind BM25 in 1976. BM25 itself came from Robertson and colleagues on the Okapi system at City University London, appearing in their runs at the Text REtrieval Conference (TREC) in the mid-1990s, first at TREC-3. Robertson and Hugo Zaragoza's "The Probabilistic Relevance Framework: BM25 and Beyond" (2009) is the definitive retrospective.

Gordon Cormack, Charles Clarke and Stefan Büttcher introduced Reciprocal Rank Fusion at SIGIR 2009, showing that this almost trivial method outperformed more elaborate fusion techniques. Roaring bitmaps were introduced by Samy Chambi, Daniel Lemire, Owen Kaser and Robert Godin in "Better bitmap performance with Roaring bitmaps" (Software: Practice and Experience, 2016).

The term "retrieval-augmented generation" comes from Patrick Lewis and colleagues at Facebook AI Research, University College London and New York University, "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (NeurIPS 2020). Their system paired a dense passage retriever, searching about 21 million 100-word Wikipedia passages through a FAISS index, with a BART sequence-to-sequence generator, and fine-tuned the retriever's query encoder and the generator together. Today's production pattern mostly keeps the retriever and the generator separate and adds the lexical index, filters, reranker and segment log described here, but the composition, a learned model consulting an external data structure at query time, is theirs.

## Exercises

Difficulty: ★ check your understanding · ★★ apply it · ★★★ stretch.

**34.1 ★ BM25 by hand.** A corpus has three chunks: d1 = "error e1047 payment timeout", d2 = "payment failed payment retry", d3 = "reset password". Using the `BM25Index` of §34.3 (k1 = 1.2, b = 0.75, Lucene's IDF, natural log), score the query "payment e1047" against each chunk. How much does the second occurrence of "payment" in d2 add?

<details>
<summary>Hint</summary>

N = 3 and avgdl = (4 + 4 + 2) / 3. Both d1 and d2 have length 4, so they share one length-normalization factor.

</details>

<details>
<summary>Solution</summary>

IDF, with log(1 + (N − df + 0.5) / (df + 0.5)):

- payment (df = 2): log(1 + 1.5 / 2.5) = log 1.6 = 0.4700
- e1047 (df = 1): log(1 + 2.5 / 1.5) = log 2.667 = 0.9808

Length normalization for a 4-token chunk: avgdl = 3.333, so norm = 1 − 0.75 + 0.75 × 4 / 3.333 = 0.25 + 0.9 = 1.15, and k1 × norm = 1.38.

Term-frequency factor tf × (k1 + 1) / (tf + 1.38): for tf = 1, 2.2 / 2.38 = 0.9244; for tf = 2, 4.4 / 3.38 = 1.3018.

- d1: (0.4700 + 0.9808) × 0.9244 = **1.341**
- d2: 0.4700 × 1.3018 = **0.612** (e1047 does not occur)
- d3: **0**

The second "payment" raised d2's factor from 0.924 to 1.302, an increase of 41%, not 100%. That is k1's saturation. And the rare term wins: d1 ranks first because e1047 occurs in one chunk only.

</details>

**34.2 ★ Reciprocal Rank Fusion by hand.** The lexical retriever returns [d3, d1, d7, d2] and the vector retriever returns [d1, d5, d3, d8]. (a) Fuse them with RRF at k = 60 and give the final order. (b) Compare a document ranked first by one retriever only with one ranked second and third by both, at k = 60 and at k = 0.

<details>
<summary>Solution</summary>

(a) Score = Σ 1/(60 + rank):

| Doc | Lexical | Vector | Score |
|-----|---------|--------|-------|
| d1 | 1/62 | 1/61 | 0.03252 |
| d3 | 1/61 | 1/63 | 0.03227 |
| d5 | | 1/62 | 0.01613 |
| d7 | 1/63 | | 0.01587 |
| d2 | 1/64 | | 0.01563 |
| d8 | | 1/64 | 0.01563 |

Order: **d1, d3, d5, d7, then d2 and d8 tied.** The two documents both retrievers found lead by a factor of two.

(b) At k = 60, first place in one list scores 1/61 = 0.0164, while second and third in both score 1/62 + 1/63 = 0.0320, so agreement wins clearly. At k = 0, the scores are 1/1 = 1.0 against 1/2 + 1/3 = 0.833, so a single first place wins. The constant is what turns "found by both" into the dominant signal.

</details>

**34.3 ★ Pick the Roaring container.** For each set of 32-bit chunk IDs, which Roaring container(s) hold it, and roughly how many bytes do they take? (a) IDs 0 to 9,999. (b) 3,000 IDs scattered between 65,536 and 131,071. (c) Every even ID from 0 to 65,534.

<details>
<summary>Solution</summary>

The high 16 bits choose the container; the low 16 bits are stored inside it.

(a) All 10,000 IDs have high bits 0, so they share one container. That is more than 4,096 values, so an array would cost 20,000 bytes and a bitmap 8 KB, but the set is one run, so a **run container** stores it as a single (start, length) pair: about 4 bytes plus a small header.

(b) All have high bits 1 (65,536 to 131,071 is exactly that range). 3,000 ≤ 4,096, so a **sorted array** of 16-bit values: 3,000 × 2 = **6,000 bytes**.

(c) 32,768 values in container 0, every other one. An array would take 65,536 bytes; runs would take 32,768 one-element runs (about 128 KB); a **bitmap** takes **8,192 bytes**. Alternating bits are the bitmap's best case.

</details>

**34.4 ★★ Filter with bitmaps.** Eight chunks, with bit i standing for chunk i and written chunk 0 first: tenant=acme is `11010110`, lang=en is `10110011`, and the tombstone bitmap of deleted chunks is `00010010`. (a) Compute acme AND en AND NOT deleted. (b) The ANN index returned candidates [6, 3, 0, 5]. What survives `keep_allowed`? (c) With 100 million chunks and uncompressed bitmaps, how many 64-bit word operations does each AND take?

<details>
<summary>Solution</summary>

(a)

```
acme          1 1 0 1 0 1 1 0
en            1 0 1 1 0 0 1 1
acme AND en   1 0 0 1 0 0 1 0
NOT deleted   1 1 1 0 1 1 0 1
result        1 0 0 0 0 0 0 0
```

Only **chunk 0** passes. Chunks 3 and 6 matched both attributes but are tombstoned.

(b) Testing each candidate's bit keeps **[0]**: 6 and 3 are deleted, and 5 is not in English.

(c) 10⁸ / 64 = **1,562,500 words** per AND (and the same for the NOT), so this query costs about 4.7 million word operations: fast, but proportional to the corpus, not to the result. Roaring would skip the containers where either side is empty.

</details>

**34.5 ★★ Tombstones and compaction.** Run this against the `SegmentedVectorStore` of §34.7:

```python
store = SegmentedVectorStore(memtable_limit=2)
store.upsert("a", [0.0])
store.upsert("b", [1.0])
store.upsert("c", [2.0])
store.delete("a")
store.upsert("b", [3.0])
store.upsert("d", [4.0])
store.compact()
```

(a) Before `compact()`, list the segments, the memtable, the `live` map, and which stored records are garbage. (b) What does `compact()` leave behind?

<details>
<summary>Solution</summary>

(a) Tracing with `seq`:

- `a` gets seq 1 and `b` seq 2. The memtable reaches 2 records and is sealed as segment 0 = {a: 1, b: 2}.
- `c` gets seq 3, into a fresh memtable.
- `delete("a")` removes `a` from `live`. Nothing in segment 0 changes.
- `b` again gets seq 4. The memtable {c: 3, b: 4} is full and is sealed as segment 1.
- `d` gets seq 5, in the memtable.

State: segments = [{a: 1, b: 2}, {c: 3, b: 4}], memtable = {d: 5}, live = {b: 4, c: 3, d: 5}. Five records are stored and **two are garbage**: a@1 (deleted) and b@2 (superseded by b@4). Both still take memory, and in a real system both still sit in segment 0's graph, where a search must step over them.

(b) `compact()` keeps only the visible records from the segments: segments = [{c: 3, b: 4}]. The memtable {d: 5} is untouched, because compaction merges sealed segments, not the write buffer. Three records remain, all live, and in a real system segment 0's index is gone and one rebuilt index covers the merged segment.

</details>

**34.6 ★★ Size the reranker budget.** On 200 labeled questions, the first relevant chunk's rank after fusion was: within the top 10 for 120 questions, 11 to 50 for 50, 51 to 100 for 18, 101 to 200 for 8, and below 200 for 4. The cross-encoder costs 0.5 ms per candidate. For B = 10, 50, 100 and 200, what fraction of questions can the reranker possibly answer, and what does reranking cost? Which B fits a 60 ms reranking budget, and what should you do about the rest?

<details>
<summary>Solution</summary>

| B | Questions with a relevant chunk inside B | Ceiling | Rerank time |
|---|------------------------------------------|---------|-------------|
| 10 | 120 | 60% | 5 ms |
| 50 | 170 | 85% | 25 ms |
| 100 | 188 | 94% | 50 ms |
| 200 | 196 | 98% | 100 ms |

**B = 100** is the largest budget that fits 60 ms, and it caps answerable questions at 94%. No reranker, however good, can recover the other 6%, because it never sees their relevant chunks. The 2% below rank 200 are a first-stage problem (chunking, embeddings, or a missing lexical match), so measure stage recall again after fixing those, not after raising B.

</details>

**34.7 ★★ Set the semantic cache threshold.** Eight new questions each find their nearest cached question at these cosine similarities, labeled by whether the cached answer is actually correct for the new question: 0.97 yes, 0.95 yes, 0.94 no, 0.92 yes, 0.90 no, 0.88 yes, 0.85 no, 0.80 yes. A miss costs 1 unit (one LLM call); a hit with the right answer costs 0; a false hit costs 50 units (a wrong answer reaches a customer). Find the best threshold among 0.98, 0.95, 0.92 and 0.80, and its saving over having no cache.

<details>
<summary>Solution</summary>

A question hits when its similarity is at least the threshold.

| Threshold | Correct hits | False hits | Misses | Cost |
|-----------|--------------|------------|--------|------|
| 0.98 | 0 | 0 | 8 | 8 |
| 0.95 | 2 | 0 | 6 | 6 |
| 0.92 | 3 | 1 (0.94) | 4 | 54 |
| 0.80 | 5 | 3 | 0 | 150 |

The best threshold is **0.95**, at 6 units against 8 with no cache: a 25% saving. Lowering it to 0.92 catches one more duplicate but lets in the 0.94 pair ("cancel my order" against "cancel my subscription"), and one false hit wipes out fifty correct ones. Because the error costs are this lopsided, the threshold sits just above the highest-similarity wrong pair you have observed, which is why it must be measured on real query pairs.

</details>

**34.8 ★★★ Design for 5,000 tenants.** A shared corpus of 200 million chunks (d = 768) belongs to 5,000 tenants. The 10 largest tenants own 60% of the chunks between them; the other 4,990 share the remaining 40%, and the median tenant owns 5,000 chunks. (a) What happens to a median tenant's top-10 query on one shared HNSW index with a tenant filter? (b) What does a flat scan of that tenant's chunks cost? (c) Propose a layout, with a rule for when a tenant gets its own index.

<details>
<summary>Solution</summary>

(a) Selectivity is 5,000 / (2 × 10⁸) = 0.000025. Post-filtering needs k/s = **400,000** candidates for 10 survivors, which is impossible at any normal efSearch. Filtering inside the traversal walks a graph in which the tenant's nodes are scattered islands (§33.9). Recall collapses with no error, and only for small tenants.

(b) 5,000 × 768 = **3.84 million multiply-adds** over 15 MB of float32 data: well under a millisecond's worth of arithmetic on one core, and exact.

(c) A hybrid:

- **Large tenants** (the 10 that hold 60%, about 12 million chunks each): each gets its own segmented HNSW index, so a query has no filter on its hot path and a tenant's data can be deleted by dropping its files.
- **Small tenants:** store chunks partitioned by tenant (sorted by tenant ID, or one small segment per tenant), and answer every query with an exact flat scan of that partition.
- **The rule:** switch a tenant to its own ANN index when a flat scan stops fitting the latency budget, for example above about 100,000 chunks (77 million multiply-adds, a few milliseconds with SIMD). Tenants are migrated as they cross the threshold, which is the "two code paths" cost from §34.9.
- **Everywhere:** the tenant ID goes into every cache key and every bitmap test, and isolation is enforced by routing, not by a filter someone might forget.

</details>

---

## Where this connects

- [Chapter 33: Vector Indexes: Nearest Neighbor Search at Embedding Scale](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). The vector index inside the retriever, and why filters break it
- [Chapter 29: System Design as Data Structure Composition](../volume-5/ch29-system-design-as-data-structure-composition.md). The composition method and the LSM write path this chapter reuses
- [Chapter 30: Advanced System Patterns](../volume-5/ch30-advanced-system-patterns-and-case-studies.md). The inverted index and BM25 formula
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). Why immutable segments and compaction beat in-place updates
- [Chapter 9: Heaps and Priority Queues](../volume-1/ch09-heaps-and-priority-queues.md). The bounded heap behind fusion, reranking and segment merging
- [Chapter 12: Hash Tables](../volume-2/ch12-hash-tables.md). The exact cache that a semantic cache approximates
- [Chapter 14: Probabilistic Data Structures](../volume-3/ch14-probabilistic-data-structures.md). Reasoning about error direction, applied to semantic cache thresholds
- [Chapter 35: Knowledge Graphs as Data Structures](ch35-knowledge-graphs-as-data-structures.md). Retrieval over explicit entities and relations instead of chunks
- [Chapter 36: Agent Memory as Data Structures](ch36-agent-memory-as-data-structures.md). RAG turned inward: retrieving an agent's own history
- [Chapter 37: Inside the Model Server](ch37-inside-the-model-server.md). What happens to the retrieved chunks once they reach the model
