# Should I Use UUIDv4 or UUIDv7 as a Primary Key?

**Short answer:** use UUIDv7 for a table that will outgrow memory. Its leading 48 bits are a millisecond timestamp, so new keys land on the last page of the B-tree instead of a random one. In the simulation below, random UUIDv4 keys caused 0.76 page writes per insert and UUIDv7 caused 0.013, about 60 times fewer. Keep UUIDv4 when the ID must not reveal when the row was created.

| | UUIDv4 | UUIDv7 | `bigint` sequence |
|---|---|---|---|
| Size | 16 bytes | 16 bytes | 8 bytes |
| Insert position in the index | Random page | Last page | Last page |
| Generated without the database | Yes | Yes | No |
| Reveals creation time | No | Yes, to the millisecond | Roughly, and the row count too |
| Guessable | No | No (62 to 74 random bits) | Yes |
| Sorts by creation time | No | Yes, across milliseconds | Yes |

## Measured: page I/O per insert

400,000 inserts into a B-tree leaf level with 80 rows per page and a buffer pool of 500 pages, which is smaller than the table:

| Key | Leaf pages | Average fill | Pages read | Pages written | Writes per insert |
|---|---|---|---|---|---|
| UUIDv4 | 7,153 | 70% | 295,698 | 302,850 | 0.757 |
| UUIDv7 | 5,000 | 100% | 1 | 5,000 | 0.013 |

The reads are the part people miss. With random keys the page a new row belongs to is usually not in memory, so an *insert* has to read from disk first. While the whole index fits in RAM neither effect shows, which is why UUIDv4 looks fine in testing and degrades in production.

**Size is a weaker argument than it sounds.** The same rows in a real SQLite file came out at 5,867 pages with UUIDv4 and 5,977 with UUIDv7: no saving at all, because SQLite rebalances neighbouring pages when it splits one in this kind of table. PostgreSQL does treat inserts at the right-hand edge specially, filling those leaf pages to the index's `fillfactor` (90% by default), so there the UUIDv7 index is smaller. The I/O saving applies to both; the space saving depends on the engine.

Reproduce both with [`labs/uuid_keys.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/uuid_keys.py).

## How to generate them

PostgreSQL 18 and later have `uuidv7()` built in:

```sql
CREATE TABLE orders (
    id         uuid PRIMARY KEY DEFAULT uuidv7(),
    placed_by  bigint NOT NULL
);
```

Python has had `uuid.uuid7()` since 3.14. Elsewhere it is a few lines:

```python
import os, time

def uuid7() -> bytes:
    ms = time.time_ns() // 1_000_000
    raw = bytearray(ms.to_bytes(6, "big") + os.urandom(10))
    raw[6] = (raw[6] & 0x0F) | 0x70      # version 7
    raw[8] = (raw[8] & 0x3F) | 0x80      # RFC 9562 variant
    return bytes(raw)
```

Store it as 16 raw bytes (`uuid` in PostgreSQL, `BINARY(16)` in MySQL). As text it takes 36 bytes, in the table and again in every index that references it.

## How much it matters depends on the storage engine

- **MySQL InnoDB, SQLite `WITHOUT ROWID`:** the table itself is stored in primary-key order, so random keys scatter whole rows. This is the worst case for UUIDv4.
- **PostgreSQL:** rows go to a separate heap, so only the index suffers. It still suffers twice, because the first change to each page after a checkpoint writes the full page to the write-ahead log (`full_page_writes`), and random keys touch many more pages.
- **SQL Server:** the table is clustered on the primary key by default, but `uniqueidentifier` values are compared starting from the *last* six bytes, so a standard UUIDv7 does not arrive in order. Use `NEWSEQUENTIALID()`, or rearrange the bytes.
- **LSM engines (RocksDB, Cassandra):** writes are buffered and sorted anyway, so random keys cost far less.

## When UUIDv4 is still right

- **The ID is public and creation time is sensitive**: accounts, medical records, invitations. A common pattern is an internal UUIDv7 or `bigint` key plus a separate random public ID.
- **You range-partition by key across many machines.** Time-ordered keys send every new write to the same shard. Hash the key first, or use v4.
- **The table is small enough to stay in memory.** Migrating existing keys is not worth it.

## Sources and further reading

- [RFC 9562](https://www.rfc-editor.org/rfc/rfc9562.html), which defines UUIDv7 and describes v4's poor index locality
- [PostgreSQL UUID functions](https://www.postgresql.org/docs/current/functions-uuid.html) and [`fillfactor`](https://www.postgresql.org/docs/current/sql-createindex.html)
- [Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md), for how B-tree pages split
- Related: [B-tree or LSM-tree?](b-tree-vs-lsm-tree.md)

*Facts and versions checked December 2026.*
