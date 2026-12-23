# How Do I Find the Top K Items in a Stream Without Storing Everything?

**Short answer:** use Space-Saving. It keeps a fixed number of counters, and when a new item arrives with no counter free, it takes over the smallest one and adds one to its count. Give it at least ten times as many counters as the K you want. In the test below, 1,000 counters found all of the top 100 among 58,575 distinct items, with counts at most 0.2% too high.

| Approach | Memory | Exact | Use it when |
|---|---|---|---|
| Hash map of counts plus a heap | One entry per distinct item | Yes | The distinct items fit in memory, which is true more often than people assume |
| Space-Saving | Fixed, m counters | Overestimates by at most n/m | You need the names of the top items |
| Count-Min Sketch plus a heap | Fixed | Overestimates | You also need to estimate counts for arbitrary items |
| Redis `TOPK` (HeavyKeeper) | Fixed | Approximate | You already run Redis |

Try the first row before anything else. Ten million distinct strings in a hash map are on the order of a gigabyte, which one machine handles easily.

## Measured: how many counters are enough?

500,000 events, looking for the true top 100. A Zipf exponent of 1.1 is strongly skewed, like words or web pages. At 0.8 the traffic is flatter and the problem is harder.

| Counters | Zipf 1.1: found of 100 | Largest overcount | Zipf 0.8: found of 100 | Largest overcount |
|---|---|---|---|---|
| 200 (2 × K) | 50 | 1,600 times | 17 | 2,400 times |
| 1,000 (10 × K) | 100 | 0.2% | 63 | 460 times |
| 5,000 (50 × K) | 100 | 0.0% | 100 | 0.3% |

With too few counters Space-Saving does not degrade politely. It reports items that appeared once with counts in the thousands. The guarantee explains it: an estimate can be too high by up to n/m, here 500,000 / 200 = 2,500, which is more than most items' true counts. So size it by the smallest count you care about: to trust items that appear at least c times out of n, use several times n/c counters.

## The algorithm

```python
def space_saving(stream, m):
    """count[x] is never too low, and too high by at most error[x]."""
    count, error = {}, {}
    for x in stream:
        if x in count:
            count[x] += 1
        elif len(count) < m:
            count[x], error[x] = 1, 0
        else:
            victim = min(count, key=count.get)     # O(m) here; O(1) with bucketed counts
            floor = count.pop(victim)
            error.pop(victim)
            count[x], error[x] = floor + 1, floor
    return count, error
```

Keep `error`. An item is *certainly* in the top k if `count[x] - error[x]` is at least the (k+1)-th largest count, so you can tell proven results from guesses.

## Combining results from many servers

Merging per-server top lists goes wrong in a quiet way. With the same stream split at random over 20 servers:

| Each server sends | Top 100 found (Zipf 1.1) | Worst undercount |
|---|---|---|
| Its top 100 | 99 | 48.5% |
| Its top 500 | 100 | 0.0% |

The *names* were almost right and one *count* was nearly half what it should be, because an item just below the cut on some servers has those servers' counts dropped. Two fixes:

- **Route by key**, so that each item is counted on exactly one server. Then the merged top K is exact. The cost is that one very hot key overloads one server.
- **Send several times K** from each server, or merge the sketches themselves.

Reproduce all of this with [`labs/top_k.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/top_k.py).

## "Trending" is a different question

Top K over all time never changes much. For *trending* you need a window. Keep one summary per minute, merge the last 60 and drop the oldest each minute, or multiply all counts by a constant below 1 at intervals so that old activity fades.

## Sources and further reading

- Metwally, Agrawal and El Abbadi, "Efficient Computation of Frequent and Top-k Elements in Data Streams" (ICDT 2005)
- [Redis Top-K](https://redis.io/docs/latest/develop/data-types/probabilistic/top-k/)
- [Chapter 14](../volume-3/ch14-probabilistic-data-structures.md) for Count-Min Sketch, and [Chapter 28](../volume-5/ch28-network-topology-and-routing-data-structures.md) for heavy hitters in network traffic
- Related: [How do I check whether I have seen an item before?](have-i-seen-this-item-before.md)

*Facts checked December 2026.*
