"""Run the Python printed in the Problem Guide and check that it does what the pages say."""
import os
import random
import re

PAGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "problems")


def load(page):
    """Execute every Python block on a page in one namespace and return it."""
    text = open(os.path.join(PAGES, page + ".md"), encoding="utf-8").read()
    ns = {}
    for block in re.findall(r"^```python\n(.*?)^```", text, re.M | re.S):
        exec(compile(block, page, "exec"), ns)
    return ns


def close(a, b, rel=0.01):
    return abs(a - b) <= rel * abs(b)


def test_uuid():
    make = load("uuidv4-vs-uuidv7-primary-key")["uuid7"]
    import uuid
    u = uuid.UUID(bytes=make())
    assert u.version == 7 and u.variant == uuid.RFC_4122


def test_vector_memory():
    assert close(load("vector-index-memory")["hnsw_bytes"](1536), 6276)


def test_kv_cache():
    f = load("kv-cache-memory")["kv_cache_gib"]
    assert f(32, 8, 128, tokens=8192) == 1.0 and f(32, 8, 128, tokens=8192, sequences=40) == 40.0


def test_sieve():
    cache = load("cache-eviction-policy")["Sieve"](3)
    for k in "abc":
        cache.put(k, k)
    assert cache.get("a") == "a"
    cache.put("d", "d")                       # a was visited, so b goes
    assert cache.get("b") is None and cache.get("a") == "a" and cache.get("d") == "d"
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from cache_eviction import sieve, zipf
    trace, hits = zipf(random.Random(2), 500, 5_000, 1.0), 0
    cache = load("cache-eviction-policy")["Sieve"](50)
    for x in trace:
        if cache.get(x) is None:
            cache.put(x, True)
        else:
            hits += 1
    assert hits == sieve(trace, 50)           # the page and the lab agree exactly


def test_token_bucket():
    b = load("rate-limiting-algorithm")["TokenBucket"](rate_per_second=10, burst=5)
    assert [b.allow(0) for _ in range(6)] == [True] * 5 + [False]
    assert b.allow(0.1) and not b.allow(0.1)


def test_ddsketch():
    make, rng = load("average-p99-latency")["DDSketch"], random.Random(1)
    a, b = make(), make()
    xs = [rng.lognormvariate(3, 1) for _ in range(20_000)]
    for i, x in enumerate(xs):
        (a if i % 3 else b).add(x)
    a.merge(b)
    for q in (0.5, 0.99, 0.999):
        assert close(a.quantile(q), sorted(xs)[int(q * (len(xs) - 1))], 0.0101)


def test_space_saving():
    f, rng = load("top-k-items-in-a-stream")["space_saving"], random.Random(1)
    stream = [int(rng.paretovariate(1)) for _ in range(5_000)]
    count, error = f(stream, 50)
    for x in count:
        true = stream.count(x)
        assert count[x] - error[x] <= true <= count[x] <= true + len(stream) / 50


def test_bloom():
    f = load("have-i-seen-this-item-before")["BloomFilter"](5_000)
    for i in range(5_000):
        f.add(b"%d" % i)
    assert all(b"%d" % i in f for i in range(5_000))
    assert sum(b"x%d" % i in f for i in range(20_000)) / 20_000 < 0.015


def test_midpoint():
    mid = load("store-drag-and-drop-order")["midpoint"]
    assert mid("V", "W") == "VV" and mid("", "V") == "G"
    rng, keys = random.Random(1), [mid("", None)]
    for _ in range(2_000):
        i = rng.randrange(len(keys) + 1)
        keys.insert(i, mid(keys[i - 1] if i else "", keys[i] if i < len(keys) else None))
    assert keys == sorted(set(keys))


def test_intervals():
    Tree, rng = load("find-overlapping-time-ranges")["IntervalTree"], random.Random(1)
    items = [(s, s + rng.randrange(1, 60)) for s in (rng.randrange(1_000) for _ in range(300))]
    tree = Tree(items)
    for _ in range(300):
        a = rng.randrange(1_000)
        b = a + rng.randrange(1, 30)
        assert sorted(tree.overlapping(a, b)) == sorted((s, e) for s, e in items if s < b and e > a)


def test_timing_wheel():
    wheel, fired = load("millions-of-timers")["TimingWheel"](8), []
    wheel.add(3, lambda: fired.append(("a", wheel.now)))
    gone = wheel.add(3, lambda: fired.append(("b", wheel.now)))
    wheel.add(7, lambda: fired.append(("c", wheel.now)))
    wheel.cancel(gone)
    for _ in range(10):
        wheel.tick()
    assert fired == [("a", 3), ("c", 7)]


def test_rendezvous():
    ns = load("shard-keys-across-servers")
    servers, keys = ["s%d" % i for i in range(10)], ["k%d" % i for i in range(2_000)]
    for k in keys:
        before = ns["owner"](k, servers)
        after = ns["owner"](k, servers[1:])
        assert before == after or before == "s0"          # only the lost server's keys move
        assert ns["replicas"](k, servers, 3)[0] == before


def test_grid():
    Grid, rng = load("find-nearest-locations")["Grid"], random.Random(1)
    for cell in (30, 150, 2_000):
        grid, pts = Grid(cell), {}
        for i in range(400):
            grid.move(i, 0, 0)
            pts[i] = (rng.uniform(-500, 500), rng.uniform(-500, 500))
            grid.move(i, *pts[i])
        for _ in range(100):
            x, y = rng.uniform(-500, 500), rng.uniform(-500, 500)
            want = sorted(((px - x) ** 2 + (py - y) ** 2) ** 0.5 for px, py in pts.values())[:5]
            got = [d for d, _ in grid.nearest(x, y, 5)]
            assert all(close(g, w, 1e-9) for g, w in zip(got, want)) and len(got) == 5


def test_trigram_index():
    index, rng = load("fast-substring-search")["TrigramIndex"](), random.Random(1)
    rows = {i: "".join(rng.choices("abcd ", k=rng.randint(0, 30))) for i in range(500)}
    rows[500] = "bcd abc"
    for i, text in rows.items():
        index.add(i, text)
    for _ in range(300):
        term = "".join(rng.choices("abcd ", k=rng.randint(1, 6)))
        assert index.search(term) == {i for i, text in rows.items() if term in text}
    assert 500 not in index.search("abcd")


def test_rank_tree():
    tree, rng = load("leaderboard-rank-among-millions")["RankTree"](9_999), random.Random(1)
    scores = [rng.randrange(10_000) for _ in range(2_000)]
    for s in scores:
        tree.change(s, +1)
    for s in [scores.pop() for _ in range(500)]:
        tree.change(s, -1)
    for s in [0, 9_999] + [rng.randrange(10_000) for _ in range(300)]:
        assert tree.rank(s) == 1 + sum(x > s for x in scores)


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, f in tests:
        f()
        print("  ok  " + name)
    print("%d page snippets behave as described" % len(tests))
