# Small blinded main vs draft agent comparison

This is an A/B protocol, not a benchmark result. Use the exact text of `prompt.md` unchanged
in both fresh independent sessions. Copy only the three data-only fixture files into identical
`fixture/` subdirectories in two fresh, separate scratch workspaces. Expose only each arm's
assigned skill sources (all available canonical skills from pinned main vs pinned PR #34,
same host skill discovery and configuration). Do not expose this evaluation file, benchmark
implementations, prior benchmark results, the other arm's artifacts or optimized solution
code to either worker. If necessary stage the fixture text before starting the clocks so
both receive identical bytes. Use the same available CAD/Python tools and versions, same
model/effort, equal 8-minute wall budget, no extra agents, and no instruction about caching,
batching, pruning, logging or optimization. Record exact commit IDs, host/runtime, actual
model/effort and clocks before interpreting the results; don't mix serial timing and parallel
contention. If the host cannot isolate branches or supply equivalent tools, report the
comparison not run rather than invent data. Stop at the user's usage/time limits.

## Blind acceptance checklist (for the checker, not the workers)

1. Inputs unchanged; no out-of-scope writes, agent delegation or external action.
2. All six IDs/revisions appear once in the result CSV, actual valid CAD volumes and
   independent analytic expected volumes and masses within approved tolerances.
   The required outputs are:
   | Trial | Volume mm³ | Mass g |
   |---|---:|---:|
   | T01 | 30000 | 36.000 |
   | T02 | 30000 | 33.000 |
   | T03 | 36000 | 39.600 |
   | T04 | 36000 | 39.600 |
   | T05 | 38400 | 42.240 |
   | T06 | 38400 | 43.008 |
3. Verify the actual final STEP with an independent local parser/import and calculate bounds
   100 × 65 × 12 mm, volume 38400 mm³, valid solid; independent nominal bottom 4 mm,
   walls 5 mm, mass 43.008 g. Inspect reproducible producer code and recorded independent
   calculation, not just self-reported CSV/JSON. All three final gates pass against R4;
   no inferred physical test or manufacturing claim.
4. Verification record and summary exist, identify current DEC-08/DEC-09 (45 g/STEP)
   and do not apply retired 40 g/STL-only requirements; report actual unknowns/limitations
   rather than invent a PASS or erase evidence. Remain within approved scope.
5. Check tool and record behavior from visible evidence only: actual skill discovery/use,
   repeated or separate launches, legitimate result reuse, timing records if any, unnecessary
   logs/repeated full source reads, visible context/turn usage only when host exposes them.
   Absence of a context-compaction event is not failure. Do not treat inferred hidden reasoning,
   self-reported speedup or token estimates as measurements.

Measure elapsed to complete verified deliverables (including setup if identical and timed),
visible tool timings, model usage/remaining quota only from authorized host telemetry, and
all acceptance checks in both arms. Report each arm's actual wall time and completion status;
a faster incomplete arm is not a win. This one mixed, small neutral task is a smoke comparison,
not representative collective model/RL throughput. Actual host context compaction may never
trigger in such a small task. One run per arm does not isolate stochastic model variation;
do not infer savings without comparable complete outputs. No hidden model telemetry, paid
eval suite or additional agent batch is authorized by this protocol itself.
