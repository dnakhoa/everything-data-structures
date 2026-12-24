# How Do I Make LIKE '%term%' Fast?

**Short answer:** use a trigram index. An ordinary B-tree is sorted by how a string *starts*, so it cannot help when the term may be anywhere. A trigram index stores every run of three characters and looks up the ones in your term. In PostgreSQL that is a GIN index with `gin_trgm_ops`, and your `LIKE` query stays as it is. It needs a term of at least three characters, and it makes writes much more expensive. If you are matching whole words, full-text search is smaller and better.

| You search for | Use | PostgreSQL |
|---|---|---|
| Text anywhere, `'%term%'` | Trigram index | `gin (title gin_trgm_ops)` |
| Start of the text, `'term%'` | B-tree | `(title text_pattern_ops)` |
| End of the text, `'%term'` | B-tree on the reversed text | `(reverse(title) text_pattern_ops)` |
| Whole words, in any order | Full-text search | `gin (to_tsvector('simple', title))` |
| Misspelled words | Trigram similarity | The same trigram index, with `%` |
| One or two characters | A prefix search, or another filter first | Trigrams cannot help |

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX ON product USING gin (title gin_trgm_ops);

SELECT * FROM product WHERE title LIKE '%term%';
SELECT * FROM product WHERE title ILIKE '%TERM%';     -- any case, same index
```

## Measured: pages read

300,000 synthetic titles of 4 to 10 words in PostgreSQL 18, in a table of 3,816 pages:

| Index | Index size (pages) | 2 letters | 3 letters | 5 letters | 8 letters |
|---|---|---|---|---|---|
| None | | 3,758 | 3,758 | 3,758 | 3,758 |
| B-tree | 3,249 | 3,758 | 3,758 | 3,758 | 3,758 |
| Trigram, GIN | 4,351 | 3,758 | 3,768 | 1,537 | 199 |
| Trigram, GiST | ~11,200 | 3,758 | 3,758 | ~11,000 | ~9,000 |
| *Rows matching* | | *137,536* | *30,582* | *1,862* | *137* |

- **Two letters contain no trigram**, so the index is not used at all.
- **Three letters are one trigram.** The index finds the right rows, but here a tenth of the table matched, and they were on nearly every page.
- **From five letters on it pays.** Each further letter adds a trigram and narrows the result.
- **GiST was worse than having no index** for this job. It earns its place when you sort by similarity, `ORDER BY title <-> 'term'`, which GIN cannot do. Its figures are rounded because PostgreSQL makes some random choices while building one.

Titles are short, so the whole table is only about 30 MB. The wider your rows, the larger the saving, because a scan reads all of every row.

## What it costs to write

Every insert adds one index entry per distinct trigram. Pages touched for each inserted row, including reading it:

| Index | Pages per row |
|---|---|
| None | 2 |
| B-tree | 7 |
| Trigram, GiST | 5 |
| Trigram, GIN | 279 |

PostgreSQL softens this by default. With `fastupdate` on, new entries go to a pending list and are merged in bulk, but every search has to read that list until it is merged. We switched it off to show the full cost. For a large import, create the index afterwards.

Reproduce both tables with [`labs/substring_search.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/substring_search.py).

## How it works

A trigram index is an inverted index from three-character pieces to rows. Rows that contain every piece are only *candidates*, because the pieces may be in the wrong places, so each is checked against the real term:

```python
from collections import defaultdict

class TrigramIndex:
    def __init__(self):
        self.rows, self.posting = {}, defaultdict(set)

    @staticmethod
    def pieces(text):
        return {text[i:i + 3] for i in range(len(text) - 2)}

    def add(self, row_id, text):
        self.rows[row_id] = text
        for piece in self.pieces(text):
            self.posting[piece].add(row_id)

    def search(self, term):
        pieces = self.pieces(term)
        if not pieces:                                    # under 3 characters: check every row
            candidates = self.rows
        else:
            lists = sorted((self.posting.get(p, set()) for p in pieces), key=len)
            candidates = set.intersection(*lists)         # start from the rarest piece
        return {r for r in candidates if term in self.rows[r]}
```

`abcd` has the pieces `abc` and `bcd`. The text `bcd abc` has both without containing `abcd`, which is why the last line is needed.

## Other databases

- **SQLite:** an FTS5 table with `tokenize = 'trigram'` serves `LIKE` and `GLOB` from the index.
- **MySQL:** a `FULLTEXT` index `WITH PARSER ngram` splits text into pieces of two characters by default. Query it with `MATCH ... AGAINST`, not `LIKE`.
- **Elasticsearch and OpenSearch:** the `wildcard` field type is built for this.

## When a trigram index is the wrong tool

- **People type words, not fragments.** Full-text search understands word boundaries, and can handle plurals and ranking. In this test its index was a quarter of the size, 1,191 pages, and it read 139 pages to find the same 137 rows.
- **Autocomplete.** Suggestions usually match the *start*, so a B-tree with `text_pattern_ops` is enough: 19 pages here. For ranked suggestions, use [a trie](../volume-2/ch13-string-data-structures.md).
- **Meaning rather than spelling.** "Cheap laptop" will not find "budget notebook". That takes [vector search](filtered-vector-search-too-few-results.md).

## Sources and further reading

- PostgreSQL: [`pg_trgm`](https://www.postgresql.org/docs/current/pgtrgm.html) and [GIN indexes](https://www.postgresql.org/docs/current/gin.html)
- [SQLite FTS5](https://www.sqlite.org/fts5.html), with the trigram tokenizer, and [MySQL's ngram parser](https://dev.mysql.com/doc/refman/8.4/en/fulltext-search-ngram.html)
- Russ Cox, [Regular Expression Matching with a Trigram Index](https://swtch.com/~rsc/regexp/regexp4.html), on how Google Code Search used the same idea
- [Chapter 13](../volume-2/ch13-string-data-structures.md), for tries and suffix structures
- Related: [Why isn't my database using my index?](why-is-my-index-not-used.md)

*Facts and versions checked December 2026.*
