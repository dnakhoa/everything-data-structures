"""A million-timer problem in miniature: binary heap against a hierarchical timing wheel.

Models request timeouts: every request sets a 30 s timer and nearly all are cancelled
when the response arrives. Counts element moves, not seconds.
"""
import heapq
import random


class Counted:
    compares = 0
    __slots__ = ("due", "live")

    def __init__(self, due):
        self.due, self.live = due, True

    def __lt__(self, other):
        Counted.compares += 1
        return self.due < other.due


class Wheel:
    """Hierarchical wheel: 256 slots of 1 tick, then 64 slots of 256 ticks, then 64 of 16,384."""
    def __init__(self):
        self.now, self.moves = 0, 0
        self.levels = [(1, [set() for _ in range(256)]), (256, [set() for _ in range(64)]),
                       (16_384, [set() for _ in range(64)])]
        self.where = {}

    def add(self, timer, due):
        delta = max(due - self.now, 1)
        for width, slots in self.levels:
            if delta < width * len(slots):
                slot = slots[due // width % len(slots)]
                slot.add(timer)
                self.where[timer] = (slot, due)
                self.moves += 1
                return
        raise ValueError("beyond the wheel's range")

    def cancel(self, timer):
        slot, _ = self.where.pop(timer)
        slot.discard(timer)
        self.moves += 1

    def tick(self):
        self.now += 1
        for width, slots in reversed(self.levels[1:]):
            if self.now % width == 0:                       # cascade one coarse slot down
                slot = slots[self.now // width % len(slots)]
                for timer in list(slot):
                    slot.discard(timer)
                    self.add(timer, self.where[timer][1])
        slot = self.levels[0][1][self.now % 256]
        fired = list(slot)
        for timer in fired:
            self.where.pop(timer)
        slot.clear()
        self.moves += len(fired)
        return fired


def workload(ticks=60_000, per_tick=4, timeout=30_000, cancelled=0.99, seed=1):
    """One tick is 1 ms: 4,000 requests a second for a minute, 30 s timeouts, ~50 ms responses."""
    rng, cancels, uid = random.Random(seed), {}, 0
    for now in range(ticks):
        adds = []
        for _ in range(per_tick):
            adds.append(uid)
            if rng.random() < cancelled:
                cancels.setdefault(now + 1 + int(rng.expovariate(1 / 50)), []).append(uid)
            uid += 1
        yield now, adds, cancels.pop(now, []), now + timeout


def run_heap():
    heap, live, peak, fired, adds_n = [], {}, 0, 0, 0
    for now, adds, cancels, due in workload():
        while heap and heap[0].due <= now:
            fired += heapq.heappop(heap).live
        for u in adds:
            live[u] = Counted(due)
            heapq.heappush(heap, live[u])
            adds_n += 1
        for u in cancels:
            live.pop(u).live = False        # lazy deletion: the entry stays until it is due
        peak = max(peak, len(heap))
    return adds_n, Counted.compares, peak, fired


def run_wheel():
    w, peak, fired, adds_n = Wheel(), 0, 0, 0
    for now, adds, cancels, due in workload():
        if now:
            fired += len(w.tick())
        for u in adds:
            w.add(u, due)
            adds_n += 1
        for u in cancels:
            w.cancel(u)
        peak = max(peak, len(w.where))
    return adds_n, w.moves, peak, fired


if __name__ == "__main__":
    n, ops, peak, fired = run_heap()
    print("heap, lazy cancel  %d timers  %.2f comparisons per timer  peak entries %6d  fired %d" % (n, ops / n, peak, fired))
    n, ops, peak, fired = run_wheel()
    print("timing wheel       %d timers  %.2f slot moves per timer   peak entries %6d  fired %d" % (n, ops / n, peak, fired))
