# B-Tree or LSM-Tree: Which Storage Engine Should I Use?

**Short answer:** choose a B-tree (PostgreSQL, MySQL, SQLite) for reads, transactions, and data whose working set fits in memory. Choose an LSM-tree (RocksDB, Cassandra, ScyllaDB) when you sustain more random writes than the disk can absorb. With 100-byte rows and a buffer pool a tenth the size of the table, a B-tree wrote about 74 bytes to disk per byte of data, against 14 for a leveled LSM-tree and 3 to 4 for a tiered one.

| | B-tree | LSM, leveled | LSM, tiered |
|---|---|---|---|
| Random write cost | High: one page per row | Medium | Low |
| Point read | One path, usually one disk read | One read with Bloom filters | One or a few, with Bloom filters |
| Short range scan | Best: follow the leaves | Merge a few runs | Merge many runs |
| Wasted space | About 30% page slack | 5 to 35% stale rows | 80% or more stale rows |
| Main operational risk | Slows sharply once the working set leaves RAM | Compaction falling behind writes | Space spikes during large merges |

## Measured: the three-way trade

3 million random upserts over 500,000 keys, with 100-byte rows. Write amplification is bytes written to data files per byte of user data. Sorted runs are how many places a read may have to look. Space amplification is rows stored per live row.

| Engine | Write amplification | Sorted runs | Space amplification |
|---|---|---|---|
| B-tree, 8 KB pages, pool 10% of table | 73.7 | 1 | about 1.45 (69% fill) |
| B-tree, 8 KB pages, pool 50% | 40.9 | 1 | about 1.45 |
| B-tree, 8 KB pages, pool 90% | 8.2 | 1 | about 1.45 |
| B-tree, 16 KB pages, pool 10% | 147.4 | 1 | about 1.45 |
| LSM leveled, fanout 10 | 14.2 | 1.9 | 1.05 |
| LSM leveled, fanout 4 | 9.2 | 3.2 | 1.35 |
| LSM tiered, fanout 4 | 3.9 | 6.5 | 1.79 |
| LSM tiered, fanout 10 | 2.6 | 11.5 | 2.28 |

Read down the last two columns: every step that lowers write cost raises read or space cost. No setting wins all three. That trade is known as the RUM conjecture (read, update, memory).

The B-tree rows hold the more useful lesson. The *same* B-tree goes from 74 to 8 as its buffer pool grows from 10% to 90% of the table. Before migrating to an LSM engine because writes are slow, check whether more memory, or [time-ordered keys instead of random ones](uuidv4-vs-uuidv7-primary-key.md), solves it.

This is a model: it counts data-file writes and leaves out the write-ahead log, which both designs have, and it merges whole levels where RocksDB merges a few files at a time. Reproduce it with [`labs/lsm_vs_btree.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/lsm_vs_btree.py).

## Why the numbers come out this way

A B-tree updates in place. Changing one 100-byte row dirties an 8 KB page, and if that page is evicted before another change hits it, 8,192 bytes go to disk for 100 bytes of data: 82 times. Doubling the page size doubles that.

An LSM-tree collects writes in memory, writes them out as a sorted run, and merges runs later. Each byte is rewritten once per merge it takes part in. Leveled compaction keeps one run per level and re-merges it often. Tiered compaction lets runs accumulate and merges them together once, so it writes less and leaves more places to look.

## Decide with four questions

1. **Does the hot data fit in RAM?** If so, use a B-tree. Its weakness is random I/O, and there is little of it.
2. **Are writes mostly appends in key order**, such as events keyed by time? Then a B-tree fills pages sequentially and its write amplification falls close to 1.
3. **Are you limited by SSD wear or write bandwidth with random keys?** Use an LSM: leveled if reads matter, tiered if writes dominate.
4. **Do you need long transactions, many secondary indexes or rich queries?** The mature engines that offer these are mostly B-tree based. That usually matters more than the storage layer.

## Common mistakes

- **Comparing a bulk load.** Loading sorted data flatters both designs. Benchmark random updates at your real data size, after the data has outgrown memory.
- **Benchmarking an LSM for ten minutes.** Compaction debt has not built up yet. Run until write throughput is flat.
- **Forgetting deletes.** An LSM delete writes a tombstone, and the space returns only after compaction. Queue-like tables, with constant inserts and deletes, are a poor fit.

## Sources and further reading

- [Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md) for B-trees and [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md) for LSM-trees and the external memory model
- O'Neil, Cheng, Gawlick and O'Neil, "The Log-Structured Merge-Tree" (1996)
- Athanassoulis et al., "Designing Access Methods: The RUM Conjecture" (EDBT 2016)
- [RocksDB options](https://github.com/facebook/rocksdb/blob/main/include/rocksdb/options.h), where the default level size multiplier is 10

*Facts and versions checked December 2026.*
