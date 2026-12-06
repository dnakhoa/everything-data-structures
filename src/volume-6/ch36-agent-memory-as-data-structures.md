# Chapter 36: Agent Memory as Data Structures

## 36.1 A Cache Hierarchy with a Model as the Access Function

A language model has no memory between calls. Everything it "knows" about a conversation, a user, or a task is whatever text sits in its context window for that call. An agent that appears to remember last week's conversation is running ordinary software that decided which stored text to put back into the window.

That makes "agent memory" an engineering problem with a familiar shape. There is a small, fast, expensive tier (the context window, where every token costs compute on every call), and larger, slower, cheaper tiers behind it (logs, key-value stores, vector indexes, files). Deciding what moves between tiers is caching, and each tier is a structure from earlier in this book. The one new element is the **access function**: the model itself decides, by emitting text or tool calls, what to read and what to write, and it consumes what is retrieved as text rather than as typed records.

```
Tier                     Structure                      Cost to read
---------------------    ---------------------------    -----------------------
Context window           Bounded buffer (deque)         Paid on every call
Working memory           Stack / queue / small map      Lives inside the window
Episodic memory          Append-only log                Retrieval, then window
Semantic memory          Vector index + KV + graph      Retrieval, then window
Procedural memory        Files keyed by name            Loaded on demand
```

This is the memory hierarchy of [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md) with tokens in place of bytes. The rest of the chapter takes each tier and names its structure, its costs, and how it fails.

## 36.2 The Context Window as a Bounded Buffer

The context window is a buffer with a hard capacity measured in tokens. A conversation grows by appending turns, and when it would overflow, something must leave. The simplest policy is first in, first out: drop the oldest turns. The structure is a deque ([Chapter 5](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md)) of turns with a running token count, plus a **pinned prefix** (system instructions) that is never evicted.

```python
from collections import deque


def tokens(text):
    """Rough token estimate: about 4 characters per token for English."""
    return len(text) // 4 + 1


class ContextWindow:
    """Bounded buffer of turns under a token budget. The pinned prefix stays."""

    def __init__(self, budget, pinned):
        self.budget = budget
        self.pinned = pinned               # system instructions, always first
        self.turns = deque()
        self.used = tokens(pinned)
        self.evicted = []                  # handed on to the episodic log

    def append(self, turn):                # amortized O(1): each turn leaves once
        self.turns.append(turn)
        self.used += tokens(turn)
        while self.used > self.budget and len(self.turns) > 1:
            old = self.turns.popleft()
            self.used -= tokens(old)
            self.evicted.append(old)

    def render(self):                      # O(total text)
        return "\n".join([self.pinned, *self.turns])


ctx = ContextWindow(budget=40, pinned="You are a helpful assistant.")
for i in range(6):
    ctx.append(f"turn {i}: " + "words " * 5)
print(len(ctx.turns), "turns kept,", ctx.used, "tokens,",
      len(ctx.evicted), "evicted")       # 3 turns kept, 38 tokens, 3 evicted
```

Two details matter in practice. First, evicted turns should not be discarded. They go to the episodic log (Section 36.4), and often to a summarizer (Section 36.7), so the eviction is a demotion to a slower tier rather than a loss. Second, FIFO is the wrong policy when the oldest content is the most important: the user's original request, stated in turn one, is exactly what a long task must not forget. Real systems therefore pin more than the system prompt (the task statement, key constraints) and evict from the middle, which turns the plain deque into a buffer with protected regions at both ends.

The budget is also not only a capacity limit. Each token in the window costs compute on every call, and models tend to use information in a very long context less reliably than information in a short one, especially when it sits in the middle (Liu et al., "Lost in the Middle", TACL 2024). A smaller, better-chosen window is often both cheaper and more accurate than a full one.

## 36.3 Working Memory: Scratchpads, Stacks, and Todo Lists

Within a single task, agents keep structured state in the window: a scratchpad of intermediate results, a plan, a list of steps. These are the oldest structures in the book.

- A **todo list** processed in order is a queue. Adding discovered subtasks to the end and taking the next from the front is breadth-first; pushing subtasks to the front is depth-first.
- **Nested subgoals** ("to fix the test I must first understand the fixture, which needs the config") form a stack. Finishing a subgoal pops back to its parent, exactly like a call stack, and an agent that loses the stack loses track of why it was doing the current step.
- A **scratchpad** of named intermediate values is a small map.

These live inside the context window, so they compete for the same token budget. The common design keeps them compact and rewrites them in place (the current todo list, not the history of every edit to it), which is the difference between storing a structure and storing its change log.

## 36.4 Episodic Memory as an Append-Only Event Log

Episodic memory is the record of what happened: messages, tool calls, results, observations, each with a timestamp. Its natural structure is an **append-only log**, the same structure as a Kafka partition or an event-sourced store ([Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md), [Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md)).

The log's properties carry over directly. Appends are O(1) and sequential. Records are immutable, so the log is a reliable history even when derived views are wrong. Any derived state (a user profile, a summary, a vector index over past messages) can be rebuilt by replaying the log, which matters when the summarizer or embedding model changes. Reading by time range is a binary search on timestamps; reading by content needs a secondary index, usually a vector index over the records, which is where episodic memory meets semantic memory.

The log grows without bound, and nobody wants to replay a year of conversation into a context window. That pressure is what compaction (Section 36.7) and retrieval scoring (Section 36.8) exist to relieve.

## 36.5 Semantic Memory: Vectors, Facts, and Graphs

Semantic memory is what the agent knows, independent of when it learned it: "the user prefers Python," "the billing service is idempotent by order ID." Three structures are used, often together.

- A **vector index** over memory texts ([Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)) answers "what do I know that is related to this?" It is good at fuzzy recall and bad at exactness: it will return the memory most similar to the question, which may be an outdated version of the fact.
- A **key-value store** of facts (`user.language = "Python"`) answers exact lookups in O(1) and makes updates unambiguous: there is one slot per key. It requires deciding the keys in advance or having the model choose them consistently, which it does not always do.
- A **knowledge graph** ([Chapter 35](ch35-knowledge-graphs-as-data-structures.md)) stores facts as typed relationships between entities, supporting multi-hop questions ("which of the user's projects depend on the service that failed?") and temporal validity.

This is a retrieval-augmented generation system ([Chapter 34](ch34-retrieval-augmented-generation-as-data-structure-composition.md)) whose corpus is written by the agent itself, which adds a write path RAG over a fixed corpus does not have: deciding what is worth storing, in what form, and what it replaces.

## 36.6 Procedural Memory: Instructions Loaded by Key

Procedural memory is how to do things: a deployment runbook, a coding style guide, the steps for filing an expense report. In current systems it is usually plain files of instructions, each with a name and a short description, loaded into the context when a task calls for it.

As a data structure this is a **map from key to document**, with lookup by name or by matching the task against descriptions. The design point is that procedures are large and rarely all needed at once, so only the descriptions are kept resident and the bodies are loaded on demand. That is the two-level index of Section 36.11.

## 36.7 Summarization and Reflection as Compaction

An LSM tree ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md), [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md)) writes new data to a small in-memory level and periodically **compacts** older levels: merges sorted runs into larger, fewer runs further down. Agent memory systems do the same thing with text.

```
LSM tree                         Agent memory
------------------------------   -----------------------------------------
Memtable (recent, in memory)     Recent turns in the context window
L0 runs (flushed, raw)           Raw episodic log
L1, L2 (merged, larger, older)   Session summaries, then long-term profile
Compaction                       Summarization and reflection
Tombstone                        Deletion marker that must reach every level
```

**Summarization** merges a span of raw turns into a shorter text. **Reflection** goes a level up: periodically, the agent reads a batch of memories and writes higher-level conclusions ("Maria is organizing an event and I have agreed to help") back into the store, with pointers to the memories they were drawn from. Over time this builds a tree over the log, raw events at the leaves and abstractions above.

The analogy is useful for its differences as much as its similarities. **LSM compaction is lossless**: merging two runs keeps the newest value for every key and discards only superseded versions, and the result is exactly determined. **Summarization is lossy and nondeterministic**: details are dropped by judgment, the same input can produce different summaries, and errors compound when summaries are summarized again. Two disciplines follow. Keep the raw log, so any summary can be regenerated. And record **lineage** (which source records each summary was built from), because without it neither correction nor deletion can find every place a fact has spread.

## 36.8 Retrieval Scoring: The Memory Stream

When the store holds thousands of memories and the window has room for a dozen, something must rank them. The Generative Agents work (Park et al., UIST 2023) gave a scoring rule that has become a common reference point. Each memory in the **memory stream** (an append-only log of observations and reflections) is scored on three components:

- **Recency**: exponential decay in the time since the memory was last accessed. The paper used a decay factor of 0.995 per simulated hour.
- **Importance**: a score from 1 to 10 assigned by the model when the memory is written ("brushed teeth" low, "got engaged" high).
- **Relevance**: cosine similarity between the memory's embedding and the query's.

Each component is min-max normalized to [0, 1] across the candidates, and the score is their weighted sum (the paper weighted all three equally). The top-k memories go into the context. Selecting the top k of n is a heap problem ([Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md)):

```python
import heapq
import math
from dataclasses import dataclass


@dataclass
class Memory:
    text: str
    importance: float            # 1..10, rated once by the model at write time
    embedding: list
    created: float               # hours
    last_access: float           # hours; retrieval refreshes it


def cosine(a, b):
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def minmax(xs):
    lo, hi = min(xs), max(xs)
    return [(x - lo) / (hi - lo) if hi > lo else 0.0 for x in xs]


class MemoryStream:
    def __init__(self, decay=0.995):
        self.log = []                # append-only, in time order
        self.decay = decay           # recency multiplier per hour

    def add(self, text, importance, embedding, now):          # O(1)
        self.log.append(Memory(text, importance, embedding, now, now))

    def retrieve(self, query, now, k=3, weights=(1.0, 1.0, 1.0)):
        """Score n memories in O(n*d), select top k with a heap in O(n log k)."""
        if not self.log:
            return []
        rec = minmax([self.decay ** (now - m.last_access) for m in self.log])
        imp = minmax([m.importance for m in self.log])
        rel = minmax([cosine(query, m.embedding) for m in self.log])
        wr, wi, wv = weights
        scores = [wr * a + wi * b + wv * c for a, b, c in zip(rec, imp, rel)]
        top = heapq.nlargest(k, range(len(self.log)), key=scores.__getitem__)
        for i in top:
            self.log[i].last_access = now       # being recalled keeps it fresh
        return [(round(scores[i], 2), self.log[i].text) for i in top]


stream = MemoryStream()
stream.add("Had coffee with Maria at the cafe", 3, [0.9, 0.1, 0.0], now=0)
stream.add("Maria is planning a party on Friday", 8, [0.7, 0.6, 0.1], now=5)
stream.add("Watered the plants", 1, [0.0, 0.1, 0.9], now=20)
stream.add("Agreed to help Maria decorate", 7, [0.6, 0.7, 0.2], now=30)
for score, text in stream.retrieve(query=[0.6, 0.8, 0.0], now=48, k=2):
    print(score, text)
# 2.86 Agreed to help Maria decorate
# 2.15 Maria is planning a party on Friday
```

The heap saves only the sort; scoring is still a linear pass over every memory. At scale, systems first fetch candidates from a vector index by relevance alone, then rescore those with recency and importance. That is fast but changes the semantics: a memory that is important and recent but phrased differently from the query never reaches the rescoring step. A common fix is to union the vector candidates with the most recent few records and the highest-importance few, both cheap to keep (a deque and a small heap), before rescoring.

Note also that refreshing `last_access` on retrieval makes recency behave like LRU: memories that keep being recalled stay warm. This is a feedback loop, and a memory that is retrieved for the wrong reason keeps getting retrieved.

## 36.9 Virtual Context: Paging Between Context and Storage

MemGPT (Packer et al., 2023) made the operating-system analogy explicit in its title, "Towards LLMs as Operating Systems." It splits memory into **main context**, the analogue of RAM, and **external context**, the analogue of disk:

- Main context holds the system instructions, a writable **working context** (key facts the agent keeps about the user and task), and a FIFO queue of recent messages.
- External context holds **recall storage** (the full message history, searchable) and **archival storage** (an indexed store of arbitrary text).

The model moves data between tiers by calling functions: search recall storage, insert into archival storage, edit the working context. When the message queue approaches the context limit, the system warns the model so it can save what matters, and on overflow it evicts older messages from the queue, folding them into a recursive summary that stays in main context while the originals remain in recall storage.

This is virtual memory with two changes. The pages are text, not fixed-size blocks. And the page-replacement policy is partly delegated to the model, which decides what to write out and what to fetch back by issuing calls. An OS pager has a fixed, cheap policy; the model's policy is flexible and costs a model call per decision. When it works, the agent behaves as if its context were unbounded; when the model fails to save something before eviction, that information is retrievable only if a later search happens to find it.

## 36.10 Forgetting as Eviction, and Deletion as Tombstones

A memory store that never forgets grows without bound and fills retrieval results with stale material. Forgetting is an eviction policy, and the policies are the cache policies of [Chapter 12](../volume-2/ch12-hash-tables.md) and [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md):

| Policy | Evicts | Structure | Weakness for memory |
|---|---|---|---|
| LRU | Least recently used | Hash map + linked list | Forgets important but rarely needed facts |
| LFU | Least frequently used | Hash map + frequency buckets | Old popular memories never leave |
| TTL | Older than a fixed age | Timestamp-ordered queue | Ignores importance entirely |
| Importance-weighted | Lowest importance times recency | Heap on a decayed score | Importance is a model judgment, and can be wrong |

The common choice is importance-weighted decay, which is the memory-stream score of Section 36.8 used for eviction instead of retrieval. Eviction here usually means demotion (out of the vector index or the summary, still in the raw log), not destruction.

**Deletion is different, and harder.** When a user asks the agent to forget something, or a legal right to erasure applies, the fact must be gone from every tier: the raw log, every summary and reflection built from it, the vector index, the key-value store, any graph edges, and every cache. Two structural problems arise.

First, append-only structures do not delete in place. The standard answer, used by LSM trees and by the open-addressing hash table of Chapter 12, is a **tombstone**: a marker record saying "this key is deleted," which hides older versions at read time and is physically removed only when compaction rewrites the data. For memory, a tombstone in the log must cause every derived view to drop the record, and the physical purge must actually happen within whatever deadline applies.

Second, derived data spreads the fact. If a deleted memory contributed to a summary, the summary still contains it. Only lineage (Section 36.7) makes this tractable: with it, deletion finds every summary built from the record and regenerates each one without it. Without lineage, the honest options are regenerating all summaries from the remaining log, or not being able to guarantee deletion. This is a design decision that has to be made before the first summary is written.

## 36.11 File-Based Memory: A Two-Level Index with a Budget

A simple pattern has become common in agent tools: memory as plain files on disk. One **index file** is loaded into the context at the start of every session. It lists topics, each with a one-line description and the name of a per-topic file. The topic files are loaded only when the current task matches their description.

Structurally this is a **two-level index**, the same shape as a B-tree whose root is always in memory ([Chapter 10](../volume-1/ch10-multiway-search-trees-and-b-trees.md)). The root (the index file) is small and hot, read on every session. The leaves (topic files) are large and cold, read only when a lookup leads to them. And the root has a **size budget**: because it is paid for in every session's context, it must stay small, which means descriptions must be short and topics must be merged or split as they grow, like a B-tree node that must fit in a page.

```python
INDEX = """\
- user_profile.md: role, preferred language, time zone
- project_billing.md: billing service decisions and known bugs
- style_guide.md: writing rules for commit messages and docs
- deploy_runbook.md: how to deploy and roll back the billing service
"""

FILES = {                                         # stands in for the disk
    "user_profile.md": "Prefers Python. Time zone UTC+10.",
    "project_billing.md": "Invoices are idempotent by order ID. " * 20,
    "style_guide.md": "Short sentences. No jargon.",
    "deploy_runbook.md": "Roll back by flipping the router to blue. " * 15,
}


def load_memory(query, budget_chars):
    """The index (root) always loads; topic files (leaves) load on demand.
    Ranking is O(L*w + L log L) for L index lines; loading is O(bytes)."""
    words = set(query.lower().split())
    ranked = []
    for line in INDEX.splitlines():
        name, _, description = line[2:].partition(": ")
        overlap = len(words & set(description.replace(",", "").lower().split()))
        if overlap:
            ranked.append((overlap, name))
    context, used = [INDEX], len(INDEX)
    for _, name in sorted(ranked, reverse=True):  # best match first
        body = FILES[name]
        if used + len(body) > budget_chars:
            context.append(f"[{name} not loaded: over budget]")
            continue
        context.append(body)
        used += len(body)
    return context


for part in load_memory("roll back the billing service", budget_chars=1200)[1:]:
    print(part[:44])
# the runbook loads first; the billing notes do not fit and are skipped
```

The matching here is word overlap for brevity; in practice the model reads the index and decides which files to open, which is more accurate and costs nothing extra because the index is already in its context. The failure modes are those of any index: a description that does not mention what the file actually contains makes the file unreachable, and an index that grows past its budget crowds out the task it was meant to help.

## 36.12 Conflicting and Stale Memories

People change jobs and move cities. The store will eventually hold "the user lives in Sydney" from March and "the user moved to Melbourne" from June, and a vector search for "where does the user live?" may return either, since both are equally similar to the query.

Overwriting the old fact in place fixes retrieval and destroys history, and it is unsafe when the new memory is the mistaken one. The better structure is the one from [Chapter 17](../volume-3/ch17-persistent-data-structures.md): **records are immutable, and updates create new versions**. Each fact carries a timestamp, and a new version records which earlier version it supersedes. Reads ask for the newest version that has not been superseded; audits and corrections can still see the whole chain. With a valid-time interval as well (when the fact was true, not just when it was written), this is the bitemporal model of [Chapter 35](ch35-knowledge-graphs-as-data-structures.md).

Detecting the conflict is the hard part, because the two memories do not share a key. A key-value design detects it for free (both write `user.city`). A pure vector design does not, so systems check at write time: retrieve the most similar existing memories and ask the model whether the new one updates, contradicts, or duplicates any of them. That is a model call per write, which is the price of not having keys.

## 36.13 Shared Memory Across Agents

When several agents share a memory store (a planner and several workers, say), memory becomes a concurrency problem, with every hazard from [Chapter 18](../volume-3/ch18-concurrent-data-structures.md). Two agents read the shared todo list, both claim the same item, both do it. Two agents read the user profile, each adds a fact, and the second write overwrites the first: a lost update.

The remedies are the standard ones:

- **Single writer.** One agent owns each structure; others send it requests. Simple, and it serializes all writes through one place.
- **Append-only log with a fold.** Agents only append events; the shared state is computed by replaying the log in order. Appends never conflict, and the log's order is the serialization.
- **Atomic claims.** A compare-and-swap or a lease on each todo item, so exactly one agent takes it.
- **CRDTs** ([Chapter 27](../volume-5/ch27-distributed-data-structures.md)) when agents run apart and merge later. A grow-only or observed-remove set of facts merges without coordination. A last-writer-wins register for a field like `user.city` also merges, but by silently discarding one of two concurrent writes, which is acceptable for a preference and dangerous for a fact that both agents had good reason to record.

## 36.14 The Design Table

| Memory type | Structure | Read cost | Write cost | Typical failure |
|---|---|---|---|---|
| Context window | Deque with pinned regions | Paid every call, in tokens | O(1) append, evicts oldest | Evicts the original task |
| Working memory | Stack, queue, small map in context | Free once in context | Rewrite in place | Loses the subgoal stack, repeats work |
| Episodic | Append-only log, timestamp-ordered | O(log n) by time; needs an index by content | O(1) append | Unbounded growth |
| Semantic (vector) | ANN index over memory texts | Sublinear, approximate | Embedding per write | Returns a stale but similar fact |
| Semantic (facts) | Key-value map | O(1) exact | O(1), overwrites | Inconsistent keys, lost history |
| Semantic (graph) | Knowledge graph with indexes | Pattern and traversal costs | Extraction plus entity resolution | Extraction errors, duplicate entities |
| Procedural | Files keyed by name and description | Load on demand | Edit a file | Unreachable file, oversized index |
| Summaries | Lossy compaction levels with lineage | Small, in context | Model call per merge | Compounding errors, undeletable facts |

## 36.15 Historical Context

The vocabulary of agent memory borrows from cognitive psychology. Atkinson and Shiffrin's 1968 multi-store model divided human memory into a sensory register, a short-term store, and a long-term store; Tulving distinguished episodic from semantic memory in 1972; Baddeley and Hitch proposed their model of working memory in 1974. The borrowing is loose and should be read as naming, not as a claim of mechanism. Human recall is reconstructive and changes memories as it retrieves them, and nothing in the human brain resembles a vector index or an append-only log. The terms are convenient labels for tiers of a software system.

The software ideas are older and more exact. Virtual memory, which moves pages between a small fast store and a large slow one so that programs see a bigger address space than they have, dates to the Atlas computer at Manchester in the early 1960s. Peter Denning's 1968 working-set model described which pages a program needs resident at a time, which is the question every context-window policy is answering. Logs, LSM compaction, tombstones, LRU caches, and heaps all appear in earlier chapters of this book.

The recent work is the application of those ideas to language models. Park and colleagues' Generative Agents (UIST 2023) introduced the memory stream with recency, importance, and relevance scoring, together with reflection. Packer and colleagues' MemGPT (2023) cast context management as operating-system paging, with the model calling functions to move data between tiers. What is new is the access function: a model that reads and writes memory through text. The structures it reads and writes are not new at all.

## Exercises

Difficulty: ★ check your understanding · ★★ apply it · ★★★ stretch.

**36.1 ★ Trace the context window.** Create `ContextWindow(budget=30, pinned="System: be brief.")` from §36.2 and append four turns: `"a" * 20`, `"b" * 36`, `"c" * 28`, `"d" * 44`. (a) What do the turns cost under `tokens()`, and what are `turns`, `used` and `evicted` at the end? (b) Turn a was the user's task statement. Suppose it is moved into the pinned prefix instead, and treat token costs as additive. Replay the remaining three appends.

<details>
<summary>Solution</summary>

(a) `tokens(text)` is `len(text) // 4 + 1`. The pinned string has 17 characters, so it costs 5. The turns cost 6, 10, 8 and 12.

| Append | used after append | Evictions | used after |
|--------|-------------------|-----------|------------|
| a (6) | 11 | none | 11 |
| b (10) | 21 | none | 21 |
| c (8) | 29 | none | 29 |
| d (12) | 41 | a (35), then b (25) | 25 |

Final: `turns` = [c, d], `used` = 25, `evicted` = [a, b]. The task statement was the first thing to go.

(b) The pinned cost becomes 5 + 6 = 11. Appending b gives 21 and c gives 29. Appending d gives 41, so b is evicted (31) and then c (23). Final: `turns` = [d], `used` = 23, `evicted` = [b, c]. The task survives, but the window now holds only one recent turn: pinning is paid for out of the budget for everything else.

</details>

**36.2 ★ Score the memory stream.** A `MemoryStream` (decay 0.995 per hour, equal weights) holds three memories, and the time is now = 100 hours. m1 has importance 2, was last accessed at hour 99, and has cosine 0.9 with the query. m2 has importance 9, last access 40, cosine 0.5. m3 has importance 5, last access 90, cosine 0.2. (a) Compute each normalized component and the total scores. Which two memories does `retrieve(k=2)` return? (b) Remove m1 and score m2 and m3 again. What happened to m3's recency?

<details>
<summary>Hint</summary>

0.995¹⁰ ≈ 0.9511 and 0.995⁶⁰ ≈ 0.7403. Min-max normalization maps the smallest value in the candidate set to 0 and the largest to 1.

</details>

<details>
<summary>Solution</summary>

(a) Raw recency is 0.995^(hours since access): m1 0.995¹ = 0.9950, m2 0.995⁶⁰ = 0.7403, m3 0.995¹⁰ = 0.9511.

| | Recency | Importance | Relevance | Score |
|---|---------|------------|-----------|-------|
| m1 | (0.9950 − 0.7403) / 0.2547 = 1.000 | (2 − 2) / 7 = 0.000 | (0.9 − 0.2) / 0.7 = 1.000 | **2.00** |
| m2 | 0.000 | 1.000 | 0.3 / 0.7 = 0.429 | **1.43** |
| m3 | 0.2108 / 0.2547 = 0.828 | 3 / 7 = 0.429 | 0.000 | **1.26** |

`retrieve` returns **m1 (2.00) and m2 (1.43)**, and sets both of their `last_access` to 100.

(b) With only two candidates, each component is 1 for the larger value and 0 for the smaller. m2 gets recency 0, importance 1 and relevance 1, for **2.0**. m3 gets 1, 0 and 0, for **1.0**. m3's recency jumped from 0.83 to 1.0 although nothing about m3 changed. Min-max scores are relative to the candidate set, so the same memory scores differently depending on what it is compared with. This matters when candidates come from a vector index, as in Exercise 36.5.

</details>

**36.3 ★ Which tier answers it?** For each request, name the memory structure from §36.4 to §36.6 that should answer it, and the operation it performs: (a) "What time zone is the user in?" (b) "What did we try last Tuesday when the deploy failed?" (c) "Which of the user's services depend on the billing service?" (d) "Have I seen anything before that relates to rate limiting?" (e) "How do we roll back a release?"

<details>
<summary>Solution</summary>

(a) **Key-value fact store**, an exact lookup of `user.timezone` in O(1). A vector search could return an outdated time zone.

(b) **Episodic log**: binary-search the timestamps for last Tuesday, then filter or vector-search within that range.

(c) **Knowledge graph**: a multi-hop traversal along typed `depends_on` edges. Similarity search cannot follow an edge twice.

(d) **Vector index** over memory texts, the fuzzy recall it is good at.

(e) **Procedural memory**: match the task against file descriptions in the index, then load the runbook's body on demand.

</details>

**36.4 ★★ Lossless merge, lossy summary.** An LSM-style fact store has two runs. The newer run holds {city: Melbourne (June), lang: Python (May), team: TOMBSTONE (July)}. The older run holds {city: Sydney (March), team: Payments (February), lang: Go (January)}. (a) What does a compaction into the bottom level produce? (b) A summarizer, given the raw events, produced "Lives in Melbourne, writes Python, works on the Payments team." Which LSM guarantee did it fail to keep, and what record would let you find and fix every summary with the same mistake?

<details>
<summary>Solution</summary>

(a) For each key the newest version wins: city = Melbourne and lang = Python. The team tombstone hides Payments, and because this is the bottom level, nothing older can resurface, so the tombstone itself is dropped too. Result: **{city: Melbourne, lang: Python}**. It is fully determined, and anyone running the merge gets the same answer.

(b) It broke **deletion semantics**: a tombstoned fact came back, because the summarizer merges by judgment, not by rule. It may have weighed the older event above the deletion, or it may have run before the deletion arrived. The fix is **lineage**: each summary records the IDs of the events it was built from. A reverse index from event ID to summaries then finds every summary that used the "team: Payments" event, and each one is regenerated without it.

</details>

**36.5 ★★ The candidate set changes the answer.** At scale, retrieval first takes the top 50 memories by vector relevance and only then rescores them with recency and importance. A memory "The deadline moved to Friday" was written an hour ago with importance 10, but it ranks 400th by relevance for the query "What should I work on today?" (a) Can it be retrieved? (b) Design a candidate set that fixes this, with the structure for each part and its cost per write.

<details>
<summary>Solution</summary>

(a) **No.** It never enters the top 50, so its recency and importance are never looked at. The fast path silently changed the scoring rule from "best combined score" to "best combined score among the most similar."

(b) Union three cheap sources, then rescore the union:

- the top 50 by relevance, from the vector index (the existing ANN query);
- the 20 most recent memories, from a **deque** capped at 20 (`append`, with the oldest falling off), O(1) per write;
- the 20 most important memories, from a **min-heap** of size 20 keyed by importance. A new memory replaces the root if it beats it, O(log 20) per write.

That is at most 90 candidates, so rescoring costs 90 similarity computations. The deadline memory now enters through both the recency deque and the importance heap. If importance also decays, the heap needs periodic rebuilding, because stored keys go stale.

</details>

**36.6 ★★ Two agents, one profile.** Two agents both read the user profile {city: Sydney, lang: Python} at version 7. Agent A writes back the whole document with city = Melbourne. Agent B then writes back the whole document with lang = Rust. (a) What does the store hold afterwards? (b) Show how compare-and-swap on the version number fixes it. (c) Would per-field last-writer-wins registers (a map CRDT) fix it? What if both agents had changed city?

<details>
<summary>Solution</summary>

(a) {city: Sydney, lang: Rust}. B's write was based on version 7, so it put back the old city. A's update is **lost**.

(b) Each write says "replace version 7 with version 8". A's write succeeds and the store moves to version 8. B's write says "replace version 7", finds version 8, and fails. B re-reads {Melbourne, Python} at version 8, applies lang = Rust, and writes version 9: **{Melbourne, Rust}**.

(c) **Yes** for this case: each field is its own register, A's change touches only city and B's only lang, and the merge keeps both. If both changed city concurrently, last-writer-wins keeps one value by timestamp and silently drops the other. That is acceptable for a preference but not for a fact both agents had evidence for; there, keep both values (a multi-value register) and resolve the conflict explicitly.

</details>

**36.7 ★★★ The cost of forgetting.** An agent's memory has a raw log of 1 million events, 5,000 session summaries (each built from about 200 events), 250 weekly profiles (each built from about 20 session summaries), and one long-term profile built from all the weekly ones. A user asks the agent to forget one event. (a) Without lineage, what must be regenerated, and how many model calls does that take? (b) With lineage, what is the minimum, and what is the structure that finds it? (c) The fact had actually been repeated in three events in three different weeks. What is the worst case now, and how do you avoid regenerating anything twice?

<details>
<summary>Solution</summary>

(a) Without lineage you cannot tell which summaries used the event, so to guarantee deletion you regenerate everything derived: 5,000 + 250 + 1 = **5,251 model calls**. Alternatively you give up on the guarantee.

(b) With lineage, each derived record stores its sources, and a **reverse index** (source ID to the derived records that used it) turns the derivations into a DAG you can walk upward. The event feeds one session summary, which feeds one weekly profile, which feeds the long-term profile: **3 calls**. You also tombstone the event in the log and the vector index, and re-embed the regenerated summaries.

(c) Three events feed three session summaries in three different weeks, so three weekly profiles, and one long-term profile: at most 3 + 3 + 1 = **7 calls**. Walk the DAG with BFS and a visited set ([Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md)), and regenerate level by level (all affected sessions, then weeklies, then the long-term profile), so the shared long-term profile is regenerated once, after all its inputs are fixed, not three times.

</details>

---

## Where this connects

- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). The memory hierarchy and the LSM compaction that summarization imitates
- [Chapter 5: Stacks and Queues](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md). The deque behind the context window and the stacks and queues of working memory
- [Chapter 9: Heaps and Priority Queues](../volume-1/ch09-heaps-and-priority-queues.md). Top-k retrieval and importance-weighted eviction
- [Chapter 29: System Design as Data Structure Composition](../volume-5/ch29-system-design-as-data-structure-composition.md). Kafka's log, LSM storage engines, and cache eviction
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). Immutable, versioned records for conflicting and stale memories
- [Chapter 18: Concurrent Data Structures](../volume-3/ch18-concurrent-data-structures.md) and [Chapter 27: Distributed Data Structures](../volume-5/ch27-distributed-data-structures.md). Shared memory across agents, and CRDTs for merging it
- [Chapter 33: Vector Indexes](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). The index behind semantic recall
- [Chapter 34: Retrieval-Augmented Generation as Data Structure Composition](ch34-retrieval-augmented-generation-as-data-structure-composition.md). Retrieval over a corpus the agent writes itself
- [Chapter 35: Knowledge Graphs as Data Structures](ch35-knowledge-graphs-as-data-structures.md). Graph-shaped semantic memory and bitemporal facts
- [Chapter 37: Inside the Model Server](ch37-inside-the-model-server.md). Where the context window's token cost is actually paid
