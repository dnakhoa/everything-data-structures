"""OFFSET against keyset pagination on a real table, in 8 KB pages read. Needs a server: see pg.py."""
from pg import Scratch, version

ROWS, PAGE = 1_000_000, 20
SETUP = """
CREATE TABLE post (id bigint PRIMARY KEY, created_at timestamptz NOT NULL, title text NOT NULL);
-- 4 posts share each timestamp, and ids are not in time order
INSERT INTO post SELECT g, timestamptz '2025-01-01 00:00+00' + ((g::bigint * 7919 %% %d) / 4) * interval '1 minute',
    'post ' || g || repeat(' x', 40) FROM generate_series(1, %d) g;
CREATE INDEX post_order ON post (created_at DESC, id DESC);
""" % (ROWS, ROWS)
ORDER = "ORDER BY created_at DESC, id DESC LIMIT %d" % PAGE


def main():
    out = {}
    with Scratch("pagination") as db:
        db.run(SETUP)
        db.run("VACUUM ANALYZE post;")
        print("PostgreSQL %d, %s posts, %d per page\n" % (version(), format(ROWS, ","), PAGE))
        print("%8s %12s %14s %8s %12s %12s" % ("page", "OFFSET", "deferred join", "keyset", "as an OR", "bounded OR"))
        for page in (1, 10, 100, 1_000, 10_000, 25_000):
            skip = (page - 1) * PAGE
            offset = "SELECT * FROM post %s OFFSET %d" % (ORDER, skip)
            deferred = ("SELECT post.* FROM (SELECT id FROM post %s OFFSET %d) p JOIN post USING (id) "
                        "ORDER BY created_at DESC, id DESC" % (ORDER, skip))
            if skip:
                at, last = db.rows("SELECT created_at, id FROM post ORDER BY created_at DESC, id DESC LIMIT 1 OFFSET %d"
                                   % (skip - 1))[0]
                row = "(created_at, id) < ('%s', %s)" % (at, last)
                spelled = "(created_at < '%s' OR (created_at = '%s' AND id < %s))" % (at, at, last)
            else:
                row = spelled = "true"
            keyset = "SELECT * FROM post WHERE %s %s" % (row, ORDER)
            written_or = "SELECT * FROM post WHERE %s %s" % (spelled, ORDER)
            bounded = "SELECT * FROM post WHERE %s %s" % (
                "created_at <= '%s' AND %s" % (at, spelled) if skip else "true", ORDER)
            assert db.rows(offset) == db.rows(keyset) == db.rows(deferred) == db.rows(written_or) == db.rows(bounded)
            out[page] = [db.explain(q)["pages"] for q in (offset, deferred, keyset, written_or, bounded)]
            print("%8s %12s %14s %8s %12s %12s" % tuple(format(x, ",") for x in [page] + out[page]))

        print("\nReading 50 pages while others post (5 new posts between page loads)")
        for method in ("OFFSET", "keyset"):
            seen, where = [], "true"
            db.run("DELETE FROM post WHERE id > %d;" % ROWS)
            before = {r[0] for r in db.rows("SELECT id FROM post ORDER BY created_at DESC, id DESC LIMIT %d" % (50 * PAGE))}
            for page in range(50):
                skip = "OFFSET %d" % (page * PAGE) if method == "OFFSET" else ""
                rows = db.rows("SELECT id, created_at FROM post WHERE %s %s %s" % (where, ORDER, skip))
                seen += [r[0] for r in rows]
                if method == "keyset":
                    where = "(created_at, id) < ('%s', %s)" % (rows[-1][1], rows[-1][0])
                db.run("INSERT INTO post SELECT %d + g, '2030-01-01', 'new' FROM generate_series(1, 5) g;"
                       % (ROWS + page * 5))
            out[method] = len(seen) - len(set(seen)), len(before - set(seen))
            print("  %-7s %4d rows shown twice, %4d of the original 1,000 not reached" % ((method,) + out[method]))

        print("\nA cursor on created_at alone, with 4 posts sharing each timestamp")
        db.run("DELETE FROM post WHERE id > %d;" % ROWS)
        seen, where = set(), "true"
        for _ in range(50):
            rows = db.rows("SELECT id, created_at FROM post WHERE %s ORDER BY created_at DESC LIMIT 18" % where)
            seen |= {r[0] for r in rows}
            where = "created_at < '%s'" % rows[-1][1]
        oldest = rows[-1][1]
        total = int(db.run("SELECT count(*) FROM post WHERE created_at >= '%s'" % oldest))
        out["ties"] = total - len(seen), total
        print("  50 pages of 18: %d of %d posts never shown" % out["ties"])
    return out


def check(out):
    """The claims the page makes from these numbers."""
    offset, deferred, keyset, written_or, bounded = out[10_000]
    assert keyset == out[1][2] < 30 and bounded < 40
    assert offset == written_or > 200 * deferred
    assert out["keyset"] == (0, 0) and out["OFFSET"][0] == 245
    assert out["ties"][0] == 100


if __name__ == "__main__":
    check(main())
