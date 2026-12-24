"""Run the SQL printed in the Problem Guide on a real PostgreSQL and check what it does.

See pg.py for how to start a server. A test whose extension or version is missing is
skipped, unless REQUIRE_ALL=1 is set, as it is in CI.
"""
import os
import re
import subprocess
import sys
import threading

from pg import Scratch, SQLError, has_extension, version

PAGES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "problems")
SEEN = {}


def blocks(page):
    text = open(os.path.join(PAGES, page + ".md"), encoding="utf-8").read()
    found = re.findall(r"^```sql\n(.*?)^```", text, re.M | re.S)
    SEEN[page] = len(found)
    return found


def statements(block):
    """Split a block into statements. Good enough for the pages, which use no semicolons in strings."""
    bare = re.sub(r"--[^\n]*", "", block)
    return [s.strip() + ";" for s in bare.split(";") if s.strip()]


def fails(db, sql, text):
    try:
        db.run(sql)
    except SQLError as error:
        assert text in str(error), error
        return True
    return False


def needs(extension=None, major=None):
    def mark(test):
        test.extension, test.major = extension, major
        return test
    return mark


@needs(major=18)
def test_uuid_key():
    with Scratch("uuid") as db:
        db.run(blocks("uuidv4-vs-uuidv7-primary-key")[0])
        db.run("INSERT INTO orders (placed_by) SELECT g FROM generate_series(1, 1000) g;")
        assert db.run("SELECT bool_and(uuid_extract_version(id) = 7) FROM orders") == "t"
        # one session generates them in order
        assert db.run("SELECT array_agg(placed_by ORDER BY id) = array_agg(placed_by ORDER BY placed_by) FROM orders") == "t"


@needs(extension="btree_gist")
def test_booking():
    setup, table, first, clash, after = statements(blocks("find-overlapping-time-ranges")[0])
    with Scratch("booking") as db:
        db.run(setup + table)
        db.run(first)
        assert fails(db, clash, "conflicting key value violates exclusion constraint")
        db.run(after)
        assert db.run("SELECT count(*) FROM booking") == "2"


@needs(extension="btree_gist", major=18)
def test_booking_without_overlaps():
    _, _, first, clash, after = statements(blocks("find-overlapping-time-ranges")[0])
    page = open(os.path.join(PAGES, "find-overlapping-time-ranges.md"), encoding="utf-8").read()
    key = re.search(r"`(PRIMARY KEY \(.*?WITHOUT OVERLAPS\))`", page).group(1)
    with Scratch("booking18") as db:
        db.run("CREATE EXTENSION IF NOT EXISTS btree_gist;"
               "CREATE TABLE booking (room_id bigint, during tstzrange, %s);" % key)
        db.run(first + after)
        assert fails(db, clash, "conflicting key value violates exclusion constraint")


def test_adjacency_list():
    adjacency, by_path, _ = blocks("store-a-tree-in-sql")
    create, index, query = statements(adjacency)
    with Scratch("tree") as db:
        db.run(create + index)
        # a binary tree of 20,000 nodes: the parent of n is n / 2
        db.run("INSERT INTO category SELECT g, nullif(g / 2, 0), 'c' || g FROM generate_series(1, 20000) g; ANALYZE category;")
        parent = {n: n // 2 for n in range(1, 20001)}

        def under(n):
            while n > 42:
                n = parent[n]
            return n == 42
        got = {int(r[0]) for r in db.rows(query)}
        assert got == {n for n in parent if under(n)}
        assert "Seq Scan" not in db.explain(query)["nodes"]
        # the page's guard against cycles: make 42 its own descendant and the query still ends
        cycle = query.replace(") SELECT * FROM sub;", ") CYCLE id SET is_cycle USING path SELECT * FROM sub;").replace(
            ")\nSELECT * FROM sub;", ") CYCLE id SET is_cycle USING path\nSELECT * FROM sub;")
        assert cycle != query
        looped = db.run("BEGIN; UPDATE category SET parent_id = 84 WHERE id = 42; SET LOCAL statement_timeout = '20s';" + cycle)
        assert len({line.split("|")[0] for line in looped.splitlines()}) == len(got)
        # materialized path: the index only helps LIKE with the right operator class
        db.run("""ALTER TABLE category ADD COLUMN path text;
                  WITH RECURSIVE p AS (SELECT id, '/' || id || '/' AS path FROM category WHERE parent_id IS NULL
                      UNION ALL SELECT c.id, p.path || c.id || '/' FROM category c JOIN p ON c.parent_id = p.id)
                  UPDATE category SET path = p.path FROM p WHERE p.id = category.id;
                  CREATE INDEX by_path ON category (path text_pattern_ops); ANALYZE category;""")
        like = by_path.replace("/1/42/%", "/1/2/5/10/21/42/%")
        assert like != by_path
        assert {int(r[0]) for r in db.rows(like)} == got
        assert db.explain(like)["indexes"] == ["by_path"]


def test_closure_table():
    create, index, insert = statements(blocks("store-a-tree-in-sql")[2])
    with Scratch("closure") as db:
        db.run(create + index + "INSERT INTO category_tree VALUES (1, 1, 0), (42, 42, 0), (1, 42, 1);" + insert)
        assert sorted(db.rows("SELECT * FROM category_tree WHERE descendant = 98")) == \
            [["1", "98", "2"], ["42", "98", "1"], ["98", "98", "0"]]


def test_card_order():
    create, query = statements(blocks("store-drag-and-drop-order")[0])
    with Scratch("cards") as db:
        db.run(create + "INSERT INTO card VALUES (1, 7, 'a'), (2, 7, 'B'), (3, 7, 'V'), (4, 7, 'VV'), (5, 8, 'A');")
        assert [r[0] for r in db.rows(query)] == ["2", "3", "4", "1"]        # byte order, so 'a' is last
        assert fails(db, "INSERT INTO card VALUES (6, 7, 'V');", "duplicate key value")


def test_job_queue():
    index, claim = statements(blocks("millions-of-timers")[0])
    with Scratch("jobs") as db:
        db.run("CREATE TABLE job (id bigint PRIMARY KEY, due_at timestamptz NOT NULL, done_at timestamptz);" + index +
               "INSERT INTO job SELECT g, now() + (g - 5000) * interval '1 second' FROM generate_series(1, 10000) g;"
               "ANALYZE job;")
        got = {}

        def worker(name):
            got[name] = {r[0] for r in db.rows("BEGIN;" + claim + "SELECT pg_sleep(1) \\g /dev/null\nCOMMIT;")}
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert [len(g) for g in got.values()] == [100] * 4                    # LIMIT held for every worker
        assert len(set().union(*got.values())) == 400                         # and nothing was claimed twice
        # A plan that repeats the subquery must not claim more than LIMIT. The IN form does.
        tiny = """TRUNCATE job; INSERT INTO job SELECT g, now() - (51 - g) * interval '1 second' FROM generate_series(1, 50) g;
            ANALYZE job; SET enable_hashagg = off; SET enable_sort = off; SET enable_hashjoin = off;
            SET enable_mergejoin = off; SET enable_material = off;"""
        inner = re.search(r"\((\s*SELECT.*?SKIP LOCKED)\s*\)", claim, re.S).group(1).replace("LIMIT 100", "LIMIT 5")
        assert len(db.rows(tiny + claim.replace("LIMIT 100", "LIMIT 5"))) == 5
        assert len(db.rows(tiny + "UPDATE job SET done_at = now() WHERE id IN (%s) RETURNING id;" % inner)) == 50


@needs(extension="vector")
def test_filtered_vectors():
    iterative, by_category, partial = statements(blocks("filtered-vector-search-too-few-results")[0])
    query = ("SELECT id FROM items WHERE category_id = 123 ORDER BY embedding <-> "
             "(SELECT embedding FROM items WHERE id = 1) LIMIT 10")
    with Scratch("vectors") as db:
        db.run("""CREATE EXTENSION IF NOT EXISTS vector;
            CREATE TABLE items (id bigint PRIMARY KEY, category_id int NOT NULL, embedding vector(8) NOT NULL);
            SELECT setseed(0.5) \\g /dev/null
            INSERT INTO items SELECT g, CASE WHEN g % 100 = 0 THEN 123 ELSE g % 100 END,
                (SELECT array_agg(random() + 0 * g + 0 * d) FROM generate_series(1, 8) d)::vector FROM generate_series(1, 10000) g;
            CREATE INDEX by_graph ON items USING hnsw (embedding vector_l2_ops); ANALYZE items;""")
        force = "SET enable_seqscan = off; SET enable_sort = off;"
        assert db.explain(query, force)["indexes"][0] == "by_graph"
        assert len(db.rows(force + "SET hnsw.iterative_scan = off;" + query)) < 10
        assert len(db.rows(force + iterative + query)) == 10
        db.run(by_category + "ANALYZE items;")
        assert "items_category_id_idx" in db.explain(query)["indexes"]
        db.run("DROP INDEX by_graph; DROP INDEX items_category_id_idx;" + partial)
        assert "items_embedding_idx" in db.explain(query, force)["indexes"]
        assert len(db.rows(force + "SET hnsw.iterative_scan = off;" + query)) == 10


@needs(extension="postgis")
def test_nearest_places():
    index, query = statements(blocks("find-nearest-locations")[0])
    with Scratch("places") as db:
        db.run("""CREATE EXTENSION IF NOT EXISTS postgis;
            CREATE TABLE place (id bigint PRIMARY KEY, location geography(Point) NOT NULL);
            SELECT setseed(0.5) \\g /dev/null
            INSERT INTO place SELECT g, ST_MakePoint(174 + random(), -37.5 + random())::geography
            FROM generate_series(1, 20000) g;""" + index + "ANALYZE place;")
        exact = query.replace("location <-> ST_MakePoint(174.76, -36.85)::geography",
                              "ST_Distance(location, ST_MakePoint(174.76, -36.85)::geography)")
        assert exact != query
        assert [r[0] for r in db.rows(query)] == [r[0] for r in db.rows(exact)]
        assert db.explain(query)["indexes"] == ["place_location_idx"]
        assert "Seq Scan" in db.explain(exact)["nodes"]


def test_index_not_used():
    by_expression, covering = blocks("why-is-my-index-not-used")
    lower_index, lower, day_index, day = statements(by_expression)
    forced = "SET enable_seqscan = off;"                                      # the diagnostic the page recommends
    with Scratch("why_index") as db:
        db.run("""CREATE TABLE orders (id bigint PRIMARY KEY, customer_id bigint NOT NULL, email text NOT NULL,
                name text COLLATE "en-x-icu" NOT NULL, created_at timestamptz NOT NULL, total numeric NOT NULL);
            INSERT INTO orders SELECT g, g * 7 % 1000, 'User' || g || '@Example.com', 'name' || g,
                timestamptz '2025-09-01 00:00+00' + g * interval '2 minutes', g FROM generate_series(1, 50000) g;
            CREATE INDEX by_email ON orders (email); CREATE INDEX by_name ON orders (name);
            CREATE INDEX by_customer ON orders (customer_id); VACUUM ANALYZE orders;""")
        assert "Seq Scan" in db.explain(lower, forced)["nodes"]
        assert "Seq Scan" in db.explain("SELECT * FROM orders WHERE customer_id = 42.0", forced)["nodes"]
        assert db.explain("SELECT * FROM orders WHERE customer_id = 42")["indexes"] == ["by_customer"]
        prefix = "SELECT * FROM orders WHERE name LIKE 'name4999%'"
        assert "Seq Scan" in db.explain(prefix, forced)["nodes"]
        db.run("CREATE INDEX by_prefix ON orders (name text_pattern_ops);")
        assert db.explain(prefix)["indexes"] == ["by_prefix"]
        db.run(lower_index + day_index + "ANALYZE orders;")
        assert db.explain(lower)["indexes"] == ["orders_lower_idx"] and len(db.rows(lower)) == 1
        assert db.explain(day)["indexes"] == ["orders_created_at_idx"] and len(db.rows(day)) == 720
        create, query = statements(covering)
        db.run("DROP INDEX by_customer;" + create + "VACUUM ANALYZE orders;")
        assert "Index Only Scan" in db.explain(query)["nodes"]


def test_keyset_pagination():
    main, conditions = blocks("offset-vs-keyset-pagination")
    index, first, following = statements(main)
    with Scratch("keyset") as db:
        db.run("""CREATE TABLE post (id bigint PRIMARY KEY, created_at timestamptz);
            INSERT INTO post SELECT g, timestamptz '2025-06-01 00:00+00' + (g / 4) * interval '100 microseconds'
            FROM generate_series(1, 20000) g;""" + index + "VACUUM ANALYZE post;")
        everything = db.rows("SELECT * FROM post ORDER BY created_at DESC, id DESC LIMIT 60")
        assert db.rows(first) == everything[:20]
        last_id, last_at = everything[19]

        def after(at, last):
            q = re.sub(r"< \('[^']+', \d+\)", "< ('%s', %s)" % (at, last), following)
            assert q != following
            return q
        assert db.rows(after(last_at, last_id)) == everything[20:40]
        assert "Sort" not in db.explain(after(last_at, last_id))["nodes"]
        shapes = [c.split("--")[0].strip() for c in conditions.strip().splitlines()]
        assert len(shapes) == 3
        for shape in shapes:
            where = shape.replace(":at", "'%s'" % last_at).replace(":id", last_id)
            assert db.rows("SELECT * FROM post %s ORDER BY created_at DESC, id DESC LIMIT 20" % where) == everything[20:40]
        # a cursor rounded down to milliseconds, as a JavaScript Date would, skips rows
        rounded = db.run("SELECT date_trunc('milliseconds', timestamptz '%s')" % last_at)
        assert db.rows(after(rounded, last_id))[0] != everything[20]
        # rows whose sort column is NULL are never returned after the first page
        db.run("INSERT INTO post VALUES (99999, NULL);")
        reached = "SELECT count(*) FROM post WHERE (created_at, id) < ('2999-01-01', 1)"
        assert db.run(reached) == "20000" and db.run("SELECT count(*) FROM post") == "20001"


@needs(extension="pg_trgm")
def test_substring_search():
    extension, index, like, ilike = statements(blocks("fast-substring-search")[0])
    with Scratch("trigram") as db:
        db.run(extension + """CREATE TABLE product (id bigint PRIMARY KEY, title text NOT NULL);
            INSERT INTO product SELECT g, md5(g::text) || CASE WHEN g % 5000 = 0 THEN ' midterms ' ELSE ' ' END || md5((-g)::text)
            FROM generate_series(1, 20000) g;""" + index + "ANALYZE product;")
        for query in (like, ilike):
            assert db.explain(query)["indexes"] == ["product_title_idx"] and len(db.rows(query)) == 4
        assert "Seq Scan" in db.explain("SELECT * FROM product WHERE title LIKE '%te%'")["nodes"]
        db.run("CREATE INDEX suffix ON product (reverse(title) text_pattern_ops); ANALYZE product;")
        tail = db.run("SELECT right(title, 9) FROM product WHERE id = 77")
        ends = "SELECT id FROM product WHERE reverse(title) LIKE reverse('%%%s')" % tail
        assert db.explain(ends)["indexes"] == ["suffix"] and db.rows(ends) == [["77"]]


def test_leaderboard():
    main, wrong = blocks("leaderboard-rank-among-millions")
    index, simple, bands, fill, banded = statements(main)
    with Scratch("ranks") as db:
        db.run("CREATE TABLE player (id bigint PRIMARY KEY, score int NOT NULL);"
               "INSERT INTO player SELECT g, g * 7919 % 10000 FROM generate_series(1, 30000) g;" + index + bands + fill)
        want = 1 + sum(1 for g in range(1, 30001) if g * 7919 % 10000 > 4200)
        assert db.run(simple) == db.run(banded) == str(want)
        assert db.run("SELECT rank FROM (SELECT score, rank() OVER (ORDER BY score DESC) FROM player) r "
                      "WHERE score = 4200 LIMIT 1") == str(want)
        assert db.run(wrong) == "1"


if __name__ == "__main__":
    only = sys.argv[1:]
    major, ran, skipped = version(), 0, 0
    for name, test in sorted(globals().items()):
        if not name.startswith("test_") or (only and name not in only):
            continue
        extension, minimum = getattr(test, "extension", None), getattr(test, "major", None)
        missing = (extension and not has_extension(extension) and "extension " + extension) or \
                  (minimum and major < minimum and "PostgreSQL %d" % minimum)
        if missing:
            print("skip  %s: needs %s" % (name, missing))
            skipped += 1
            continue
        test()
        ran += 1
        print("  ok  " + name)
    print("PostgreSQL %d: %d tests passed, %d skipped" % (major, ran, skipped))
    if not only and not skipped:
        for page in sorted(os.listdir(PAGES)):
            if page.endswith(".md") and page[:-3] not in SEEN:
                assert not blocks(page[:-3]), "%s has SQL that no test runs" % page
    if skipped and os.environ.get("REQUIRE_ALL"):
        sys.exit("some tests were skipped")
