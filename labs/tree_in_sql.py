"""Four ways to store a tree in SQL, measured in rows stored and rows written."""
import random
import sqlite3

N = 10_000


def build_tree(kind, seed=1):
    rng = random.Random(seed)
    parent = {1: None}
    for i in range(2, N + 1):
        parent[i] = rng.randrange(1, i) if kind == "bushy" else max(1, i - rng.randrange(1, 40))
    return parent


def depths(parent):
    d = {1: 0}
    for i in range(2, N + 1):
        d[i] = d[parent[i]] + 1
    return d


def load(parent):
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE adj(id INTEGER PRIMARY KEY, parent INT);
        CREATE INDEX adj_parent ON adj(parent);
        CREATE TABLE path(id INTEGER PRIMARY KEY, path TEXT UNIQUE);
        CREATE TABLE closure(anc INT, des INT, depth INT, PRIMARY KEY(anc, des)) WITHOUT ROWID;
        CREATE INDEX closure_des ON closure(des);
        CREATE TABLE nested(id INTEGER PRIMARY KEY, lft INT, rgt INT);
    """)
    kids, paths, chain = {i: [] for i in parent}, {}, {}
    for i, p in parent.items():
        if p:
            kids[p].append(i)
        paths[i] = (paths[p] if p else "/") + "%d/" % i
        chain[i] = [(i, 0)] + [(a, d + 1) for a, d in (chain[p] if p else [])]
    db.executemany("INSERT INTO adj VALUES(?,?)", parent.items())
    db.executemany("INSERT INTO path VALUES(?,?)", paths.items())
    db.executemany("INSERT INTO closure VALUES(?,?,?)", ((a, i, d) for i in chain for a, d in chain[i]))
    left, right, tick, stack = {}, {}, 0, [(1, False)]
    while stack:
        i, done = stack.pop()
        tick += 1
        if done:
            right[i] = tick
            continue
        left[i] = tick
        stack.append((i, True))
        stack.extend((c, False) for c in kids[i])
    # A child is pushed above its parent's closing marker, so intervals nest correctly.
    db.executemany("INSERT INTO nested VALUES(?,?,?)", ((i, left[i], right[i]) for i in left))
    return db


def written(db, *statements):
    before = db.total_changes
    for sql, args in statements:
        db.execute(sql, args)
    return db.total_changes - before


def measure(kind):
    parent = build_tree(kind)
    d, db = depths(parent), load(parent)
    size = dict(db.execute("SELECT anc, COUNT(*) FROM closure GROUP BY anc"))
    node = min((i for i in size if i != 1), key=lambda i: abs(size[i] - 100))    # a subtree of about 100
    target = next(i for i in range(N, 0, -1)
                  if not db.execute("SELECT 1 FROM closure WHERE anc=? AND des=?", (node, i)).fetchone())
    print("%s tree: %d nodes, mean depth %.1f; moving a subtree of %d nodes"
          % (kind, N, sum(d.values()) / N, size[node]))
    rows = {t: db.execute("SELECT COUNT(*) FROM " + t).fetchone()[0] for t in ("adj", "path", "closure", "nested")}
    new = N + 1
    ins, mov = {}, {}
    ins["adj"] = written(db, ("INSERT INTO adj VALUES(?,?)", (new, target)))
    mov["adj"] = written(db, ("UPDATE adj SET parent=? WHERE id=?", (target, node)))
    tp = db.execute("SELECT path FROM path WHERE id=?", (target,)).fetchone()[0]
    np = db.execute("SELECT path FROM path WHERE id=?", (node,)).fetchone()[0]
    ins["path"] = written(db, ("INSERT INTO path VALUES(?,?)", (new, tp + "%d/" % new)))
    mov["path"] = written(db, ("UPDATE path SET path = ? || substr(path, ?) WHERE path >= ? AND path < ?",
                               (tp + "%d/" % node, len(np) + 1, np, np[:-1] + "0")))
    ins["closure"] = written(db, ("INSERT INTO closure SELECT anc, ?, depth + 1 FROM closure WHERE des=? "
                                  "UNION ALL SELECT ?, ?, 0", (new, target, new, new)))
    mov["closure"] = written(
        db,
        ("DELETE FROM closure WHERE des IN (SELECT des FROM closure WHERE anc=?1) "
         "AND anc NOT IN (SELECT des FROM closure WHERE anc=?1)", (node,)),
        ("INSERT INTO closure SELECT up.anc, down.des, up.depth + down.depth + 1 "
         "FROM closure up, closure down WHERE up.des=? AND down.anc=?", (target, node)))
    l, r = db.execute("SELECT lft, rgt FROM nested WHERE id=?", (node,)).fetchone()
    tr = db.execute("SELECT rgt FROM nested WHERE id=?", (target,)).fetchone()[0]
    ins["nested"] = db.execute("SELECT COUNT(*) FROM nested WHERE rgt >= ?", (tr,)).fetchone()[0] + 1
    lo, hi = min(l, tr), max(r, tr)
    mov["nested"] = db.execute("SELECT COUNT(*) FROM nested WHERE (lft BETWEEN ?1 AND ?2) OR (rgt BETWEEN ?1 AND ?2)",
                               (lo, hi)).fetchone()[0]
    print("  %-18s %9s %12s %14s" % ("model", "rows", "insert leaf", "move subtree"))
    for t, label in (("adj", "adjacency list"), ("path", "materialized path"),
                     ("closure", "closure table"), ("nested", "nested sets")):
        print("  %-18s %9d %12d %14d" % (label, rows[t], ins[t], mov[t]))


if __name__ == "__main__":
    for kind in ("bushy", "deep"):
        measure(kind)
