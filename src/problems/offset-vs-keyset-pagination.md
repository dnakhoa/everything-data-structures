# Why Do Later Pages Get Slower With OFFSET?

**Short answer:** `OFFSET 200000` makes the database produce 200,000 rows and throw them away, so every page costs more than the one before. Use keyset pagination, also called cursor or seek pagination: remember the last row shown and ask for the rows after it. Every page then costs the same. In our test page 10,000 read 200,769 database pages with `OFFSET` and 23 with a keyset. Keep `OFFSET` for short lists and for screens that need a "go to page 57" box.

| | `OFFSET` | Keyset |
|---|---|---|
| Cost of page *n* | Grows with *n* | Constant |
| Rows added while the user reads | Repeats or skips rows | Unaffected |
| Jump to page 57 | Yes | No, only next and previous |
| Needs | Nothing | A unique sort order and an index that matches it |
| Good for | Admin tables, short lists | Feeds, infinite scroll, APIs, exports |

## Measured: pages read per page shown

A million posts in PostgreSQL 18, 20 per page, newest first, with an index that matches the order:

| Page | `OFFSET` | `OFFSET` on ids only, then join | Keyset |
|---|---|---|---|
| 1 | 23 | 90 | 23 |
| 100 | 2,010 | 97 | 23 |
| 1,000 | 20,079 | 166 | 23 |
| 10,000 | 200,769 | 856 | 23 |
| 25,000 | 501,918 | 2,005 | 23 |

These are 8 KB database pages, counting repeat visits and pages already in memory. In this table neighbouring posts are stored far apart, which is the expensive case for `OFFSET`.

## The query

```sql
CREATE INDEX ON post (created_at DESC, id DESC);

-- First page
SELECT * FROM post
ORDER BY created_at DESC, id DESC
LIMIT 20;

-- Next page: pass in the created_at and id of the last row shown
SELECT * FROM post
WHERE (created_at, id) < ('2025-06-23 04:19:00+00', 512345)
ORDER BY created_at DESC, id DESC
LIMIT 20;
```

For the previous page, flip the comparison and the sort order, then reverse the rows in your application.

## Four ways to get it wrong

**1. Spelling the comparison out with `OR`.** These two conditions return the same rows, but in PostgreSQL the second read as many pages as `OFFSET`, 200,769 for page 10,000, because the index cannot use it to find a starting point:

```sql
WHERE (created_at, id) < (:at, :id)                                  -- 23 pages
WHERE created_at < :at OR (created_at = :at AND id < :id)            -- 200,769 pages
WHERE created_at <= :at AND (created_at < :at OR id < :id)           -- 27 pages
```

MySQL is the other way round: its manual warns that a row comparison may not use the index and recommends spelling it out. The third form gives any database a plain range to start from. Use it when you support several, and also when the columns sort in opposite directions, which a row comparison cannot express.

**2. Sorting by a column that is not unique.** With `created_at < :at` alone, posts that share a timestamp with the last row are skipped. With four posts per timestamp and pages of 18, 100 of the first 1,000 posts were never shown. Always add a unique column, usually the primary key, to the sort order *and* to the cursor.

**3. Losing precision in the cursor.** PostgreSQL timestamps have microseconds; a JavaScript `Date` has milliseconds. A rounded cursor points slightly before the real row, and rows in between vanish. Pass the timestamp as text, exactly as the database returned it.

**4. Sorting by a column that can be `NULL`.** A comparison with `NULL` is never true, so those rows disappear from every page after the first. Make the column `NOT NULL`, or sort by a `coalesce` expression and index that.

## OFFSET also shows the wrong rows

If five posts arrive between one page load and the next, everything shifts down by five, and page 2 starts with the last five rows of page 1. Reading 50 pages at that pace, `OFFSET` showed 245 rows twice, and 245 of the 1,000 rows the reader should have reached were never shown. Deletions do the opposite and skip rows. The keyset version showed every row once.

## When you must have page numbers

- **Page through the index, not the table.** Select only the ids with `OFFSET`, then join to fetch the 20 full rows. It still grows with depth, but it was 235 times cheaper at page 10,000.
- **Cap the depth.** Stop at page 50, say, and offer a search or a date filter instead.
- **Do not count exactly on every request.** `SELECT count(*)` reads every matching row. Show "more than 1,000", or ask for 21 rows to learn whether a next page exists.

For an API, return the cursor as one opaque string, such as the sort values in base64, so that you can change the sort order later without breaking clients.

Reproduce it with [`labs/pagination.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/pagination.py).

## Sources and further reading

- PostgreSQL: [`LIMIT` and `OFFSET`](https://www.postgresql.org/docs/current/queries-limit.html) and [row comparison](https://www.postgresql.org/docs/current/functions-comparisons.html)
- MySQL: [row constructor optimization](https://dev.mysql.com/doc/refman/8.4/en/row-constructor-optimization.html)
- Markus Winand, [No Offset](https://use-the-index-luke.com/no-offset)
- [Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md): a B-tree finds a *key* in a few steps, but has no way to find the *n*th entry
- Related: [Why isn't my database using my index?](why-is-my-index-not-used.md), [How do I show a player's rank?](leaderboard-rank-among-millions.md)

*Facts and versions checked December 2026.*
