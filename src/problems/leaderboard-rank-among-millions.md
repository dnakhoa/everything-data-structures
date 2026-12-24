# How Do I Show a Player's Rank Among Millions?

**Short answer:** a rank is a count: one plus the number of players with a better score. Up to about a hundred thousand players, `count(*)` over an index on the score is enough. Beyond that, use a structure that keeps counts as it goes. A Redis sorted set answers in O(log n), and so does a Fenwick tree when scores are whole numbers in a known range. In plain SQL, a small table of counts per score band does the same job. Never run `rank()` over the whole table to find one player.

| Method | Cost of one rank | Cost of a score change | Use when |
|---|---|---|---|
| `count(*)` of better scores | One index entry per better player | One index update | Small tables, or only top players ask |
| Counts per score band, in SQL | A few rows, plus part of one band | Two extra row updates | You want to stay in the database |
| Redis sorted set | O(log n) | O(log n) | Busy live leaderboards |
| Fenwick tree in memory | At most 14 array cells for 10,000 scores | The same, twice | Whole-number scores, one process |
| `rank()` over everyone | The whole table | None | A nightly report of all ranks |

## Measured: pages read to find one rank

A million players with scores from 0 to 9,999 in PostgreSQL 18. The last row counts array cells instead of 8 KB pages:

| Method | Rank 100 | Rank 10,000 | Rank 500,000 | Rank 990,000 |
|---|---|---|---|---|
| `rank()` over everyone | 975,664 | 975,664 | 975,664 | 975,664 |
| `count(*)` of better scores | 3 | 15 | 443 | 5,406 |
| Counts for each score | 2 | 59 | 55 | 55 |
| Counts for bands of 100 | 4 | 6 | 6 | 39 |
| Fenwick tree, cells | 5 | 8 | 8 | 3 |

`count(*)` is excellent for the leaders and gets worse further down. Pages understate it too: at rank 500,000 they are few because the index is compact, but the database still counts 500,000 entries, on every request. Most players are in the middle, so most requests are the slow ones.

`rank()` counts repeat visits, because it walks the index and fetches each player from the table. A better index would bring the pages down, but it would still rank a million players to report one.

## In SQL

```sql
CREATE INDEX ON player (score);

-- Simple: one plus the players ahead
SELECT 1 + count(*) FROM player WHERE score > 4200;

-- Faster: count whole bands of 100 points, then the rest of one band
CREATE TABLE band_count (band int PRIMARY KEY, players bigint NOT NULL);
INSERT INTO band_count SELECT score / 100, count(*) FROM player GROUP BY 1;

SELECT 1 + (SELECT coalesce(sum(players), 0) FROM band_count WHERE band > 4200 / 100)
         + (SELECT count(*) FROM player WHERE score > 4200 AND score < (4200 / 100 + 1) * 100);
```

When a score changes, lower the count of the old band and raise the new one in the same transaction. Popular bands become hot rows that updates queue for, so for a busy game, consider rebuilding the counts every few seconds and accepting a rank that is slightly out of date.

## In Redis

`ZADD board 4200 alice` stores a score, `ZREVRANGE board 0 9 WITHSCORES` returns the top ten, and `ZREVRANK board alice` returns a position, starting from 0.

**Ties need care.** `ZREVRANK` gives players with equal scores *different* positions, ordered by name. If equal scores should share a rank, use `1 + ZCOUNT board (4200 +inf`, where the opening bracket means "strictly more than". Both take O(log n). A sorted set can do this because its skip list records how many entries each link jumps over; [Chapter 7](../volume-1/ch07-binary-search-trees.md) covers skip lists, and does the same trick in a tree.

## In memory: a Fenwick tree

Keep one counter per possible score, arranged so that any prefix sum needs only a few cells. A thousand random updates touched 7.3 cells each, and 10,000 counters are enough however many players there are:

```python
class RankTree:
    def __init__(self, max_score):
        self.tree = [0] * (max_score + 2)
        self.players = 0

    def change(self, score, by):                # by=+1 to add a player, -1 to remove one
        self.players += by
        i = score + 1
        while i < len(self.tree):
            self.tree[i] += by
            i += i & -i

    def rank(self, score):                      # 1 + players with a strictly better score
        i, at_or_below = score + 1, 0
        while i:
            at_or_below += self.tree[i]
            i -= i & -i
        return 1 + self.players - at_or_below
```

Moving a player from 4,100 to 4,200 is `change(4100, -1)` and `change(4200, +1)`. [Chapter 23](../volume-4/ch23-advanced-competitive-programming-data-structures.md) explains why it works.

## Two mistakes that give wrong ranks

**Filtering in the wrong place.** This looks right and says that *every* player is number 1, because `WHERE` runs before the window function and leaves one player to rank:

```sql
SELECT rank() OVER (ORDER BY score DESC) FROM player WHERE id = 42;      -- always 1
```

**Choosing a ranking function by its name.** For scores of 90, 80, 80 and 70:

| Function | Result | Meaning |
|---|---|---|
| `rank()` | 1, 2, 2, 4 | Sports ranking. Matches `1 + count(*)` |
| `dense_rank()` | 1, 2, 2, 3 | No gaps. Counts distinct scores, not players |
| `row_number()` | 1, 2, 3, 4 | Ties broken arbitrarily unless you add a second sort column |

## Do you need the exact rank?

Show exact ranks to the top thousand and "top 34%" to everyone else. A percentage needs only the band counts, does not flicker with each game played, and tells a player in 340,112th place more than the number does. For "players near me", take a few rows on either side of the player's score from the index, which costs the same at any rank.

Reproduce it with [`labs/leaderboard_rank.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/leaderboard_rank.py).

## Sources and further reading

- Redis: [`ZREVRANK`](https://redis.io/docs/latest/commands/zrevrank/) and [`ZCOUNT`](https://redis.io/docs/latest/commands/zcount/)
- PostgreSQL: [window functions](https://www.postgresql.org/docs/current/functions-window.html)
- Related: [How do I find the top K items in a stream?](top-k-items-in-a-stream.md), [Why do later pages get slower with `OFFSET`?](offset-vs-keyset-pagination.md)

*Facts and versions checked December 2026.*
