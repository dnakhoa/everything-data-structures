"""What random primary keys cost a B-tree: UUIDv4 against UUIDv7.

Part 1 fills a real SQLite B-tree (WITHOUT ROWID, clustered on the key).
Part 2 simulates the leaf level with an LRU buffer pool and counts page I/O.
Keys arrive one per millisecond, so v7 keys are strictly time-ordered.
"""
import bisect
import os
import random
import sqlite3
import tempfile
from collections import OrderedDict


def v4(rng, i):
    return rng.getrandbits(128).to_bytes(16, "big")


def v7(rng, i):
    ms = 1_760_000_000_000 + i
    return ((ms << 80) | (0x7 << 76) | rng.getrandbits(76)).to_bytes(16, "big")


def sqlite_pages(make, rows, payload=84):
    rng = random.Random(1)
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    db = sqlite3.connect(path)
    db.execute("PRAGMA page_size=8192")
    db.execute("CREATE TABLE t(id BLOB PRIMARY KEY, body BLOB) WITHOUT ROWID")
    body = b"x" * payload
    with db:
        for i in range(rows):
            db.execute("INSERT INTO t VALUES(?,?)", (make(rng, i), body))
    pages = db.execute("PRAGMA page_count").fetchone()[0]
    db.close()
    os.remove(path)
    return pages


def leaf_io(make, rows, per_page, pool):
    """Returns (leaves, average fill, pages read, dirty pages written)."""
    rng = random.Random(1)
    lows, leaves, ids = [b""], [[]], [0]
    lru, next_id, reads, writes = OrderedDict(), 1, 0, 0

    def touch(pid, new=False):
        nonlocal reads, writes
        if pid in lru:
            lru.move_to_end(pid)
            return
        reads += 0 if new else 1
        lru[pid] = True
        if len(lru) > pool:          # every cached page was written to, so it is dirty
            lru.popitem(last=False)
            writes += 1

    for i in range(rows):
        key = make(rng, i)
        at = bisect.bisect_right(lows, key) - 1
        leaf = leaves[at]
        touch(ids[at])
        if len(leaf) == per_page:
            append = at == len(leaves) - 1 and key > leaf[-1]
            cut = per_page if append else per_page // 2
            right = leaf[cut:]
            del leaf[cut:]
            lows.insert(at + 1, right[0] if right else key)
            leaves.insert(at + 1, right)
            ids.insert(at + 1, next_id)
            touch(next_id, new=True)
            next_id += 1
            if key >= lows[at + 1]:
                leaf = right
        bisect.insort(leaf, key)
    return len(leaves), rows / (len(leaves) * per_page), reads, writes + len(lru)


if __name__ == "__main__":
    rows = 400_000
    print("SQLite, %d rows of 100 bytes, 8 KB pages" % rows)
    for name, make in (("UUIDv4", v4), ("UUIDv7", v7)):
        p = sqlite_pages(make, rows)
        print("  %s  %6d pages  %5.1f MB" % (name, p, p * 8192 / 1e6))
    print("Leaf level, 80 rows per page, buffer pool of 500 pages (4 MB)")
    for name, make in (("UUIDv4", v4), ("UUIDv7", v7)):
        n, fill, r, w = leaf_io(make, rows, 80, 500)
        print("  %s  %5d leaves  fill %3.0f%%  %7d reads  %7d writes  %.3f writes/insert"
              % (name, n, fill * 100, r, w, w / rows))
