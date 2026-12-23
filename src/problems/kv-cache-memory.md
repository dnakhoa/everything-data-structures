# How Much GPU Memory Does an LLM KV Cache Need?

**Short answer:** `2 × layers × KV heads × head dimension × bytes per value`, for every token of every active sequence. At 16-bit precision Llama 3.1 8B needs 128 KiB per token, so one 8,192-token conversation takes 1 GiB and a full 128K context takes 16 GiB, about as much as the model's own weights. Multiply by the number of concurrent sequences.

## KV cache size for common models

Computed from each model's published `config.json`, at 16 bits per value, for **one** sequence.

| Model | Layers | KV heads × dim | Per token | 8K context | 32K | 128K |
|---|---|---|---|---|---|---|
| Llama 3.1 8B | 32 | 8 × 128 | 128 KiB | 1.0 GiB | 4.0 GiB | 16 GiB |
| Qwen3 8B | 36 | 8 × 128 | 144 KiB | 1.1 GiB | 4.5 GiB | 18 GiB |
| Qwen3 32B | 64 | 8 × 128 | 256 KiB | 2.0 GiB | 8.0 GiB | 32 GiB |
| Llama 3.3 70B | 80 | 8 × 128 | 320 KiB | 2.5 GiB | 10 GiB | 40 GiB |
| gpt-oss-20b | 24 (12 full) | 8 × 64 | 24 KiB | 0.2 GiB | 0.8 GiB | 3.0 GiB |
| gpt-oss-120b | 36 (18 full) | 8 × 64 | 36 KiB | 0.3 GiB | 1.1 GiB | 4.5 GiB |
| DeepSeek-V3 | 61 | compressed (MLA) | 69 KiB | 0.5 GiB | 2.1 GiB | 8.6 GiB |

Qwen3's native context is 40,960 tokens; its 128K figures apply when the context is extended.

The last three rows show how much the architecture matters. DeepSeek-V3 has 671 billion parameters and a smaller cache per token than an 8B Llama, because multi-head latent attention stores one 512-value latent and a 64-value positional key per layer instead of full keys and values. Storing its full keys and values would take about 3,900 KiB per token, 57 times as much. In gpt-oss, every other layer looks back only 128 tokens, so half the layers stop growing.

## The calculation

```python
def kv_cache_gib(layers, kv_heads, head_dim, tokens, sequences=1, bytes_per_value=2):
    per_token = 2 * layers * kv_heads * head_dim * bytes_per_value   # 2 = one key, one value
    return per_token * tokens * sequences / 2**30

kv_cache_gib(32, 8, 128, tokens=8192)                  # Llama 3.1 8B: 1.0 GiB
kv_cache_gib(32, 8, 128, tokens=8192, sequences=40)    # forty users: 40 GiB
```

Three mistakes account for most wrong estimates:

- **Using `num_attention_heads` instead of `num_key_value_heads`.** With grouped-query attention the KV heads are fewer. For Llama 3.1 8B it is 8, not 32, and the mistake overstates the cache fourfold.
- **Deriving `head_dim` as `hidden_size / num_attention_heads`.** Qwen3 32B sets it explicitly to 128, while the division gives 80. Read `head_dim` when the config has it.
- **Forgetting concurrency.** The cache is per sequence. Weights are shared; caches are not, except for common prefixes.

## How many users fit on one GPU?

Take the memory left after the weights and divide. An 80 GB GPU serving Llama 3.1 8B at 16 bits holds about 16 GB of weights. Leave around 10% for activations and fragmentation and roughly 55 GB remains, which is about 420,000 tokens of cache: 51 conversations of 8,192 tokens, or three at 128K. Paged allocation, as in vLLM, lets you budget for the tokens sequences actually use rather than the maximum they might reach.

## Reducing it

| Method | Saves | Cost |
|---|---|---|
| Store the cache in 8 bits | 2× | Small quality loss; measure it |
| Prefix caching | Everything shared, such as a system prompt | None when prompts share a prefix; order prompts with the stable part first |
| Paged allocation | The unused part of each reservation | A block table lookup |
| Offload idle sessions to CPU memory or SSD | All of it while idle | Transfer time when the session resumes |
| A model with GQA, MLA or sliding-window layers | 4× to 57× | Fixed when the model was trained |

## Sources and further reading

- The `config.json` of [Llama 3.1 8B](https://huggingface.co/meta-llama/Llama-3.1-8B-Instruct), [Qwen3 32B](https://huggingface.co/Qwen/Qwen3-32B), [gpt-oss-120b](https://huggingface.co/openai/gpt-oss-120b) and [DeepSeek-V3](https://huggingface.co/deepseek-ai/DeepSeek-V3)
- [`labs/memory_calculators.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/memory_calculators.py) reproduces the table
- [Chapter 37](../volume-6/ch37-inside-the-model-server.md), for paged attention, radix-tree prefix caching and scheduling
- Related: [How much RAM does a vector index need?](vector-index-memory.md)

*Facts and versions checked December 2026.*
