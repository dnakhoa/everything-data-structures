# Why Isn't My Database Using My Index?

**Short answer:** either the index *cannot* serve the condition, or the planner expects reading the whole table to be cheaper. To find out which in PostgreSQL, run `SET enable_seqscan = off` in a test session and repeat `EXPLAIN`. If it still reads the whole table, the condition does not match the index: look for a function around the column, a mismatched type, or a missing first column. If it switches to the index, the planner had a choice and decided against it, usually because the query matches too much of the table.

| What you see | Cause | Fix |
|---|---|---|
| `lower(email) = '...'` reads the whole table | The index holds `email`, not `lower(email)` | Index the expression |
| `date(created_at) = '...'` reads the whole table | Same: a function hides the column | Write a range on the bare column |
| `customer_id = 42.0` on a `bigint` column | The column is converted to the parameter's type | Send the right type from the driver |
| `LIKE 'abc%'` ignores the index | Language collations do not sort byte by byte | `text_pattern_ops`, or the "C" collation |
| `LIKE '%abc%'` ignores the index | The start of the string is unknown | [A trigram index](fast-substring-search.md) |
| The query filters only on the second column | The index is sorted by the first | Reorder the columns, or add an index |
| The index is used and the query is still slow | It fetches too many rows from the table | A covering index, or a better column order |

## Measured: the condition does not match

A million orders in PostgreSQL 18, in a table of 19,231 pages of 8 KB. "Pages read" counts every page access, whether or not it was already in memory.

| Condition | Plan | Pages read |
|---|---|---|
| `email = '...'` | Index | 8 |
| `lower(email) = '...'` | Whole table | 19,231 |
| `lower(email) = '...'`, with an index on `lower(email)` | Index | 8 |
| `created_at` range covering one day | Index | 74 |
| `date(created_at) = '...'` for the same day | Whole table | 19,231 |
| `customer_id = 42` | Index | 95 |
| `customer_id = 42.0` | Whole table | 19,231 |

```sql
CREATE INDEX ON orders (lower(email));                      -- index what you search for
SELECT * FROM orders WHERE lower(email) = 'user7@example.com';

CREATE INDEX ON orders (created_at);                        -- or leave the column bare
SELECT * FROM orders
WHERE created_at >= '2025-10-01' AND created_at < '2025-10-02';
```

The type mismatch is the hardest to spot, because the SQL looks right and the wrong type comes from the database driver. MySQL has its own version: comparing a *string* column with a number, `phone = 5551234`, cannot use an index on `phone`.

## Measured: the planner is right to refuse

The same table, with an index on `customer_id`, whose values are spread evenly over the table:

| Share of rows matched | Planner's choice | Pages read | Plain index scan, forced |
|---|---|---|---|
| 0.01% | Index | 52 | 52 |
| 1% | Index (bitmap) | 7,862 | 10,058 |
| 5% | Index (bitmap) | 18,002 | 49,953 |
| 20% | Index (bitmap) | 19,405 | 199,527 |
| 90% | Whole table | 19,231 | 898,406 |

An index finds rows one at a time, and each may be on a different page. With 52 rows to a page, matching 5% of rows means touching 94% of the pages. At 20% the index plan reads *more* than the whole table. A bitmap scan limits the damage by collecting the row locations first and visiting each page once.

So an index in the plan does not mean the query is efficient. Look at `Buffers` in `EXPLAIN (ANALYZE, BUFFERS)` and compare it with the size of the table. The picture is much better when the column follows the table's physical order, as `created_at` does here: a whole day of 2,880 orders took 74 pages.

## Which column goes first?

**Columns compared with `=` first, then the one you sort by or give a range.** One customer's 20 latest orders:

| Index | Pages read |
|---|---|
| `(created_at)` | 5,684 |
| `(created_at, customer_id)` | 942 |
| `(customer_id)` | 98 |
| `(customer_id, created_at)` | 26 |

With the customer first, all of that customer's orders sit together and already in date order, so the database reads 20 entries and stops. The reverse order holds the same data and reads 36 times as many pages.

**Can the first column be missing?** The old rule was no. PostgreSQL 18 added *skip scan*, which searches once for each value of the first column, so the answer now depends on how many values there are. Counting one day's orders:

| Index | Distinct values in the first column | Pages read |
|---|---|---|
| `(created_at)` | | 12 |
| `(status, created_at)` | 4 | 47 |
| `(customer_id, created_at)` | 10,000 | 3,844, the entire index |

## Avoiding the table altogether

If the index contains every column the query needs, the database can answer from the index alone:

```sql
CREATE INDEX ON orders (customer_id) INCLUDE (total);
SELECT sum(total) FROM orders WHERE customer_id = 42;
```

That took 8 pages instead of 95. In PostgreSQL it depends on `VACUUM`: a page changed since the last vacuum has to be visited to check which rows are visible. Updating 2% of the rows, scattered over the table, took the query straight back to 95 pages, and `VACUUM` brought it back to 8.

When you always want the same small slice, a **partial index** stores only that. For the 20 oldest pending orders, an index on `(created_at) WHERE status = 'pending'` read 3 pages and takes up 5. An index on `(status)` read 20 and takes up 851.

Reproduce everything here with [`labs/index_usage.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/index_usage.py).

## If none of that explains it

- **The table is small.** Reading a few pages directly is faster than any index. Test with realistic data volumes.
- **Statistics are out of date**, typically right after a bulk load. Compare estimated with actual rows in `EXPLAIN ANALYZE`; if they are far apart, run `ANALYZE`.
- **The index is invalid.** A failed `CREATE INDEX CONCURRENTLY` leaves behind an index that costs writes and serves no reads. Check `indisvalid` in `pg_index`.
- **Storage is fast but the settings assume a spinning disk.** PostgreSQL's default `random_page_cost` of 4 makes index scans look expensive. On SSDs values close to 1 are common.

Set `enable_seqscan` back on afterwards. It is a diagnostic, not a fix.

## Sources and further reading

- PostgreSQL: [multicolumn indexes and skip scan](https://www.postgresql.org/docs/current/indexes-multicolumn.html), [index-only scans](https://www.postgresql.org/docs/current/indexes-index-only-scans.html), [indexes on expressions](https://www.postgresql.org/docs/current/indexes-expressional.html), [operator classes](https://www.postgresql.org/docs/current/indexes-opclass.html), [using `EXPLAIN`](https://www.postgresql.org/docs/current/using-explain.html)
- MySQL: [type conversion in comparisons](https://dev.mysql.com/doc/refman/8.4/en/type-conversion.html)
- [Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md), for how a B-tree is searched
- Related: [Why do later pages get slower with `OFFSET`?](offset-vs-keyset-pagination.md)

*Facts and versions checked December 2026.*
