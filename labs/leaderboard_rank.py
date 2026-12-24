"""What it costs to find one player's rank among a million. Needs a server: see pg.py."""
import random

from pg import Scratch, version

PLAYERS, TOP = 1_000_000, 10_000          # scores run from 0 to 9,999


class Fenwick:
    """Counts per score, with prefix sums in O(log TOP). `steps` counts array cells touched."""

    def __init__(self, size):
        self.tree, self.steps = [0] * (size + 1), 0

    def add(self, score, change):
        i = score + 1
        while i < len(self.tree):
            self.tree[i] += change
            self.steps += 1
            i += i & -i

    def up_to(self, score):
        i, total = score + 1, 0
        while i:
            total += self.tree[i]
            self.steps += 1
            i -= i & -i
        return total


SETUP = """
CREATE TABLE player (id bigint PRIMARY KEY, score int NOT NULL);
SELECT setseed(0.42) \\g /dev/null
INSERT INTO player SELECT g, least(9999, (2000 * -ln(1 - random()))::int) FROM generate_series(1, %d) g;
CREATE INDEX player_score ON player (score);
CREATE TABLE score_count (score int PRIMARY KEY, players bigint NOT NULL);
INSERT INTO score_count SELECT score, count(*) FROM player GROUP BY score;
CREATE TABLE band_count (band int PRIMARY KEY, players bigint NOT NULL);
INSERT INTO band_count SELECT score / 100, count(*) FROM player GROUP BY 1;
""" % PLAYERS
WINDOW = "SELECT rank FROM (SELECT id, rank() OVER (ORDER BY score DESC) FROM player) r WHERE id = {id}"
COUNT = "SELECT 1 + count(*) FROM player WHERE score > {score}"
PER_SCORE = "SELECT 1 + coalesce(sum(players), 0) FROM score_count WHERE score > {score}"
BANDS = ("SELECT 1 + (SELECT coalesce(sum(players), 0) FROM band_count WHERE band > {score} / 100)"
         " + (SELECT count(*) FROM player WHERE score > {score} AND score < ({score} / 100 + 1) * 100)")
METHODS = {"rank() over everyone": WINDOW, "count(*) of better scores": COUNT,
           "sum of counts per score": PER_SCORE, "bands of 100, then count": BANDS}


def main():
    out = {}
    with Scratch("leaderboard") as db:
        db.run(SETUP)
        db.run("VACUUM ANALYZE;")
        tree = Fenwick(TOP)
        for score, players in db.rows("SELECT score, players FROM score_count"):
            tree.add(int(score), int(players))
        print("PostgreSQL %d, %s players, scores 0 to %s\n" % (version(), format(PLAYERS, ","), format(TOP - 1, ",")))
        print("%-28s" % "pages read for a player at" + "".join("%16s" % ("rank ~" + format(r, ",")) for r in (100, 10_000, 500_000, 990_000)))
        picks = [db.rows("SELECT id, score FROM player ORDER BY score DESC, id OFFSET %d LIMIT 1" % (r - 1))[0]
                 for r in (100, 10_000, 500_000, 990_000)]
        for name, query in METHODS.items():
            cells = []
            for i, (player, score) in enumerate(picks):
                q = query.format(id=player, score=score)
                rank = int(db.run(q))
                assert rank == int(db.run(COUNT.format(score=score))), (name, rank)
                out[name, i] = db.explain(q)["pages"]
                cells.append(out[name, i])
            print("%-28s" % name + "".join("%16s" % format(c, ",") for c in cells))
        cells = []
        for i, (player, score) in enumerate(picks):
            tree.steps = 0
            rank = 1 + PLAYERS - tree.up_to(int(score))
            assert rank == int(db.run(COUNT.format(score=score)))
            cells.append(tree.steps)
        out["fenwick"] = cells
        print("%-28s" % "Fenwick tree, cells read" + "".join("%16s" % c for c in cells))
        tree.steps, rng = 0, random.Random(1)
        for _ in range(1_000):
            tree.add(rng.randrange(TOP), 1)
        out["update"] = tree.steps / 1_000
        print("\nFenwick tree: %.1f cells written per score added or removed, %s counters in all" % (out["update"], format(TOP, ",")))

        print("\nThe filter in the wrong place")
        player, score = picks[2]
        out["wrong"] = int(db.run("SELECT rank() OVER (ORDER BY score DESC) FROM player WHERE id = %s" % player))
        print("  SELECT rank() OVER (...) FROM player WHERE id = ...   says rank %d; the true rank is %s"
              % (out["wrong"], format(int(db.run(COUNT.format(score=score))), ",")))
        print("\nTies: four players score 90, 80, 80, 70")
        out["ties"] = db.rows("SELECT score, rank() OVER w, dense_rank() OVER w, row_number() OVER w "
                              "FROM (VALUES (90), (80), (80), (70)) t(score) WINDOW w AS (ORDER BY score DESC)")
        for row in out["ties"]:
            print("  score %s: rank %s, dense_rank %s, row_number %s" % tuple(row))
    return out


def check(out):
    """The claims the page makes from these numbers."""
    names = list(METHODS)
    assert out[names[0], 0] > 100 * out[names[1], 3]
    assert out[names[1], 0] < 5 < 300 < out[names[1], 2]
    assert max(out[names[3], i] for i in range(4)) < 60
    assert max(out["fenwick"]) <= 14 and out["wrong"] == 1


if __name__ == "__main__":
    check(main())
