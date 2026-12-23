# How Much RAM Does a Vector Index Need?

**Short answer:** for an HNSW index, about `4 × dimensions + 8 × M` bytes per vector, where M is the number of links per node (16 is a common default). One million 1,536-dimension float32 vectors need about 6.3 GB, and 100 million need about 630 GB. The vectors dominate, not the graph, so the way to shrink the index is to compress the vectors: int8 cuts the total to about a quarter, and one bit per dimension to about a twentieth.

## Memory by dimension and precision

HNSW with M = 16, in GB (10⁹ bytes). Each figure includes 132 bytes of links per vector.

| Dimensions | Precision | Bytes per vector | 1M | 10M | 100M | 1B |
|---|---|---|---|---|---|---|
| 384 | float32 | 1,668 | 1.7 | 16.7 | 167 | 1,668 |
| 384 | int8 | 516 | 0.5 | 5.2 | 52 | 516 |
| 768 | float32 | 3,204 | 3.2 | 32 | 320 | 3,204 |
| 768 | int8 | 900 | 0.9 | 9.0 | 90 | 900 |
| 1,024 | float32 | 4,228 | 4.2 | 42 | 423 | 4,228 |
| 1,024 | int8 | 1,156 | 1.2 | 11.6 | 116 | 1,156 |
| 1,536 | float32 | 6,276 | 6.3 | 63 | 628 | 6,276 |
| 1,536 | float16 | 3,204 | 3.2 | 32 | 320 | 3,204 |
| 1,536 | int8 | 1,668 | 1.7 | 16.7 | 167 | 1,668 |
| 1,536 | binary | 324 | 0.3 | 3.2 | 32 | 324 |
| 3,072 | float32 | 12,420 | 12.4 | 124 | 1,242 | 12,420 |
| 3,072 | int8 | 3,204 | 3.2 | 32 | 320 | 3,204 |
| 3,072 | binary | 516 | 0.5 | 5.2 | 52 | 516 |

These are the vectors and links alone. Add IDs, metadata, deleted entries that have not been cleaned up, and the allocator's overhead; budgeting another 20 to 50% is sensible until you have measured your own.

## Where the formula comes from

```python
def hnsw_bytes(dim, m=16, bytes_per_dim=4, id_bytes=4):
    vector = dim * bytes_per_dim
    base = 2 * m * id_bytes              # the bottom layer allows 2M links
    upper = m / (m - 1) * id_bytes       # expected links in all higher layers together
    return vector + base + upper

hnsw_bytes(1536) * 1e6 / 1e9             # 6.28 GB per million vectors
```

A node reaches layer 1 with probability 1/M, layer 2 with probability 1/M², and so on, so all the upper layers together add about one link per vector. That is why the "hierarchical" part of HNSW is nearly free, and why FAISS documents the simpler `d × 4 + M × 2 × 4`.

The full calculator, which you can edit for your own sizes, is [`labs/memory_calculators.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/memory_calculators.py).

## Four ways to use less, in the order to try them

1. **Halve the precision.** float16 (pgvector's `halfvec`) loses almost no recall on normal embeddings. In pgvector it also raises the HNSW limit from 2,000 to 4,000 dimensions, which a 3,072-dimension embedding needs.
2. **Use fewer dimensions.** If the model was trained for truncation (Matryoshka embeddings), keep the first 512 or 768 dimensions and renormalize. If it was not, truncating damages the vectors.
3. **Quantize, then rescore.** Search int8 or one-bit codes in RAM, fetch the full vectors for the top 100 or so from disk, and re-rank. The rescoring step is what makes one-bit codes usable; without it recall drops sharply.
4. **Move the graph to SSD.** DiskANN keeps compressed vectors in RAM and the graph and full vectors on NVMe, which puts a billion vectors within reach of one machine at the price of some latency.

## When you do not need an index at all

100,000 vectors of 768 dimensions are 307 MB. An exact scan reads them all, returns perfect recall, supports any filter, and takes tens of milliseconds or less on one modern core. Below roughly that size an approximate index adds memory, build time and missed results in exchange for time you may not notice. The same is true when a filter leaves only a few thousand candidates, as in [filtered vector search](filtered-vector-search-too-few-results.md).

## Sources and further reading

- [FAISS: guidelines to choose an index](https://github.com/facebookresearch/faiss/wiki/Guidelines-to-choose-an-index), which gives the per-vector HNSW formula
- [pgvector README](https://github.com/pgvector/pgvector#hnsw), for dimension limits and `halfvec`
- [Chapter 33](../volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md), for product quantization, RaBitQ, IVF and DiskANN
- Related: [How much GPU memory does an LLM KV cache need?](kv-cache-memory.md)

*Facts and versions checked December 2026.*
