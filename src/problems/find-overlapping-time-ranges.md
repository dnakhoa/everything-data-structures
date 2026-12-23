# How Do I Find Overlapping Time Ranges or Prevent Double Booking?

**Short answer:** two ranges overlap when `a.start < b.end AND b.start < a.end`. To *prevent* overlaps, let the database do it: PostgreSQL's exclusion constraint, or `WITHOUT OVERLAPS` in version 18 and later, is the only approach here that is safe when two people book at once. To *find* overlaps quickly, use an interval tree in memory or a GiST index on a range column. An ordinary index on the start time reads about half the table.

## Preventing double booking

```sql
CREATE EXTENSION IF NOT EXISTS btree_gist;      -- lets GiST compare room_id with =

CREATE TABLE booking (
    room_id bigint    NOT NULL,
    during  tstzrange NOT NULL,
    EXCLUDE USING gist (room_id WITH =, during WITH &&)
);

INSERT INTO booking VALUES (1, '[2026-12-23 09:00+13, 2026-12-23 10:00+13)');   -- accepted
INSERT INTO booking VALUES (1, '[2026-12-23 09:30+13, 2026-12-23 10:30+13)');   -- rejected
INSERT INTO booking VALUES (1, '[2026-12-23 10:00+13, 2026-12-23 11:00+13)');   -- accepted
```

In PostgreSQL 18 and later the same rule can be written as a key: `PRIMARY KEY (room_id, during WITHOUT OVERLAPS)`.

**Why not check first and then insert?** Two requests can both check, both find the slot free, and both insert. Under the default isolation level nothing stops them. Without PostgreSQL there are two safe ways:

- **Lock something that exists.** `SELECT ... FROM room WHERE id = 1 FOR UPDATE`, then check, then insert, in one transaction. Bookings for a room now happen one at a time.
- **Use fixed slots.** If bookings fall on 15-minute boundaries, store one row per slot with a unique key on `(room_id, slot_start)`. Overlap turns into a duplicate key, which every database can reject.

**Use half-open ranges**, `[start, end)`. A meeting ending at 10:00 and one starting at 10:00 then do not overlap, with no special case.

## Measured: how much each index reads

100,000 bookings over a year and a one-hour query window, averaged over 500 queries. Most bookings last between 15 minutes and 3 hours.

| Share of very long bookings (30 to 90 days) | Matches | Index on start time | Start time plus longest booking | Interval tree |
|---|---|---|---|---|
| None | 30 | 51,502 | 46 | 61 |
| 0.01% (about 10 rows) | 32 | 51,502 | 21,627 | 104 |
| 1% | 177 | 51,501 | 21,734 | 1,694 |

- **An index on the start time** can use only half of the condition, `start < query_end`, so it reads every booking since the beginning of time.
- **Adding `start > query_start - longest_booking`** fixes that beautifully, until one long booking arrives. About ten rows in 100,000 made it 470 times worse.
- **The interval tree** depends on the number of matches, not on the longest range, so one outlier does not hurt it.

Reproduce it with [`labs/interval_overlap.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/interval_overlap.py).

## An interval tree in memory

Sort by start, treat the array as a balanced tree, and store in each node the largest end in its subtree. A subtree whose largest end is at or before the query's start cannot contain a match.

```python
class IntervalTree:
    def __init__(self, intervals):
        self.items = sorted(intervals)                       # (start, end) pairs
        self.max_end = [0] * len(self.items)
        self._build(0, len(self.items))

    def _build(self, lo, hi):
        if lo >= hi:
            return float("-inf")
        mid = (lo + hi) // 2
        self.max_end[mid] = max(self.items[mid][1], self._build(lo, mid), self._build(mid + 1, hi))
        return self.max_end[mid]

    def overlapping(self, start, end):
        found, stack = [], [(0, len(self.items))]
        while stack:
            lo, hi = stack.pop()
            if lo >= hi:
                continue
            mid = (lo + hi) // 2
            if self.max_end[mid] <= start:
                continue                                     # everything here ends too early
            stack.append((lo, mid))
            s, e = self.items[mid]
            if s < end:
                if e > start:
                    found.append((s, e))
                stack.append((mid + 1, hi))
        return found
```

## Related questions with simpler answers

- **Merge overlapping ranges:** sort by start and sweep, extending the current range while the next start is not past its end. O(n log n), no tree.
- **How many rooms do I need?** Sort all starts and ends together and sweep, adding one at each start and subtracting one at each end. The maximum is the answer. Process ends before starts at equal times.
- **Is this one slot free?** Within a single room bookings never overlap, so check only the neighbour before and after in a sorted list: O(log n).

## Sources and further reading

- [PostgreSQL range types and exclusion constraints](https://www.postgresql.org/docs/current/rangetypes.html) and [`WITHOUT OVERLAPS`](https://www.postgresql.org/docs/current/sql-createtable.html)
- [Chapter 7](../volume-1/ch07-binary-search-trees.md) for augmented trees, [Chapter 17](../volume-3/ch17-persistent-data-structures.md) and [Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md) for data that is valid over time

*Facts and versions checked December 2026.*
