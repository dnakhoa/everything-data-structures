# How Do I Store a Drag-and-Drop Order in a Database?

**Short answer:** give each row a string sort key and use *fractional indexing*: moving an item writes one new key that sorts between its two neighbours, so exactly one row changes. For a short list edited by one person, plain integers renumbered on every move are simpler and fine. Do not use floating-point midpoints: they run out after 52 inserts at the same spot, and two rows end up with the same position.

| Approach | Rows written per move | Breaks when | Use it for |
|---|---|---|---|
| Integers 1, 2, 3, renumbered | Every row in between | Lists are long or edited concurrently | Up to a few hundred rows |
| Integers with gaps (1024, 2048, ...) | 1, then all rows when a gap fills | Repeated inserts at one spot | Medium lists with a renumber job |
| Float midpoints | 1 | 52 inserts at one spot | Nothing: strings do the same job safely |
| Fractional string keys | 1 | Keys grow under repeated same-spot inserts | Long lists and concurrent editing |
| Linked list (`next_id`) | 2 to 3 | You need to read the list in order with `ORDER BY` | Rarely worth it |

## Measured: how each one wears out

| Test | Result |
|---|---|
| Float midpoints, inserting at one spot | Collision after 52 inserts |
| Integer gap of 1,024, 1,000 inserts at one spot in a 1,000-row list | 148,500 rows rewritten |
| Integer gap of 65,536, same test | 93,248 rows rewritten |
| String keys, 10,000 appends | 3.6 characters on average, longest 4 |
| String keys, 10,000 inserts at random places | 4.5 on average, longest 7 |
| String keys, 10,000 inserts at one spot | 836 on average, longest 1,669 |

Making the integer gap 64 times larger saved only about a third of the rewrites, because each insert at the same spot halves the gap: 1,024 lasts 10 inserts and 65,536 lasts 16. A string key grows by one character for every six such inserts instead, and never forces a rewrite of other rows. Real people do not drop 10,000 cards in one place, but scripts do, so keep a job that rewrites a list when its longest key passes 50 characters or so.

Reproduce it with [`labs/list_ordering.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/list_ordering.py), which includes a complete key generator.

## How a key between two keys is made

Read the key as the digits of a fraction and pick a value in between. When there is no digit in between, add one:

```python
DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"   # in ASCII order

def midpoint(a, b):
    """A digit string strictly between a and b. b=None means no upper limit."""
    if b is not None:
        n = 0
        while n < len(b) and (a[n] if n < len(a) else "0") == b[n]:
            n += 1                                      # keep the shared prefix
        if n:
            return b[:n] + midpoint(a[n:], b[n:])
    lo = DIGITS.index(a[0]) if a else 0
    hi = DIGITS.index(b[0]) if b is not None else 62
    if hi - lo > 1:
        return DIGITS[(lo + hi + 1) // 2]               # there is room at this digit
    if b is not None and len(b) > 1:
        return b[0]
    return DIGITS[lo] + midpoint(a[1:], None)           # no room: go one digit deeper

midpoint("V", "W")     # 'VV'
midpoint("", "V")      # 'G'
```

Used alone, this makes appended keys grow steadily. Production libraries put a variable-length integer in front, so that appending just counts upward; that is what keeps the append row in the table at 4 characters. Use an existing library, such as `fractional-indexing` for JavaScript and its ports, rather than writing your own.

## The schema

```sql
CREATE TABLE card (
    id       bigint PRIMARY KEY,
    list_id  bigint NOT NULL,
    position text COLLATE "C" NOT NULL,
    UNIQUE (list_id, position)
);

SELECT * FROM card WHERE list_id = 7 ORDER BY position, id;
```

Two details cause most of the bugs:

- **Collation.** Keys must compare byte by byte. Under a language collation such as `en_US`, `a` and `B` sort differently and the order silently breaks. Use `COLLATE "C"` in PostgreSQL, or a binary collation such as `utf8mb4_bin` in MySQL.
- **Concurrent inserts at the same spot.** Two people computing a key between the same neighbours get the *same* key. Either let the unique constraint reject the second and retry, or add a few random characters to the end of the key and break any remaining tie with `id`.

## Sources and further reading

- [Figma: real-time editing of ordered sequences](https://www.figma.com/blog/realtime-editing-of-ordered-sequences/)
- [`fractional-indexing`](https://github.com/rocicorp/fractional-indexing), based on David Greenspan's design
- [Chapter 27](../volume-5/ch27-distributed-data-structures.md), for sequence CRDTs, which solve the harder problem of concurrent text editing
- Related: [How do I store a tree in SQL?](store-a-tree-in-sql.md)

*Facts checked December 2026.*
