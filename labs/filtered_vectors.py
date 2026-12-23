"""Vector search with a metadata filter: post-filtering, filtering inside the graph walk, and exact scan.

Uses a one-layer proximity graph built the way HNSW builds its base layer. Needs Python 3.12+.
"""
import heapq
import random
from math import sumprod

DIM, N, M, K = 32, 8_000, 12, 10


class Graph:
    def __init__(self, vectors, m=M, ef=60):
        self.v, self.links, self.dists = vectors, [[]], 0
        for i in range(1, len(vectors)):
            near = self.search(vectors[i], ef, upto=i)
            chosen = self._select(near, m)
            self.links.append(chosen)
            for j in chosen:
                self.links[j].append(i)
                if len(self.links[j]) > 2 * m:
                    ranked = sorted((-sumprod(self.v[j], self.v[x]), x) for x in self.links[j])
                    self.links[j] = self._select(ranked, 2 * m)

    def _select(self, ranked, m):
        """HNSW's diversity rule: skip a candidate that is closer to a chosen link than to the node."""
        out = []
        for d, x in ranked:
            if all(-sumprod(self.v[x], self.v[y]) > d for y in out):
                out.append(x)
                if len(out) == m:
                    return out
        for _, x in ranked:
            if len(out) == m:
                break
            if x not in out:
                out.append(x)
        return out

    def search(self, q, ef, upto=None, keep=None):
        """Best-first walk. `keep` filters what is collected, never what is walked through."""
        n = upto or len(self.v)
        starts = {s * n // 8 for s in range(8)}
        cand = [(-sumprod(q, self.v[s]), s) for s in starts]
        self.dists += len(cand)
        heapq.heapify(cand)
        best = [(-d, s) for d, s in cand if keep is None or keep(s)]
        heapq.heapify(best)
        seen = set(starts)
        while cand:
            d, u = heapq.heappop(cand)
            if len(best) >= ef and d > -best[0][0]:
                break
            for w in self.links[u]:
                if w in seen:
                    continue
                seen.add(w)
                dw = -sumprod(q, self.v[w])
                self.dists += 1
                if len(best) < ef or dw < -best[0][0]:
                    heapq.heappush(cand, (dw, w))
                    if keep is None or keep(w):
                        heapq.heappush(best, (-dw, w))
                        if len(best) > ef:
                            heapq.heappop(best)
        return sorted((-d, x) for d, x in best)


def unit(rng, centre=None):
    x = [rng.gauss(0, 1) for _ in range(DIM)] if centre is None else [c + rng.gauss(0, 0.12) for c in centre]
    n = sumprod(x, x) ** 0.5
    return [a / n for a in x]


if __name__ == "__main__":
    rng = random.Random(1)
    centres = [unit(rng) for _ in range(100)]
    data = [unit(rng, centres[rng.randrange(100)]) for _ in range(N)]
    queries = [unit(rng, centres[rng.randrange(100)]) for _ in range(100)]
    g = Graph(data)
    print("%d vectors, %d dims, top %d, averages over %d queries" % (N, DIM, K, len(queries)))
    print("  %-10s %-26s %9s %10s %11s" % ("filter", "method", "returned", "recall@10", "distances"))
    for share in (1.0, 0.1, 0.01, 0.002):
        tag = [rng.random() < share for _ in range(N)]
        allowed = [i for i in range(N) if tag[i]]
        truth = [set(heapq.nsmallest(K, allowed, key=lambda i: -sumprod(q, data[i]))) for q in queries]

        def run(label, find, cost=None):
            g.dists, got, hit = 0, 0, 0
            for q, t in zip(queries, truth):
                r = find(q)[:K]
                got, hit = got + len(r), hit + len(t & {x for _, x in r})
            print("  %-10s %-26s %9.1f %9.0f%% %11.0f" % ("%g%%" % (share * 100), label, got / len(queries),
                  100 * hit / sum(map(len, truth)), cost if cost is not None else g.dists / len(queries)))
        run("post-filter, ef=40", lambda q: [r for r in g.search(q, 40) if tag[r[1]]])
        run("post-filter, ef=200", lambda q: [r for r in g.search(q, 200) if tag[r[1]]])
        run("filter during walk, ef=40", lambda q: g.search(q, 40, keep=lambda i: tag[i]))
        run("exact scan of matches", lambda q: sorted((-sumprod(q, data[i]), i) for i in allowed), cost=len(allowed))
