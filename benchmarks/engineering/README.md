# Time to a verified engineering revision

This standalone experiment measures three decisions in a small, synthetic CAD and
water-flow workflow. No plugin installation, account, network or model calls are
needed. It uses optional Python dependencies outside the plugin runtime.

## Reproduce

From this directory on Linux with Python 3.12.14, CadQuery 2.7.0, NumPy 2.3.5
and SciPy 1.17.0 installed, run

```sh
python -m unittest -v
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python bench.py > first.json
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python bench.py > second.json
python summarize.py < first.json
python summarize.py < second.json
```

Each invocation builds and verifies the initial state, warms both paths for each
case, then measures eight matched pairs in alternating order. Each pair starts
from the same verified predecessor in a single fixed process environment.
The baseline regenerates both STEP solids and both velocity fields. One separate
checker process verifies the two outputs after both builds finish. The elapsed
interval runs from the start of a revision through the final identity check.
It includes file I/O, hashing, dispatch, queuing and checking. The cross-run
comparison, temporary directory cleanup and one-time initialization are outside
this interval. Timings use a monotonic clock on the same host.

## Workload and checks

Two independent 80 mm ducts have 2 mm walls, 6 × 4 and 8 × 5 mm bores, and
pressure gradients of 8 and 10 Pa/m. Each duct has its own imposed gradient.
No shared manifold or coupled boundary conditions are modeled. CAD and flow
consume the same dimensions. The model assumes steady, fully developed laminar
flow of water with dynamic viscosity 0.001 Pa s. A Jacobi solver computes the
axial velocity on a 33 × 33 cross-section with no-slip walls and a maximum
relative discrete residual of 1e-8. This deliberately small model isolates
workflow effects. It is neither an optimization of the linear solver nor a
validation of general 3D flow.

* **Incremental** widens the first bore from 6 to 6.5 mm. Rebuild the first
  duct and copy only the second duct's verified, hash-checked artifacts.
  Scope is one invocation with constant code, units and configuration.
* **Warm** raises both gradients by 2%. Rebuild both solids and solve both
  fields again, initializing from the previous compatible velocity fields.
* **Event** uses the same width edit as incremental but recomputes everything.
  Submit each immutable output to the same checker as soon as it is complete.
  Only the first check can overlap the second build. No artificial delays.

Every revision gets two fresh STEP imports, validity, dimensions, volume and
bidirectional solid difference checks (1e-6 mm or mm³), plus no-slip, finite
field and sparse direct solution checks. The checker independently assembles the
discrete operator and allows 1e-12 residual roundoff above the solver criterion.
Peak-normalized field error must be at most 2e-8 against both the direct solve
and the paired baseline. Incremental and event fields also require byte identity.
STEP exports are compared geometrically because headers can vary. The final
gate rechecks artifact hashes and specifications. This tests a separate
numerical implementation in a worker process, without modeling human review.
Tests also check grid convergence against the rectangular duct flow series.

## Results on a two-CPU quota

All times below are seconds to a verified revision. The two invocations are
shown separately. [Paired times](timings.csv) include all 48 measured pairs.

| Case | Batch | Baseline median (range) | Candidate median (range) |
|---|---|---:|---:|
| Incremental | 1 | 0.280 (0.246–0.293) | 0.162 (0.151–0.172) |
| Incremental | 2 | 0.289 (0.257–0.396) | 0.205 (0.175–0.236) |
| Warm | 1 | 0.281 (0.248–0.374) | 0.283 (0.211–0.330) |
| Warm | 2 | 0.286 (0.256–0.371) | 0.261 (0.254–0.290) |
| Event | 1 | 0.292 (0.277–0.399) | 0.257 (0.219–0.366) |
| Event | 2 | 0.314 (0.245–0.344) | 0.248 (0.232–0.295) |

Across both batches, the ratio of pooled medians gives 39.1% less time for
incremental (16/16 pairs faster), 4.0% for warm (11/16) and 16.6% for event
(14/16). Warm starts reduced iterations from 3,917 to 3,102 per duct but the
wall-time gain varied by batch. First-output readiness to dispatch fell from
about 106–108 ms to under 0.01 ms in the event case. Median dispatch to actual
start increased from under 1 ms to 12–18 ms. Maximum independent field error
was below 7e-9 and maximum relative residual below 1e-8.

Imports took 2.82–3.39 s and the first verified build including checker startup
took 2.99–3.35 s. Complete invocations took 21.64 and 22.32 s. Peak parent and
child RSS were about 373 and 374 MiB respectively across modes. These are
process high-water marks, not additive or per-mode measurements. The checker
can contend with the producer. A direct solver may be preferable on small
grids. Do not add the percentages or extrapolate them to whole agent sessions.

A separate sensitivity check changed the 6 × 4 mm duct gradient from 8 Pa/m
to 8.08, 9.6, 4 and 0.8 Pa/m. Cold solves used 3,917 iterations in all four
cases. Warm solves used 2,960, 3,545, 3,917 and 4,372 respectively. All passed
the same checks. The largest reduction in forcing made the old field a worse
initial guess than zero. These are iteration counts only.
