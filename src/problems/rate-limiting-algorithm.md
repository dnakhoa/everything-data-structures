# Which Rate Limiting Algorithm Should I Use?

**Short answer:** use a token bucket for an API: it stores two numbers per client, lets you set burst size and sustained rate separately, and is easy to explain. Use a sliding window counter when the rule really is "N per minute". Avoid the fixed window for anything that protects a resource, because a client can send twice the limit across a window boundary. Use a sliding log only when the count must be exact and limits are small.

| Algorithm | State per client | Worst case in any 60 s, limit 100/min | Best for |
|---|---|---|---|
| Fixed window | 1 counter | 200 | Rough quotas, daily limits |
| Sliding window log | Up to 100 timestamps | 100 (exact) | Small, strict limits such as login attempts |
| Sliding window counter | 2 counters | Usually near 100; 155 with bursty traffic below | Per-minute limits at scale |
| Token bucket, burst 100 | 2 numbers | About 200: a full bucket plus a minute's refill | APIs where bursts are fine |
| Token bucket, burst 10 | 2 numbers | About 110 | Protecting a fragile backend |

## Measured: how far each one overshoots

The limit is 100 requests per 60 seconds. "Edge burst" sends 100 requests just before a window boundary and 100 just after. "Bursty hour" is 4,947 requests in irregular bursts.

| Algorithm | Edge burst: admitted of 200 | Bursty hour: admitted | Bursty hour: most in any 60 s |
|---|---|---|---|
| Fixed window | 200 | 3,719 | 182 |
| Sliding log (exact) | 100 | 3,199 | 100 |
| Sliding window counter | 102 | 3,356 | 155 |
| Token bucket, burst 100 | 103 | 4,194 | 199 |
| Token bucket, burst 10 | 13 | 1,300 | 70 |

The sliding window counter is usually described as accurate, and on smooth traffic it is: Cloudflare measured 0.003% of 400 million requests wrongly handled. It assumes the previous window's requests were spread evenly, and bursts break that assumption, which is how it admitted 155 here.

The token bucket's 199 is not a bug. A bucket of size B that refills at rate r allows up to B + r × t requests in any span t. If you need at most 100 in every minute, choose B and r so that B + 60r ≤ 100: for example, a burst of 20 and a refill of 80 per minute.

Reproduce it with [`labs/rate_limiters.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/rate_limiters.py).

## Token bucket

No background job refills anything. Each request works out how much would have refilled since the last one:

```python
class TokenBucket:
    def __init__(self, rate_per_second, burst):
        self.rate, self.burst = rate_per_second, burst
        self.tokens, self.last = float(burst), 0.0

    def allow(self, now):
        self.tokens = min(self.burst, self.tokens + (now - self.last) * self.rate)
        self.last = now
        if self.tokens < 1:
            return False                 # retry after (1 - self.tokens) / self.rate seconds
        self.tokens -= 1
        return True
```

GCRA, the variant behind many Redis limiters, is the same policy storing a single timestamp: the time at which the bucket would be full again.

## Making it work across servers

- **Do the read and the write as one atomic step.** Reading a counter, checking it and writing it back in three calls lets concurrent requests all pass. In Redis, put the logic in a Lua script, or for a fixed window use `INCR` and set the expiry on the first increment.
- **Use one clock.** Take the time from the store, not from each application server, or a server whose clock runs ahead mints extra tokens.
- **Decide what happens when the store is down.** Allowing requests keeps you up; refusing them protects what is behind you. Login limits should refuse. Most others should allow.
- **Tell the client.** Return HTTP 429 with a `Retry-After` header. Without it, clients retry at once and add load.

## When you need something else

A rate limiter caps requests over time. If the real problem is slow requests piling up, cap the number *in flight* with a semaphore instead. And if one tenant can starve others while staying under its limit, you need fair queueing between tenants, not a tighter limit.

## Sources and further reading

- Cloudflare, ["How we built rate limiting capable of scaling to millions of domains"](https://blog.cloudflare.com/counting-things-a-lot-of-different-things/)
- [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md), for rate limiters inside a larger design
- Related: [How do I schedule millions of timeouts?](millions-of-timers.md)

*Facts checked December 2026.*
