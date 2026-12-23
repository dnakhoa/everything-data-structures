"""Write, read and space amplification of a B-tree and two LSM compaction policies.

All three take the same stream of random upserts. Rows are 100 bytes. Write-ahead
logs are left out because every design has one and it adds about 1x to each.
"""
import random
from collections import OrderedDict

ROW = 100
KEYS = 500_000
UPSERTS = 3_000_000


def lsm(memtable, fanout, tiered, seed=1):
    """Whole-level merges on real key sets. Returns write amp, average runs, space amp."""
    rng = random.Random(seed)
    levels, written = [], 0
    runs_seen, space_seen, samples = 0, 0.0, 0
    live = set()
    for _ in range(UPSERTS // memtable):
        batch = {rng.randrange(KEYS) for _ in range(memtable)}
        live |= batch
        written += len(batch)
        carry, i = batch, 0
        while carry is not None:
            if i == len(levels):
                levels.append([])
            cap = memtable * fanout ** (i + 1)
            if tiered:
                levels[i].append(carry)
                if len(levels[i]) == fanout:
                    carry = set().union(*levels[i])
                    written += len(carry)
                    levels[i] = []
                else:
                    carry = None
            else:
                merged = carry | levels[i][0] if levels[i] else carry
                if levels[i] or i:
                    written += len(merged)
                if len(merged) >= cap and cap < KEYS:
                    levels[i], carry = [], merged
                else:
                    levels[i], carry = [merged], None
            i += 1
        runs = [r for lv in levels for r in lv]
        runs_seen += len(runs)
        space_seen += sum(map(len, runs)) / len(live)
        samples += 1
    return written / UPSERTS, runs_seen / samples, space_seen / samples


def btree(page_bytes, pool_share, seed=1):
    """Update-in-place at 69% fill. A dirty page costs one full page write when evicted."""
    rng = random.Random(seed)
    per_page = int(page_bytes / ROW * 0.69)
    pages = KEYS // per_page
    pool, lru, writes = int(pages * pool_share), OrderedDict(), 0
    for _ in range(UPSERTS):
        p = rng.randrange(KEYS) // per_page
        if p in lru:
            lru.move_to_end(p)
            continue
        lru[p] = None
        if len(lru) > pool:
            lru.popitem(last=False)
            writes += 1
    return writes * page_bytes / (UPSERTS * ROW)


if __name__ == "__main__":
    print("%d random upserts over %d keys, %d-byte rows" % (UPSERTS, KEYS, ROW))
    for share in (0.1, 0.5, 0.9):
        print("B-tree 8 KB pages, buffer pool %2.0f%% of table: write amp %5.1f" % (share * 100, btree(8192, share)))
    print("B-tree 16 KB pages, buffer pool 10%% of table: write amp %5.1f" % btree(16384, 0.1))
    for name, tiered in (("leveled", False), ("tiered", True)):
        for t in (4, 10):
            w, r, s = lsm(5_000, t, tiered)
            print("LSM %-7s fanout %2d: write amp %5.1f  sorted runs %4.1f  space amp %.2f" % (name, t, w, r, s))
