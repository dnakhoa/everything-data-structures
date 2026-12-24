"""LIKE '%term%' with and without a trigram index, in 8 KB pages read. Needs a server: see pg.py."""
import random

from pg import Scratch, version

ROWS = 300_000
START = "b c d f g h j k l m n p r s t v w br ch cr dr fl gr pl pr sh sl st th tr".split()
VOWEL = "a e i o u ai ea ee oo ou".split()
END = "n r s t l m d ck ng nd st rt".split() + [""] * 12


def vocabulary(rng, size=20_000):
    words = set()
    while len(words) < size:
        words.add("".join(rng.choice(START) + rng.choice(VOWEL) + rng.choice(END) for _ in range(rng.choice((1, 2, 2, 3)))))
    words = sorted(words)
    rng.shuffle(words)
    return words


def load(db):
    """300,000 titles of 4 to 10 words, with word frequencies falling as 1/rank, as in real text."""
    rng = random.Random(7)
    words = vocabulary(rng)
    weights, total = [], 0.0
    for i in range(len(words)):
        total += 1 / (i + 10)
        weights.append(total)
    lines = ["%d\t%s" % (i, " ".join(rng.choices(words, cum_weights=weights, k=rng.randint(4, 10))))
             for i in range(1, ROWS + 1)]
    db.run("CREATE EXTENSION pg_trgm;\nCREATE TABLE product (id bigint PRIMARY KEY, title text NOT NULL);\n"
           "COPY product FROM stdin;\n" + "\n".join(lines) + "\n\\.\nVACUUM ANALYZE product;")
    return words


def size(db, name):
    return int(db.run("SELECT pg_relation_size('%s') / 8192" % name))


def main():
    out = {}
    with Scratch("substring") as db:
        words = load(db)
        out["table"] = size(db, "product")
        print("PostgreSQL %d, %s titles, table of %s pages\n" % (version(), format(ROWS, ","), format(out["table"], ",")))
        long = [w for w in words[2_000:] if len(w) >= 9][0]
        terms = {"2 letters": "ck", "3 letters": long[:3], "5 letters": long[1:6], "8 letters": long[1:9]}
        indexes = {
            "none": "",
            "B-tree": "CREATE INDEX lab ON product (title text_pattern_ops);",
            "GIN trigram": "CREATE INDEX lab ON product USING gin (title gin_trgm_ops);",
            "GiST trigram": "CREATE INDEX lab ON product USING gist (title gist_trgm_ops);",
        }
        print("%-14s %11s  %s" % ("index", "index pages", "pages read for LIKE '%term%' (rows read and thrown away)"))
        print("%-14s %11s  %s" % ("", "", "  ".join("%-20s" % ("%s '%s'" % (k, v)) for k, v in terms.items())))
        for name, create in indexes.items():
            db.run("DROP INDEX IF EXISTS lab;" + create + "VACUUM ANALYZE product;")
            pages = size(db, "lab") if create else 0
            cells = []
            for label, term in terms.items():
                r = db.explain("SELECT * FROM product WHERE title LIKE '%%%s%%'" % term)
                out[name, label] = r
                cells.append("%-20s" % ("%s (%s)" % (format(r["pages"], ","), format(int(r["discarded"]), ","))))
            out[name] = pages
            print("%-14s %11s  %s" % (name, format(pages, ","), "  ".join(cells)))
        for label, term in terms.items():
            out[label] = int(db.run("SELECT count(*) FROM product WHERE title LIKE '%%%s%%'" % term))
        print("%-14s %11s  %s" % ("rows matching", "", "  ".join("%-20s" % format(out[k], ",") for k in terms)))

        print("\nPages touched per inserted row, with that index in place")
        for name, create in indexes.items():
            create = create.replace("gin_trgm_ops);", "gin_trgm_ops) WITH (fastupdate = off);")
            db.run("DROP INDEX IF EXISTS lab;" + create)
            r = db.explain("INSERT INTO product SELECT id + %d, title FROM product WHERE id <= 1000" % ROWS)
            db.run("DELETE FROM product WHERE id > %d; VACUUM product;" % ROWS)
            out["insert", name] = r["pages"] / 1000
            print("  %-14s %6.1f" % (name, out["insert", name]))

        print("\nOther shapes of the same question")
        db.run("DROP INDEX lab; CREATE INDEX gin ON product USING gin (title gin_trgm_ops);"
               "CREATE INDEX prefix ON product (title text_pattern_ops);"
               "CREATE INDEX suffix ON product (reverse(title) text_pattern_ops);"
               "CREATE INDEX word ON product USING gin (to_tsvector('simple', title)); VACUUM ANALYZE product;")
        term = terms["8 letters"]
        for label, where in (
                ("ILIKE, any case", "title ILIKE '%%%s%%'" % term.upper()),
                ("starts with", "title LIKE '%s%%'" % long),
                ("ends with, on reverse(title)", "reverse(title) LIKE reverse('%%%s')" % long),
                ("whole word, full-text index", "to_tsvector('simple', title) @@ to_tsquery('simple', '%s')" % long)):
            r = db.explain("SELECT * FROM product WHERE " + where)
            out[label] = r
            print("  %-30s %6s pages  %5d rows  index: %s" % (label, format(r["pages"], ","), r["rows"], ", ".join(r["indexes"])))
        for name in ("prefix", "suffix", "word"):
            print("  size of %-8s %6s pages" % (name, format(size(db, name), ",")))
    return out


def check(out):
    """The claims the page makes from these numbers."""
    none, gin = out["none", "8 letters"]["pages"], out["GIN trigram", "8 letters"]["pages"]
    assert gin * 15 < none == out["B-tree", "8 letters"]["pages"]
    assert out["GIN trigram", "2 letters"]["indexes"] == []
    assert out["GiST trigram", "8 letters"]["pages"] > none
    assert out["ILIKE, any case"]["pages"] == gin


if __name__ == "__main__":
    check(main())
