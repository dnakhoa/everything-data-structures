# Problem Guide: Which Data Structure Solves This?

Start here if you have a problem rather than a topic. Each page answers one question that comes up in real systems: the answer first, then a comparison, measurements you can rerun, working code, and the cases where the answer changes. The chapters explain the structures behind them.

## Databases and storage

| Question | Short answer |
|---|---|
| [Should I use UUIDv4 or UUIDv7 as a primary key?](uuidv4-vs-uuidv7-primary-key.md) | UUIDv7 once the table outgrows memory: about 60 times fewer page writes per insert in our test |
| [B-tree or LSM-tree?](b-tree-vs-lsm-tree.md) | B-tree unless sustained random writes exceed what the disk can take; try more memory first |
| [How do I store a tree or hierarchy in SQL?](store-a-tree-in-sql.md) | `parent_id` and a recursive query; a path or closure table when reads demand it |
| [How do I store a drag-and-drop order?](store-drag-and-drop-order.md) | Fractional string keys: one row written per move. Float midpoints fail after 52 inserts at one spot |
| [Why isn't my database using my index?](why-is-my-index-not-used.md) | The condition hides the column, or the query matches too many rows; one setting tells you which |
| [Why do later pages get slower with `OFFSET`?](offset-vs-keyset-pagination.md) | It produces and discards every earlier row. Keyset pagination read 23 pages where `OFFSET` read 200,769 |
| [How do I make `LIKE '%term%'` fast?](fast-substring-search.md) | A trigram index, for terms of three letters or more. It makes writes much more expensive |
| [How do I show a player's rank among millions?](leaderboard-rank-among-millions.md) | Count the better scores while small; then counts per band, a Redis sorted set or a Fenwick tree |
| [How do I find overlapping time ranges or prevent double booking?](find-overlapping-time-ranges.md) | A database exclusion constraint to prevent them, an interval tree to find them |

## Vector search and LLM serving

| Question | Short answer |
|---|---|
| [Why does filtered vector search return too few results?](filtered-vector-search-too-few-results.md) | The filter runs after the index picks candidates; scan the matches exactly when the filter is selective |
| [How much RAM does a vector index need?](vector-index-memory.md) | `4 × dimensions + 8 × M` bytes per vector: 6.3 GB per million at 1,536 dimensions |
| [How much GPU memory does an LLM KV cache need?](kv-cache-memory.md) | `2 × layers × KV heads × head dimension × bytes`, per token, per sequence: 1 GiB per 8K tokens for Llama 3.1 8B |

## Caching, traffic and scale

| Question | Short answer |
|---|---|
| [Which cache eviction policy should I use?](cache-eviction-policy.md) | S3-FIFO by default; LRU gets a 0% hit ratio on a loop slightly larger than the cache |
| [Which rate limiting algorithm should I use?](rate-limiting-algorithm.md) | Token bucket for APIs; a fixed window lets through twice the limit |
| [How should I assign keys to servers?](shard-keys-across-servers.md) | Rendezvous hashing for up to about a hundred servers; never `hash % N` |
| [How do I schedule millions of timeouts?](millions-of-timers.md) | A timing wheel when most are cancelled, a heap otherwise, a queue if all last equally long |

## Streams, metrics and location

| Question | Short answer |
|---|---|
| [How do I check whether I have seen an item before?](have-i-seen-this-item-before.md) | A Bloom filter: 100 million items in 125 MB, but never let it exceed its capacity |
| [How do I find the top K items in a stream?](top-k-items-in-a-stream.md) | Space-Saving with at least 10 × K counters |
| [Can I average p99 latencies across servers?](average-p99-latency.md) | No: it was off by −73% and +168% in our tests. Merge histograms or sketches |
| [How do I find the nearest locations quickly?](find-nearest-locations.md) | A spatial index, or a grid that also searches neighbouring cells |

## How the measurements work

Every number comes from a short script in the [`labs/`](https://github.com/dnakhoa/everything-data-structures/tree/main/labs) folder of the book's repository. Most use only the Python standard library; the four on indexes, pagination, substring search and ranks run against a real PostgreSQL 18 server, and [`labs/pg.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/pg.py) shows how to start one. All use fixed random seeds. They count things that do not depend on the machine, such as pages written, rows touched, vectors compared and items missed, rather than seconds. Run one and you should get the same table, give or take a few pages for PostgreSQL. The SQL and Python printed on these pages is tested on every change to the book:

```bash
python3 labs/cache_eviction.py
```

They use synthetic data, chosen to show how the options differ. Before a large decision, rerun them with your own sizes, or with your own trace.

You may reuse the tables and code with attribution: the text is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and the code is MIT. To cite a figure, link the page it appears on, or cite the book as [doi:10.5281/zenodo.25076884](https://doi.org/10.5281/zenodo.25076884).

## Not here?

[Appendix B](../appendices/appendix-b-when-to-use-what.md) maps needs to structures in one page, and [Chapter 25](../volume-4/ch25-complete-selection-guide-and-complexity-reference.md) is the full selection guide.
