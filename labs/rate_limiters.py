"""How far each rate limiter lets a client exceed "100 requests per 60 seconds".

For each algorithm: the most requests admitted in ANY 60-second span, and how many
requests it refuses that an exact limiter would have admitted.
"""
import random
from collections import deque

LIMIT, WINDOW = 100, 60.0


class FixedWindow:
    def __init__(self):
        self.window, self.count = -1, 0

    def allow(self, t):
        w = int(t // WINDOW)
        if w != self.window:
            self.window, self.count = w, 0
        if self.count < LIMIT:
            self.count += 1
            return True
        return False


class SlidingLog:
    """Exact, at the price of one timestamp per admitted request."""
    def __init__(self):
        self.log = deque()

    def allow(self, t):
        while self.log and self.log[0] <= t - WINDOW:
            self.log.popleft()
        if len(self.log) < LIMIT:
            self.log.append(t)
            return True
        return False


class SlidingCounter:
    """Two counters; assumes the previous window's requests were evenly spread."""
    def __init__(self):
        self.window, self.count, self.prev = -1, 0, 0

    def allow(self, t):
        w = int(t // WINDOW)
        if w != self.window:
            self.prev = self.count if w == self.window + 1 else 0
            self.window, self.count = w, 0
        overlap = 1 - (t % WINDOW) / WINDOW
        if self.prev * overlap + self.count < LIMIT:
            self.count += 1
            return True
        return False


class TokenBucket:
    """Refills at LIMIT/WINDOW per second and holds at most `burst` tokens."""
    def __init__(self, burst=LIMIT):
        self.burst, self.tokens, self.last = burst, float(burst), 0.0

    def allow(self, t):
        self.tokens = min(self.burst, self.tokens + (t - self.last) * LIMIT / WINDOW)
        self.last = t
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


def worst_span(admitted):
    q, worst = deque(), 0
    for t in admitted:
        q.append(t)
        while q[0] <= t - WINDOW:
            q.popleft()
        worst = max(worst, len(q))
    return worst


def edge_burst():
    """100 requests just before a window boundary and 100 just after it."""
    return [59 + i / 100 for i in range(100)] + [60 + i / 100 for i in range(100)]


def greedy():
    """A client that retries ten times a second for ten minutes."""
    return [i / 10 for i in range(6_000)]


def bursty(seed=1):
    """An hour of idle gaps and bursts, averaging close to the limit."""
    rng, t, out = random.Random(seed), 0.0, []
    while t < 3_600:
        t += rng.expovariate(1 / 30)
        for _ in range(rng.randrange(5, 90)):
            t += rng.expovariate(20)
            out.append(t)
    return out


if __name__ == "__main__":
    makers = [("Fixed window", FixedWindow), ("Sliding log (exact)", SlidingLog),
              ("Sliding counter", SlidingCounter), ("Token bucket, burst 100", TokenBucket),
              ("Token bucket, burst 10", lambda: TokenBucket(10))]
    for name, trace in (("edge burst", edge_burst()), ("greedy client", greedy()), ("bursty hour", bursty())):
        print("%s: %d requests" % (name, len(trace)))
        for label, make in makers:
            lim = make()
            ok = [t for t in trace if lim.allow(t)]
            print("  %-24s admitted %5d   most in any 60 s %4d" % (label, len(ok), worst_span(ok)))
