# Everything Data Structures

[![Deploy](https://github.com/dnakhoa/everything-data-structures/actions/workflows/deploy.yml/badge.svg)](https://github.com/dnakhoa/everything-data-structures/actions/workflows/deploy.yml)
[![Prose: CC BY 4.0](https://img.shields.io/badge/prose-CC%20BY%204.0-blue.svg)](https://creativecommons.org/licenses/by/4.0/)
[![Code: MIT](https://img.shields.io/badge/code-MIT-green.svg)](LICENSE)
[![Chapters](https://img.shields.io/badge/chapters-37-orange.svg)](https://dnakhoa.github.io/everything-data-structures/)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25076884.svg)](https://doi.org/10.5281/zenodo.25076884)

A complete, free book on data structures, from asymptotic analysis and pointer arithmetic all the way to CRDTs, learned indexes, the storage engines behind Spanner and Kafka, and the data structures inside AI systems: vector indexes (HNSW, IVF-PQ, DiskANN), RAG pipelines, knowledge graphs, agent memory, and the KV cache of an LLM inference server.

**📖 Read it online: [dnakhoa.github.io/everything-data-structures](https://dnakhoa.github.io/everything-data-structures/)**

Six volumes · 37 chapters · 4 appendices · ~300,000 words · 304 exercises with worked solutions · Python, C, C++, Java and Go examples.

Written by [Ngoc Anh Khoa Doan](https://github.com/dnakhoa), with the editorial help of Claude.

Also by the author: **[Frontier LLM Engineering](https://github.com/dnakhoa/frontier-llm-engineering)**: a free field guide to how frontier language models are actually built, with exercises and runnable labs.

---

## Why this exists

Most data structure resources stop at red-black trees. This one keeps going, through competitive-programming machinery (link-cut trees, wavelet trees, Mo's algorithm), through research-grade structures (FM-indexes, succinct trees, fractional cascading), and out the other side into system design, where the central claim of Volume V is that **a routing table is a trie, consistent hashing is a hash ring, and a message queue is a persistent FIFO**. Systems are data structures composed at scale.

Volume VI pushes the same claim into AI engineering. **Agent memory, RAG and knowledge graphs are data structures in practice**: a vector database is a layered proximity graph plus a quantization codebook; RAG is an inverted index, a vector index, bitmaps and a top-k heap under a ranking function; a knowledge graph is a triple store with permutation indexes; and an LLM server keeps its KV cache in a page table and its shared prompts in a radix tree. Even the model's weights are a data structure: named arrays behind an offset table, compressed in blocks and patched with low-rank overlays. The vocabulary is new. The structures are the ones this book has been building since Chapter 1.

Every chapter covers the same ground: the idea, the invariants, the operations with complexity analysis, working code, real-world usage, and the historical context of who invented it and why. Every chapter then ends with an exercise set (★ check your understanding, ★★ apply it, ★★★ stretch), each with a folded worked solution and, for the harder ones, a hint.

---

## Problem Guide

Have a problem rather than a topic? The **[Problem Guide](https://dnakhoa.github.io/everything-data-structures/problems/index.html)** answers twenty questions from real systems: UUIDv4 or UUIDv7, B-tree or LSM-tree, why an index is ignored, why `OFFSET` gets slow, which cache eviction policy or rate limiter, how much memory a vector index or KV cache needs, why filtered vector search loses results, how to prevent double booking, and more. Every number comes from a short script in [`labs/`](labs/) that needs only the Python standard library, or for the database pages a throwaway PostgreSQL:

```bash
python3 labs/cache_eviction.py
```

---

## Learning paths

You do not have to read this front to back. Pick the track that matches what you're doing.

### 🌱 Track 1: First course (beginner)

Never studied data structures formally, or want a clean rebuild of the fundamentals.

| # | Chapter | Why it's here |
|---|---------|---------------|
| 1 | [The Philosophy and Mathematics of Data Structures](src/volume-1/ch01-the-philosophy-and-mathematics-of-data-structures.md) | Big-O, amortized analysis, the no-free-lunch tradeoff |
| 2 | [Primitive Types and Memory Organization](src/volume-1/ch02-primitive-types-and-memory-organization.md) | What a pointer actually is |
| 3 | [Arrays](src/volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md) | Contiguous storage, dynamic resizing |
| 4 | [Linked Lists](src/volume-1/ch04-linked-lists-the-art-of-distributed-storage.md) | The other way to store a sequence |
| 5 | [Stacks and Queues](src/volume-1/ch05-stacks-and-queues-ordered-access-patterns.md) | LIFO, FIFO, and what they're for |
| 6 | [Tree Fundamentals and Binary Trees](src/volume-1/ch06-tree-fundamentals-and-binary-trees.md) | Traversals, representations |
| 7 | [Binary Search Trees](src/volume-1/ch07-binary-search-trees.md) | Ordered data, and how it degrades |
| 9 | [Heaps and Priority Queues](src/volume-1/ch09-heaps-and-priority-queues.md) | The workhorse of scheduling |
| 12 | [Hash Tables](src/volume-2/ch12-hash-tables.md) | O(1) average, and the fine print |

Finish with [Appendix A: Complexity Cheat Sheet](src/appendices/appendix-a-complexity-cheat-sheet.md).

### 💼 Track 2: Interview preparation

The structures that actually come up, plus the judgment to pick between them.

Track 1, then:

- [Chapter 8: Self-Balancing Trees](src/volume-1/ch08-self-balancing-trees.md). AVL, red-black, splay, treaps
- [Chapter 11: Graphs](src/volume-2/ch11-graphs-modeling-relationships.md). BFS/DFS, cycle detection, topological sort, strongly connected components, union-find, MST, Dijkstra, Bellman-Ford and Floyd-Warshall
- [Chapter 13: String Data Structures](src/volume-2/ch13-string-data-structures.md). Tries, suffix arrays
- [Chapter 14: Probabilistic Data Structures](src/volume-3/ch14-probabilistic-data-structures.md). Bloom filters come up constantly
- [Chapter 25: Complete Selection Guide](src/volume-4/ch25-complete-selection-guide-and-complexity-reference.md). The decision matrix
- [Appendix B: When to Use What](src/appendices/appendix-b-when-to-use-what.md)

### ⚔️ Track 3: Competitive programming

Assumes you know the fundamentals and want the contest arsenal.

- [Chapter 23: Advanced Competitive Programming Data Structures](src/volume-4/ch23-advanced-competitive-programming-data-structures.md). The big one: segment trees with lazy propagation, Fenwick trees, heavy-light decomposition, link-cut trees, Mo's algorithm, suffix automaton, eertree, wavelet trees, Li Chao trees, sparse tables, Cartesian trees, sqrt decomposition, DSU with rollback
- [Chapter 10: Multiway Search Trees and B-Trees](src/volume-1/ch10-multiway-search-trees-and-b-trees.md)
- [Chapter 21: Algorithm Design Using Data Structures](src/volume-3/ch21-algorithm-design-using-data-structures.md)
- [Chapter 24: Research-Grade Data Structures](src/volume-4/ch24-research-grade-data-structures.md). When you want to go past the standard set

### 🏗️ Track 4: Systems and distributed engineering

For backend, infra, and system-design work.

- [Chapter 10: B-Trees](src/volume-1/ch10-multiway-search-trees-and-b-trees.md). Why every database index is one
- [Chapter 16: External Memory and Cache-Oblivious Structures](src/volume-3/ch16-external-memory-and-cache-oblivious-structures.md)
- [Chapter 17: Persistent Data Structures](src/volume-3/ch17-persistent-data-structures.md)
- [Chapter 18: Concurrent Data Structures](src/volume-3/ch18-concurrent-data-structures.md)
- [Chapter 27: Distributed Data Structures](src/volume-5/ch27-distributed-data-structures.md). DHTs, consistent hashing, CRDTs, consensus, quorums
- [Chapter 28: Network Topology and Routing](src/volume-5/ch28-network-topology-and-routing-data-structures.md)
- [Chapter 29: System Design as Data Structure Composition](src/volume-5/ch29-system-design-as-data-structure-composition.md)
- [Chapter 30: Advanced System Patterns](src/volume-5/ch30-advanced-system-patterns-and-case-studies.md)
- [Chapter 31: Real-World Case Studies](src/volume-5/ch31-real-world-case-studies.md). Spanner, Dynamo, Kafka, Delta Lake, Cloudflare
- [Appendix D: Network and System Design Quick Reference](src/appendices/appendix-d-network-and-system-design-quick-reference.md)


### 🤖 Track 5: AI engineering (RAG, agents, LLM serving)

For engineers building retrieval, agents, or inference infrastructure who want to know what is actually inside the boxes.

- [Chapter 9: Heaps](src/volume-1/ch09-heaps-and-priority-queues.md), [Chapter 12: Hash Tables](src/volume-2/ch12-hash-tables.md) and [Chapter 13: Tries and Radix Trees](src/volume-2/ch13-string-data-structures.md). The parts everything below is made of
- [Chapter 15: Spatial Data Structures](src/volume-3/ch15-spatial-and-geometric-data-structures.md). Why KD-trees fail on embeddings
- [Chapter 16: External Memory and LSM Trees](src/volume-3/ch16-external-memory-and-cache-oblivious-structures.md). How vector databases ingest
- [Chapter 33: Vector Indexes](src/volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). HNSW, IVF, product quantization, DiskANN, filtered search
- [Chapter 34: RAG as Data Structure Composition](src/volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md). BM25, hybrid search, reciprocal rank fusion, reranking
- [Chapter 35: Knowledge Graphs](src/volume-6/ch35-knowledge-graphs-as-data-structures.md). Triple stores, property graphs, GraphRAG
- [Chapter 36: Agent Memory](src/volume-6/ch36-agent-memory-as-data-structures.md). Context windows, episodic logs, summarization as compaction
- [Chapter 37: Inside the Model Server](src/volume-6/ch37-inside-the-model-server.md). BPE, KV cache, PagedAttention, radix-tree prefix caching
- [Chapter 38: The Model Is a Data Structure](src/volume-6/ch38-the-model-is-a-data-structure.md). Checkpoints, weight quantization, LoRA overlays, merging and unlearning

---

## Full contents

### [Volume I: Foundations and Fundamentals](src/volume-1/index.md)

*Part 1: Mathematical Foundations*
1. [The Philosophy and Mathematics of Data Structures](src/volume-1/ch01-the-philosophy-and-mathematics-of-data-structures.md)
2. [Primitive Types and Memory Organization](src/volume-1/ch02-primitive-types-and-memory-organization.md)

*Part 2: Fundamental Linear Structures*

3. [Arrays: The Foundation of Contiguous Storage](src/volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md)
4. [Linked Lists: The Art of Distributed Storage](src/volume-1/ch04-linked-lists-the-art-of-distributed-storage.md)
5. [Stacks and Queues: Ordered Access Patterns](src/volume-1/ch05-stacks-and-queues-ordered-access-patterns.md)

*Part 3: Hierarchical Structures and Trees*

6. [Tree Fundamentals and Binary Trees](src/volume-1/ch06-tree-fundamentals-and-binary-trees.md)
7. [Binary Search Trees](src/volume-1/ch07-binary-search-trees.md)
8. [Self-Balancing Trees](src/volume-1/ch08-self-balancing-trees.md)
9. [Heaps and Priority Queues](src/volume-1/ch09-heaps-and-priority-queues.md)
10. [Multiway Search Trees and B-Trees](src/volume-1/ch10-multiway-search-trees-and-b-trees.md)

### [Volume II: Advanced Structures and Algorithms](src/volume-2/index.md)

11. [Graphs: Modeling Relationships](src/volume-2/ch11-graphs-modeling-relationships.md)
12. [Hash Tables](src/volume-2/ch12-hash-tables.md)
13. [String Data Structures](src/volume-2/ch13-string-data-structures.md)

### [Volume III: Specialized and Modern Structures](src/volume-3/index.md)

14. [Probabilistic Data Structures](src/volume-3/ch14-probabilistic-data-structures.md)
15. [Spatial and Geometric Data Structures](src/volume-3/ch15-spatial-and-geometric-data-structures.md)
16. [External Memory and Cache-Oblivious Structures](src/volume-3/ch16-external-memory-and-cache-oblivious-structures.md)
17. [Persistent Data Structures](src/volume-3/ch17-persistent-data-structures.md)
18. [Concurrent Data Structures](src/volume-3/ch18-concurrent-data-structures.md)
19. [Emerging and Specialized Structures](src/volume-3/ch19-emerging-and-specialized-structures.md)
20. [Data Structure Design Patterns](src/volume-3/ch20-data-structure-design-patterns.md)
21. [Algorithm Design Using Data Structures](src/volume-3/ch21-algorithm-design-using-data-structures.md)
22. [Practical Considerations](src/volume-3/ch22-practical-considerations.md)

### [Volume IV: Competitive Programming and Research-Grade Structures](src/volume-4/index.md)

23. [Advanced Competitive Programming Data Structures](src/volume-4/ch23-advanced-competitive-programming-data-structures.md)
24. [Research-Grade Data Structures](src/volume-4/ch24-research-grade-data-structures.md)
25. [Complete Selection Guide and Complexity Reference](src/volume-4/ch25-complete-selection-guide-and-complexity-reference.md)

### [Volume V: Network and System Design Data Structures](src/volume-5/index.md)

27. [Distributed Data Structures](src/volume-5/ch27-distributed-data-structures.md)
28. [Network Topology and Routing Data Structures](src/volume-5/ch28-network-topology-and-routing-data-structures.md)
29. [System Design as Data Structure Composition](src/volume-5/ch29-system-design-as-data-structure-composition.md)
30. [Advanced System Patterns](src/volume-5/ch30-advanced-system-patterns-and-case-studies.md)
31. [Real-World Case Studies](src/volume-5/ch31-real-world-case-studies.md)
32. [Synthesis and Future Directions](src/volume-5/ch32-synthesis-and-future-directions.md)

### [Volume VI: AI Systems as Data Structure Composition](src/volume-6/index.md)

33. [Vector Indexes: Nearest Neighbor Search at Embedding Scale](src/volume-6/ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)
34. [Retrieval-Augmented Generation as Data Structure Composition](src/volume-6/ch34-retrieval-augmented-generation-as-data-structure-composition.md)
35. [Knowledge Graphs as Data Structures](src/volume-6/ch35-knowledge-graphs-as-data-structures.md)
36. [Agent Memory as Data Structures](src/volume-6/ch36-agent-memory-as-data-structures.md)
37. [Inside the Model Server](src/volume-6/ch37-inside-the-model-server.md)
38. [The Model Is a Data Structure: Weights, Checkpoints, and Quantization](src/volume-6/ch38-the-model-is-a-data-structure.md)

Chapters are numbered 1 to 38 with no Chapter 26: an early draft's Chapter 26 was folded into the appendices, and the numbers were kept stable so links do not break.

### Appendices

- [A. Complexity Cheat Sheet](src/appendices/appendix-a-complexity-cheat-sheet.md)
- [B. When to Use What](src/appendices/appendix-b-when-to-use-what.md)
- [C. Glossary](src/appendices/appendix-c-glossary.md)
- [D. Network and System Design Quick Reference](src/appendices/appendix-d-network-and-system-design-quick-reference.md)
- [Bibliography](src/appendices/bibliography.md)

---

## Building locally

The site is [mdBook](https://rust-lang.github.io/mdBook/). To preview with live reload:

```bash
cargo install mdbook && mdbook serve --open
```

Every chapter is also plain Markdown, so you can read the whole course on GitHub without building anything.

## Contributing

Corrections, clarifications, and better examples are welcome. Open an issue or a pull request; each page on the site has an "edit this page" link that takes you straight to the right file.

## Citing

The book is archived on Zenodo under the DOI [10.5281/zenodo.25076884](https://doi.org/10.5281/zenodo.25076884). That DOI always resolves to the latest edition, and each release also gets a DOI of its own. GitHub's "Cite this repository" button gives the same citation in APA and BibTeX.

> Doan, N. A. K. (2026). *Everything Data Structures*. Zenodo. https://doi.org/10.5281/zenodo.25076884

```bibtex
@book{doan_everything_data_structures,
  author    = {Doan, Ngoc Anh Khoa},
  title     = {Everything Data Structures},
  year      = {2026},
  publisher = {Zenodo},
  doi       = {10.5281/zenodo.25076884},
  url       = {https://dnakhoa.github.io/everything-data-structures/}
}
```

## Privacy

The website counts visits with [GoatCounter](https://www.goatcounter.com/), which sets no cookies and collects no personal data. It records which page was read and which site linked to it.

## License

Prose is licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); code samples are [MIT](LICENSE). Use it in your class, your study group, or your blog. Just credit the source.
