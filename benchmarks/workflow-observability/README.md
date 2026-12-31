# Passive operation records — overhead on the warm workflow

This benchmark adds **only an optional boundary observer** to the existing
[W07 warm deterministic-result-reuse fixture](../deterministic-reuse/README.md).
Both compared arms already use one warm producer, dependency manifests, successful result
reuse and fresh independent numerical verification. Nothing is compared to cold imports or
an unreused workflow. The observer is a **benchmark-only** single-writer JSONL example, not
a production logger, daemon, profiler or plugin runtime.

Run from the repository root with NumPy:

```bash
python benchmarks/workflow-observability/benchmark.py --checks-only
python benchmarks/workflow-observability/benchmark.py --runs 5
```

On Linux, if available, a controlled repetition on one CPU can reduce scheduling variation.
Choose an allowed CPU on your host, for example:

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 taskset -c 8 python benchmarks/workflow-observability/benchmark.py --runs 7
```

Pairs alternate mode order. Both variants execute the identical three batches of six verified
384×384 float64 tasks (0/6, 6/6 and 3/6 result-cache hits). Whole-sequence wall time includes
workflow creation, recording initialization/close, append/flush, computation and independent
verifier subprocess startup. Input generation and producer import are outside timing in both.
Directly timed observer method calls measure time spent in collection/serialization/write on
that run, not isolated net overhead; paired total wall differences include scheduling variation.
Do not interpret a negative paired difference as a performance improvement.

The observed arm writes 23 meaningful boundary records (18 prepared results, 3 caller-observed
verifier invocations, 2 cache publication boundaries), from one observer's clock and file.
Each record carries observed duration, revision, tool/version, code/input/output digest where
available, dependency IDs, outcome, cache status, and a reference digest for the checked result
set. A prepared output is not verification PASS. Process CPU and Linux cumulative RSS high-water
are available for producer operations; the verifier is observed from its caller only and
child resource/queue/model time is unknown. Artifact size is not OS I/O. Records contain no
raw prompt, arbitrary arguments, exception bodies or code contents. Flush is not fsync or
proof of crash durability. The simple fixture uses only predefined safe labels and allowlisted
metadata, not a general-purpose DLP/redaction system.

Correctness checks compare both arms' output SHA-256/result manifests, equal cache hit/miss
counts and 18 fresh independently checked results. They validate recorded task IDs, revision,
artifact hashes, verified dependencies/results, interval counts and unknown fields. Checks-only
also covers bounded recording, omission of disallowed secret-like metadata/error text, a synthetic
duration bracketed by an independent outer monotonic clock, a truncated record,
unavailable storage without interrupting work, failed compute/verification without new evidence
or cache publication, and **simulated** overlapping intervals. The overlap test is explicitly
not a benchmark of parallel agents; it distinguishes summed time, same-clock covered time and
a duration-chain lower bound, and rejects a cross-clock interval union. Actual multi-worker,
model-thinking/turn telemetry, distributed clocks, sustained throughput, logging contention,
crash durability and production overhead remain unmeasured. No speedup from optimization is
claimed: the fixture only measures observation cost and visibility.
