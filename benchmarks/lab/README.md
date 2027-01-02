# Local lab runner measurements

Use Linux with Python 3.10+ and two available CPUs. From this directory run

```sh
python3 bench.py > run.json
python3 summarize.py < run.json
```

The benchmark creates its own private temporary labs, approves only the two
bundled arithmetic examples for the experiment and removes its temporary data.
There is no project input. Tests run separately with
`python -m unittest discover -s plugins/plotune-requirements/tests -p test_lab.py`
from the repository root. The [engineering benchmarks](../engineering/README.md)
cover selective rebuilds, cold versus warm water flow and early verification.

## Method

One warmup pair and 16 measured pairs per case with alternating order on
a Linux host with a two-CPU quota. Times are monotonic seconds. The observations
are small synthetic jobs, with shared-host variability. Compare the median of
each arm. These are separate interventions and their gains cannot be added.

- **Schedule.** Two independent integer sums and two separate closed-form checks.
  The same runner uses one slot or up to two CPU slots, with a 5 ms polling
  interval in both arms. Timing includes interpreter launches, validation,
  reporting and final checkpoint. It excludes initial lab and policy setup.
- **Recovery.** Inject a supervisor exception after a completed pair, leaving a
  claim for the next job. Compare time from restart through checkpoint for
  resubmitting the entire graph versus resuming. Both use one slot. Validate
  all four result files against known bytes. This is a controlled interruption,
  not a power-loss or external side-effect test.
- **Observation.** Time identical numerical work, JSON serialization, hashing,
  file write and readback, with and without one inline record commit. For
  **batch**, run eight operations per arm and import eight records together.
  No extra CLI startup or daily report generation is charged to these inline
  cases. Use an existing process or import batches at a handoff. Per-call
  process launch can dominate small jobs.
- **Simulated month.** Ingest 1,000 dated observations on each of 30 synthetic
  days, generate daily reports, reopen SQLite halfway through and verify the
  cumulative count and comparison. The database size excludes job artifacts.
  Peak RSS is measured separately for the parent and largest child over the
  invocation. It is not aggregate concurrent memory.

## Earlier trials

[Initial trial](initial.json) used rollback journaling. Recording one operation
at a time increased median elapsed time by 10.6%. [Pilot](pilot.json) used
SQLite write-ahead logging with synchronous commits and bounded batch imports.
Single-record overhead was still 9.2%. The batch median was 2.9% lower than
the uninstrumented arm, within noisy timing variation. Logging itself costs
time. These earlier development snapshots predate the direct recording timer.
Set LAB_ROLLBACK_JOURNAL=1 for a rollback journal control with the current code.

## Final run

[Raw pairs and aggregates](results.json), Python 3.13.5. Values in seconds.

| Case | Baseline median (range) | Candidate median (range) |
|---|---:|---:|
| Schedule | 0.250 (0.197–0.401) | 0.135 (0.111–0.192) |
| Recovery | 0.223 (0.171–0.310) | 0.127 (0.088–0.190) |
| Observation | 0.066 (0.043–0.093) | 0.072 (0.051–0.100) |
| Batch of eight | 0.457 (0.373–0.617) | 0.425 (0.361–0.619) |

Scheduling reduced median wall time by 45.9% and recovery by 43.1% for these
fixtures. Per-operation observation increased median wall time by 8.1%. The
batched arm was 7.0% faster in this sample despite doing more work, so use
direct instrumentation to interpret the noisy comparison. The median fraction
of timed work spent recording events was 3.50% individually and 0.73% batched.
Only the direct batched measurement met the 2% target. Confirm end-to-end costs
on the target machine before broad rollout.

The simulated month retained 30,000 events in 11,837,440 database bytes.
Median daily reporting took 20 ms and cumulative reporting took 393 ms.
The simulation took 4.37 s. Peak parent and child RSS were 62 and 18 MiB.
This measures storage and aggregation over simulated dates. Continuous uptime,
hosted agent behavior and real lab throughput remain unmeasured.
