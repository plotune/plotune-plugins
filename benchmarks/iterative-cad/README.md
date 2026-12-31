# Mixed CAD workflow fixture

From the repository root, with Python and CadQuery installed (2.7.0 was used for the initial run):

```bash
python benchmarks/iterative-cad/benchmark.py --runs 3
```

The neutral desk-organizer geometry has two dimensional revisions; the software estimator has two
revisions. On every operation, both variants use the same durable file exchange and dependency
checks. The baseline starts a fresh process per operation; the candidate retains a local Python
console, with lazy imports. Verification always runs in separate fresh processes, using an analytic
volume and known fixture coefficients instead of its producer's CAD objects or estimator. The
final STEP is reimported to check geometry; its time-dependent header is excluded from binary
comparison. Other required output bytes and results must match across runs.

Run order alternates by pair. After timings, a killed-session restart case, stale revision
rejections, missing current analysis and tampered input rejections protect the comparison.
The restart-case metric is total wall time for all 16 operations including a kill between
completed operations and a new console. It is not the time to restart or recover alone, and
is excluded from the fresh/persistent medians. A mid-write crash is not tested. The fixture
uses temporary local files, no customer data, external service, agents or production changes.
It is not a production process manager, skill-adherence eval or a measurement of end-to-end
model/solver/RL throughput; CAD computation is intentionally small and import overhead is large.
