# Why Does Filtered Vector Search Return Too Few Results?

**Short answer:** the index finds the nearest vectors first and applies your `WHERE` clause afterwards. An HNSW index that collects 40 candidates and then drops everything outside a filter matching 1% of rows keeps about 0.4 of them, so a query for 10 rows returns none or one. The fix depends on how selective the filter is: scan the matching rows exactly when few match, and filter during the graph walk when many do.

| Filter keeps | Use | Why |
|---|---|---|
| Few rows (under about 1%, or a few thousand rows) | An ordinary index on the filter column, then an exact distance scan | Exact results, and less work than walking the graph |
| A middling share | Filtering during the graph walk (iterative or filter-aware search) | Keeps walking until k matches are found |
| Most rows | Plain HNSW with a slightly larger candidate list | Few candidates are lost |
| One of a handful of fixed values, such as a tenant | A partial index or a partition per value | Each value gets its own graph, with nothing to filter |

## Measured: recall by filter selectivity

8,000 clustered vectors of 32 dimensions, top 10 requested, averaged over 100 queries. "Distances" counts vector comparisons, which is most of the cost of a search.

| Filter matches | Method | Rows returned | Recall@10 | Distances |
|---|---|---|---|---|
| 10% | Filter afterwards, 40 candidates | 3.8 | 38% | 261 |
| 10% | Filter afterwards, 200 candidates | 9.9 | 99% | 1,153 |
| 10% | Filter during the walk | 10.0 | 100% | 2,144 |
| 10% | Exact scan of matches | 10.0 | 100% | 764 |
| 1% | Filter afterwards, 40 candidates | 0.4 | 4% | 261 |
| 1% | Filter afterwards, 200 candidates | 2.1 | 21% | 1,153 |
| 1% | Filter during the walk | 10.0 | 100% | 7,400 |
| 1% | Exact scan of matches | 10.0 | 100% | 76 |

Two things stand out. Raising the candidate list from 40 to 200 costs four times as much and still finds only a fifth of the answers at 1%. And filtering during the walk repairs recall by visiting 7,400 of the 8,000 vectors, about 100 times the work of scanning the 76 that match. The collection here is small; on a large one the exact scan grows with the number of matching rows, so the crossover moves, but the shape holds.

Reproduce it with [`labs/filtered_vectors.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/filtered_vectors.py).

## The arithmetic

If a fraction *s* of rows match, independently of the query, a post-filtered search with candidate list size `ef` returns about `ef × s` rows. To expect k results you need `ef ≥ k / s`: 1,000 candidates for 10 results at 1%. When the filter is *correlated* with the query the estimate fails in both directions. Searching for running shoes with `category = 'shoes'` loses almost nothing; searching for them with `category = 'kitchen'` can lose everything at any `ef`.

## Fixing it in pgvector

pgvector 1.0.0 (8 December 2026) turned iterative scans on by default for HNSW: if the filter leaves too few rows, the scan continues instead of stopping. Before 1.0 you have to ask for it, and it exists only from 0.8.0 (October 2024).

```sql
-- pgvector 0.8 to 0.8.x: keep scanning until enough rows pass the filter
SET hnsw.iterative_scan = strict_order;

-- Selective filter: let Postgres use an ordinary index and sort exactly
CREATE INDEX ON items (category_id);

-- A few fixed values: one small graph each
CREATE INDEX ON items USING hnsw (embedding vector_l2_ops) WHERE (category_id = 123);
```

An iterative scan still gives up after `hnsw.max_scan_tuples`, 20,000 by default, so a very selective filter over a large table can come back short even on 1.0. IVFFlat is not covered by the new default; set `ivfflat.iterative_scan = relaxed_order`.

Upgrading has one trap. The project's notes warn that iterative scans can slow down queries that filter on the *distance itself* (`WHERE embedding <-> q < 0.5`). Put the `ORDER BY ... LIMIT` in a materialized CTE and apply the distance filter outside it.

## When this is not your problem

- **Results are short with no filter at all.** The candidate list is smaller than your `LIMIT`. pgvector's default `hnsw.ef_search` is 40, so without iterative scans `LIMIT 100` cannot return 100 rows.
- **IVFFlat returns too few rows.** Too few lists are being probed (before pgvector 1.0 the default was one list; it is now the square root of the number of lists), or the index was built before the table had data.
- **Rows are missing for one tenant only.** Check for `NULL` vectors, and zero vectors under cosine distance. pgvector indexes neither.

## Sources and further reading

- [pgvector README: filtering and iterative index scans](https://github.com/pgvector/pgvector#filtering) and its [changelog](https://github.com/pgvector/pgvector/blob/master/CHANGELOG.md)
- [Qdrant: a guide to filtering in vector search](https://qdrant.tech/articles/vector-search-filtering/), for a filter-aware graph
- How HNSW and IVF work: [Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). Filters inside a RAG pipeline: [Chapter 34](../volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)
- Related: [How much RAM does a vector index need?](vector-index-memory.md)

*Facts and versions checked December 2026.*
