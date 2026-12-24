"""Why PostgreSQL does or does not use an index, in 8 KB pages read. Needs a server: see pg.py."""
from pg import Scratch, version

ROWS = 1_000_000
SETUP = """
SELECT setseed(0.42) \\g /dev/null
CREATE TABLE orders (
    id bigint PRIMARY KEY, customer_id bigint NOT NULL, status text NOT NULL,
    email text NOT NULL, created_at timestamptz NOT NULL, total numeric NOT NULL, note text NOT NULL);
INSERT INTO orders
SELECT g, 1 + (random() * 9999)::int,
       (ARRAY['paid','paid','paid','paid','paid','paid','paid','shipped','shipped','refunded'])[1 + (g::bigint * 7919 %% 10)],
       'User' || (random() * 200000)::int || '@Example.com',
       timestamptz '2025-01-01 00:00+00' + g * interval '30 seconds',
       (random() * 500)::numeric(8,2), repeat('x', 60)
FROM generate_series(1, %d) g;
UPDATE orders SET status = 'pending' WHERE id %% 1000 = 0;
""" % ROWS
DAY = "created_at >= '2025-10-01 00:00+00' AND created_at < '2025-10-02 00:00+00'"


def show(db, label, query, before=""):
    r = db.explain(query, before)
    how = "whole table" if not r["indexes"] else "bitmap" if "Bitmap Heap Scan" in r["nodes"] else \
        "index only" if "Index Only Scan" in r["nodes"] else "index"
    print("%-58s %-12s %8s pages%s" % (label, how, format(r["pages"], ","),
          "  (%d index searches)" % r["searches"] if r["searches"] > 1 else ""))
    r["how"] = how
    return r


def index(db, *definitions):
    """Replace every index except the primary key."""
    old = [r[0] for r in db.rows("SELECT indexname FROM pg_indexes WHERE tablename = 'orders' AND indexname <> 'orders_pkey'")]
    db.run("".join("DROP INDEX %s;" % i for i in old) + "".join("CREATE INDEX ON orders %s;" % d for d in definitions)
           + "ANALYZE orders;")


def main():
    out = {}
    with Scratch("index_usage") as db:
        db.run(SETUP)
        db.run("VACUUM (FULL, ANALYZE) orders;")
        db.run("VACUUM orders;")
        print("PostgreSQL %d, %s orders, %s pages\n" % (version(), format(ROWS, ","), db.run(
            "SELECT pg_relation_size('orders') / 8192")))

        print("1. How much of the table matches (customer_id is in random order)")
        index(db, "(customer_id)")
        for share in (0.0001, 0.001, 0.01, 0.05, 0.2, 0.5, 0.9):
            q = "SELECT sum(total) FROM orders WHERE customer_id <= %d" % (share * 10_000)
            chosen = show(db, "   %g%% of rows, planner's choice" % (share * 100), q)
            forced = show(db, "   %g%% of rows, index forced" % (share * 100), q,
                          "SET enable_seqscan = off; SET enable_bitmapscan = off;")
            out[share] = chosen, forced

        print("\n2. The condition does not match the index")
        index(db, "(email)", "(created_at)", "(customer_id)")
        email = db.run("SELECT email FROM orders WHERE id = 500")
        out["email"] = show(db, "   email = '...'", "SELECT * FROM orders WHERE email = '%s'" % email)
        out["lower"] = show(db, "   lower(email) = '...'", "SELECT * FROM orders WHERE lower(email) = '%s'" % email.lower())
        out["day"] = show(db, "   created_at range for one day", "SELECT * FROM orders WHERE " + DAY)
        out["date"] = show(db, "   date(created_at) = '...'", "SELECT * FROM orders WHERE date(created_at AT TIME ZONE 'UTC') = '2025-10-01'")
        out["int"] = show(db, "   customer_id = 42", "SELECT * FROM orders WHERE customer_id = 42")
        out["numeric"] = show(db, "   customer_id = 42.0", "SELECT * FROM orders WHERE customer_id = 42.0")
        index(db, "(lower(email))")
        out["lower_index"] = show(db, "   lower(email) = '...' with an index on lower(email)",
                                  "SELECT * FROM orders WHERE lower(email) = '%s'" % email.lower())

        print("\n3. Column order: one customer's 20 latest orders")
        q = "SELECT * FROM orders WHERE customer_id = 42 ORDER BY created_at DESC LIMIT 20"
        for columns in ("(created_at)", "(customer_id)", "(created_at, customer_id)", "(customer_id, created_at)"):
            index(db, columns)
            out[columns] = show(db, "   index " + columns, q)

        print("\n4. Skipping the first column: orders from one day")
        for columns in ("(status, created_at)", "(customer_id, created_at)", "(created_at)"):
            index(db, columns)
            out["skip" + columns] = show(db, "   index " + columns, "SELECT count(*) FROM orders WHERE " + DAY)

        print("\n5. Covering and partial indexes")
        q = "SELECT sum(total) FROM orders WHERE customer_id = 42"
        index(db, "(customer_id)")
        out["plain"] = show(db, "   sum(total), index (customer_id)", q)
        index(db, "(customer_id) INCLUDE (total)")
        out["covering"] = show(db, "   sum(total), index (customer_id) INCLUDE (total)", q)
        db.run("UPDATE orders SET note = 'y' WHERE id % 50 = 0;")
        out["dirty"] = show(db, "   the same after updating 2% of rows", q)
        db.run("VACUUM orders;")
        out["vacuumed"] = show(db, "   the same after VACUUM", q)
        for definition in ("(status)", "(created_at) WHERE status = 'pending'"):
            index(db, definition)
            out[definition] = show(db, "   pending orders, index " + definition,
                                   "SELECT * FROM orders WHERE status = 'pending' ORDER BY created_at LIMIT 20")
            size = int(db.run("SELECT (sum(pg_relation_size(indexrelid)) / 8192)::bigint FROM pg_index "
                              "WHERE indrelid = 'orders'::regclass AND NOT indisprimary"))
            out["size" + definition] = size
            print("      size of that index: %s pages" % format(size, ","))
    return out


def check(out):
    """The claims the page makes from these numbers."""
    table = out["lower"]["pages"]
    assert out[0.05][0]["pages"] > 0.9 * table and out[0.2][0]["pages"] > table
    assert out[0.9][0]["how"] == "whole table"
    assert all(out[k]["how"] == "whole table" for k in ("lower", "date", "numeric"))
    assert out["(customer_id, created_at)"]["pages"] < 40 < 500 < out["(created_at, customer_id)"]["pages"]
    assert out["skip(status, created_at)"]["searches"] > 1
    assert out["skip(status, created_at)"]["pages"] < 100 < 3_000 < out["skip(customer_id, created_at)"]["pages"]
    assert out["covering"]["pages"] == out["vacuumed"]["pages"] < 10 < 80 < out["dirty"]["pages"]


if __name__ == "__main__":
    check(main())
