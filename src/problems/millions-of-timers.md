# How Do I Schedule Millions of Timeouts Efficiently?

**Short answer:** use a timing wheel when most timers are cancelled before they fire, as network and request timeouts are. It adds and cancels in O(1), and cancelled timers disappear at once. Use a binary heap for up to around a hundred thousand timers, or when you need exact ordering. And if every timer has the *same* duration, use neither: a plain queue is already in expiry order.

| Structure | Add | Cancel | Next to expire | Precision | Seen in |
|---|---|---|---|---|---|
| Queue (one fixed duration) | O(1) | O(1) with a linked list | O(1) | Exact | Connection idle timeouts |
| Binary heap | O(log n) | O(log n) with an index, or lazily | O(1) | Exact | Most language runtimes and event loops |
| Hashed or hierarchical timing wheel | O(1) | O(1) | Next tick | One tick | Linux kernel, Kafka, Netty |
| Balanced tree | O(log n) | O(log n) | O(1) if cached | Exact | High-resolution kernel timers |
| Database table with an index on due time | O(log n) disk | O(log n) disk | One index read | Your polling interval | Durable jobs |

## Measured: request timeouts

One minute of traffic at 4,000 requests per second. Every request sets a 30-second timeout, and 99% are cancelled about 50 ms later when the response arrives.

| Structure | Timers | Work per timer | Peak entries held | Fired |
|---|---|---|---|---|
| Binary heap, lazy cancellation | 240,000 | 9.5 comparisons | 120,000 | 1,160 |
| Hierarchical timing wheel | 240,000 | 2.0 slot moves | 1,463 | 1,160 |

The memory column matters more than the work column. A heap cannot remove an entry from the middle without an index, so the usual shortcut marks it dead and leaves it until it reaches the top. Here that means carrying 30 seconds of finished requests, 82 times more entries than are actually live, each of which can keep its request object from being freed. If you use a heap, either store each entry's position so that you can delete it, or rebuild the heap when more than half of it is dead.

Reproduce it with [`labs/timers.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/timers.py).

## A timing wheel

Picture a clock face with one bucket per tick. A timer due in d ticks goes d buckets ahead of the hand:

```python
class TimingWheel:
    """Holds timers due 1 to size - 1 ticks from now."""
    def __init__(self, size):
        self.size, self.now, self.next_id = size, 0, 0
        self.slots = [{} for _ in range(size)]

    def add(self, delay, callback):
        if not 0 < delay < self.size:
            raise ValueError("delay does not fit this wheel")
        slot = self.slots[(self.now + delay) % self.size]
        self.next_id += 1
        slot[self.next_id] = callback
        return slot, self.next_id                # the handle to cancel with

    def cancel(self, handle):
        slot, timer_id = handle
        slot.pop(timer_id, None)                 # gone at once, nothing left behind

    def tick(self):
        self.now += 1
        slot = self.slots[self.now % self.size]
        due = list(slot.values())
        slot.clear()
        for callback in due:
            callback()
```

For long delays at fine precision, stack wheels like the hands of a clock: 256 slots of 1 ms, then 64 slots of 256 ms, then 64 slots of 16 s cover 17 minutes with 384 buckets. When a coarse slot comes due, its timers are re-inserted into the finer wheel below. Timers cancelled early, which is most of them, never pay for that.

## Timers that must survive a restart

In-memory structures lose everything when the process stops. For reminders, retries and scheduled emails, store them:

```sql
CREATE INDEX ON job (due_at) WHERE done_at IS NULL;

-- Each worker claims a batch that no other worker can see
WITH due AS MATERIALIZED (
    SELECT id FROM job
    WHERE done_at IS NULL AND due_at <= now()
    ORDER BY due_at
    LIMIT 100
    FOR UPDATE SKIP LOCKED
)
UPDATE job SET done_at = now()
FROM due
WHERE job.id = due.id
RETURNING job.*;
```

**Keep `MATERIALIZED`.** The shorter form, `WHERE id IN (SELECT ... LIMIT 100 FOR UPDATE SKIP LOCKED)`, is widely copied and usually works, but PostgreSQL may choose a plan that runs the subquery again for every row. Each run skips the jobs already claimed and takes the next ones. We forced that plan on a table of 50 jobs, and `LIMIT 5` claimed all 50.

`SKIP LOCKED` lets many workers poll the same table without waiting for each other. This version marks a job done when it is claimed, so a worker that crashes loses it; to retry instead, record a lease expiry and mark the job done after it succeeds.

At larger scale the two combine: poll the table for what is due in the next minute, and load those into a wheel or heap in memory.

## Two operational traps

- **Everyone at once.** A million timers set for midnight fire at midnight. Add random jitter whenever the exact moment does not matter.
- **Wall-clock time.** Measure timeouts with a monotonic clock. The wall clock jumps when it is corrected, and timers then fire early, late or twice.

## Sources and further reading

- Varghese and Lauck, "Hashed and Hierarchical Timing Wheels" (SOSP 1987)
- [Linux `kernel/time/timer.c`](https://github.com/torvalds/linux/blob/master/kernel/time/timer.c), whose opening comment explains its wheel
- Confluent, ["Apache Kafka, Purgatory, and Hierarchical Timing Wheels"](https://www.confluent.io/blog/apache-kafka-purgatory-hierarchical-timing-wheels/)
- [Netty `HashedWheelTimer`](https://github.com/netty/netty/blob/4.1/common/src/main/java/io/netty/util/HashedWheelTimer.java)
- [Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md), for heaps and lazy deletion

*Facts checked December 2026.*
