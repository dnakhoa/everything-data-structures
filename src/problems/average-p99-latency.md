# Can I Average p99 Latencies Across Servers?

**Short answer:** no. A percentile describes the shape of a distribution, and averaging throws the shape away. With one slow, busy server in a fleet of ten, the average of the ten p99s came out 73% too low; with one slow, nearly idle server it came out 168% too high. Send mergeable histograms or sketches from each server, add their buckets together, and take the percentile of the sum.

## Measured: four ways to combine p99s

Ten servers with log-normal latencies. The true value is the p99 over every request.

| Method | Ten identical servers (true 81 ms) | One slow, low-traffic server (true 87 ms) | One slow, busy server (true 574 ms) |
|---|---|---|---|
| Average of p99s | 81 ms (0%) | 234 ms (+168%) | 154 ms (−73%) |
| Average weighted by traffic | 81 ms (0%) | 85 ms (−2%) | 263 ms (−54%) |
| Maximum of p99s | 83 ms (+2%) | 1,611 ms (+1,745%) | 811 ms (+41%) |
| Histogram, default Prometheus buckets | 95 ms (+17%) | 97 ms (+11%) | 697 ms (+22%) |
| Merged DDSketch, 1% accuracy | 81 ms (−1%) | 87 ms (0%) | 573 ms (0%) |

The first column is why this mistake survives. When servers behave alike the average looks right, and it goes wrong exactly when one of them misbehaves, which is when you are looking at the graph. Weighting by traffic does not rescue it either.

Reproduce it with [`labs/percentiles.py`](https://github.com/dnakhoa/everything-data-structures/blob/main/labs/percentiles.py).

## What to use instead

| Structure | Merges exactly | Error | Notes |
|---|---|---|---|
| Fixed-bucket histogram | Yes, if the buckets are the same | As wide as the bucket | Fine if you put bucket edges at your targets |
| DDSketch | Yes | Relative, for example 1% of the value | A few hundred counters |
| Exponential or native histogram | Yes | Relative | The same idea, built into OpenTelemetry and Prometheus |
| t-digest | Approximately | Small at the tails, no hard guarantee | Merge order changes results slightly |
| Raw values | Yes | None | Fine for small volumes and offline analysis |

DDSketch and exponential histograms rest on one idea: make buckets grow by a constant ratio, so that every bucket is, say, 2% wide relative to its own values. Any value reported from inside a bucket is then within 1% of the truth, at 2 ms or at 20 seconds.

```python
import math
from collections import Counter

class DDSketch:
    def __init__(self, accuracy=0.01):
        self.gamma = (1 + accuracy) / (1 - accuracy)
        self.buckets, self.n = Counter(), 0

    def add(self, x):                         # x > 0
        self.buckets[math.ceil(math.log(x, self.gamma))] += 1
        self.n += 1

    def merge(self, other):                   # exact: the same as having seen all the data
        self.buckets.update(other.buckets)
        self.n += other.n

    def quantile(self, q):
        rank, seen = q * (self.n - 1), 0
        for i in sorted(self.buckets):
            seen += self.buckets[i]
            if seen > rank:
                return 2 * self.gamma ** i / (self.gamma + 1)
```

## In Prometheus

Sum the buckets first, then compute the quantile:

```text
# Right: one distribution, one percentile
histogram_quantile(0.99, sum by (le) (rate(http_request_duration_seconds_bucket[5m])))

# Wrong: an average of percentiles
avg(histogram_quantile(0.99, rate(http_request_duration_seconds_bucket[5m])))
```

Metrics of type *summary* arrive with quantiles already computed on each server, so they cannot be combined at all. The Prometheus documentation says so directly. Native histograms, stable since Prometheus 3.8, remove the need to choose buckets by hand; you still have to turn on scraping them.

## The same mistake in other clothes

- **Averaging over time.** The mean of sixty one-minute p99s is not the hour's p99.
- **Adding percentiles.** The p99 of a request that calls A then B is not p99(A) + p99(B). That sum is usually too high, since both are rarely slow together.
- **Fan-out.** If a page makes 100 parallel calls and waits for all of them, 63% of pages hit at least one call slower than that service's p99, because 1 − 0.99¹⁰⁰ = 0.63.

## Sources and further reading

- Masson, Rim and Lee, ["DDSketch"](https://arxiv.org/abs/1908.10693) (VLDB 2019)
- [Prometheus: histograms and summaries](https://prometheus.io/docs/practices/histograms/) and the [native histogram specification](https://prometheus.io/docs/specs/native_histograms/)
- [OpenTelemetry exponential histograms](https://opentelemetry.io/docs/specs/otel/metrics/data-model/)
- [Chapter 14](../volume-3/ch14-probabilistic-data-structures.md) and [Chapter 30](../volume-5/ch30-advanced-system-patterns-and-case-studies.md), for quantile sketches in context

*Facts and versions checked December 2026.*
