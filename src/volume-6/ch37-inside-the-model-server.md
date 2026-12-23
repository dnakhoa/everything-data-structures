# Chapter 37: Inside the Model Server: The Data Structures of LLM Inference

## 37.1 The Shape of the Problem

To a server, a large language model is a function called over and over: give it the tokens so far, get back a score for every possible next token, pick one, append it, repeat. Vendor kernels handle the matrix multiplications. What the builders of a model server actually design is the bookkeeping around them: how text becomes integers, where each conversation's intermediate state lives, which requests run together, and how the next token is chosen. Each of those is a data structure from earlier in this book.

Two phases dominate. **Prefill** runs the whole prompt through the model in one pass and is compute-bound, because thousands of tokens are processed in parallel. **Decode** then produces one token per forward pass. Each decode step reads every weight and all of the sequence's cached state to produce a few bytes of output, so decode is limited by memory bandwidth, not arithmetic. The remedy is to batch many sequences into each step, so one read of the weights serves all of them. Batch size is the main lever for throughput, and, as Section 37.4 shows, what caps it is memory for cached state.

| Stage | Structure | Key operation | Cost |
|-------|-----------|---------------|------|
| Tokenizer | Hash map of merge ranks, vocabulary array | Encode n bytes | O(n²) simple, O(n log n) with a heap |
| Embedding | Dense V × d array | Look up a token | O(d) |
| KV cache | Append-only arrays in fixed-size blocks | Append, read all | O(1), O(t) |
| Block manager | Free list, block tables, refcounts | Allocate, fork | O(1), O(blocks) |
| Prefix cache | Radix tree over token IDs | Longest cached prefix | O(prefix length) |
| Scheduler | Queues under a memory budget | Admit, preempt | O(1), O(log n) with priorities |
| Sampler | Heap | Top-k, top-p | O(V log k) |
| Constrained decoding | Automaton plus state-to-mask index | Allowed tokens | O(1) lookup, O(V) to apply |
| Speculative decoding | Token tree plus ancestor mask | Verify candidates | One forward pass |
| Mixture of experts | Top-k per token, bucketed dispatch | Route T tokens | O(T·E) |

## 37.2 Tokenization: A Ranked Merge Table

Models see integer token IDs from a fixed vocabulary, typically tens of thousands to a few hundred thousand entries. The dominant way to build that vocabulary is **byte-pair encoding** (BPE). Philip Gage described BPE in 1994 as a compression algorithm: repeatedly replace the most frequent pair of adjacent bytes with a byte value unused in the data. Sennrich, Haddow, and Birch (ACL 2016) repurposed it for neural machine translation: start from characters, repeatedly merge the most frequent adjacent pair of symbols into a new symbol, and stop after a fixed number of merges. Frequent words become single tokens, and rare words are spelled from reusable pieces.

Training yields an ordered list of merges. At inference time the list becomes a **hash map from pair to rank** ([Chapter 12](../volume-2/ch12-hash-tables.md)). Encoding is greedy: split the input into base symbols, find the adjacent pair with the lowest rank, merge every occurrence, and repeat until no adjacent pair is in the table. Order matters; applying the same merges in another order can produce segmentations the model never saw in training.

**Byte-level fallback.** If the base symbols are the 256 byte values rather than Unicode characters, every input can be encoded, including any script, emoji, or invalid UTF-8, because every byte is already a token. GPT-2 (Radford et al., 2019) popularised byte-level BPE, and it is now the common design.

The **vocabulary** is a bidirectional map: a hash map from token bytes to ID for encoding, and an array indexed by ID for decoding ([Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md)). One subtlety: a token can end in the middle of a multi-byte UTF-8 character, so a server streaming text must buffer bytes until they form complete characters.

```python
# A ranked merge table, as training would produce it. Lower rank merges first.
MERGES = [(b"l", b"o"), (b"lo", b"w"), (b"e", b"r"), (b"e", b"s"), (b"es", b"t"),
          (b"n", b"e"), (b"ne", b"w"), (b"low", b"est"), (b"new", b"est")]
RANKS = {pair: rank for rank, pair in enumerate(MERGES)}     # hash map: pair -> rank

def build_vocab(ranks):
    """Bidirectional map: dict bytes -> id, list id -> bytes. 256 byte tokens first."""
    id_to_token = [bytes([i]) for i in range(256)]
    token_to_id = {t: i for i, t in enumerate(id_to_token)}
    for a, b in sorted(ranks, key=ranks.get):
        if a + b not in token_to_id:
            token_to_id[a + b] = len(id_to_token)
            id_to_token.append(a + b)
    return token_to_id, id_to_token

def merge(seq, pair):
    """Replace every adjacent occurrence of pair with one symbol. O(n)."""
    out, i = [], 0
    while i < len(seq):
        if i + 1 < len(seq) and (seq[i], seq[i + 1]) == pair:
            out.append(seq[i] + seq[i + 1])
            i += 2
        else:
            out.append(seq[i])
            i += 1
    return out

def encode(text, ranks, token_to_id):
    """Greedy BPE: merge the lowest-ranked adjacent pair until none is in the table."""
    seq = [bytes([b]) for b in text.encode("utf-8")]   # byte level: nothing is unknown
    while len(seq) > 1:
        pair = min(zip(seq, seq[1:]), key=lambda p: ranks.get(p, float("inf")))
        if pair not in ranks:
            break
        seq = merge(seq, pair)
    return [token_to_id[t] for t in seq]

def decode(ids, id_to_token):
    """One array lookup per token, then UTF-8 decoding. O(len(ids))."""
    return b"".join(id_to_token[i] for i in ids).decode("utf-8", errors="replace")

token_to_id, id_to_token = build_vocab(RANKS)
for text in ["lowest newest", "lower", "Zürich"]:   # "Zürich" falls back to 7 byte tokens
    ids = encode(text, RANKS, token_to_id)
    print(ids, [id_to_token[i] for i in ids], decode(ids, id_to_token))
```

Each round of `encode` scans n symbols with O(1) average hash lookups, and there can be n − 1 rounds, so a chunk costs O(n²). Production tokenizers keep n small by **pre-tokenizing**: a regular expression splits text into words, numbers, and punctuation, and BPE runs on each piece. They reach O(n log n) by keeping candidate pairs in a heap keyed by rank ([Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md)) and symbols in a doubly linked list ([Chapter 4](../volume-1/ch04-linked-lists-the-art-of-distributed-storage.md)), so each merge touches only its neighbours. Since words recur constantly, memoizing chunk-to-IDs in a hash map also pays.

**Where tries come in.** Two parts of tokenization are prefix problems, not pair problems. **Special tokens** (end-of-text, chat-role markers) must be recognised as single units before BPE runs. Finding every occurrence of any string from a fixed set in one pass is multi-pattern search, the Aho-Corasick automaton of [Chapter 13](../volume-2/ch13-string-data-structures.md). And **WordPiece**, the tokenizer family used by BERT, segments each word by greedy longest match: emit the longest vocabulary entry that prefixes the remaining text, then continue. A trie answers longest prefix match in time proportional to the match, instead of probing a hash map once per candidate length. Song et al. (EMNLP 2021) showed that adding Aho-Corasick-style failure links to that trie makes WordPiece tokenization linear in the input length. Chapter 13 covers both structures; only the alphabet changes here.

## 37.3 The Embedding Table

The model's first layer is the simplest structure in this chapter: a dense array with one row per token ID and d columns. Lookup is row indexing, O(1) to locate and O(d) to read. With a 128,256-entry vocabulary, d = 4,096, and 2-byte values, the table is about 1.05 GB. The token ID is a direct address, which is why vocabularies are contiguous integers from zero and why the tokenizer's ID-to-bytes array must agree with the table row for row. Many models end with a matrix of the same shape (sometimes the same matrix, called weight tying) that maps the final hidden state to one logit per vocabulary entry: the sampler's input in Section 37.8. The 16-bit formats are covered in [Chapter 2](../volume-1/ch02-primitive-types-and-memory-organization.md).

## 37.4 The KV Cache: An Append-Only Array per Layer

Attention lets each new token look back at every earlier token. In every layer, each earlier token is represented by a **key** and a **value** vector per attention head. In a causal model those depend only on earlier tokens, so once computed they never change. The server stores them rather than recomputing them: the **KV cache**.

For each sequence, layer, and key-value head, the KV cache is an **append-only array** of keys and another of values, indexed by position. Decode step t appends one key and one value per layer per head, O(1), then reads all t entries to compute attention, O(t). Nothing is updated in place. The only other operations are discarding a finished sequence and truncating a tail (Section 37.10).

The append is cheap; the memory is not. A worked example, with the assumptions stated so you can substitute your own model (they match the published configuration of Llama 3 8B, an 8-billion-parameter model):

- 32 layers
- 8 key-value heads per layer (grouped-query attention, GQA: 32 query heads share 8 KV heads)
- head dimension 128
- 16-bit values, 2 bytes each
- 8,192-token context

```
KV bytes per token = 2 (key, value) × 32 layers × 8 heads × 128 dims × 2 bytes
                   = 131,072 bytes = 128 KiB
One full sequence  = 8,192 tokens × 128 KiB = 1 GiB (about 1.07 GB)
Weights            = 8 × 10^9 parameters × 2 bytes ≈ 16 GB
```

On an accelerator with 80 GB of memory, the weights leave about 64 GB. Reserve some for activations and workspace, and call it 55 GB for KV: about 51 sequences at full context. The weights are paid once and shared by the whole batch; the KV cache is paid per sequence, in proportion to its length. At 32,768 tokens the same accelerator holds about 12 full-length sequences. Without grouped-query attention (32 KV heads instead of 8), the per-token cost quadruples to 512 KiB and even the 8,192-token batch drops to about 12. This is a large part of why GQA exists, why servers quantize KV caches to 8 bits, and why the next three sections are about using KV memory well. For the same arithmetic on other models, see [How much GPU memory does an LLM KV cache need?](../problems/kv-cache-memory.md)

**Multi-head latent attention.** Grouped-query attention shrinks the cache by sharing heads. DeepSeek-V2 (DeepSeek-AI, 2024) shrinks it by storing something smaller: one compressed **latent vector** per token per layer, from which every head's key and value are derived by learned projections. It is the bargain of Chapter 33's quantized vectors, a short code in place of the full array, except that here the encoder is trained with the model. DeepSeek-V3's published configuration has 61 layers, a 512-value latent, and 64 more values that carry position:

```
MLA bytes per token      = 61 layers × (512 + 64) values × 2 bytes
                         = 70,272 bytes ≈ 69 KiB
Full keys and values     = 61 layers × 2 × 128 heads × 128 dims × 2 bytes
                         ≈ 4.0 MB, about 57 times more
```

A 671-billion-parameter model ends up with a smaller cache per token than the 8-billion-parameter one above.

The naive layout reserves one contiguous array per sequence, sized for the longest output it might produce. Final lengths are unknown in advance, so most of each reservation sits empty, and reservations of different sizes fragment the memory between them: the external fragmentation of every variable-size allocator.

## 37.5 PagedAttention: The KV Cache as Virtual Memory

Kwon et al. (SOSP 2023) recognised this as the problem operating systems solved with paging, and built the vLLM server around the same answer. The KV cache is divided into fixed-size **blocks**, each holding keys and values for B tokens (vLLM's default is 16). A sequence's cache need not be contiguous. Each sequence has a **block table**, an array mapping logical block numbers to physical block numbers, exactly as a page table maps virtual pages to physical frames. Position p lives in physical block `table[p // B]` at slot `p % B`, an O(1) translation, and the PagedAttention kernel reads through that indirection.

<figure>
{{#include ../images/paged-kv-cache.svg}}
<figcaption>Two samples of one prompt share its physical block through their block tables; copy-on-write split the block where they diverged.</figcaption>
</figure>

The rest of the operating-system vocabulary carries over:

- A **free list** of physical blocks, kept as a stack ([Chapter 5](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md)), makes allocation and release O(1). Blocks are claimed one at a time as a sequence grows, so nothing is reserved for tokens not yet generated.
- **Reference counts** let sequences share blocks. When one prompt is sampled several times in parallel, every sample's block table points at the prompt's blocks.
- **Copy-on-write** handles divergence. Before a sequence writes into a block whose count is above one, it gets a private copy. Full blocks are never written again, so only a shared, partly filled last block is ever copied. Beam search is the same mechanism with more churn: beams fork (incrementing counts) and die (decrementing them), and a block returns to the free list at zero. This is the structural sharing of [Chapter 17](../volume-3/ch17-persistent-data-structures.md), applied to GPU memory.

Fixed-size blocks eliminate **external fragmentation**: any free block serves any sequence. What remains is **internal fragmentation**, at most B − 1 unused slots in each sequence's last block, well under 1% for sequences thousands of tokens long. Smaller blocks waste less but lengthen block tables and make the kernel's reads less contiguous, the same page-size trade-off an operating system makes. The paper reports 2 to 4 times the throughput of the systems it compared against at the same latency, mostly from fitting more sequences into each batch.

```python
class BlockAllocator:
    """Paged KV memory: free list, per-sequence block tables, refcounts, copy-on-write."""

    def __init__(self, num_blocks, block_size):
        self.block_size = block_size
        self.free = list(range(num_blocks))   # stack of free physical blocks
        self.refcount = [0] * num_blocks
        self.tables = {}                      # seq_id -> physical block per logical block
        self.lengths = {}                     # seq_id -> tokens stored
        self.copies = []                      # (src, dst) block copies for the GPU to do

    def _alloc(self):                         # O(1)
        if not self.free:
            raise MemoryError("no free KV blocks: the scheduler must preempt")
        block = self.free.pop()
        self.refcount[block] = 1
        return block

    def _release(self, block):                # O(1)
        self.refcount[block] -= 1
        if self.refcount[block] == 0:
            self.free.append(block)

    def add_sequence(self, seq_id):
        self.tables[seq_id], self.lengths[seq_id] = [], 0

    def append_token(self, seq_id):
        """Reserve the slot for one new token; return (physical block, offset). O(1)."""
        table, n = self.tables[seq_id], self.lengths[seq_id]
        offset = n % self.block_size
        if offset == 0:                       # last block full, or none yet: take a new one
            table.append(self._alloc())
        elif self.refcount[table[-1]] > 1:    # about to write a shared block: copy on write
            old = table[-1]
            table[-1] = self._alloc()
            self.copies.append((old, table[-1]))
            self._release(old)
        self.lengths[seq_id] = n + 1
        return table[-1], offset

    def translate(self, seq_id, pos):
        """Logical position -> (physical block, offset), like a page table. O(1)."""
        return self.tables[seq_id][pos // self.block_size], pos % self.block_size

    def fork(self, parent, child):
        """Child shares all of parent's blocks (parallel sampling, beams). O(blocks)."""
        self.tables[child] = list(self.tables[parent])
        self.lengths[child] = self.lengths[parent]
        for block in self.tables[child]:
            self.refcount[block] += 1

    def free_sequence(self, seq_id):          # O(blocks)
        for block in self.tables.pop(seq_id):
            self._release(block)
        del self.lengths[seq_id]

kv = BlockAllocator(num_blocks=8, block_size=4)
kv.add_sequence("A")
for _ in range(7):                            # a 7-token prompt fills 1.75 blocks
    kv.append_token("A")
kv.fork("A", "B")                             # a second sample shares both blocks
kv.append_token("B")                          # first writer to the shared block copies it
kv.append_token("A")                          # A is now sole owner and writes in place
print(kv.tables, kv.copies, kv.translate("B", 5))
kv.free_sequence("A")
print([kv.refcount[b] for b in kv.tables["B"]], sorted(kv.free))
```

Allocate and release are O(1); append is O(1) plus one block copy when copy-on-write fires; translation is one array index; fork and free are O(blocks in the sequence). A real server batches the recorded copies into one GPU operation before the next forward pass.

## 37.6 Prefix Caching: A Radix Tree over Token IDs

Many requests start the same way: the same system prompt, few-shot examples, or tool definitions, or the same chat history resent every turn. Keys and values for a shared prefix are identical across requests, since they depend only on earlier tokens, so **prefix caching** keeps the KV blocks of earlier requests and reuses them.

"What is the longest prefix of this prompt whose KV I already hold?" is longest prefix match, answered by the radix tree of [Chapter 13](../volume-2/ch13-string-data-structures.md) with token IDs as the alphabet. SGLang's **RadixAttention** (Zheng et al., released in 2023, NeurIPS 2024) does exactly this. Each edge holds a run of token IDs and refers to the KV blocks storing them:

```
root
 └── [system prompt: 812 tokens]
      ├── [user A, turn 1 + reply]          ref 0
      │    └── [user A, turn 2]             ref 1  (running)
      └── [few-shot examples]               ref 0
           ├── [question 17]                ref 0  (LRU leaf: evicted first)
           └── [question 18]                ref 2  (two running samples)
```

- **Match**: walk from the root comparing token IDs, O(m) for an m-token match. The new request's block table starts with the matched blocks, and prefill runs only on the rest.
- **Insert**: split the edge where the new tokens diverge and add a child for the remainder, O(length).
- **Protect**: increment the reference count of every node on a running request's path, so its blocks cannot be evicted mid-use.
- **Evict**: when the allocator runs short, remove the least recently used **leaf** with reference count zero and free its blocks. Evicting only leaves keeps the tree prefix-closed; a parent whose last child goes becomes a candidate in turn. The LRU order comes from a heap on last-access time, or the hash map plus linked list of [Chapter 12](../volume-2/ch12-hash-tables.md) and [Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md).

The SGLang paper also schedules with the tree, ordering waiting requests by cached-prefix length so that requests sharing a prefix run while it is resident.

**The hash-chain alternative.** A simpler design hashes each *full* block together with the hash of the block before it, h(i) = hash(h(i − 1), tokens of block i), and keeps a hash map from h(i) to physical block. Lookup walks the prompt block by block until a probe misses. Chaining in the parent hash makes each key identify the whole prefix, not just the block's own tokens. vLLM's automatic prefix caching takes this approach. Sharing happens only at block granularity, so a partly matching block is recomputed, but there is no tree to maintain, each step is one O(1) probe, and the map composes directly with the allocator's reference counts. LRU over unreferenced blocks gives the same eviction behaviour.

## 37.7 Scheduling: Queues Under a Memory Budget

Early serving systems batched per request: run a batch until every sequence finished, then start the next. Short requests waited on the longest while their slots idled. Orca (Yu et al., OSDI 2022) introduced **iteration-level scheduling**, now usually called continuous batching: the scheduler decides before every forward pass, so finished sequences leave and waiting ones join one token at a time.

The scheduler's state is a set of queues ([Chapter 5](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md)), in the shape the vLLM paper describes: **waiting** (arrived, holding no blocks), **running** (holding blocks, in the next step), and **swapped** (preempted, blocks copied to CPU memory). Each iteration the scheduler (1) checks that every running sequence can get a slot for its next token; (2) if the free list cannot cover that, **preempts** running sequences, typically the most recently admitted; and (3) with blocks to spare, resumes swapped sequences, then admits waiting ones whose prompts fit with some headroom. This is **admission control against a KV budget**: the scarce resource is memory blocks, not compute slots.

Preemption is the classic choice between moving data and recomputing it. **Swapping** copies the victim's blocks to host memory and back, paying bandwidth proportional to cache size, one step down the memory hierarchy of [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). **Recomputation** frees the blocks and later reruns prefill over the prompt plus the tokens generated so far, paying compute instead, which wins for short sequences. The vLLM paper implements and compares both. vLLM's current engine kept only recomputation: its V1 rewrite removed swapping to CPU memory. With a prefix cache, part of a recomputation may even hit.

First-in, first-out ignores service-level objectives. With priorities or deadlines (interactive chat versus offline batch work), the waiting queue becomes a **binary heap** keyed by (priority, arrival time), as in [Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md), admission costs O(log n), and the preemption victim becomes the lowest-priority running sequence. Fairness between tenants layers on top as one queue per tenant with weighted round robin across them, a pattern borrowed from packet scheduling.

**Splitting prefill from decode.** The two phases of Section 37.1 want different things. One long prefill in a shared batch delays the next token of every sequence that is decoding beside it. **Disaggregated serving** gives each phase its own pool of accelerators: a prefill worker runs the prompt, hands the finished KV blocks to a decode worker, and moves on. Splitwise (Patel et al., ISCA 2024) and DistServe (Zhong et al., OSDI 2024) proposed the split, and each pool can then be sized and tuned for its own latency target.

In data-structure terms it is a **producer-consumer queue** whose items are block tables, plus a copy of the blocks they point to. The copy is the price. By the arithmetic of Section 37.4, an 8,192-token prompt carries 1 GiB of KV, which takes about 86 ms on a 100 Gb/s link and 21 ms at 400 Gb/s. Short prompts may be cheaper to run in place.

Once blocks travel between machines, they can also be kept somewhere in between. Mooncake (Qin et al., FAST 2025), the serving platform behind the Kimi chatbot, pools the cluster's spare CPU memory and SSDs into one shared KV cache, and its scheduler places requests by where their prefix already lives. That is the prefix cache of Section 37.6 extended down the memory hierarchy of Chapter 16.

**Routing across replicas.** A round-robin load balancer sends the second turn of a conversation to a replica that never saw the first, throwing away the prefix cache. **Prefix-aware routing** hashes a stable prefix of the request, such as its first few blocks of token IDs or a conversation identifier, onto a consistent hash ring ([Chapter 27](../volume-5/ch27-distributed-data-structures.md)), so requests sharing a prefix land together and adding a replica remaps only a fraction of prefixes. Pure affinity makes hot spots when one system prompt dominates; consistent hashing with bounded loads, also in Chapter 27, caps each replica's share and spills the excess to the next replica on the ring, trading some cache hits for balance.

## 37.8 Sampling: Heaps over the Vocabulary

Each step produces V logits, with V commonly between about 32,000 and 256,000. Choosing a token from them is a selection problem.

- **Greedy decoding** is argmax: one O(V) pass, deterministic. It needs no probabilities, because softmax preserves order.
- **Temperature** divides the logits by T before softmax, sharpening (T < 1) or flattening (T > 1) the distribution. O(V).
- **Top-k sampling** (Fan, Lewis, and Dauphin, ACL 2018) keeps the k most likely tokens and samples among them. Selecting the k largest of V is Chapter 9's bounded-heap problem: a size-k min-heap whose minimum is replaced whenever a larger logit arrives. O(V log k) time and O(k) space, against O(V log V) for a full sort.
- **Top-p, or nucleus, sampling** (Holtzman et al., ICLR 2020) keeps the smallest set of tokens whose probability reaches p. It needs descending order only until the running sum crosses p, so when the nucleus fits inside the top k, a top-k cut followed by sorting the survivors, O(V log k + k log k), replaces a full sort.

```python
import heapq, math, random

def sample(logits, temperature=1.0, top_k=50, top_p=0.9, rng=random):
    """Greedy when temperature is 0; otherwise top-k by heap, then top-p within it."""
    if temperature == 0:
        return max(range(len(logits)), key=logits.__getitem__)           # O(V)
    best = heapq.nlargest(top_k, range(len(logits)), key=logits.__getitem__)  # O(V log k)
    top = logits[best[0]]                                    # subtract max: no overflow
    weights = [math.exp((logits[i] - top) / temperature) for i in best]
    total, mass, kept = sum(weights), 0.0, 0
    for w in weights:                                        # best is sorted descending
        mass += w / total
        kept += 1
        if mass >= top_p:
            break
    return rng.choices(best[:kept], weights=weights[:kept])[0]

rng = random.Random(0)
logits = [rng.gauss(0, 3) for _ in range(32000)]
print(sample(logits, temperature=0), sample(logits, temperature=0.8, rng=rng))
```

This applies top-p within the top-k survivors, a common way to combine the two. On a GPU, thousands of threads select in parallel with sorting and radix-selection algorithms rather than a binary heap; the heap is the sequential statement of the same bound.

## 37.9 Constrained Decoding: An Automaton Indexed by State

Agents need output a program can parse: JSON matching a schema, a typed function call, a date in a fixed format. Constrained decoding guarantees it by setting the logit of every token that would break the format to negative infinity before sampling.

Willard and Louf (2023), the paper behind the Outlines library, made this cheap by turning it into indexing. A regular expression compiles to a deterministic finite automaton (DFA) over characters, and a JSON schema without unbounded recursion can be translated to a regular expression first. Tokens, though, are multi-character strings that do not align with the automaton's transitions. So for every DFA state s, precompute which vocabulary tokens can be consumed in full from s without reaching a dead state, and where each one leads. The result is an **index from automaton state to the set of allowed token IDs**, stored as a bitmask over the vocabulary (Chapter 3's bitsets), plus a transition table keyed by (state, token).

Building the index costs O(states × V × average token length) once per pattern, and it can be cached across requests. Each step is then one lookup for the mask, O(V) to apply it to the logits (fewer machine operations with word-wide bit tricks), and one lookup for the next state. At 128,256 tokens, a dense mask is about 16 KB per state.

```python
DIGITS = set("0123456789")

def step(state, ch):
    """DFA for the regex [0-9]+(\\.[0-9]+)? ; None is the dead state."""
    if state in (0, 1) and ch in DIGITS:
        return 1
    if state == 1 and ch == ".":
        return 2
    if state in (2, 3) and ch in DIGITS:
        return 3
    return None

ACCEPTING = {1, 3}
vocab = ["1", "23", "4.", ".", "0.5", "abc", "7.2.1", ".9", "<eos>"]
EOS = vocab.index("<eos>")

def build_index(num_states):
    """state -> (bitmask of allowed token ids, {token id: next state}).
    O(states * V * token length), once per pattern."""
    index = {}
    for s in range(num_states):
        mask, nxt = 0, {}
        for tid, tok in enumerate(vocab):
            if tid == EOS:
                if s in ACCEPTING:
                    mask |= 1 << tid
                continue
            t = s
            for ch in tok:
                t = step(t, ch)
                if t is None:
                    break
            if t is not None:
                mask |= 1 << tid
                nxt[tid] = t
        index[s] = (mask, nxt)
    return index

index = build_index(4)
for s, (mask, _) in index.items():
    print(s, [vocab[t] for t in range(len(vocab)) if mask >> t & 1])
```

State 0 allows only tokens that start with a digit (`1`, `23`, `4.`, `0.5`); state 1, after some digits, adds `.`, `.9`, and end-of-sequence; state 2, just after the point, allows only digits; `7.2.1` and `abc` are never allowed. At each step the server masks the logits with `index[state][0]`, samples, and moves to `index[state][1][token]`.

Regular languages cannot describe arbitrary nesting, such as JSON with a recursive schema. Grammar-based constrained decoding uses a context-free grammar instead, whose recognizer needs a stack (a pushdown automaton); llama.cpp's GBNF grammars are one widely used implementation. Because the stack is part of the state, the full state-to-mask table cannot be precomputed the same way, and fast grammar masking is an active area of work.

## 37.10 Speculative Decoding and Token Trees

Because decode is memory-bound, a forward pass over a few tokens costs about the same as a pass over one. Speculative decoding (Leviathan, Kalman, and Matias, ICML 2023; independently, Chen et al., 2023) exploits this. A small **draft** model proposes the next γ tokens; the large **target** model scores all γ in one forward pass. Draft tokens are checked left to right: a token x that the draft proposed with probability q(x), and the target gives probability p(x), is accepted with probability min(1, p(x)/q(x)). At the first rejection a replacement is sampled from the normalised residual max(0, p − q) and the rest of the draft is discarded; if all γ pass, the target's pass yields one extra token. Both papers show the output distribution is exactly the target's, so the speedup costs no quality and depends only on how often the draft agrees.

The data-structure consequence lands on the KV cache. Speculative tokens are appended during verification, and the rejected suffix must go. Because the cache is append-only, removal is **truncation**: reset the length and return any emptied blocks to the free list.

**Token trees.** A single draft wastes most of the verification pass when an early token is wrong. SpecInfer (Miao et al., ASPLOS 2024) proposes many candidate continuations and merges them into a **token tree**, a trie in which candidates with a common beginning share nodes. The tree is flattened into one sequence and verified in one forward pass with a **tree attention mask**: token i may attend to token j only if j is i or an ancestor of i, plus the committed context every node sees. Each root-to-leaf path is scored as if run alone, and the server keeps the longest accepted path. Building the mask from a parent array (a tree representation from [Chapter 6](../volume-1/ch06-tree-fundamentals-and-binary-trees.md)) takes one walk up the ancestors per node:

```python
def tree_attention_mask(parent):
    """parent[i] is node i's parent, or -1 if it hangs off the committed context.
    mask[i][j] is True when i may attend to j. O(n * depth) time, O(n^2) space."""
    n = len(parent)
    mask = [[False] * n for _ in range(n)]
    for i in range(n):
        j = i
        while j != -1:
            mask[i][j] = True
            j = parent[j]
    return mask

# Candidates "the cat", "the dog" and "a cat", merged into one tree:
tokens = ["the", "cat", "dog", "a", "cat"]
for tok, row in zip(tokens, tree_attention_mask([-1, 0, 0, -1, 3])):
    print(f"{tok:>4}", "".join("x" if allowed else "." for allowed in row))
```

"dog" sees "the" but not its sibling "cat", and the second "cat" sees only "a": three candidate paths verified in one pass.

## 37.11 Mixture-of-Experts Routing: Top-k and a Dispatch Table

A mixture-of-experts (MoE) layer replaces one large feed-forward block with E smaller **experts** and a **router** that sends each token to only k of them (Shazeer et al., ICLR 2017). Mixtral 8x7B, for example, routes each token to 2 of 8 experts. Parameters grow with E; compute per token grows only with k. For a batch of T tokens, routing is three data-structure steps:

1. **Top-k per token.** The router scores all E experts for each token and keeps the k best. E is small (from 8 to a few hundred), so this is a short scan or a tiny heap, O(E log k) per token.
2. **Dispatch table.** Group tokens by expert, so each expert runs one dense matrix multiplication over its tokens instead of a scattered gather. This is a **counting sort** by expert ID: count tokens per expert, prefix-sum the counts into offsets, scatter token indices into place, O(T·k + E). Read in reverse, the same table returns expert outputs to token order, weighted by the router's scores. When experts live on different devices, this step becomes an all-to-all exchange.
3. **Capacity limits.** Each expert gets a fixed capacity per batch, C = capacity factor × T·k / E, so buffers have static sizes and one popular expert cannot stall the batch. Each bucket is a **bounded queue**: once full, further tokens overflow and are dropped from that expert (passing through the residual connection unchanged) or rerouted to their next choice. The Switch Transformer paper (Fedus, Zoph, and Shazeer, JMLR 2022) made the capacity factor a central knob: too low drops tokens, too high wastes memory and compute on padding. Dropless designs such as MegaBlocks (Gale et al., MLSys 2023) let expert batches vary in size instead, paying in kernel complexity.

Training adds a load-balancing loss to keep the queues roughly even; at serving time the router is fixed, and imbalance shows up as dropped tokens or a slow expert.

## 37.12 Historical Context

None of these structures is new. Paging and page tables come from the Atlas computer at Manchester in the early 1960s. Donald Morrison published PATRICIA, the radix tree, in 1968, and Aho and Corasick their automaton in 1975. Stephen Kleene characterised regular languages in the 1950s, and Ken Thompson compiled regular expressions into automata for text search in 1968. J. W. J. Williams introduced the binary heap in 1964. Philip Gage's byte-pair encoding appeared in 1994 as a compression method in a programming magazine, two decades before Sennrich, Haddow, and Birch (ACL 2016) made it a subword vocabulary for translation.

What is new is the bottleneck. LLM inference spends most of its time waiting on accelerator memory, and much of the serving work of the early 2020s consisted of recognising which old structure fitted each part of that wait. Orca (Yu et al., OSDI 2022) brought iteration-level scheduling; vLLM (Kwon et al., SOSP 2023) brought paging; SGLang (Zheng et al., NeurIPS 2024) brought the radix tree; Outlines (Willard and Louf, 2023) brought automata indexed by state; Leviathan, Kalman, and Matias (ICML 2023) and Chen et al. (2023) brought speculative execution, an idea from processor design, to token generation, and SpecInfer (Miao et al., ASPLOS 2024) extended it to trees. Mixture-of-experts routing (Shazeer et al., ICLR 2017; Fedus, Zoph, and Shazeer, JMLR 2022) is bucketing with bounded queues. It is the pattern Volume V found in distributed systems: when a new system hits a wall, the fix is usually an old structure in a new place.

## 37.13 One Request, Every Structure

Follow one agent request through the stack. An incident-response agent is asked to summarise the open incidents for a payments service and file a ticket. Every structure it touches appeared earlier in this book.

1. **Admission.** The API gateway finds the caller's key in a hash map ([Chapter 12](../volume-2/ch12-hash-tables.md)) and checks its **token bucket** ([Chapter 29](../volume-5/ch29-system-design-as-data-structure-composition.md)).
2. **Memory.** The agent reads its episodic memory, an **append-only event log**, into a context window that behaves as a bounded buffer ([Chapter 36](ch36-agent-memory-as-data-structures.md)); the log has the shape of Kafka's in Chapter 29.
3. **Retrieval.** It queries an **inverted index** scored with BM25 ([Chapter 34](ch34-retrieval-augmented-generation-as-data-structure-composition.md), on the search infrastructure of [Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md)) and an **HNSW graph** over chunk embeddings ([Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)), whose layers descend like the skip list of [Chapter 8](../volume-1/ch08-self-balancing-trees.md). A bounded heap keeps the best fused results ([Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md)). Which services depend on payments comes from a **knowledge graph** ([Chapter 35](ch35-knowledge-graphs-as-data-structures.md), built on [Chapter 11](../volume-2/ch11-graphs-modeling-relationships.md)).
4. **Storage.** Fetching chunk text, the document store checks an LRU cache, then a **Bloom filter** per sorted file ([Chapter 14](../volume-3/ch14-probabilistic-data-structures.md)), before reading the on-disk runs of an LSM tree ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md)).
5. **Routing.** A prefix-aware router hashes the prompt's leading blocks onto a **consistent hash ring** with bounded loads ([Chapter 27](../volume-5/ch27-distributed-data-structures.md)), picking the replica most likely to hold the system prompt's KV.
6. **Tokenization.** A trie-based matcher extracts the chat-role special tokens ([Chapter 13](../volume-2/ch13-string-data-structures.md)); the rest goes through the **merge-rank hash map** and the vocabulary array (Section 37.2).
7. **Prefix cache.** The token IDs walk the **radix tree** (Section 37.6). The system prompt and tool definitions are already cached, their reference counts go up, and only the retrieved text and the question need prefill. Under pressure, unreferenced leaves leave in LRU order.
8. **Scheduling.** The request waits in a **priority queue** ([Chapter 9](../volume-1/ch09-heaps-and-priority-queues.md)) and is admitted at the next iteration once the **free list** ([Chapter 5](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md)) covers its uncached suffix, joining the running batch mid-flight.
9. **Paged KV.** Its **block table** ([Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md), a page table in all but name) begins with the shared prefix blocks and grows a block at a time; a second sample would trigger **copy-on-write** ([Chapter 17](../volume-3/ch17-persistent-data-structures.md)) on one block.
10. **Each decode step.** The **embedding array** is indexed by token ID, every layer appends to the **append-only KV arrays**, MoE layers **counting-sort** tokens into bounded expert queues, and the sampler takes the top k logits with a **heap**.
11. **Structured output.** The tool call must be valid JSON, so logits are masked through the **automaton's state-to-bitmask index** (Section 37.9). If the server speculates, candidates arrive as a **token tree** with an ancestor mask ([Chapter 6](../volume-1/ch06-tree-fundamentals-and-binary-trees.md)), and rejected tokens are truncated from the KV arrays.
12. **Back out.** IDs become bytes through the vocabulary array, with a buffer for partial UTF-8 characters ([Chapter 2](../volume-1/ch02-primitive-types-and-memory-organization.md)). The tool runs, and its result is appended to the agent's log and embedded into the vector index for the next request.

Count what one request touched: hash maps, arrays, bitsets, stacks, queues, heaps, linked lists, tries, radix trees, automata, graphs, skip-list layers, Bloom filters, LSM trees, a hash ring, copy-on-write sharing, and an append-only log. The model weights are the only component that did not come from an earlier chapter, and even they sit in dense arrays addressed by integer offsets; [Chapter 38](ch38-the-model-is-a-data-structure.md) argues that they are a data structure too. The rest of the AI stack is the thirty-five chapters before this one, composed. Volume V made that claim about system design, and it holds at the newest layer of computing for the same reason: a system's cost is set by how it stores, finds, and moves data, and those are the problems data structures exist to solve.

## Exercises

Difficulty: ★ check your understanding · ★★ apply it · ★★★ stretch.

**37.1 ★ Size the KV cache.** A model has 80 layers, 8 key-value heads per layer, head dimension 128, and 16-bit values. After the weights are loaded, 16 GiB of accelerator memory is left for KV. (a) What is the KV cost per token, and per 8,192-token sequence? (b) How many full-length sequences fit? (c) How many fit if the KV cache is quantized to 8 bits? (d) With paging (16-token blocks) and an average real length of 1,500 tokens, how many sequences fit at 16 bits?

<details>
<summary>Solution</summary>

(a) 2 (key, value) × 80 × 8 × 128 × 2 bytes = 327,680 bytes = **320 KiB per token**. An 8,192-token sequence costs 8,192 × 320 KiB = **2.5 GiB**.

(b) 16 / 2.5 = 6.4, so **6** sequences. Reserving full-length contiguous space gives this number no matter how short the sequences really are.

(c) 160 KiB per token and 1.25 GiB per sequence: 16 / 1.25 = 12.8, so **12** sequences.

(d) 1,500 tokens need ⌈1,500 / 16⌉ = 94 blocks, which hold 1,504 tokens: 1,504 × 320 KiB = 481,280 KiB = 470 MiB. Then 16,384 MiB / 470 MiB = 34.9, so **34** sequences, more than five times as many as (b), from the same memory. That is the batch-size gain PagedAttention exists for.

</details>

**37.2 ★ Trace the block allocator.** Using `BlockAllocator(num_blocks=6, block_size=4)` from §37.5 (the free list pops from the end), run: `add_sequence("A")`, six calls to `append_token("A")`, `fork("A", "B")`, `append_token("B")`, `append_token("A")`, then `append_token("B")` twice. (a) Give both block tables, the `copies` list, and the refcounts. (b) What do `translate("A", 5)` and `translate("B", 5)` return? (c) After `free_sequence("A")`, what is the sorted free list?

<details>
<summary>Solution</summary>

(a) Step by step:

- A's tokens 0 to 3 go to block 5 (popped first), and tokens 4 and 5 to block 4. A = [5, 4], with free list [0, 1, 2, 3].
- `fork`: B = [5, 4], and blocks 5 and 4 now have refcount 2.
- B's token 6 goes to offset 2 of block 4, which is shared, so copy-on-write takes block 3 and records `copies = [(4, 3)]`. B = [5, 3], and block 4 drops to refcount 1.
- A's token 6 goes to offset 2 of block 4, now refcount 1, so A writes in place.
- B's token 7 goes to offset 3 of block 3, its own block. B's token 8 is at offset 0, so B takes a new block, 2. B = [5, 3, 2].

Final: A = [5, 4], B = [5, 3, 2], copies = [(4, 3)]. Refcounts: block 5 is 2 (shared prompt), blocks 4, 3 and 2 are 1, and blocks 0 and 1 are free.

(b) Position 5 is logical block 1, offset 1. `translate("A", 5)` = **(4, 1)** and `translate("B", 5)` = **(3, 1)**: the same logical position now lives in two physical blocks, because B copied block 4 before writing.

(c) Freeing A decrements block 5 to 1 (B still uses it) and block 4 to 0, which returns it to the free list: **[0, 1, 4]**. B's blocks all have refcount 1.

</details>

**37.3 ★★ Radix tree insert and eviction.** A prefix cache with one token per page (as in SGLang) receives three requests, which finish in order at times 1, 2 and 3: R1 = [1 2 3 4 5 6], R2 = [1 2 3 4 7 8], R3 = [1 2 9]. (a) Draw the radix tree after all three are inserted, with each node's last-access time. (b) R4 = [1 2 3 4 7 8 10 11] arrives at time 4. How many tokens need prefill, and which nodes are protected while it runs? (c) While R4 runs, the allocator needs 3 free token slots. What is evicted? (d) How much would a block-hash cache with 4-token blocks have shared for R2 and R3?

<details>
<summary>Solution</summary>

(a) R1 creates one edge [1 2 3 4 5 6]. R2 diverges after 4, so that edge is split into [1 2 3 4] with children [5 6] and [7 8]. R3 diverges after 2, so [1 2 3 4] is split again into [1 2], with children [3 4] and [9]:

```
root
 └── [1 2]                 t3
      ├── [3 4]            t2
      │    ├── [5 6]       t1
      │    └── [7 8]       t2
      └── [9]              t3
```

(b) The match covers [1 2], [3 4] and [7 8], 6 tokens, so only **2 tokens** (10 and 11) need prefill. Their KV is inserted as a new child [10 11] under [7 8]. The nodes [1 2], [3 4], [7 8] and [10 11] get their reference counts incremented, so none of them can be evicted while R4 runs.

(c) Only unreferenced **leaves** can go. The leaves are [5 6] (t1), [9] (t3) and [10 11] (referenced). Evict [5 6] first, the least recently used, freeing 2 slots. [3 4] is not a leaf, because [7 8] is still below it. Next evict [9], freeing 1 more slot. Three slots are freed, and the shared prefix [1 2] survives.

(d) Only full blocks are hashed. R2's first block [1 2 3 4] matches R1's, so 4 tokens are shared; its second block [7 8] is partial and cannot be cached or matched. R3 = [1 2 9] has no full block at all, so it shares **nothing**, while the radix tree shared [1 2]. The hash chain trades sharing granularity for simplicity.

</details>

**37.4 ★ The top-k heap's real cost.** Top-k sampling selects k = 50 from V = 128,256 logits. (a) Compare the worst-case comparison counts of a size-k min-heap (V log₂ k) and a full sort (V log₂ V). (b) If the logits arrive in random order, the heap's root is replaced only when a new value beats the current 50th best, which happens about k ln(V/k) times. How many replacements is that, and what does the selection really cost?

<details>
<summary>Solution</summary>

(a) log₂ 50 = 5.64, so the heap costs at most 128,256 × 5.64 ≈ **724,000** comparisons. log₂ 128,256 = 16.97, so a full sort costs about 128,256 × 16.97 ≈ **2.18 million**: three times more.

(b) 50 × ln(128,256 / 50) = 50 × ln 2,565 = 50 × 7.85 ≈ **392** replacements, each costing about 2 log₂ 50 ≈ 11 comparisons as it sifts down. Every other logit costs one comparison against the root. The total is about 128,256 + 392 × 11 ≈ **133,000** comparisons: essentially one pass over the vocabulary. Adding top-p afterwards sorts only the 50 survivors, about 50 × 5.64 ≈ 282 comparisons.

</details>

**37.5 ★★ Build a token mask.** The output must match the regular expression `-?[0-9]+`. Its DFA has state 0 (start), state 1 (after a leading minus) and state 2 (one or more digits, accepting). From state 0, `-` goes to 1 and a digit goes to 2; from states 1 and 2, a digit goes to 2; every other move is dead. The vocabulary is token IDs 0 to 7: `-`, `-4`, `12`, `7`, `3-`, `--`, `a1`, `<eos>`. (a) Using the rule of `build_index` in §37.9, list the allowed tokens and the bitmask (bit i set for token i) for each state, and the transitions. (b) Why is `3-` never allowed, although it starts with a digit? (c) How much memory do dense masks take for a 500-state automaton over a 128,256-token vocabulary?

<details>
<summary>Solution</summary>

(a) A token is allowed if the DFA can consume all of its characters without dying. `<eos>` is allowed only in an accepting state.

| State | Allowed tokens | Bitmask | Transitions |
|-------|----------------|---------|-------------|
| 0 | `-`, `-4`, `12`, `7` | 0b00001111 = 15 | `-` → 1, `-4` → 2, `12` → 2, `7` → 2 |
| 1 | `12`, `7` | 0b00001100 = 12 | `12` → 2, `7` → 2 |
| 2 | `12`, `7`, `<eos>` | 0b10001100 = 140 | `12` → 2, `7` → 2 |

`--` and `a1` are never allowed. From state 1, `-` and `-4` are rejected because a second minus has no transition. End-of-sequence is masked out in states 0 and 1, so the output can never be empty or a bare `-`.

(b) Tokens are consumed **whole**. From state 0, `3` moves to state 2, and then `-` has no transition, so the token as a whole would break the format. Its first character being valid does not matter. This is exactly the misalignment between tokens and automaton transitions that the index exists to precompute.

(c) 128,256 bits = 16,032 bytes per state, so 500 × 16,032 = **8.0 MB**, built once per pattern and cached across requests.

</details>

**37.6 ★★ Speculative acceptance.** At one position, the target model's distribution over three tokens is p = (the: 0.3, a: 0.5, an: 0.2) and the draft's is q = (0.6, 0.2, 0.2). (a) The draft proposed "the". With what probability is it accepted? (b) If it is rejected, from which distribution is the replacement drawn, and what does it produce? (c) If each draft token is accepted independently with probability α, the expected number of tokens per target pass with γ draft tokens is (1 − α^(γ+1)) / (1 − α) (Leviathan et al.). Compute it for γ = 4 at α = 0.8 and α = 0.5. (d) The draft proposed 4 tokens and the second was rejected. How many KV entries does the target cache truncate?

<details>
<summary>Solution</summary>

(a) min(1, p/q) = min(1, 0.3 / 0.6) = **0.5**.

(b) The normalized residual max(0, p − q): (max(0, −0.3), max(0, 0.3), max(0, 0)) = (0, 0.3, 0), which normalizes to (0, 1, 0). The replacement is **"a"** with certainty. The draft over-proposed "the", and the residual puts the missing mass where the target wanted it, which is why the output distribution is exactly p.

(c) α = 0.8: (1 − 0.8⁵) / 0.2 = (1 − 0.32768) / 0.2 = **3.36** tokens per pass. α = 0.5: (1 − 0.5⁵) / 0.5 = 0.96875 / 0.5 = **1.94**. The draft's agreement rate decides whether speculation pays.

(d) The four draft tokens were appended during verification. The first is kept and the second through fourth are rejected, so **3 entries** are truncated: the length is reset and any block emptied by the truncation goes back to the free list. The replacement token for position 2 gets its KV on the next forward pass.

</details>

**37.7 ★★ Dispatch by counting sort.** A mixture-of-experts layer has E = 4 experts and routes T = 6 tokens with k = 2. The router's choices are t0: (2, 0), t1: (1, 2), t2: (2, 3), t3: (0, 2), t4: (2, 1), t5: (3, 2). (a) Build the dispatch table: counts per expert, prefix-sum offsets, and the token order in each expert's slice (scattering tokens in token order). (b) With capacity factor 1.0, what is each expert's capacity, and which assignments are dropped? (c) With capacity factor 2.0, how many slots are padding?

<details>
<summary>Solution</summary>

(a) Counts per expert: expert 0 has 2 (t0, t3), expert 1 has 2 (t1, t4), expert 2 has 6 (every token), and expert 3 has 2 (t2, t5). The total is 12 = T·k. The prefix sums give offsets [0, 2, 4, 10, 12]:

| Expert | Slots | Tokens |
|--------|-------|--------|
| 0 | 0 to 1 | t0, t3 |
| 1 | 2 to 3 | t1, t4 |
| 2 | 4 to 9 | t0, t1, t2, t3, t4, t5 |
| 3 | 10 to 11 | t2, t5 |

(b) C = 1.0 × 12 / 4 = **3**. Experts 0, 1 and 3 are under capacity. Expert 2 keeps t0, t1 and t2 and **drops t3, t4 and t5**. Each dropped token still gets its other expert's output, and the residual connection carries the rest. A quarter of all assignments were lost to one popular expert.

(c) C = 6, so nothing is dropped, but the buffers hold 4 × 6 = 24 slots for 12 assignments: **12 slots, half the buffer, are padding**. That is the Switch Transformer trade-off: too low drops tokens, too high wastes compute.

</details>

**37.8 ★★★ Prefix-aware routing under skew.** Four replicas serve 1,000 active requests. 700 of them share one system prompt P, whose hash maps to replica R0; the other 300 hash evenly, 75 to each replica. Requests are placed with consistent hashing with bounded loads at ε = 0.25 (Chapter 27), walking clockwise R0, R1, R2, R3. (a) What is each replica's capacity? (b) Assuming each replica's own 75 requests are placed first, how are P's 700 requests distributed, and what is each replica's load? (c) Compare this with pure affinity and with round robin, in load balance and in how many replicas must hold P's KV.

<details>
<summary>Hint</summary>

The capacity is ⌈(1 + ε) · m / n⌉. A request whose home replica is full keeps walking clockwise to the next replica with spare capacity.

</details>

<details>
<summary>Solution</summary>

(a) ⌈1.25 × 1,000 / 4⌉ = ⌈312.5⌉ = **313**.

(b) R0 has 75 of its own, so it takes 313 − 75 = 238 of P's requests. The remaining 462 walk to R1, which also takes 238. The last 224 go to R2, whose load becomes 75 + 224 = 299.

| Replica | Own | P | Load |
|---------|-----|---|------|
| R0 | 75 | 238 | 313 |
| R1 | 75 | 238 | 313 |
| R2 | 75 | 224 | 299 |
| R3 | 75 | 0 | 75 |

The loads sum to 1,000 and P's share to 700.

(c) **Pure affinity** puts 775 requests on R0 and 75 on each of the others. P's KV lives in one place, but R0 is overloaded about tenfold relative to its peers. **Round robin** gives 250 each, perfectly balanced, but every replica must hold P's KV, and a conversation's later turns land on replicas that never saw its earlier ones, missing the prefix cache. **Bounded loads** caps the peak at 313 (1.25 times the average) and keeps P resident on three replicas: one or two extra copies of the prefix and a few cold misses, in exchange for no overloaded replica. R3 remains underused, which is the price of keeping P's requests near their home.

</details>

---

## Where this connects

- [Chapter 2: Primitive Types and Memory Organization](../volume-1/ch02-primitive-types-and-memory-organization.md). The narrow number formats that set KV cache and weight sizes
- [Chapter 3: Arrays](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md). Embedding tables, block tables, vocabularies, and token bitmasks
- [Chapter 5: Stacks and Queues](../volume-1/ch05-stacks-and-queues-ordered-access-patterns.md). The free list and the scheduler's waiting, running, and swapped queues
- [Chapter 9: Heaps and Priority Queues](../volume-1/ch09-heaps-and-priority-queues.md). Top-k sampling, expert selection, and priority admission
- [Chapter 12: Hash Tables](../volume-2/ch12-hash-tables.md). The BPE merge table, block-hash prefix caching, and LRU eviction
- [Chapter 13: String Data Structures](../volume-2/ch13-string-data-structures.md). Tries, radix trees, and Aho-Corasick behind special tokens, WordPiece, and prefix caching
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). The memory hierarchy that swapped KV blocks move through
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). Structural sharing and copy-on-write, as used for parallel sampling and beam search
- [Chapter 27: Distributed Data Structures](../volume-5/ch27-distributed-data-structures.md). Consistent hashing with bounded loads for prefix-aware routing
- [Chapter 29: System Design as Data Structure Composition](../volume-5/ch29-system-design-as-data-structure-composition.md). The token bucket, and the composition thesis this volume extends
- [Chapter 33: Vector Indexes](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). The HNSW graphs that retrieval queries before a prompt reaches the server
- [Chapter 34: Retrieval-Augmented Generation](ch34-retrieval-augmented-generation-as-data-structure-composition.md). The pipeline that assembles the prompts this server caches and serves
- [Chapter 36: Agent Memory](ch36-agent-memory-as-data-structures.md). The logs and buffers on the agent's side of the request
