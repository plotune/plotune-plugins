# Deterministic result reuse — warm baseline experiment

From the repository root with NumPy installed (2.3.5 for the initial run):

```bash
python benchmarks/deterministic-reuse/benchmark.py --checks-only
python benchmarks/deterministic-reuse/benchmark.py --runs 3
```

This experiment extends the previous **warm, revision-aware workflow principle**, not the
previous CAD fixture's numeric result. Both variants use the same already-imported NumPy process,
durable inputs/outputs and revision manifests; they do not restart the producer per task. The
candidate checks a private fixture result directory before doing the exact same computation.
Every task in every batch, including reuse, passes a fresh verifier process with an independent
Fourier solution. The verifier is not the producing smoothing algorithm. Required output hashes
and scientific-result manifests must match the no-reuse baseline; origin records separately
distinguish reused and newly computed results.

Three sequential scenarios contain six educational periodic-smoothing tasks each, using 384×384
float64 NPY arrays (~1.18 MB each) and 180 recurrence steps (one mixed case changes step count
and weight). First the result directory is empty (0/6 hits); then the entire batch repeats
(6/6); then three jobs repeat and three have changed software revision identity, configuration or
seed/input bytes (3/6). This fixture deliberately changes the software revision label and a
runtime-version key in a negative test, not the actual installed executable. Separate tests
exercise source identity as a dependency. Both variants read and hash the input on every task,
and write each output; the candidate additionally looks up metadata, reads/checks payloads on
hits, and publishes checked misses. Input generation and producer import are outside timing.
Both variants include the independent verifier's process startup, and run order alternates by
pair. Phase medians are computed separately, so they need not sum to a wall-time median;
the total sequence wall is the sum of each run's three batch wall times.

The checks-only mode covers content changes at equal byte length and mtime, changed manifest
fields, failed, malformed/incomplete, stale or tampered cached artifacts, safe recalculation,
a corrupt payload with a correspondingly changed checksum rejected by the independent oracle,
and no publication after verifier or computation failure. These are trusted local fixture
conditions, not a security adversary or concurrent cache-writer test. Publication uses a
directory rename after validation in a single private writer; no production locking, remote
storage, crash durability, ACL, eviction, long-run stability or cross-machine equivalence is
claimed. This is a benchmark, not a recommended cache implementation or a new plugin runtime.
It measures local verified numerical tasks; actual hit percentages, model/solver/hardware,
collective agents and long-running workflow/RL throughput are unmeasured.
