"""Memory arithmetic for vector indexes and LLM KV caches. Edit the inputs for your own sizes."""
GB, GIB, KIB, MIB = 1e9, 2 ** 30, 2 ** 10, 2 ** 20


def vector_bytes(dim, codec):
    """Bytes per stored vector."""
    return {"float32": 4 * dim, "float16": 2 * dim, "int8": dim, "binary": dim / 8}[codec]


def hnsw_link_bytes(m, id_bytes=4):
    """Base layer reserves 2M links; the upper layers add about M/(M-1) more on average."""
    return id_bytes * (2 * m + m / (m - 1))


def kv_bytes_per_token(layers, kv_heads, head_dim, bytes_per_value=2):
    """One key and one value vector per layer, for every layer that keeps the whole context."""
    return 2 * layers * kv_heads * head_dim * bytes_per_value


# (name, layers, key-value heads, head dimension) from each model's published config.json.
MODELS = [
    ("Llama 3.1 8B", 32, 8, 128),
    ("Qwen3 8B", 36, 8, 128),
    ("Qwen3 32B", 64, 8, 128),
    ("Llama 3.3 70B", 80, 8, 128),
]


def main():
    links = hnsw_link_bytes(16)
    print("Vector index memory with HNSW, M=16 (%.0f bytes of links per vector), in GB" % links)
    print("  %-14s %9s %8s %8s %8s %8s" % ("vector", "B/vector", "1M", "10M", "100M", "1B"))
    for dim in (384, 768, 1024, 1536, 3072):
        for codec in ("float32", "float16", "int8", "binary"):
            per = vector_bytes(dim, codec) + links
            print("  %4d %-9s %9.0f" % (dim, codec, per)
                  + "".join(" %8.1f" % (per * n / GB) for n in (1e6, 1e7, 1e8, 1e9)))
    print("KV cache at 16 bits per value")
    for name, layers, heads, head_dim in MODELS:
        per = kv_bytes_per_token(layers, heads, head_dim)
        print("  %-14s %4.0f KiB/token" % (name, per / KIB)
              + "".join("   %s: %5.2f GiB" % (label, per * n / GIB)
                        for label, n in (("8K", 8192), ("32K", 32768), ("128K", 131072))))
    mla = 61 * (512 + 64) * 2                           # one compressed latent plus a small RoPE key
    full = kv_bytes_per_token(61, 128, 128)
    print("  DeepSeek-V3    %.1f KiB/token with MLA, against %.0f KiB if its full keys and values were stored (%.0fx)"
          % (mla / KIB, full / KIB, full / mla))
    for name, layers in (("gpt-oss-20b", 24), ("gpt-oss-120b", 36)):
        per = kv_bytes_per_token(layers // 2, 8, 64)    # every other layer has a 128-token window
        print("  %-14s %4.0f KiB/token, plus a fixed %.1f MiB for its sliding-window layers"
              % (name, per / KIB, per * 128 / MIB))


if __name__ == "__main__":
    main()
