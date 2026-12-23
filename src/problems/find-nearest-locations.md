# How Do I Find the Nearest Locations Quickly?

**Short answer:** if your data is in PostgreSQL, use PostGIS with a GiST index and `ORDER BY location <-> point LIMIT k`, which returns the true nearest rows. For fast-moving points held in memory, such as drivers, use a grid of cells (geohash, H3 or S2) and always search the neighbouring cells too. Searching only the point's own geohash cell returned the wrong nearest driver 22% of the time in the test below.

| Structure | Finds the true k nearest | Updates | Use it for |
|---|---|---|---|
| R-tree (PostGIS GiST) | Yes | Moderate | Stored places, polygons, mixed queries |
| Grid of cells in a hash map | Yes, if you widen the search correctly | Very cheap | Moving points, dispatch, matchmaking |
| Redis `GEOSEARCH` | Yes, within a radius or box | Cheap | A simple shared service |
| k-d tree | Yes | Poor; rebuild instead | Static points in memory |
| Linear scan | Yes | None needed | Up to tens of thousands of points |

## Measured: the geohash boundary problem

5,000 drivers in a 20 km square, 2,000 queries for the 5 nearest:

| Cell size | Cells searched | Nearest is wrong | Recall@5 | Points checked |
|---|---|---|---|---|
| Precision 5 (about 4 × 5 km here) | Own cell | 4.8% | 92.2% | 227 |
| Precision 5 | Own + 8 neighbours | 0.0% | 100.0% | 1,703 |
| Precision 6 (about 1.0 × 0.6 km) | Own cell | 21.6% | 61.3% | 7 |
| Precision 6 | Own + 8 neighbours | 0.0% | 100.0% | 67 |
| Precision 7 (about 120 × 150 m) | Own cell | 80.3% | 4.7% | 0.2 |
| Precision 7 | Own + 8 neighbours | 16.9% | 40.5% | 2 |

Two separate mistakes show up here:

- **Ignoring neighbours.** Someone standing near the edge of a cell is closer to drivers next door than to drivers on the far side of their own. Two points a metre apart can share no geohash prefix at all.
- **Cells too small for the density.** At precision 7 even nine cells often hold too few drivers. Choose a size that puts several times k points in the nine cells: here precision 6, with 67.

Reproduce it with [`labs/geohash_neighbors.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/geohash_neighbors.py).

## A search that is always correct

Search outward in rings of cells. Stop when the k-th best distance so far is no greater than the distance to the nearest unsearched ring, because nothing outside can then be closer:

```python
import heapq, math
from collections import defaultdict

class Grid:
    """Points in metres on a local flat projection, fine within a city."""
    def __init__(self, cell):
        self.cell, self.cells, self.where = cell, defaultdict(dict), {}

    def _at(self, x, y):
        return math.floor(x / self.cell), math.floor(y / self.cell)

    def move(self, name, x, y):
        old, new = self.where.get(name), self._at(x, y)
        if old is not None and old != new:
            del self.cells[old][name]
        self.where[name] = new
        self.cells[new][name] = (x, y)

    def nearest(self, x, y, k, max_rings=50):
        cx, cy = self._at(x, y)
        found = []
        for r in range(max_rings + 1):
            for i in range(cx - r, cx + r + 1):
                step = 1 if abs(i - cx) == r else 2 * r          # only the outline of the square
                for j in range(cy - r, cy + r + 1, step):
                    for name, (px, py) in self.cells.get((i, j), {}).items():
                        found.append((math.hypot(px - x, py - y), name))
            found = heapq.nsmallest(k, found)
            edge = min(x - (cx - r) * self.cell, (cx + r + 1) * self.cell - x,
                       y - (cy - r) * self.cell, (cy + r + 1) * self.cell - y)
            if len(found) == k and found[-1][0] <= edge:
                break
        return found
```

## In PostGIS

```sql
CREATE INDEX ON place USING gist (location);

SELECT id, location <-> ST_MakePoint(174.76, -36.85)::geography AS metres
FROM place
ORDER BY metres
LIMIT 5;
```

The `<->` operator in `ORDER BY` walks the index in distance order, so there is no radius to guess. `ORDER BY ST_Distance(...)` gives the same rows but computes every distance first.

## Geohash, H3 or S2?

- **Geohash** cells are rectangles that narrow towards the poles. A prefix search works in any database with string keys, which is its main advantage.
- **H3** uses hexagons, whose six neighbours all sit at the same distance. That suits heat maps, pricing zones and counts by area. Parent cells only approximately contain their children.
- **S2** cells nest exactly and cover the sphere evenly, which suits indexing regions by sets of cells.

All three only narrow the candidates. Compute the real distance at the end, and remember that straight-line distance is not travel time: rank the final few with a routing engine if roads matter.

## Sources and further reading

- [PostGIS nearest-neighbour operator](https://postgis.net/docs/geometry_distance_knn.html), [Redis `GEOSEARCH`](https://redis.io/docs/latest/commands/geosearch/) and the [H3 documentation](https://h3geo.org/docs/)
- [Chapter 15](../volume-3/ch15-spatial-and-geometric-data-structures.md), for quadtrees, k-d trees and R-trees
- Related, for embeddings rather than places: [filtered vector search](filtered-vector-search-too-few-results.md)

*Facts checked December 2026.*
