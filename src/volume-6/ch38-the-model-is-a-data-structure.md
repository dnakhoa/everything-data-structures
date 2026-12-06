# Chapter 38: The Model Is a Data Structure: Weights, Checkpoints, and Quantization

## 38.1 The Last Component

Chapter 37 ended by tracing one request through every structure in the book. Only one component didn't come from an earlier chapter: the model weights. This chapter closes that gap. Its claim is that a trained model is a data structure in the same sense as a B-tree or a Bloom filter. It has a representation, a construction algorithm, a query operation with a known cost, a serialized form, and update, compression and merge operations, each with its own trade-offs.

[Chapter 1](../volume-1/ch01-the-philosophy-and-mathematics-of-data-structures.md) defined a data structure as a systematic organization of data that enables efficient access and modification. In practice that means a representation, the operations it supports, and the guarantees those operations keep. Hold a large language model up against that definition:

| Data structure concept | In a trained model | Structure underneath | Cost |
|------------------------|--------------------|----------------------|------|
| Representation | Weights: a fixed set of named dense arrays | A map from name to tensor ([Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md)) | N numbers |
| Build | Training | Optimization over a corpus of D tokens | About 6·N·D operations |
| Query | Forward pass | Array lookup, soft key-value lookups, matrix products | About 2·N operations per token |
| Serialize | A checkpoint file | Header, offset table, one flat buffer | O(N) bytes, O(1) to find a tensor |
| Compress | Quantization | Blocks of small integers with a scale per block | 4 to 8 bits per entry instead of 16 |
| Patch | LoRA adapters | A low-rank overlay on a read-only base | Under 1% of N |
| Merge | Weight averaging, task arithmetic | Element-wise operations on identical layouts | O(N) |
| Point update | Knowledge editing | A rank-one change to one matrix | Side effects elsewhere |
| Delete | Machine unlearning | No clean operation; retrain or shard | Up to a full rebuild |

The table is the chapter's map. The first half (Sections 38.2 to 38.5) covers what is stored and how it is queried. The second half (Sections 38.6 to 38.10) covers how the structure is built, shipped, shrunk, patched and optimized. Section 38.11 is about where the analogy stops working, because it does, and knowing where is as useful as the analogy itself.

## 38.2 What Is Stored: Counting Parameters

A model's **configuration** is its schema. It fixes the shape of every array before a single number is learned, the way a table definition fixes columns before any rows exist. Use the same model as Chapter 37 so the numbers connect. The published configuration of Llama 3 8B is:

- vocabulary V = 128,256 tokens
- hidden width d = 4,096
- 32 layers
- 32 query heads and 8 key-value heads of dimension 128 (grouped-query attention, so the key and value projections are 4,096 × 1,024)
- feed-forward width 14,336, with three matrices per layer (gate, up and down)
- separate input embedding and output projection (no weight tying)

Every parameter lives in one of a few kinds of array:

```
Embedding           128,256 × 4,096                        =   525,336,576
Per layer:
  Attention q, o    2 × 4,096 × 4,096                      =    33,554,432
  Attention k, v    2 × 4,096 × 1,024                      =     8,388,608
  Feed-forward      3 × 4,096 × 14,336                     =   176,160,768
  Two norm vectors  2 × 4,096                              =         8,192
  Layer total                                              =   218,112,000
32 layers           32 × 218,112,000                       = 6,979,584,000
Final norm          4,096                                  =         4,096
Output projection   128,256 × 4,096                        =   525,336,576
Total                                                      = 8,030,261,248
```

That's the "8B". Three things stand out. First, **70% of the structure is feed-forward matrices**, 17% is attention, and 13% is the two vocabulary-sized tables at either end. Second, nothing in the count depends on what the model knows. Two models with this configuration, one trained well and one not at all, are exactly the same size, just as an empty and a full fixed-size hash table occupy the same memory. Third, the structure is completely **static**: no array grows, shrinks or is reallocated after training. Everything dynamic at inference time lives in the KV cache of [Chapter 37](ch37-inside-the-model-server.md), outside the weights.

Each array is stored **row-major** with known strides, so element (i, j) of a matrix with c columns is at offset i·c + j ([Chapter 3](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md)). Each array has a hierarchical name, such as `model.layers.17.mlp.down_proj.weight`, so the whole model is a **map from names to arrays**. At 2 bytes per number (bfloat16, [Chapter 2](../volume-1/ch02-primitive-types-and-memory-organization.md)), that map is 16.06 GB.

## 38.3 The Checkpoint: A Header, an Offset Table, and One Flat Buffer

A structure that lives in memory needs a serialized form so it can be written to disk, copied and loaded again. For model weights, the format that won is **safetensors**, which Hugging Face introduced in 2022. Its layout is the simplest one that could work:

1. 8 bytes: an unsigned little-endian integer N, the size of the header.
2. N bytes: a JSON object that maps each tensor name to its `dtype`, its `shape`, and `data_offsets`, a [begin, end) byte range. An optional `__metadata__` entry holds free-form strings. The header can be padded with spaces so the data that follows starts at an aligned address.
3. The rest of the file: one flat byte buffer with every tensor's bytes, at the offsets the header names. The ranges may not overlap or leave holes.

So the header is an **offset table**, which is the same idea as a block table in [Chapter 37](ch37-inside-the-model-server.md) or a B-tree page directory. Finding a tensor takes one hash-map lookup in the parsed header and one slice of the buffer. Nothing has to be decoded, copied or executed.

```python
import json, struct
from array import array

DTYPES = {"F32": ("f", 4), "I8": ("b", 1)}

def save(tensors, metadata=None):
    """tensors: name -> (dtype, shape, flat list). Returns the file's bytes."""
    header, chunks, offset = {}, [], 0
    for name, (dtype, shape, values) in tensors.items():
        raw = array(DTYPES[dtype][0], values).tobytes()      # row-major, little-endian here
        header[name] = {"dtype": dtype, "shape": shape,
                        "data_offsets": [offset, offset + len(raw)]}
        chunks.append(raw)
        offset += len(raw)
    if metadata:
        header["__metadata__"] = metadata
    h = json.dumps(header, separators=(",", ":")).encode()
    h += b" " * (-len(h) % 8)                 # pad with spaces so the data starts 8-aligned
    return struct.pack("<Q", len(h)) + h + b"".join(chunks)

class SafeTensorsView:
    """Read one tensor without parsing the rest: a hash map lookup, then a slice."""

    def __init__(self, blob):
        self.buf = memoryview(blob)            # with mmap, this is the file itself
        (n,) = struct.unpack_from("<Q", self.buf, 0)
        self.header = json.loads(bytes(self.buf[8:8 + n]))
        self.meta = self.header.pop("__metadata__", {})
        self.base = 8 + n

    def get(self, name):                       # O(1) to locate, O(size) to read
        info = self.header[name]
        begin, end = info["data_offsets"]
        code, _ = DTYPES[info["dtype"]]
        return info["shape"], self.buf[self.base + begin:self.base + end].cast(code)

blob = save({
    "embed.weight": ("F32", [4, 2], [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8]),
    "layers.0.mlp.up.weight": ("F32", [2, 3], [1, 2, 3, 4, 5, 6]),
    "layers.0.mlp.up.qweight": ("I8", [2, 3], [-7, 0, 7, 3, -3, 1]),
}, metadata={"format": "toy"})

view = SafeTensorsView(blob)
print(len(blob), "bytes; header", view.base - 8, "bytes; data starts at", view.base)
# 326 bytes; header 256 bytes; data starts at 264
shape, data = view.get("layers.0.mlp.up.weight")
print(shape, list(data))                         # [2, 3] [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
emb = view.get("embed.weight")[1]
print([round(x, 2) for x in emb[3 * 2:4 * 2]])   # row 3 of the embedding: [0.7, 0.8]
```

The last line is the embedding lookup of [Chapter 37](ch37-inside-the-model-server.md), done directly against the file: the token ID times the row width gives an offset.

**Why the format matters.** The format it replaced was Python's `pickle`, which is what PyTorch's `torch.save` writes. A pickle file isn't data. It's a small program that rebuilds objects when it runs, and running an untrusted pickle can execute arbitrary code. A safetensors file contains only a header and numbers, so loading one can't run anything. Because the data sits at known offsets, a loader can **memory-map** the file and treat each tensor as a view of the operating system's page cache: tensors load lazily, the first time they're touched, and a server that splits a model across eight accelerators reads only its own slice of each matrix. This is the external-memory pattern of [Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md): don't parse what you can address.

**Shards are a two-level index.** Large models are split across several files, such as `model-00001-of-00004.safetensors`, and a small `model.safetensors.index.json` holds a `weight_map` from each tensor name to its file. A lookup goes from name to file through that map, then from name to byte range through the file's own header. That's two levels of index, like a B-tree root pointing at leaf pages.

**GGUF puts everything in one file.** The llama.cpp project's GGUF format (2023) takes the opposite approach. One file holds a magic number and version, then typed key-value metadata, then a table of tensor descriptors (name, dimensions, type, offset), then padding to an alignment boundary, then the tensor data. The metadata includes the tokenizer's vocabulary and merge table, so the BPE structure of [Chapter 37](ch37-inside-the-model-server.md) travels in the same file as the weights. GGUF also defines tensor types for quantized blocks (Section 38.8), so the file layout and the compression scheme are designed together.

## 38.4 Reading the Structure: The Forward Pass as a Query

To answer a query, the model reads its arrays in a fixed order. In data-structure terms, each part of the forward pass is a lookup of some kind.

**The embedding is an array lookup.** A token ID indexes a row, at O(d) cost, as Section 38.3 just did.

**Attention is a soft hash map.** A hash map takes a key and returns the value stored under an equal key, or nothing. Attention takes a **query** vector, compares it with the **key** vector of every earlier token using a dot product, turns the scores into weights with a softmax, and returns the weighted average of the **values**. It never fails to match: every value contributes in proportion to how well its key matches. Lower the softmax temperature and the weights concentrate on the best match until attention becomes an exact nearest-key lookup.

```python
import math

def dot(u, v):
    return sum(a * b for a, b in zip(u, v))

def hard_lookup(query, keys, values):
    """A hash map with no exact match: return the value of the best-matching key."""
    best = max(range(len(keys)), key=lambda i: dot(query, keys[i]))
    return values[best]

def soft_lookup(query, keys, values, temperature=1.0):
    """Attention: every value, weighted by softmax of key similarity. O(t * d)."""
    scores = [dot(query, k) / temperature for k in keys]
    top = max(scores)
    weights = [math.exp(s - top) for s in scores]
    total = sum(weights)
    return [sum(w * v[j] for w, v in zip(weights, values)) / total
            for j in range(len(values[0]))]

keys = [[1, 0], [0, 1], [0.7, 0.7]]
values = [[10, 0], [0, 10], [5, 5]]
q = [0.9, 0.3]
print("hard:", hard_lookup(q, keys, values))      # hard: [10, 0]
for t in (1.0, 0.1, 0.01):
    print("soft, temperature %-4s:" % t, [round(x, 2) for x in soft_lookup(q, keys, values, t)])
# soft, temperature 1.0 : [5.91, 4.09]
# soft, temperature 0.1 : [8.22, 1.78]
# soft, temperature 0.01: [9.99, 0.01]
```

Read through [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md), attention over the KV cache is a **flat index scan**: an exact maximum-inner-product search over every stored key, O(t·d) per query. The obvious next step has been tried. Memorizing Transformers (Wu et al., ICLR 2022) added an approximate nearest-neighbour lookup over a memory of past keys and values to reach much longer contexts. The structure of Chapter 33 was put inside the model.

**Feed-forward layers are key-value memories.** A feed-forward layer computes f(x·K)·V: multiply the input by a matrix whose 14,336 columns act as **keys**, apply a nonlinearity f, and use the resulting activations to mix 14,336 rows of a second matrix that act as **values**. Geva et al. (EMNLP 2021) took this reading literally and found that many keys respond to recognizable input patterns, and that their values push the output toward tokens that tend to follow those patterns. Llama 3 8B has 32 such layers, so 32 × 14,336 = 458,752 key-value slots, and the 70% of parameters counted in Section 38.2 are, on this reading, a large associative memory. Llama's layers use a gated variant (SwiGLU), which adds a third matrix but doesn't change the picture.

**The cost is fixed.** A forward pass multiplies each weight once per token, about 2·N arithmetic operations. For Llama 3 8B that's about 1.6 × 10¹⁰ per token, whatever the question, plus an attention term that grows with the length of the context. Compare a B-tree, whose lookup cost grows with log n, the amount of data stored. Here cost grows with N, the size of the structure, and not with how much the model "knows" or how hard the question is. During decode every weight is read from memory once per step, which is why Chapter 37 found decode limited by memory bandwidth, and why Section 38.8 can make a model faster just by making its numbers smaller.

## 38.5 The Query Contract: Approximate, Not Exact

Every structure in this book makes a promise about its answers. A hash map returns exactly what was inserted. A Bloom filter ([Chapter 14](../volume-3/ch14-probabilistic-data-structures.md)) can say "present" for an absent key but never "absent" for a present one, and its false-positive rate is bounded by its size. A learned index ([Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md)) predicts a position and then corrects it with a bounded local search. A language model promises less than all of these: it returns a **probability distribution** over the next token. Its answer is plausible under the statistics of what it was built from, with no exactness guarantee and no error bound.

The simplest language model makes this concrete, because it really is a familiar structure. A **bigram model** is a hash map from each symbol to a counter of the symbols that follow it ([Chapter 12](../volume-2/ch12-hash-tables.md)). Building it is one pass of inserts; querying it is two lookups.

```python
import math
from collections import Counter, defaultdict

class BigramModel:
    """The smallest language model: a hash map of counts, built by one pass."""

    def __init__(self, text, alpha=0.1):
        self.counts = defaultdict(Counter)       # prev char -> Counter of next chars
        for a, b in zip(text, text[1:]):          # build: O(n) inserts
            self.counts[a][b] += 1
        self.vocab = sorted(set(text))
        self.alpha = alpha                        # add-alpha smoothing: nothing is impossible

    def prob(self, prev, nxt):                    # query: two hash lookups
        row = self.counts[prev]
        return (row[nxt] + self.alpha) / (sum(row.values()) + self.alpha * len(self.vocab))

    def bits(self, text):
        """Bits an arithmetic coder driven by this model would spend on text."""
        return sum(-math.log2(self.prob(a, b)) for a, b in zip(text, text[1:]))

corpus = "the cat sat on the mat. the dog sat on the log. the cat saw the dog. " * 20
model = BigramModel(corpus)

for probe in ["the cat sat on the log.", "the dog saw the cat.", "god eht no tas tac."]:
    b = model.bits(probe)
    print("%-24s %5.1f bits, %.2f bits/char (raw: 8)" % (probe, b, b / (len(probe) - 1)))
# the cat sat on the log.   22.5 bits, 1.02 bits/char (raw: 8)
# the dog saw the cat.      21.0 bits, 1.10 bits/char (raw: 8)
# god eht no tas tac.      155.8 bits, 8.65 bits/char (raw: 8)

print("entries in the structure:", sum(len(r) for r in model.counts.values()))   # 26
```

Three ideas are in that output.

**A model is a compressor.** If a model gives the actual next symbol probability p, an arithmetic coder can encode that symbol in about −log₂ p bits, so a better predictor is a better compressor. Claude Shannon measured the predictability of English this way in 1951. Delétang et al. (ICLR 2024) made the point at scale: a large language model driving an arithmetic coder compressed ImageNet image patches to 43.4% of their raw size and LibriSpeech audio to 16.4%, better than PNG and FLAC, although it was trained only on text. The catch is the one every index has: the structure's own size counts. Add the model's own size (about 140 GB for the 70-billion-parameter Chinchilla model they used, 16 GB even for Llama 3 8B) to the compressed output and it only pays off on enormous inputs.

**It answers queries that were never inserted.** "the cat sat on the log." never appears in the corpus, yet it's cheap, because every adjacent pair in it is common. The structure generalizes from its entries. A scrambled sentence costs more than raw bytes because the model expects English. The 26 entries of this bigram table summarize 1,380 characters; the 8 billion weights of Llama 3 8B summarize more than 15 trillion tokens. The neural network replaces the explicit table with a function that can score contexts it never stored, which is exactly the step the table can't take.

**Some entries are stored exactly.** The summary isn't purely statistical. Carlini et al. (USENIX Security 2021) extracted hundreds of verbatim training sequences from GPT-2, including names, phone numbers and code. So the honest description is partly an exact store and mostly a lossy sketch, and you can't tell from the outside which entries are which. A hallucination is the structure's false positive: a plausible entry that was never inserted. Unlike a Bloom filter's false positive, its rate has no bound you can compute from the structure's size.

The view runs both ways. Chapter 19's **learned index** replaces a B-tree with a model that predicts where a key is. A language model is the reverse: a model that has become the structure, built to answer one kind of lookup ("what comes next?") over a corpus too large to keep.

## 38.6 Building the Structure: Training as Construction

Every static structure in this book trades build cost for query cost. A perfect hash function ([Chapter 12](../volume-2/ch12-hash-tables.md)) costs extra work up front so every later lookup is guaranteed O(1). A suffix array ([Chapter 13](../volume-2/ch13-string-data-structures.md)) is sorted once and searched forever. Training is the same trade, scaled up until the build becomes the dominant fact about the structure.

A common estimate (Kaplan et al., 2020) is that training a model of N parameters on D tokens takes about 6·N·D arithmetic operations: 2·N per token for the forward pass and about twice that for the backward pass that computes gradients. Meta reports training Llama 3 8B on more than 15 trillion tokens:

```
Build:  6 × 8.03 × 10^9 × 15 × 10^12  ≈ 7.2 × 10^23 operations
Query:  2 × 8.03 × 10^9               ≈ 1.6 × 10^10 operations per token
Ratio:  build / query = 3 × D         ≈ 4.5 × 10^13
```

One build pays for about 45 trillion tokens of queries before query costs catch up with it. Meta's model card puts the build at about 1.3 million GPU-hours. That ratio, more than any property of neural networks, explains the economics of the field: build once, at great cost, then amortize over as many queries as possible.

Three properties of this build matter for the rest of the chapter.

- **It's not insertion.** A hash map is built by inserting entries one at a time, and each entry goes to one slot. Training adjusts every weight a little on every batch, so no entry of the corpus has a location. That's why the structure can generalize (Section 38.5) and also why point updates and deletes are hard (Section 38.9).
- **It's not reproducible from the structure.** You can't recover the corpus from the weights, any more than you can recover the documents from a Bloom filter over their words. Training is also non-deterministic in practice: the same code and data on different hardware gives different weights.
- **Its input is the most valuable part.** The corpus, its filtering and its mixture often matter more than the architecture. That fact sets up the next section.

## 38.7 Shipping the Structure: Open Weights

Because the weights are a serialized structure, they can be downloaded. That's all an **open-weight** model is: the built structure, published as files. A typical release contains:

| File | What it is | Book analogue |
|------|-----------|---------------|
| `config.json` | Layer count, widths, head counts, vocabulary size | The schema (Section 38.2) |
| `tokenizer.json` | Vocabulary and BPE merge table | The hash maps of [Chapter 37](ch37-inside-the-model-server.md) |
| `model-0000k-of-0000n.safetensors` | The weights | The offset-table files of Section 38.3 |
| `model.safetensors.index.json` | Tensor name to shard file | The top level of a two-level index |

What's missing matters as much. A release almost never includes the training corpus, the code that filtered and mixed it, the training code and hyperparameters, or the intermediate checkpoints. In data-structure terms you get the finished index without the documents or the indexer. You can query it, copy it, compress it (Section 38.8), patch it (Section 38.9) and keep optimizing it (Section 38.10). You can't rebuild it, audit what went into it, or remove an entry from it cleanly.

That's the difference between **open weights** and **open source**. A compiled binary without its source isn't open-source software, even if anyone may run it. The Open Source Initiative's Open Source AI Definition (version 1.0, October 2024) draws the line in the same place: besides the parameters, it requires the code used to train and run the model and enough information about the training data for a skilled person to build a substantially equivalent system. Most "open" models publish the structure under a license and stop there, and some licenses restrict how the structure may be used. The reverse case explains itself the same way: a model served only through an API never leaves its owner's machines, so its users get query access to the structure and nothing else.

## 38.8 Shrinking the Structure: Quantization

Section 38.4 established that decode reads every weight once per generated token. For a single sequence on an accelerator with 3.35 TB/s of memory bandwidth (an H100 SXM), the 16.06 GB of Llama 3 8B in bfloat16 allows at most 3.35 × 10¹² / 16.06 × 10⁹ ≈ 208 decode steps per second, before reading any KV cache. Halve the bytes per weight and that ceiling doubles. **Quantization**, storing each weight in fewer bits, is therefore unusual among compression schemes: it makes the structure smaller and faster to query at the same time, because the query is limited by bytes moved, not by arithmetic. Search engines compress posting lists in blocks for the same reason ([Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md)): when a query is limited by bytes read, fewer bytes means a faster query, even after paying to decode them.

This book has met quantization twice already. [Chapter 2](../volume-1/ch02-primitive-types-and-memory-organization.md) introduced the narrow formats (bfloat16, FP8, int8 and int4), and [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md) compressed embedding vectors with scalar, binary and product quantization. Weight quantization uses the same tools on a different structure, under a different constraint: the error has to be small not in distance between vectors, but in what the model computes.

**Absmax scalar quantization.** The simplest scheme maps a group of weights to integers with one shared scale. For b bits, the largest integer is q_max = 2^(b−1) − 1 (7 for 4 bits). The scale is the largest absolute weight divided by q_max, each weight is stored as round(w / scale), and the reconstructed weight is q × scale. The error per weight is at most half a step, scale / 2.

**Outliers break one scale per tensor.** One large weight stretches the scale for everyone. Weights in a trained matrix cluster near zero with a few large values, and if those few set the step size, most of the others round to zero. The fix is to give each **block** of 32 to 128 consecutive weights its own scale, so an outlier only damages its own block. The structure becomes an array of blocks, each holding packed small integers plus a header, which is the same shape as the paged KV cache and the compressed posting lists earlier in the book.

```python
import random

def quantize_absmax(ws, bits=4):
    """Symmetric absmax: one float scale, ints in [-qmax, qmax]."""
    qmax = 2 ** (bits - 1) - 1                   # 7 for 4 bits
    scale = max(abs(w) for w in ws) / qmax or 1.0
    return scale, [max(-qmax, min(qmax, round(w / scale))) for w in ws]

def dequantize(scale, qs):
    return [q * scale for q in qs]

def quantize_groups(ws, group=32, bits=4):
    """One scale per block of `group` weights, the shape of GGUF Q4_0 (simplified)."""
    return [quantize_absmax(ws[i:i + group], bits) for i in range(0, len(ws), group)]

def pack_nibbles(qs):
    """Two signed 4-bit values per byte, offset by 8 so each fits in 0..15."""
    qs = qs + [0] * (len(qs) % 2)
    return bytes(((qs[i] + 8) & 0xF) | (((qs[i + 1] + 8) & 0xF) << 4)
                 for i in range(0, len(qs), 2))

def unpack_nibbles(packed, n):
    out = []
    for b in packed:
        out += [(b & 0xF) - 8, (b >> 4) - 8]
    return out[:n]

def rmse(a, b):
    return (sum((x - y) ** 2 for x, y in zip(a, b)) / len(a)) ** 0.5

random.seed(38)
weights = [random.gauss(0, 0.02) for _ in range(4096)]   # one row of a weight matrix
weights[1000] = 0.5                                       # a single outlier, 25 sigma

scale, qs = quantize_absmax(weights)
print("per-tensor: scale %.4f, zeros %d of %d, rmse %.5f"
      % (scale, qs.count(0), len(qs), rmse(weights, dequantize(scale, qs))))
# per-tensor: scale 0.0714, zeros 3799 of 4096, rmse 0.01801

blocks = quantize_groups(weights, group=32)
approx = [w for s, q in blocks for w in dequantize(s, q)]
print("per-group:  %d scales, rmse %.5f" % (len(blocks), rmse(weights, approx)))
# per-group:  128 scales, rmse 0.00261

packed = pack_nibbles(blocks[0][1])
assert unpack_nibbles(packed, 32) == blocks[0][1]
bits = (len(packed) + 2) * 8 / 32                         # 16 bytes of nibbles + fp16 scale
print("block 0: %d bytes of nibbles + 2-byte scale = %.1f bits per weight" % (len(packed), bits))
# block 0: 16 bytes of nibbles + 2-byte scale = 4.5 bits per weight
```

With one scale for the whole row, a single outlier turns 3,799 of 4,096 weights into zero, and the error (0.018) is nearly as large as the weights themselves (standard deviation 0.02). With 128 scales the error drops sevenfold. The price is the scales: a 2-byte scale per 32 weights adds half a bit per weight, so "4-bit" is really 4.5 bits. That's the size of GGUF's `Q4_0` block: a 16-bit scale plus 16 bytes of nibbles, 18 bytes for 32 weights. The real format differs in detail: it sets the scale so the integers span −8 to 7, and it pairs weight j with weight j + 16 in each byte. `Q8_0` is the same idea with 8-bit integers (34 bytes, 8.5 bits per weight). The packing is the bit-field arithmetic of [Chapter 2](../volume-1/ch02-primitive-types-and-memory-organization.md): two 4-bit values per byte, shifted and masked.

**Quantizing the metadata.** Once the scales are half a bit per weight, they're worth compressing too. GGUF's "K-quants" group blocks into super-blocks of 256 weights and store each block's scale (and, in most types, a minimum) as a small integer, 6 bits in `Q3_K` to `Q5_K`, relative to 16-bit values stored once per super-block. QLoRA (Dettmers et al., NeurIPS 2023) calls the same idea **double quantization**: quantize the quantization constants, saving about 0.37 bits per parameter. This is a pattern from succinct structures ([Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md)): once the payload is small, the directory becomes the cost, so the directory gets compressed too.

**Choosing which errors to make.** Rounding each weight to the nearest level treats every weight as equally important, and they aren't. Three ideas go further, each still storing blocks of integers with scales:

- **Keep outlier activations out of the integer path.** Dettmers et al. (LLM.int8(), NeurIPS 2022) found that from roughly 6.7 billion parameters up, a few hidden dimensions systematically carry activations far larger than the rest, in every layer. LLM.int8() computes those few dimensions in 16 bits and everything else in int8. SmoothQuant (Xiao et al., ICML 2023) instead rescales each channel so that some of the activations' range moves into the weights, where it's easier to quantize.
- **Compensate for errors as you go.** GPTQ (Frantar et al., ICLR 2023) quantizes a matrix one column at a time and, after each column, adjusts the not-yet-quantized columns to cancel the error just introduced, using second-order information from a small calibration set. It quantized 175-billion-parameter models to 3 or 4 bits in about four GPU-hours. The idea goes back to Optimal Brain Damage (LeCun, Denker and Solla, 1989) and Optimal Brain Surgeon (Hassibi and Stork, 1993), which used second-order information to decide which weights could be deleted.
- **Protect the weights that matter.** AWQ (Lin et al., MLSys 2024) observes that about 1% of weights, those multiplied by large activations, dominate the error, and scales their channels up before quantizing so they get finer steps.

**Codebooks: product quantization comes back.** Below about 3 bits per weight, rounding each number on its own runs out of levels. The answer is the one [Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md) used for embeddings: quantize short vectors of weights together against a learned **codebook**, storing only codebook indices. AQLM (Egiazarian et al., ICML 2024) uses additive codebooks, and QuIP# (Tseng et al., ICML 2024) uses codebooks built from the E8 lattice after a random rotation that spreads outliers evenly. Both reach about 2 bits per weight with usable models. The structure that compressed the vector index in Chapter 33 now compresses the model that produced the vectors.

**Building it small from the start.** All of the above is post-training quantization: build the structure at full precision, then compress it. **Quantization-aware training** instead simulates the rounding during training so the weights settle where rounding hurts least. Taken to the limit, BitNet b1.58 (Ma et al., 2024) trains models whose weights are only −1, 0 or +1, log₂ 3 ≈ 1.58 bits each, so the matrix products need additions and subtractions but no multiplications.

For Llama 3 8B, ignoring the tensors that real files often keep at higher precision (norms, and sometimes the embedding and output tables):

| Format | Bits per weight | Size | Decode ceiling at 3.35 TB/s |
|--------|-----------------|------|-----------------------------|
| bfloat16 | 16 | 16.06 GB | about 208 tokens/s |
| int8, per-channel scales | about 8 | 8.03 GB | about 417 tokens/s |
| `Q8_0` (blocks of 32) | 8.5 | 8.53 GB | about 393 tokens/s |
| `Q4_0` (blocks of 32) | 4.5 | 4.52 GB | about 741 tokens/s |
| 2-bit codebook (AQLM, QuIP#) | about 2 | about 2.0 GB | about 1,670 tokens/s |
| Ternary (BitNet b1.58) | 1.58 | 1.59 GB | about 2,110 tokens/s |

The ceilings are upper bounds for one sequence. Real kernels lose some speed to dequantizing on the fly, and at large batch sizes decode becomes compute-bound and the gain shrinks. Accuracy also drops as bits fall, slowly down to about 4 bits for most models and faster below that. Every row is the same trade as a Bloom filter's bits per key or a product quantizer's code length: **memory against accuracy**, the trade this book has been making since Chapter 1.

## 38.9 Changing the Structure: Overlays, Merges, Edits, and Deletes

A static structure is cheap to query and expensive to change. The model is no exception, and each way of changing it maps onto a familiar pattern.

**Full fine-tuning is a bulk rewrite.** Continuing training on new data rewrites every weight. Its cost is mostly memory: mixed-precision training with the Adam optimizer keeps, for each parameter, a 16-bit weight and gradient, a 32-bit master copy, and two 32-bit optimizer statistics, 16 bytes in all (Rajbhandari et al., SC 2020). For Llama 3 8B that's about 128 GB before any activations: a rebuild that needs eight times the memory of the structure it rebuilds.

**LoRA is an overlay.** Hu et al. (ICLR 2022) observed that the change fine-tuning makes to a weight matrix can be approximated by a matrix of low rank. LoRA leaves the base matrix W (d_out × d_in) frozen and learns two thin matrices, B (d_out × r) and A (r × d_in), with r usually 8 to 64. The layer computes W·x + (α/r)·B·(A·x). For one 4,096 × 4,096 attention projection at r = 16, the overlay is 16 × (4,096 + 4,096) = 131,072 numbers, 0.78% of the base.

```python
def dot(u, v):
    return sum(a * b for a, b in zip(u, v))

class LoRALinear:
    """A frozen base matrix plus a low-rank overlay: W' = W + scale * (B @ A)."""

    def __init__(self, base, rank, alpha):
        self.base = base                                   # d_out x d_in, read-only
        d_out, d_in = len(base), len(base[0])
        # Real LoRA draws A at random; a fixed pattern keeps the example reproducible.
        self.A = [[0.01 * ((i + j) % 3 - 1) for j in range(d_in)] for i in range(rank)]
        self.B = [[0.0] * rank for _ in range(d_out)]      # zero: the overlay starts empty
        self.scale = alpha / rank

    def delta(self):
        return [[self.scale * sum(self.B[i][r] * self.A[r][j] for r in range(len(self.A)))
                 for j in range(len(self.A[0]))] for i in range(len(self.B))]

    def forward(self, x):                                  # read through the overlay
        base_out = [dot(row, x) for row in self.base]
        ax = [dot(row, x) for row in self.A]
        return [b + self.scale * dot(self.B[i], ax) for i, b in enumerate(base_out)]

    def merged(self):                                      # compaction: fold the overlay in
        d = self.delta()
        return [[w + dw for w, dw in zip(wr, dr)] for wr, dr in zip(self.base, d)]

    def overlay_params(self):
        return len(self.A) * len(self.A[0]) + len(self.B) * len(self.B[0])

W = [[1.0 if i == j else 0.0 for j in range(8)] for i in range(8)]
layer = LoRALinear(W, rank=2, alpha=4)
x = [1, 2, 3, 4, 5, 6, 7, 8]
assert layer.forward(x) == [dot(r, x) for r in W]          # empty overlay: base behaviour
layer.B[0][0] = 1.0                                         # "training" touches only A and B
merged_out = [dot(r, x) for r in layer.merged()]
assert all(abs(a - b) < 1e-9 for a, b in zip(layer.forward(x), merged_out))
print("overlay %d params vs base %d" % (layer.overlay_params(), 8 * 8))   # 32 vs 64
print("output[0] before 1.0, after %.2f" % layer.forward(x)[0])            # after 0.94
```

At 8 × 8 the overlay is half the base. At 4,096 × 4,096 it's under 1%, because its size grows with d_out + d_in while the base grows with their product. Structurally this is the overlay pattern found throughout the book. The base is a read-only snapshot; the adapter is a small delta read through on every query; `merged()` folds the delta into the base, the way LSM compaction folds a memtable into sorted runs ([Chapter 16](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md)). Keeping adapters unmerged buys what persistent structures buy ([Chapter 17](../volume-3/ch17-persistent-data-structures.md)): many versions sharing one base. S-LoRA (Sheng et al., MLSys 2024) serves thousands of adapters over one copy of a base model, paging adapter weights in and out alongside the KV cache in one memory pool, the block allocator of Chapter 37 with a second tenant. QLoRA (Dettmers et al., NeurIPS 2023) combines this section with the last: the base is stored in 4 bits, the adapters in 16, which was enough to fine-tune a 65-billion-parameter model on one 48 GB GPU.

**Merging works because the layouts match.** Two models fine-tuned from the same base have identical schemas: the same names, shapes and meanings for every offset. That makes element-wise operations meaningful. Averaging the weights of several fine-tuned models often gives a better model than any one of them (model soups, Wortsman et al., ICML 2022). Ilharco et al. (ICLR 2023) treat the difference between a fine-tuned model and its base as a **task vector**, a diff of the structure that can be added to give the base a skill, or subtracted to take one away. Adding two task vectors goes wrong where they disagree: if one task pushes a weight up and the other down, the sum cancels and both lose. TIES-merging (Yadav et al., NeurIPS 2023) resolves this the way a merge tool resolves conflicting patches: drop small changes, elect a sign for each weight by total magnitude, and average only the changes that agree with it (Exercise 38.5). None of this would work between two models trained from different random starts, even with the same configuration, because the same offset would mean different things. Matching layouts aren't enough; the entries must have a shared meaning.

**Point updates exist, with side effects.** Meng et al. (ROME, NeurIPS 2022) located factual associations in specific feed-forward layers, the key-value memories of Section 38.4, and changed a single fact with a rank-one update to one matrix. MEMIT (Meng et al., ICLR 2023) applies thousands of such edits at once. They're closer to `update(key, value)` than anything else available, but the "key" isn't stored anywhere: it's spread across the same weights as many other facts. An edit can leak into related facts it shouldn't touch and miss paraphrases of the fact it should change. The structure has no isolated slots.

**Delete is the missing operation.** Every mutable structure in this book supports delete, if only by tombstones ([Chapter 36](ch36-agent-memory-as-data-structures.md)). A trained model has nothing equivalent, because no training example has a location in the weights. Removing one example's influence exactly means rebuilding the structure without it. The data-structure answer is to partition the build so a delete only rebuilds one part. SISA training (Bourtoule et al., IEEE S&P 2021) splits the training data into shards, trains one model per shard and combines their outputs. Deleting an example retrains only its shard, from a checkpoint saved before that example was seen. It's the same move as sharding a database so a rebuild touches one partition, and it costs some accuracy, because no single model sees all the data.

## 38.10 Optimizing the Structure in a Loop

Recent work often describes "AI improving AI". In data-structure terms, most of it is a loop that changes the structure's contents while holding its layout fixed: generate queries, score the structure's answers, nudge the weights toward higher scores, and repeat.

**Reinforcement learning on the weights.** InstructGPT (Ouyang et al., NeurIPS 2022) trained a reward model from human preference rankings and then optimized the language model against it with PPO. Human raters preferred the outputs of the 1.3-billion-parameter result to those of the original 175-billion-parameter GPT-3. Direct Preference Optimization (Rafailov et al., NeurIPS 2023) removes the separate reward model and optimizes on preference pairs directly. Reasoning models trained with RL from verifiable rewards, such as DeepSeek-R1 (DeepSeek-AI, 2025), replace preferences with checks a program can run: does the final answer equal the known one, do the unit tests pass. In every case the loop reads the structure (sampling answers), evaluates the answers against an objective that lives outside the structure, and writes small changes to every weight.

A splay tree ([Chapter 8](../volume-1/ch08-self-balancing-trees.md)) changes its shape according to how it's accessed and never changes what it stores. RL is the opposite: the shape is fixed by the configuration and only the contents move.

**Which part of the structure a loop changes.** "Self-improvement" covers loops that act on different parts of the structure, and they have different limits:

| Loop | What changes | Book analogue |
|------|--------------|---------------|
| RL or preference fine-tuning | The weights (contents) | Rewriting entries under an objective |
| Training on model-generated data | The corpus (build input) | Rebuilding an index from its own query log |
| Model-written training code or architecture search | The build algorithm or the schema | Changing the structure's design itself |

Only the first edits the weights directly. All three need a signal from outside the structure: a reward, a verifier, or a benchmark.

**Goodhart's law applies to every loop.** The loop optimizes a proxy (a reward model's score, a test's pass rate), not the real goal. Push long enough and the structure finds answers that score well without being good, which is called **reward hacking**. Gao, Schulman and Hilton (ICML 2023) measured this in a controlled setting: as optimization against a learned reward model continues, the score from a larger held-out "gold" reward model, standing in for true quality, first rises and then falls. Two defences recur. A **KL penalty** keeps the updated model's output distribution close to the original: a bound on how far one round of changes may move the structure away from the one that was built. And **verifiable rewards** are better proxies because they're closer to an exact query contract: a unit test either passes or it doesn't, which brings the statistical contract of Section 38.5 a little closer to the exact one of a hash map, for the queries that can be checked.

## 38.11 Where the Frame Breaks

The data-structure view explains a lot: why models can be downloaded, why quantization speeds them up, why adapters are small, why merging needs a shared base, and why delete is hard. It strains in three places, and those are worth naming.

**The structure is also the program.** A hash map's code is the same for every map, and only the entries differ. A model's forward pass is the same code for every model too, but the weights decide what that code computes. Two Llama 3 8B checkpoints run identical code on identical shapes and behave completely differently. The weights are data in the sense that they can be stored, copied and diffed, and code in the sense that they determine behaviour. The stored-program computer has blurred that line since von Neumann, and Lisp made it a feature, but in no other structure in this book is the line so thin.

**There are entries, but you can't list them.** Section 38.4 said feed-forward layers act as key-value memories, and Section 38.9 edited one fact in place. Both are true, and neither gives you an index of what's stored. Models store more features than they have dimensions by overlapping them, a phenomenon called **superposition** (Elhage et al., 2022), so one weight takes part in many features and one feature is spread over many weights. Interpretability research responds with a data-structure move: build a second structure that indexes the first. Sparse autoencoders (Bricken et al., 2023; Templeton et al., 2024) learn a large dictionary of directions such that each internal activation is a sparse combination of a few of them, and many of those directions turn out to correspond to recognizable concepts. Templeton et al. extracted millions of such features from a production model. The model is a structure whose layout has to be reverse-engineered, by building an index over it after the fact.

**The contract is statistical.** Every other structure in this book states its guarantees in worst-case, expected or amortized terms. A model's quality is measured empirically on benchmarks, and it holds for inputs that resemble the build data. The structure assigns probabilities; it doesn't promise answers.

So the precise version of this chapter's claim is: **a trained language model is a static, lossy, associative data structure with a statistical query contract, built by optimization rather than by insertion.** Each word in that sentence names a family covered earlier in the book. Static structures trade build cost for query cost, lossy ones trade accuracy for space, associative ones map keys to values, and probabilistic ones trade certainty for size.

## 38.12 Historical Context

Language models began as data structures in the literal sense. Claude Shannon's "Prediction and Entropy of Printed English" (1951) had people guess the next letter of a text to estimate the information content of English, between about 0.6 and 1.3 bits per letter. Statistical machine translation in the 1990s and 2000s used n-gram tables: hash maps from word sequences to counts, compressed and distributed. An early paper with the phrase in its title was Brants et al., "Large Language Models in Machine Translation" (EMNLP-CoNLL 2007). Their model was an n-gram table of 300 billion entries built from 2 trillion tokens, with a scoring rule so simple they named it "Stupid Backoff". The first "large language models" were hash tables.

The neural side began as memory too. John Hopfield's 1982 network was presented as a **content-addressable memory**: give it part of a stored pattern and it completes the rest. Ramsauer et al. (ICLR 2021) showed that attention's update rule is the retrieval step of a modern Hopfield network with exponentially large capacity, so the soft lookup of Section 38.4 is a descendant of that memory.

Quantization has older roots in signal processing. Robert Gray's 1984 survey of vector quantization laid out the codebooks that product quantization ([Chapter 33](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md)) and 2-bit weight codebooks both use. Jacob et al. (CVPR 2018) made integer-only inference standard on phones; LLM.int8() (2022), GPTQ (2023) and AWQ (2024) carried it to language models, and the GGML library (2022) and llama.cpp's GGUF format (2023) made quantized open-weight models runnable on laptops. Safetensors (2022) replaced executable pickle files with an offset table. Kraska et al. (SIGMOD 2018) argued that indexes are models, the learned indexes of [Chapter 19](../volume-3/ch19-emerging-and-specialized-structures.md). This chapter has argued the converse.

## 38.13 The Design Table

| Operation | Data-structure name | Mechanism | Cost for Llama 3 8B | Section |
|-----------|--------------------|-----------|---------------------|---------|
| Define | Schema | `config.json` fixes every shape | 8,030,261,248 slots | 38.2 |
| Build | Static construction | Training, about 6·N·D | About 7 × 10²³ operations | 38.6 |
| Query | Lookup | Forward pass, about 2·N per token | Reads 16 GB per decode step | 38.4 |
| Serialize | Offset table plus flat buffer | safetensors, GGUF | O(1) to locate a tensor | 38.3 |
| Load | Memory map | Lazy, page by page | Only the tensors touched | 38.3 |
| Compress | Block quantization, codebooks | Scale per block, packed integers | 16 → 4.5 bits per weight | 38.8 |
| Patch | Overlay | LoRA adapters | 0.17% of N at rank 16 on attention | 38.9 |
| Merge | Element-wise diff and apply | Averaging, task vectors, TIES | O(N), needs a shared base | 38.9 |
| Point update | In-place edit | ROME, MEMIT | Rank-one change, side effects | 38.9 |
| Delete | Partitioned rebuild | SISA shards | Retrain one shard | 38.9 |
| Optimize | Contents rewritten under an objective | RLHF, DPO, verifiable rewards | Many passes over all N | 38.10 |
| Inspect | Secondary index | Sparse autoencoders | A dictionary larger than the model's width | 38.11 |

## Exercises

Difficulty: ★ check your understanding · ★★ apply it · ★★★ stretch.

**38.1 ★ Count the parameters.** A model's configuration gives: vocabulary 32,000, hidden width 4,096, 32 layers, 32 query heads and 8 key-value heads of dimension 128, feed-forward width 14,336 with three matrices per layer, two norm vectors per layer plus a final norm, and separate embedding and output tables. (a) How many parameters does it have? (b) How large is it in bfloat16, and in `Q4_0` at 4.5 bits per weight? (c) Compared with Llama 3 8B, where does the difference come from?

<details>
<summary>Solution</summary>

(a) The layers are identical to Llama 3 8B's: 218,112,000 each, 6,979,584,000 for 32. The embedding and output tables are 32,000 × 4,096 = 131,072,000 each. Total: 2 × 131,072,000 + 6,979,584,000 + 4,096 = **7,241,732,096**. This is the configuration of Mistral 7B.

(b) bfloat16: 7,241,732,096 × 2 bytes ≈ **14.48 GB**. `Q4_0`: 7,241,732,096 × 4.5 / 8 ≈ **4.07 GB**.

(c) Entirely from the vocabulary. The two vocabulary tables shrink from 1.05 billion parameters to 262 million; nothing else changes. The schema, not the training, sets the size.

</details>

**38.2 ★ Read a safetensors header.** A file's first 8 bytes encode N = 192. Its header is:

```
{"a": {"dtype": "F32",  "shape": [2, 3], "data_offsets": [0, 24]},
 "b": {"dtype": "BF16", "shape": [4, 4], "data_offsets": [24, 56]},
 "c": {"dtype": "I8",   "shape": [16],   "data_offsets": [56, 72]}}
```

(a) At which absolute byte offsets in the file does tensor `b` start and end? (b) Check that every tensor's byte range matches its shape and type. (c) Another file has the same header except that `b` has `"data_offsets": [24, 60]`. Name two rules it breaks.

<details>
<summary>Solution</summary>

(a) Data starts after the 8-byte length and the 192-byte header, at byte 200. Tensor `b` occupies **bytes 224 to 256** (200 + 24 to 200 + 56, end exclusive).

(b) `a`: 6 elements × 4 bytes = 24, and its range is 24 bytes. `b`: 16 elements × 2 bytes = 32, range 32. `c`: 16 × 1 = 16, range 16. The ranges are consecutive with no gaps.

(c) `b`'s range is 36 bytes but its shape and type need 32, so its size is wrong; and its range now ends at 60, overlapping `c`, which starts at 56. A loader that trusted the offsets would read 4 bytes of `c` as part of `b`. Validating offsets against shapes is what makes reading an untrusted file safe.

</details>

**38.3 ★★ Quantize a block by hand.** Quantize these eight weights to 4 bits with absmax (q_max = 7, round to nearest): `[0.12, −0.40, 0.05, 0.31, −0.02, 1.40, −0.18, 0.09]`. (a) Give the scale, the integers, the reconstructed weights and the largest error. (b) Repeat with two blocks of four. Which weights improve, and why? (c) With a 16-bit scale per block, how many bits per weight does each version cost? What does that say about block size?

<details>
<summary>Solution</summary>

(a) Scale = 1.40 / 7 = **0.2**. Integers: **[1, −2, 0, 2, 0, 7, −1, 0]**. Reconstructed: [0.2, −0.4, 0, 0.4, 0, 1.4, −0.2, 0]. Errors: [0.08, 0, 0.05, 0.09, 0.02, 0, 0.02, 0.09]; the largest is **0.09**, within the bound of half a step (0.1).

(b) First block `[0.12, −0.40, 0.05, 0.31]`: scale 0.40 / 7 ≈ 0.0571, integers [2, −7, 1, 5], reconstructed [0.114, −0.4, 0.057, 0.286], errors at most 0.024. Second block `[−0.02, 1.40, −0.18, 0.09]`: scale 0.2, integers [0, 7, −1, 0], the same errors as before. The first block improves about fourfold because it no longer shares a scale with the outlier 1.40. The second block, which contains the outlier, doesn't improve at all. Root-mean-square error falls from 0.057 to 0.035.

(c) One block of 8: 4 + 16/8 = **6 bits per weight**. Two blocks of 4: 4 + 16/4 = **8 bits per weight**, the cost of int8, which would have been far more accurate. Small blocks isolate outliers but spend the savings on scales. That's why real formats use blocks of 32 to 128, and why K-quants and double quantization compress the scales themselves.

</details>

**38.4 ★★ An adapter budget.** You fine-tune Llama 3 8B with LoRA at rank 16 on the q, k, v and o projections of all 32 layers (q and o are 4,096 × 4,096; k and v map 4,096 inputs to 1,024 outputs). (a) How many adapter parameters is that, and what fraction of the model? (b) How large is one adapter in bfloat16? (c) How many such adapters fit in 8 GB of spare accelerator memory, and what would a full fine-tune of the same model need for weights, gradients and Adam state?

<details>
<summary>Solution</summary>

(a) A rank-r adapter on a d_out × d_in matrix has r × (d_out + d_in) parameters. q and o: 16 × 8,192 = 131,072 each. k and v: 16 × (1,024 + 4,096) = 81,920 each. Per layer: 425,984. For 32 layers: **13,631,488**, about **0.17%** of 8,030,261,248.

(b) 13,631,488 × 2 bytes ≈ **27.3 MB**.

(c) 8 × 10⁹ / 27.26 × 10⁶ ≈ **293 adapters**, all sharing one copy of the base. A full fine-tune needs about 16 bytes per parameter: 8,030,261,248 × 16 ≈ **128.5 GB**, before activations. The overlay is roughly 4,700 times smaller than the training state of the structure it patches.

</details>

**38.5 ★★ Merge two task vectors.** A base model has four weights θ = [1.0, 2.0, −1.0, 0.5]. Fine-tuning on task A gives [1.4, 2.0, −1.2, 0.1], and on task B gives [0.8, 2.6, −1.2, 0.8]. (a) Compute the task vectors and the merge θ + τ_A + τ_B. (b) Which weights do the tasks disagree on, and what does simple addition do to them? (c) Apply TIES-style merging without the trimming step: for each weight, elect the sign with the larger total magnitude and average only the changes with that sign.

<details>
<summary>Solution</summary>

(a) τ_A = [0.4, 0, −0.2, −0.4] and τ_B = [−0.2, 0.6, −0.2, 0.3]. Sum merge: **[1.2, 2.6, −1.4, 0.4]**.

(b) Weights 0 and 3 conflict. On weight 0, A wants +0.4 and B −0.2, so the sum gives +0.2, half of what A wanted. On weight 3, A wants −0.4 and B +0.3, so the sum gives −0.1, almost undoing both. Weight 2 shows the opposite problem: both tasks want −0.2, and the sum applies −0.4, double what either asked for.

(c) Weight 0: + wins (0.4 against 0.2), average of agreeing changes 0.4, giving 1.4. Weight 1: only B changed it, +0.6, giving 2.6. Weight 2: both −0.2, average −0.2, giving −1.2. Weight 3: − wins (0.4 against 0.3), giving 0.1. TIES result: **[1.4, 2.6, −1.2, 0.1]**. It keeps the dominant task's change where they conflict and doesn't double-count where they agree. It's a three-way merge of two patches against a common ancestor, with a rule for conflicts.

</details>

**38.6 ★★ Bandwidth sets the speed.** An accelerator has 3.35 TB/s of memory bandwidth. (a) What's the upper bound on decode steps per second for one sequence of Llama 3 8B in bfloat16, and in `Q4_0`? (b) With a batch of 32 sequences in bfloat16, what's the bound on total tokens per second if only weight reads count? (c) Give two reasons the `Q4_0` speedup is smaller in practice than (a) suggests.

<details>
<summary>Solution</summary>

(a) bfloat16: 3.35 × 10¹² / 16.06 × 10⁹ ≈ **208 steps/s**. `Q4_0`: 3.35 × 10¹² / 4.52 × 10⁹ ≈ **741 steps/s**.

(b) One read of the weights serves the whole batch, so 32 × 208.6 ≈ **6,670 tokens/s**. Batching amortizes the weight reads, as in [Chapter 37](ch37-inside-the-model-server.md).

(c) Any two of these: each step also reads the KV cache, which weight quantization doesn't shrink; the kernel spends work unpacking nibbles and multiplying by scales; at large batch sizes the arithmetic, not the memory traffic, becomes the limit, and quantized weights don't reduce arithmetic; some tensors (norms, often the embedding and output tables) stay at higher precision.

</details>

**38.7 ★★★ A model is a compressor.** A model assigns these probabilities to the actual next tokens of a five-token text: 0.5, 0.25, 0.9, 0.125, 0.6. (a) How many bits would an arithmetic coder driven by this model need? (b) How many bits would storing the token IDs take with a 128,256-entry vocabulary? (c) Why doesn't this make a 16 GB model a good general-purpose compressor for a 1 GB file?

<details>
<summary>Solution</summary>

(a) Σ −log₂ p = 1 + 2 + 0.152 + 3 + 0.737 ≈ **6.9 bits**.

(b) log₂ 128,256 ≈ 16.97 bits per ID, so about **85 bits** for five tokens.

(c) The decoder needs the same model to decode, so the model's size is part of the compressed size, just as an index's size is part of its cost. Even if the model compressed the file tenfold, 0.1 GB of output plus 16 GB of model is far more than the original. Delétang et al. make the same point: counting the parameters, large models only win on inputs much larger than themselves, or when the model is already present at both ends, which is the situation of every deployed model.

</details>

**38.8 ★★★ Design a delete.** A company trains a model on 10 million customer documents and must be able to remove any customer's documents on request. (a) Why can't it delete them the way an LSM tree deletes a key? (b) Design a SISA-style layout with S shards, and give the cost of a delete. (c) What does the layout cost, and what would you tell the company about S?

<details>
<summary>Solution</summary>

(a) An LSM tree writes a tombstone and drops the key's entries at the next compaction, because every entry has a location. In a model, a document's influence is spread over every weight that its training batches changed, so there's nothing to mark as deleted.

(b) Split the documents into S disjoint shards, train one model per shard, and answer queries by combining the S models' outputs. Within each shard, train on slices in sequence and checkpoint after each. To delete a document, retrain only its shard, starting from the checkpoint taken before its slice. The cost is about 1/S of a full rebuild, less with slices, and other shards are untouched.

(c) Each model sees only 1/S of the data, so accuracy drops as S grows, and serving S models (or a combination of them) costs more than serving one. S is a knob between delete cost and quality, much like the number of partitions in a sharded database trades rebuild cost against cross-partition work. Tell the company to pick S from their expected delete rate and accuracy target, and to group a customer's documents in one shard so a delete touches one model.

</details>

---

## Where this connects

- [Chapter 1: The Philosophy and Mathematics of Data Structures](../volume-1/ch01-the-philosophy-and-mathematics-of-data-structures.md). The definition this chapter holds a model up against
- [Chapter 2: Primitive Types and Memory Organization](../volume-1/ch02-primitive-types-and-memory-organization.md). The bfloat16, FP8, int8 and int4 formats, and the bit fields that pack quantized weights
- [Chapter 3: Arrays](../volume-1/ch03-arrays-the-foundation-of-contiguous-storage.md). Row-major tensors, strides, and the embedding table as an indexed array
- [Chapter 12: Hash Tables](../volume-2/ch12-hash-tables.md). The n-gram count tables that were the first large language models, and the header lookup in a checkpoint
- [Chapter 14: Probabilistic Data Structures](../volume-3/ch14-probabilistic-data-structures.md). Bounded false positives, the guarantee a model's query contract lacks
- [Chapter 16: External Memory and Cache-Oblivious Structures](../volume-3/ch16-external-memory-and-cache-oblivious-structures.md). Memory-mapped loading, and LSM compaction as the model for merging adapters
- [Chapter 17: Persistent Data Structures](../volume-3/ch17-persistent-data-structures.md). Many versions sharing one base, as many adapters share one model
- [Chapter 19: Emerging and Specialized Structures](../volume-3/ch19-emerging-and-specialized-structures.md). Learned indexes, the converse of this chapter, and succinct structures that compress their own directories
- [Chapter 30: Advanced System Patterns](../volume-5/ch30-advanced-system-patterns-and-case-studies.md). Block-compressed posting lists, where fewer bytes also meant faster queries
- [Chapter 33: Vector Indexes](ch33-vector-indexes-nearest-neighbor-search-at-embedding-scale.md). Product quantization and codebooks, reused here to compress weights; attention as a flat index scan
- [Chapter 36: Agent Memory](ch36-agent-memory-as-data-structures.md). Tombstones and deletion, which models have no direct equivalent for
- [Chapter 37: Inside the Model Server](ch37-inside-the-model-server.md). The KV cache, tokenizer and block allocator around the structure this chapter opens up
