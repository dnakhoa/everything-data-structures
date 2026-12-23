# How Do I Store a Tree or Hierarchy in SQL?

**Short answer:** start with an adjacency list, a `parent_id` column with an index, and read subtrees with a recursive query. It writes one row for every insert or move, and every major database supports recursive queries. Move to a materialized path when you read whole subtrees or breadcrumbs constantly. Use a closure table when you need fast ancestor checks in both directions, for example for permissions. Avoid nested sets unless the tree almost never changes.

| Model | Read a subtree | Read ancestors | Insert a leaf | Move a subtree |
|---|---|---|---|---|
| Adjacency list | Recursive query | Recursive query | 1 row | 1 row |
| Materialized path | Prefix range scan | Split the path | 1 row | Every row in the subtree |
| Closure table | One indexed join | One indexed join | One row per ancestor | Subtree size × ancestors, twice |
| Nested sets | One range scan | Range condition | Up to half the table or more | A large part of the table |

## Measured: rows written

A tree of 10,000 nodes, moving a subtree of 100 nodes:

| Model | Rows stored | Insert a leaf | Move the subtree |
|---|---|---|---|
| **Bushy tree, mean depth 10** | | | |
| Adjacency list | 10,000 | 1 | 1 |
| Materialized path | 10,000 | 1 | 100 |
| Closure table | 107,362 | 16 | 2,100 |
| Nested sets | 10,000 | 5,884 | 3,049 |
| **Deep tree, mean depth 246** | | | |
| Adjacency list | 10,000 | 1 | 1 |
| Materialized path | 10,000 | 1 | 100 |
| Closure table | 2,465,184 | 499 | 68,700 |
| Nested sets | 10,000 | 4,594 | 3,742 |

Depth decides whether a closure table is reasonable. It stores one row for every ancestor of every node, so its size is roughly nodes × average depth: ten times the tree for an organization chart, and 246 times for a deep comment thread. Nested sets renumber everything to the right of the change, so an insert near the front rewrites most of the table, and every writer waits for it.

Reproduce it with [`labs/tree_in_sql.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/tree_in_sql.py), which runs all four models in SQLite.

## Adjacency list

```sql
CREATE TABLE category (
    id        bigint PRIMARY KEY,
    parent_id bigint REFERENCES category(id),
    name      text NOT NULL
);
CREATE INDEX ON category (parent_id);        -- without this, each level is a full scan

-- Everything under category 42
WITH RECURSIVE sub AS (
    SELECT id, parent_id, name, 0 AS depth FROM category WHERE id = 42
    UNION ALL
    SELECT c.id, c.parent_id, c.name, sub.depth + 1
    FROM category c JOIN sub ON c.parent_id = sub.id
)
SELECT * FROM sub;
```

The database does one index lookup per node, so a subtree of a few thousand rows returns quickly. **Guard against cycles:** nothing here stops someone making a node its own grandparent, and then the query never ends. PostgreSQL 14 and later can add `CYCLE id SET is_cycle USING path`; elsewhere, limit the depth. Before a move, check that the new parent is not inside the subtree being moved.

## Materialized path

Store each node's ancestry as text, `/1/42/97/`, and a subtree becomes a prefix search:

```sql
SELECT * FROM category WHERE path LIKE '/1/42/%';
```

For the index to serve that query in PostgreSQL, create it with `text_pattern_ops` or use the "C" collation. Keep the trailing slash, or `/1/4` will also match `/1/42`. PostgreSQL's `ltree` type packages this model with its own operators and GiST index.

## Closure table

```sql
CREATE TABLE category_tree (
    ancestor   bigint NOT NULL,
    descendant bigint NOT NULL,
    depth      int    NOT NULL,
    PRIMARY KEY (ancestor, descendant)
);
CREATE INDEX ON category_tree (descendant);

-- Add node 98 under node 42: copy 42's ancestors, plus the node itself
INSERT INTO category_tree
SELECT ancestor, 98, depth + 1 FROM category_tree WHERE descendant = 42
UNION ALL SELECT 98, 98, 0;
```

Keep `parent_id` as the source of truth and treat the closure table as an index you can rebuild.

## Sources and further reading

- [PostgreSQL recursive queries](https://www.postgresql.org/docs/current/queries-with.html) and [`ltree`](https://www.postgresql.org/docs/current/ltree.html)
- Joe Celko, *Trees and Hierarchies in SQL for Smarties*, for nested sets
- [Chapter 6](../volume-1/ch06-tree-fundamentals-and-binary-trees.md) for tree representations in memory, and [Chapter 35](../volume-6/ch35-knowledge-graphs-as-data-structures.md) when the hierarchy is really a graph
- Related: [How do I store a drag-and-drop order?](store-drag-and-drop-order.md)

*Facts and versions checked December 2026.*
