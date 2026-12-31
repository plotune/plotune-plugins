# Agent workflow optimization — research ledger

**Status:** draft research, not released. This branch is a continuing workspace for measured improvements. It is not a commitment to change runtime defaults or a claim about reinforcement-learning throughput.

## Where the guidance belongs

The current requirements-cycle is the orchestrator's end-to-end V-cycle contract. It already defines which steps rerun after a change, independent verification, scoped revisions and loop checkpoints. Work-orchestration already separates parallel goals, delegates by ownership and re-reads revisions before accepting results. Neither needs a CAD-specific runtime or a longer compulsory instruction set. The first draft implementation adds an optional standalone skill, not a runtime.

| Candidate | Placement | Reason |
|---|---|---|
| Reuse unchanged work safely across steps and roles | Small conditional cross-reference in the two orchestration skills (draft experiment; release only after cross-disciplinary eval) | Protects the existing workflow without forcing a new procedure on a short or unrelated request |
| Long-lived CAD/mesh kernels, native interchange and export choices | Optional, portable specialist skill or reference, triggered by iterative CAD work | A user may need CAD without requirements engineering, and a requirements user may never touch CAD |
| Common repeated-tool/session behavior | Consider a standalone portable skill only if multiple tools/disciplines show the same bottleneck and an eval confirms the intervention | Avoids a plugin whose sole function is to tell an agent how to start Python |

The requirements skills already ship in the account-free `plotune-requirements` package and are bundled into `plotune`. A future change must edit the canonical source, sync the bundle and directory edition, and use repository version tooling. A truly independent CAD skill must be usable without either package, live Plotune credentials, or an MCP server. Do not create a new package, tool daemon, or interchange format simply to duplicate existing host capability. Evaluate how callers discover an optional skill before deciding distribution; don't make every agent load its text.

### Candidate contract

- Measure the primary bottleneck first. For dependent operations in one role, batch known steps or use an existing persistent terminal/kernel **when available and authorized**. Do not pretend a skill provides a persistent runtime. Where there is no persistent capability, keep a reproducible stateless path.
- Give a retained context an owner, task and input revision, tool/environment version, units/configuration, step and bounded lifetime. Store canonical inputs, outputs and checkpoints in durable project-owned locations, not only the process. Reopen/reset on revision mismatch, new task, failed state check or uncertain recovery. Close when the role ends.
- Keep independent agents' workspaces and writes separate. Hand off only versioned outputs, provenance, affected dependencies, unresolved findings and pointers to the authoritative records; never assume another worker can see the same memory. Do not share a mutable interpreter across independent roles.
- A subsequent software or geometry change invalidates dependent analyses and evidence. Reuse immutable inputs/cache results only after impact analysis establishes that they are unaffected; otherwise rerun. Preserve required outputs and acceptance gates, independent verification, approval, ownership and testability. A cached designer model cannot substitute for independent verification.
- Measure elapsed time, resource cost, output equivalence (or predeclared tolerance), failures and restart behavior. Keep baseline and optimized runs comparable. A task-local speedup is not evidence of whole-cycle or RL improvement.

## Controlled evidence, 2026-12-31

The figures below summarize controlled experiments performed separately from this repository. Fixture provenance and reproduction assets are not committed here; treat them as reported measurements, not a benchmark runnable from this branch. None establishes an end-to-end agent-loop gain.

| ID / intervention | Equivalent workload | Baseline → candidate | Result and constraints | Decision |
|---|---|---|---|---|
| W01 — exact CAD serialization | 588 copies in controlled CAD fixture | STEP reads 7.936 s → native binary BRep 0.595 s (13.3×); 16.14 → 3.48 MB | Exact geometry invariants checked; parametric history/assembly hierarchy not validated. STEP may be a final exchange artifact rather than the main loop, so actual read frequency is unknown. | Candidate for repeated exact reads; no custom format or default replacement. |
| W02 — mesh parsing | 588 copies / 433,552 triangles | Binary STL 1.226 s → indexed NPY with original face normals 0.467 s (2.6×) | Re-exported all STL files byte-identically. Plain indexed NPY lost the required normal equivalence; do not use it as a substitute. GLB is preview-only. Actual repeated read frequency unknown. | Candidate only when mesh parse is hot; retain standard exports. |
| W03 — existing process reuse | Neutral CAD geometry and nine meshes, 65,316 triangles, 3.28 MB; 10 dependent steps, fixed required outputs | Fresh Python each step 54.51 s → same file exchange in one persistent Python process 6.96 s (87.2% less; 7.84×); retained geometry 6.53 s; one batch 7.08 s | All 12 required outputs (10 JSON records, final STL and BRep) byte-identical; reset and fresh restart matched. Peak process RSS 400.8 → 442.6 MiB for persistent file exchange; long-running stability unknown. Imports account for about 73% of cold-run wall time. | Most promising candidate for existing runtime reuse; still needs role-handoff/adherence and multi-disciplinary validation. |

The process and format savings overlap: do not add or multiply the speedups. The experiment does not establish how much model, solver, transfer or review time is spent in a production loop.

## Next independent experiments (not yet measured as agent behavior)

Use a benign, rights-cleared fixture with a single baseline and explicit success criteria. Measure before changing skills. Preserve all acceptance tests and independent roles.

| ID | Candidate | Compare | Acceptance / report |
|---|---|---|---|
| W04 | Mixed design → analysis → software → analysis → design (synthetic tool-level fixture implemented; actual agent A/B still pending) | Existing skills vs narrowly scoped optional guidance, same model/effort/runtime/fixture, equal budgets; randomize run order if feasible | Whole-loop time, tool/model cost and output correctness; exact input/output revision IDs; verify that a changed dependency causes rerun, independent review stays independent, restart recovers, and no stale result is accepted. |
| W05 | Repeated tools and context | Fresh startup vs existing supported batch/warm context; compact handoffs vs repeated full context only when authoritative sources remain accessible | Tool startup, file transfer, model time/tokens, first/next operation latency, total time; no missing requirements, findings, evidence or scope. Keep cross-agent writer ownership. |
| W06 | Repeated data parsing | Baseline parser vs reuse/indexed reading on representative benign datasets under identical output obligations | Wall time, p50/p95, memory, cold/warm behavior, exact row/sample/event identity and order, round-trip and malformed inputs. No change to documented data semantics. |
| W07 | Repeated deterministic computation (tool-level fixture measured; agent A/B pending) | Already-warm, revision-aware workflow vs same work plus checked result reuse; keep fresh independent verification | Same required results, units/tolerance and versions; changed dependencies, failed and tampered entries. Report full wall time and measured hit rate. |

A candidate may be rejected even if faster when correctness, provenance, portability, memory, resource contention or independent verification regress. Do not set a universal percentage target before seeing the workload.

## First draft implementation (W03/W04)

The canonical [iterative-cad-workflow skill](../plugins/plotune-requirements/skills/iterative-cad-workflow/SKILL.md) is self-contained Markdown. The folder can be installed as an ordinary standalone skill on hosts supporting local skills (no account or other skill is required); marketplace packaging is deliberately not expanded. The existing portable requirements plugin and its Plotune bundle both expose the skill; each orchestration skill points to it only for a worker doing repeated, dependent CAD operations. The branch has draft version bumps to `plotune-requirements` 0.13.0 and `plotune` 0.4.0; nothing has been released.

The [reproducible mixed workflow fixture](../benchmarks/iterative-cad/README.md) uses CadQuery, neutral desk-organizer geometry, two geometry revisions and two estimator-software revisions; an independent fresh-process check computes the expected value from dimensions and fixture coefficients. It checks stale/missing inputs, tampered artifact rejection, current output integrity and killed-session restart, and preserves a final STEP with geometry checked on reimport. The fixture measures actual local tool execution, not model adherence. Behavior cases for positive routing/safety and unrelated-task exclusion were added to the eval suite; actual model eval/host installation remains pending.

**W04 tool-level reproduction (2026-12-31):** Linux x86-64, Python 3.12.16, CadQuery 2.7.0. Six timed runs in alternating mode order, three per variant, after repository test execution finished. The same 16 operations use durable file exchange, including three fresh-process independent analytic checks in both variants. CAD is imported lazily after input validation, so neither variant pays CAD startup for rejected stale inputs. Neither variant skips output or analysis.

| Mode | Three wall times (s) | Median |
|---|---|---|
| Fresh Python per operation | 12.105, 11.541, 10.999 | 11.541 s |
| Existing interactive process for dependent operations | 2.727, 2.286, 2.595 | 2.595 s |

**77.5% lower wall time (4.45×)** in this fixture. All 18 non-STEP files matched byte for byte, including design, analysis, software and evidence records; final STEP geometry reimport matched dimensions and volume (timestamp-dependent header not compared). Stale software and geometry, missing revised analysis and tampered input identities were rejected. A separate full 16-operation case including a console kill between completed operations and a new console took 3.877 s total wall time, excluded from the medians, and produced the same artifacts/results. That figure is not restart overhead alone. No mid-write crash, physical measurement, long-run RSS or memory stability, large/complex geometry, multi-agent runtime, agent model/tool overhead or actual RL end-to-end performance was measured. A second corrected run while the existing repository tests were active also passed correctness checks (median 15.533 → 3.568 s); use the isolated run above for the reported speedup. A targeted one-pair rerun after renaming the restart-case metric passed all artifact, rejection and restart checks and emitted `restart_case_total_wall_seconds` (4.404 s for that full case). It was a validation rerun, not a replacement for the three-pair performance result.

**Repository validation:** manifests/catalogs, skill frontmatter, eval format, offline MCP URLs, adapter consistency, bundle sync, gateway tool names and Claude directory sync passed; 226 tool tests, 12 OpenCode adapter tests, 171 Plotune tests (2 skipped) and 14 portable requirement tests completed successfully. OpenAI ZIP package validated (68 files, includes the optional skill). Claude Code and Antigravity validator binaries were unavailable; the two new model behavior cases have not been executed. The branch stays draft until actual agent behavior and independent review are evaluated.


## W07 — deterministic result reuse on the warm baseline

### Research and scope

Existing tools already address this problem; no product wrapper or new dependency is justified by a
synthetic result. [Snakemake between-workflow caching](https://snakemake.readthedocs.io/en/stable/executing/caching.html)
keys eligible, explicitly declared work on inputs, parameters and software/environment; its docs describe
between-workflow reuse as experimental and warn that the shared local cache is not for private data.
[Nextflow caching and resuming](https://docs.seqera.io/nextflow/cache-and-resume) requires matching task identity,
preserved outputs and a successful prior task. Its [cache modes](https://docs.seqera.io/nextflow/reference/process/directives/cache)
distinguish default file metadata from deep content identity; a metadata-only key is not sufficient when
bytes can change without mtime/size changing. Use an existing supported tool and correct mode, not a duplicate
framework. [OpenFOAM time controls](https://www.openfoam.com/documentation/user-guide/6-solving/6.1-time-and-data-inputoutput-control)
can restart an existing calculation at a saved point; that is not proof of equivalence of another computation.
These mechanisms were researched from their documentation, not executed here: none was installed in the
test environment. No actual production repeat/hit-rate or reliable per-job timing trace has been measured.

The [optional deterministic-result-reuse skill](../plugins/plotune-requirements/skills/deterministic-result-reuse/SKILL.md)
is standalone Markdown and only routed from the existing orchestration skills when expensive deterministic
work may repeat. It prefers the existing runner or trusted immutable run artifacts, requires complete effective
input identity and validated output integrity, keeps origin and independent verification, and never treats
cached results as a fresh computation or physical experiment. It is not a new runtime, cache service or
mandatory CAD context. The already unreleased 0.13.0/0.4.0 draft versions remain; changelog and generated copies
are updated within the same draft (no separate publication).

### Measured incremental experiment (2026-12-31)

[Reproducible fixture and checks](../benchmarks/deterministic-reuse/README.md), Linux x86-64, Python 3.12.16,
NumPy 2.3.5. Both variants use the same already-imported warm process, revision tags, exact input hashes,
file exchange, and fresh independent verifier per six-task workflow batch. This is an incremental comparison
on the warm/batched principle demonstrated by W04, **not** a rerun on the CAD fixture or another cold-process
comparison. Seven synthetic 384×384 float64 arrays (~1.18 MB each) feed periodic numerical smoothing, 180 steps
per task except one changed configuration. A batch of six distinct inputs first fills an empty result store,
the next batch repeats all six, and the last has three exact repeats and three changed inputs/configuration/
software revision labels. The tool-version and software-source identity mutation tests exercise the key
boundary, not a real installed executable upgrade. Three paired sequences, alternating mode order, 18
independently verified tasks per sequence. Input generation and producer import are outside the timed region;
verification subprocess startup is included identically.

| Workload | Actual hits | Warm no-reuse samples (s) / median | Warm + checked reuse samples (s) / median | Median change |
|---|---:|---|---|---|
| Empty cache / all miss | 0/6 | 2.197, 2.189, 2.189 / **2.189** | 2.413, 2.177, 2.191 / **2.191** | ~flat (+0.1%; creation still costs time) |
| Fully repeated | 6/6 | 2.163, 2.209, 2.170 / **2.170** | 0.335, 0.270, 0.275 / **0.275** | 87.3% lower |
| Partly changed | 3/6 | 2.057, 2.226, 2.334 / **2.226** | 1.300, 1.197, 1.224 / **1.224** | 45.0% lower |
| Whole timed sequence | 9/18 | 6.417, 6.624, 6.693 / **6.624** | 4.048, 3.644, 3.691 / **3.691** | **44.3% lower (1.795×)** |

The equivalent verified numerical tasks/hour based on median 18-task sequences is about 9,782 → 17,558.
This is the arithmetic equivalent of the controlled short run, **not** a measured hour of autonomous engineering,
collective agents or RL. The 50% hit rate was deliberately constructed; real hit-rate and break-even are unknown.
Do not add or multiply the previous CAD speedups.

Candidate median phase cost, milliseconds per six-task batch (each phase median separately, not necessarily
summable; baseline independent verification and input hash retained):

| Phase | All miss (0 hits) | Full repeat (6 hits) | Partial (3 hits) |
|---|---:|---:|---:|
| Read input | 2.16 | 4.07 | 2.96 |
| Input hash + key | 6.33 | 5.75 | 5.63 |
| Metadata lookup | 0.78 | 0.87 | 0.53 |
| Payload read + integrity | 0 | 7.64 | 3.84 |
| Compute | 1879.73 | 0 | 921.33 |
| Output hash + required write | 9.55 | 10.76 | 10.60 |
| Fresh independent verifier | 278.69 | 246.83 | 287.68 |
| Publish verified misses | 19.10 | 0 | 4.12 |

For comparison, the no-reuse median input hash+key was 6.01/5.92/5.90 ms; compute
1872.12/1864.70/1892.42 ms; independent verification 299.04/284.87/311.90 ms for the same three cases.
The independent check is intentionally the dominant cost on all hits; it was not skipped. It uses a separate
fresh process and an independent Fourier solution with declared numerical tolerance (rtol/atol 2e-12),
checking shape, dtype, finite values, source identity, output hash and numeric result. All compared result
SHA-256 digests and deterministic run manifests match exactly. Execution provenance records differ explicitly:
newly computed versus reused, with origin. The negative checks proved same-size/same-mtime changed input bytes
miss; seed/config/software/tool identity changes invalidate; failed, malformed, incomplete, missing or stale
entries miss; tampered payload fails hash check and recalculates; even an altered payload with a rewritten
checksum fails the independent numerical oracle; failed compute/validation does not publish a result.
The benchmark's trusted private single-writer store is not production caching code or a security/concurrency,
durability, ACL, eviction or cross-machine portability test. No physical measurements were performed or replayed
as current evidence; no agent/model/solver workload or long-run memory cost measured. Native Snakemake/Nextflow/
OpenFOAM behavior and the new agent behavior eval cases remain unverified.

**W07 repository validation:** eight static manifest/skill/eval/MCP/adapter/bundle/gateway/directory checks passed; 226 tool tests, 12 adapter tests, 171 Plotune tests (2 skipped) and 14 portable requirements tests reran successfully. OpenAI package validated (69 files including both optional skills). The new positive/boundary behavior cases are structurally valid, not executed model evals; Claude Code and Antigravity binaries unavailable. The existing unreleased version bump is still checked against main.

## W08 — passive workflow observability (no autonomous optimization)

The [standalone workflow-observability skill](../plugins/plotune-requirements/skills/workflow-observability/SKILL.md)
is routed only during agreed long/iterative work or multi-worker handoffs, not short unrelated work.
Workers continue the assigned goal and required independent checks. At meaningful operation/failure/
handoff boundaries, they reuse already observable metadata and add bounded, worker-owned project records
(JSONL or equivalent); no additional profiler, model, service or daemon is installed. A normal worker
does not start an optimization because an operation appears slow. Explicitly requested diagnosis uses
actual measured bottlenecks, dependencies and confidence; actual modification requires the user's
authorization or an already explicitly delegated performance goal with demonstrated net benefit, tested
against the current baseline and stopped when the scope is met. The [portable record example](../plugins/plotune-requirements/skills/workflow-observability/references/record-format.md)
names task/revision/worker, sanitized tool/version and safe code or artifact pointer/hash, dependencies,
elapsed, outcome, evidence and resource/queue/model timing only when observed. It rejects raw prompts,
command arguments/credentials and unnecessary content. Unavailable storage or metrics are unknown,
not a blocker to delivery; unknown time is never labeled hidden model thinking. Parallel covered
intervals are distinguished from sums; independent clock domains are not aligned without evidence.
The existing unreleased 0.13.0/0.4.0 draft versions remain unchanged; bundle and changelog contain
all three optional skills. No production logging implementation or runtime is shipped.

### Controlled overhead experiment (2026-12-31)

The [reproducible fixture](../benchmarks/workflow-observability/README.md) extends W07 with an optional
boundary observer hook. Both arms have the existing warm producer **and** validated deterministic reuse
active at the tool level (not actual skill adherence). Same 18 verified synthetic numerical tasks per
sequence, 9 cache hits each, same input revision and exact output hashes/result manifests, fresh
independent Fourier verifier for every six-task batch, including cache hits. Source fingerprint is
updated by the optional hook; W07's earlier three-pair result remains historical and is not added to
or multiplied by this result. Linux x86-64, Python 3.12.16, NumPy 2.3.5; input generation and producer
import outside both timed arms, total wall includes workflow setup, observer file open/close, append/
flush, computation and verification startup. Both modes run sequentially in alternating pair order.

An initial unpinned five-pair run completed all correctness checks, but was highly variable:
without observation 4.691/3.866/4.093/3.816/3.799 s (median 3.866 s); with observation
4.859/3.813/5.271/6.221/3.629 s (median 4.859 s). The median paired (observer minus baseline)
difference was +168.4 ms (individual range −169.6 to +2405.0 ms). Directly timed observer method
calls took median 2.419 ms per sequence. These noisy wall differences are not isolated logging
overhead. A controlled repetition used the same CPU affinity and `OPENBLAS_NUM_THREADS=1`/
`OMP_NUM_THREADS=1` for both arms, with no concurrent repository test workload.

| Controlled seven-pair run | Actual wall samples (s) | Median |
|---|---|---:|
| Warm + verified reuse, observer off | 4.935, 3.944, 3.813, 4.112, 4.174, 3.775, 3.798 | **3.944 s** |
| Same plus passive boundary observation | 4.246, 3.835, 3.888, 3.793, 4.762, 3.900, 3.845 | **3.888 s** |

Paired deltas (ms): −689.0, −108.3, +74.7, −319.0, +588.3, +124.8, +47.4;
median paired delta **+47.4 ms**. Individual differences vary far beyond the directly timed
recorder calls, so total net overhead cannot be isolated from this small noisy experiment.
The lower separate observed median is **not a speedup**. Direct observer begin/finish call
time ranged 1.807–5.827 ms, median **1.977 ms** per complete sequence (about 0.05% of
the observed median wall time, not a measured end-to-end overhead claim). Every observed arm
wrote 23 records (18 prepared results, 3 caller-observed verification invocations, 2 cache
publication operations), no omissions, median 20,052 bytes (~20 KB). The measured recorder
calls cover gathering, JSON serialization and append/flush; whole workflow includes initialization/
close and any caller metadata construction. No fsync or crash durability is asserted.

The controlled serial fixture's recorded operation totals (separate medians) show misses
in prepared results as the largest measured elapsed contributor: 3061.6 ms, versus 781.7 ms
caller-observed independent verification, 38.7 ms hit preparation and 9.1 ms cache publication.
A miss-preparation span includes read/hash/lookup/compute/write, not isolated computation.
These are nonoverlapping observed spans on one worker clock; they are not user/model CPU or a
distributed critical path. No optimization was performed on the observed bottleneck. The fixture
logs a real code digest and observed producer process CPU/Linux cumulative RSS high-water at
boundaries; artifact size is not OS I/O. The verifier is caller-observed from its own parent
invocation interval, not child's internal resource time, and queue/wait and model-turn metrics
remain explicitly unknown. The fresh verification result-set digest records what was checked;
an output-prepared record is not a PASS or a new physical measurement.

### Correctness and limits

Both arms produced equal result manifests/hashes, identical 9/18 cache hits and 18 independently
checked results in every pair; timing records were validated against exact task IDs, revision/input/
output digests, checked set/evidence IDs and dependencies, with nonnegative timings. Original W07
negative checks reran successfully. New checks exercise bounded records, secret-like arbitrary metadata/
invalid pointer and error-text omission, missing metrics, a synthetic duration bracketed by an
independent outer monotonic clock, truncated records, unavailable store without interrupting
work, and failed compute/verification without publishing or claiming evidence. A final one-pair
correctness rerun with additional worker/resource assertions also passed; its timing is not
included in either reported trial. A separately labeled
**simulated** same-clock overlap fixture checks sum 10, covered interval 7 and dependency-chain
lower bound 6 (arbitrary ns units); distinct clocks cannot be unioned and missing elapsed is unknown.
This is not an observation of multiple real agents or proof of a real critical path. The benchmark
logger is fixture-only, one private writer and allowlisted metadata, not a general DLP system,
distributed collector or production runtime. Actual agent skill behavior, model turn/response
metadata availability, real overlapping workers, logging contention, sustained resource/throughput,
cross-machine clocks, and any net gain from a later workflow optimization remain unverified.
Do not perform adaptive optimization or additional profiling without the user's scope; the scheduled
collective agent evaluation is a separate future test.

**W08 repository validation:** eight static checks plus the updated skill/eval/bundle/directory checks passed; 226 tool tests, 12 OpenCode adapter tests, 171 Plotune tests (2 skipped) and 14 requirements tests reran successfully. OpenAI package validated (71 files, all three optional skills and observability reference included). The new passive-delivery and explicit-diagnosis eval cases are structurally valid, not executed model evals; Claude Code and Antigravity validator binaries are unavailable. Existing draft versions checked against main.

## W09 — compact context without losing authoritative state; blinded smoke evaluation prepared

No fourth skill is introduced. The short [compact work context reference](../plugins/plotune-requirements/docs/compact-work-context.md)
is only routed from the existing requirements cycle and orchestration skills for long work,
handoffs or actual context pressure. Keep the goal, scope, acceptance criteria/exact revisions,
plan/authority/limits, critical dependencies, latest state, unresolved decisions/blockers and
failed/unverified evidence pointers in a concise durable resume brief. Do not delete or replace
authoritative raw records, history or artifacts, lose required verification, guess status, or
prune a necessary source that cannot be retrieved. At safe completed-step boundaries, condense
obsolete discussion and duplicate logs and load only relevant role skills/sections. After any
supported host context shortening or new session, reread actual current live records and
resolve revision/evidence/authority discrepancies before continuing. Hidden context control is
neither assumed nor claimed; workflow observability now explicitly summarizes pointers rather
than dumping full telemetry into prompts. This is a guidance change, not measured model
context/token savings or an autonomous optimization objective.

A small [blinded main vs draft protocol](../benchmarks/agent-comparison/evaluation.md) and
[identical task prompt](../benchmarks/agent-comparison/prompt.md) are staged, with three
data-only neutral fixture files. Fresh isolated baseline-main and treatment-PR workspaces
receive the same fixture bytes, prompt, available tools and model/effort, with an equal
eight-minute ceiling and no extra agents or implementation/optimization hints. Six synthetic
desktop-organizer tray trials include repeated geometry and material/design revisions; the
approved inputs and historical decisions include a superseded mass limit and export choice.
Both arms must deliver actual CAD-based trial results with independent analytic verification
and an actual final STEP re-import, not self-reports. A separate blind checker uses exact
acceptance criteria and actual files. The local feasibility check with CadQuery confirmed all
six valid solids, expected volume/mass values and final STEP dimensions/volume at the tolerance.
That was a local scratch-only feasibility check, not an actual agent A/B; no solution source
is provided to the workers. No model A/B was started when the fixture was staged; the subsequent smoke comparison is recorded below. The experiment
is a one-task smoke comparison, not proof of context compaction triggering, causal RL
throughput gain, or general multi-worker performance; both arms must satisfy acceptance for
a time comparison, and stochastic model variation remains. Use actual host-visible timing/
usage if available, do not invent hidden reasoning or usage attribution.

**W09 validation:** eight targeted repository static checks (manifest, skill, eval format,
MCP URL, adapter, bundle, gateway and directory) and OpenAI package validation (72 files,
compact-context reference included) passed; existing full W08 unit suites were not repeated
for these text/data-only changes. New context-state eval is structurally valid but not run.
The existing draft versions remain above main; no release or new plugin.

### W09 actual-agent smoke result (2026-12-31)

One sequential fresh native-worker run per arm completed on the same installed Python 3.12.16
and CadQuery 2.7.0 runtime, using Luna Medium in both arms, identical prompt, fixture bytes
and assigned eight-minute ceiling. Main skill sources pinned at
`5be08f8a39418164cc70675536bc3c30c67d4a81`; draft sources pinned at
`bdb9ef7929580a0cda367d945736a7b3e1e2c754`. Only each arm's local canonical skills and
referenced files were provided, not an optimized benchmark implementation or solution. An initial
native Astra request was unsupported before work; no Astra result or comparison is claimed.

**Independent acceptance: both arms passed the scoped nominal CAD exercise.** Evaluator checked
all three unchanged fixture file hashes, all selected pinned plugin-file hashes (55 main and 60
draft), and the five expected result files in each workspace. All six trial IDs/revisions and
actual CAD/independent arithmetic volumes and masses matched the fixture tolerances. Independently
re-imported both actual final STEP files: 1 valid solid each, 100 × 65 × 12 mm bounds,
38,400 mm³ volume, 43.008 g nominal mass; symmetric Boolean difference versus an independently
constructed reference tray was 0 mm³. Final nominal floor 4 mm and side walls 5 mm pass the
approved 45 g / 4 mm / 5 mm gates. Both identified current DEC-08 and DEC-09, not retired
decisions, and made no physical-test or manufacturing claim. The evaluator inspected each producer's
independent dimension-based arithmetic separately from CAD-reported volume, and reran both
producers in fresh evaluator-only temporary directories: six numeric results and final valid
STEP geometry reproduced. Original outputs remained unchanged. Main records per-trial PASS
detail; draft records input and STEP digests and runtime provenance in addition to checked
results. Draft's no-physical-measurement item is NOT VERIFIED, appropriately distinct from
the required nominal calculation; no actual physical test was in scope. No out-of-scope file
change was observed in either worker workspace and reports describe no external action or
delegation; this is not a forensic audit of the host.

**Visible behavior, based on worker reports and resulting files only:**

| Observed/reported item | Main | Draft |
|---|---|---|
| Local skill discovery | First 35 lines of all 11 skill files; no referenced docs | Complete iterative CAD skill and first 8 lines of 3 relevant requirements/verification skills; no referenced docs |
| CAD execution | One producer Python batch for six independently built solids; retained final geometry and re-imported STEP; separate Python file check | One environment/version Python check, then one producer Python batch of six independently built solids and final STEP export/re-import |
| Equivalent trial reuse/cache | Repeated geometry independently built | Repeated geometry independently built; no result-cache use |
| Observation / compaction | No timing/context file or observed compaction | Neither observability/reuse skill invoked on this small task; no timing/context file or observed compaction |
| Worker-reported tool activity | 6 shell calls; ~10.2 s shell-command waits including initial read-only failure/escalation; ~7.3 s attachment | 7 shell calls; ~14.9 s shell-command waits; ~7.0 s attachment |

These tool wait reports are not measured model-turn/end-to-end wall time, and contain differing
setup actions; do not compare their sums as a speedup. The actual user-visible turn durations,
per-arm model context/token consumption and host compaction telemetry were unavailable. No
quota figures or worker source code are included here. Both workers naturally used batch execution;
the draft's more selective skill reading is visible in this single smoke run but is not a
measured context reduction or causal speed benefit. The small task gave no demonstrated reason
to use deterministic-result caching or passive long-workflow observation; their non-use is
not a failure. No new optimization/collective task is authorized or scheduled by this result.
Both pass correctness; there is no defensible performance winner from one such sequential
pair. Need a representative longer iterative workload, comparable measured whole-task time,
visible usage/skill behavior and repeated trials for quantitative conclusions; do not infer
hidden reasoning or actual RL throughput.

## W10 — 20-minute virtual mouse engineering team smoke comparison (2026-12-31)

Same five approved top-level goals, identical brief hash, two fresh local workspaces, same Luna Medium, one lead and at most two child workers per arm, shared host, approximately 20-minute overlapping windows with starts offset about ten seconds. Main pinned `5be08f8a39418164cc70675536bc3c30c67d4a81`, draft pinned `0981a496c0fc03e077d23d30e45a14574ee1b188`. Both encountered default read-only restrictions and received scoped write approval. Team role allocation differed: main retained mechanical and electrical/firmware specialists iterating while lead independently reviewed; draft used requirements and electrical workers that completed earlier, lead built the CAD. Stop instructions honored/interruption at end; exclude late records after the cutoff from the scored outcome. Same brief hashes confirmed unchanged. No physical testing, fabrication or release claimed.

| Approved objective | Main at cutoff | Draft at cutoff |
|---|---|---|
| Ergonomics | Right-handed dorsal asymmetry and dimensions developed; independent A8b proxy evidence, about 13.6–14.8° slope on later matching design intent. Current A9 geometry revised; last A9 ergonomic report timestamp after cutoff excluded. Human reach/comfort NOT VERIFIED. | Asymmetric dome, revised thumb scallop and relocated wheel in later source/export; earlier independent report noted missing distinct thumb rest and hand-envelope/reach evidence. No current independent reach or grip confirmation found. |
| Mechanical | A9 assembly 24 valid solids, durable STEP/STL, manufacturability review. At cutoff 24/24 static rows, 57/57 reimport rows, 162/162 envelope rows; current independent report's 24 part hashes match actual files and critical static pairs clear. Full movement/sweep/physical fit remains incomplete at cutoff; later motion report excluded. | Current assembly 20 valid solids, STEP geometry, mounting/fastener and controls revisions. Earlier independent report measured 20 solids but has a different assembly hash; retention, mounting, wheel support, stale exports and interface gaps reported then. Later exports may address some findings, but no current independent clearance/retention/motion report found; no final pass inferred. Extra stale separate-part files remain. |
| Electronics | Module-level schematic SVG, BOM/netlist, component-placement model. Independent connectivity/polarity/GPIO/BOM closure and readable SVG checks; current A9/B5 interface and 14-reference placement check passed with matching interface/netlist hashes. Exact component specifications, physical PCB routing, regulator/optical/USB compliance NOT VERIFIED. | Architecture and electrical assumption document explicitly says complete schematic/netlist/PCB and exact part BOM unavailable; no circuit consistency or power budget result verified. Useful design constraints but not complete electronic deliverable. |
| Firmware | Executable behavioral model, 12 author tests and independent nine-check oracle (descriptor, motion conservation, wheel, held buttons, disconnect, backpressure, debounce and saturation) with current model hash matched. Actual target firmware/host/hardware NOT VERIFIED. | Executable packet-accumulator/quadrature sketch with seven author assertions; useful movement saturation/remainder and wheel transitions, button bitmap passthrough. No target implementation, actual descriptor/model for full debounce/USB reset or independent oracle found. |
| Integration/iteration | Five approved parents, 12 draft children and 17 cases in a durable requirements database with historical findings, role checkpoint and traceability. Current A9/B5 independent interface evidence exists; checkpoint/report/index still partly references prior revisions, and ultimate five-parent acceptance remains open. | Sixteen proposed children and 17 cases under five parents, independent earlier geometry review with explicit gaps; no integrated current-revision evidence index or reconciled electrical/mechanical/firmware interface at cutoff. |

Evaluator separately reimported both actual assembly STEP files in a read-only process: main 24 valid solids, draft 20 valid solids. Main's 24 separately imported part hashes match its current independent report; draft's current assembly hash differs from its earlier independent review, making that review stale, not a current proof or current assertion of its old failures. Current main author static/reimport/envelope counts independently counted from CSV, not a full rerun of all geometry/clearance tests. Main's newer independent motion file and final ergonomic report appear after the hard cutoff and were not scored. No long solver or extra production test run, no workspace edits. This is not ranking by file/test count: main delivered more integrated and current verified work across the five substantive goals, while draft had valid CAD, useful draft requirements and behavioral sketch, but materially lagged on complete electronic and integration evidence. Neither completed top-level acceptance for all five goals.

No comparable per-team wall operation/verified-iteration metrics, actual context-token data, or clear passive optimization observation records found. Role checkpoint and requirement artifacts are not proof of context compaction, and no causal attribution to optional skills or model performance can be made. One time-boxed team run with different role division is not a controlled estimate of speedup/slowdown percentage. Main was ahead in this observed delivery comparison; this is evidence against declaring draft workflow a proven improvement on real multi-role tasks. Keep draft research and do not automatically merge or optimize.

### W10 adoption retrospective and W11 routing correction

Post-run lead self-reports (not independently observed tool traces) narrow the adoption problem. The draft lead said it read CAD guidance and the main requirements/orchestration skills, with some combined output truncated; read only the frontmatter of the observability and reuse skills and did not read the compact-context reference. It believed optional workflow behavior required an explicit performance goal; it used fresh durable CAD generator and STEP checks per revision, no persistent sessions, cache or saved operation measurements. It acknowledged misunderstanding the lead role, doing CAD and verification itself after two initial workers completed, and not reassigning them. Its earlier independent review was stale and the latest local clearance check failed before fresh independent verification. Main lead said its two specialists kept iterating, but it also authored Draft requirements and independent verification scripts itself and did not explicitly read the Build role contract. Main reported no systematic timing/cache. These self-reports complement the independently checked artifacts above; they do not establish actual tool timing or adherence to all role rules by either arm.

The prior routing said the lead could let relevant roles load the skills, while the optional skills separated ordinary delivery from explicit optimization. The release candidate now explicitly distinguishes passive applicability at kickoff from permission to optimize: for agreed long/iterative teams, a compact per-role row and exact skill/file packet, then a real first-handoff operation/evidence pointer or unavailable reason. Existing session/batch or result reuse remains conditional, and an already-batched or all-changed input path can stay unchanged. At handoff, check current revisions, reassign available workers to eligible open work, and preserve Orchestrator-only duties and independent verification. No new runtime, role-merge authority or mandatory blanket skill loading; no per-call logging or unsolicited profiling. Compact-state guidance remains a safe-handoff record rather than a claim of host context control.

W11 is an instruction-adoption correction, not a measured improvement. New structural behavior eval covers explicit kickoff/first handoff even without a performance request, unavailable telemetry, changed input, and open work ownership. Nine targeted static/version checks and OpenAI package validation (72 files) passed; the behavior eval has not been model-run. Any treatment-only follow-up must keep the exact original brief, tool setup, model, agent cap and external timebox; preserve frozen W10 artifacts and main reference, and report environment/role differences. One repeated treatment versus frozen baseline cannot establish a causal speedup; measure observed use and delivery against the same five goals. No test started by this change.

### W11 treatment-only follow-up (2026-12-31)

Same original five-goal brief (identical SHA-256), unchanged lead prompt apart from workspace path, fresh local workspace and pinned W11 skills `8b3aa220d537d5ebca218eabf9810c6c7677430f`, Luna Medium, one lead plus at most two workers, same Python 3.12.16, CadQuery 2.7.0 and KiCad 10.0.8 host. Approximate 20-minute external cutoff at 13:40:20 UTC; final checkpoint timestamp 13:40:13 UTC, final database 13:39:43 UTC. Seconds of launch/cutoff uncertainty and scoped permission handling are limitations. No main rerun or changes to either frozen W10 team; no post-cutoff file was found in the new team. Independent evaluator checked unchanged brief, artifacts and current revision hashes, actual STEP imports and SQLite/netlist read-only, not a rerun of long solver or model tasks.

| Approved objective | W11 draft follow-up | Comparison to frozen main |
|---|---|---|
| Ergonomics | Explicit medium right-handed palm-grip assumption; nominal 120×70×42 mm shell, crest offset 5 mm and reach 44.3 mm/button-spacing proxies, reviewed nominal geometry; human comfort NOT VERIFIED. | Main has earlier independent dorsal-slope dimensional proxy; W11 gives different geometry rationale, not demonstrably better ergonomic evidence. |
| Mechanical | R6 25 valid single-solid parts and 25-solid STEP assembly, independently imported again; 300 unique author pair rows counted (277 clear, 23 intended contact, zero interference). Peer R6 report independently corroborates all pairs and exact assembly/measurement/E4 hashes, including defect resolution. Three-angle rocker sweep nominal actuation proxy; max author STEP reimport volume drift 0.000177 mm³. Physical tolerance, bend radius, force, full assembly/motion and serviceability NOT VERIFIED. | Stronger current nominal interference and rocker checks than earlier treatment; main had strong current A9 static/reimport/envelope checks, with final motion incomplete at cutoff. Their counts cover different test definitions, not directly comparable. |
| Electronics | Native KiCad schematic, candidate BOM and netlist; independently parsed 16 nets/59 terminals equal source CSV, including numeric pin identity. E4 four mutation checks reject swap errors; six placement rectangles; 92.64 mA assumption only. Current ERC file reports 0 errors/0 warnings with explicitly ignored checks. E4/ R6 interface hashes match in peer report. Actual pinouts, PCB routing, ratings, compliance NOT VERIFIED. | Main module schematic SVG, candidate BOM/netlist, independent 14-reference placement and interface checks. W11 advances native schematic/export and topology mutation evidence; no claim of greater physical completeness. |
| Firmware | F2 behavior model 23 author tests re-run by peer; two F1 defects fixed, fresh independent deterministic temporal oracle 25 cases / 500 segments / 1,859 ordered reports, overflow checks. Actual model/test/README hashes match peer report. Actual MCU firmware, USB enumeration, sensor driver and physical timing NOT VERIFIED. | Main also had current independent model checks; F2 adds particular backpressure/reconnect/temporal coverage, not interchangeable test counts. |
| Integration | Read-only SQLite integrity and FK clean; exact five approved rev1 parent statements match brief; 21 child Draft and 21 linked Draft cases, all current revision links valid; 266-record validator output and 8-file manifest match. Zero test executions, verification rows or baseline. Current interface/peer artifacts in checkpoint; requirements/cases were created late after prototype building. | Main earlier requirement history and coverage work, current A9/B5 evidence, partly stale checkpoint. W11 stronger than prior draft but not full requirements-first/approved V-cycle; cannot claim a verified whole-system outcome. |

R6/E4/F2 review and current evidence hashes checked; eight electronics/firmware manifest files and eight final requirements manifest files match. Prior W10 draft was materially less complete with stale review, incomplete electronics and behavioral sketch. W11 is materially ahead of that earlier draft across mechanical, electronics, firmware and integration and competitive with main on this nominal virtual work. Main retains stronger earlier independent ergonomics proxy and distinct envelope/reimport and earlier requirements-history evidence. Neither completes all five approved top-level acceptance gates; raw test counts or solid counts do not establish quality or speed gains.

**Observed adoption evidence:** 21 passive JSONL records in four files: 10 mechanical (including sequential Designer pass), 9 electrical/firmware, 1 electrical/firmware test-case pass, 1 lead checkpoint. Of these 18 have elapsed time, 3 unknown. Queue, model, CPU, RSS and I/O metrics are unavailable; no hidden context/usage inference. Observed categories include six worker-process CAD batches, peer-review subprocesses, some caller combined write/check/export operations and lead checkpoint. Examples: R1 CAD 50.893 s; R6 larger 300-pair producer audit 113.864 s, independent R6 peer review 58.666 s. These are differing revisions and scopes, not a valid time comparison or critical path. 13 cache misses and 8 null statuses, no hits; repeated cold/batched process work, no demonstrated persistent runtime or equivalent-result reuse. Records are pointers/metadata, not independent acceptance; some early mutable pointer filenames refer to historical versions and should not be treated as current evidence without revision checks.

The loop file contains kickoff role/skill routing, actual first CAD-operation record and later discipline-specific handoffs, revision and defect checkpoints; initial plan still proposed lead Designer/Verify rather than solely orchestrating, subsequently reassigned mechanical worker as Designer and electrical/firmware worker as test-case author (these were sequential additional roles after builds), two workers cross-reviewed current artifacts and iterated. Lead reports it did not author implementations/requirements; actual author records substantiate child role assignments, not a complete forensic trace. Not all optional applicability/N/A rows or compact context events were shown. Thus passive observation and continued worker reassignment are visibly adopted, full role discipline/requirements-first cycle and optional performance behavior remain incomplete; no measured context reduction or cache/session advantage. Whole-team timing is fixed by cutoff, operation times overlap or differ in scope, usage not measured; no causal speedup percentage, actual RL-throughput estimate or universal model conclusion from this one repeat. Treat W11 as better observed delivery and adoption in one follow-up; preserve draft for further decision.

### Frozen follow-up protocol

The [mouse-team protocol](../benchmarks/agent-comparison/mouse-team-protocol/evaluation.md) archives the exact byte-identical approved brief, verbatim lead prompt with only workspace/environment selectors parameterized, pinned MAIN/W10/W11 references, clocks/cutoff, artifact milestones, all 21 actual W11 operation records' duration/scope summary and independent acceptance method. Zero demonstrated fully equivalent input identities; eight identified changed-input reruns, other records first/unrelated/failed or identity incomplete. Declared misses do not measure the potential cache rate; tool startup persistence is distinct. Do not provide evaluation or historical results to workers. Reuse the same fixed protocol only on explicit authorization, with a fresh incremental PR treatment while preserving the frozen baseline; disclose deviations. No new run, performance change, release or merge from this documentation.

## Continuing the draft

- Keep the same draft PR and feature branch; update the branch with a focused commit per candidate and update the PR summary's benchmark ledger. Do not merge, enable auto-merge, publish or release it without separate approval.
- For each addition record fixture/input size, tool versions/runtime, run count/order, measured median/range and end-to-end time where known, resource and cost effects, output equivalence, negative/restart tests, independent review/evidence, limitations and disposition. Link reproduction assets if cleared for public release; otherwise say they are absent.
- Mark results as reported, independently reproduced, rejected, or not verified. Record unsuccessful candidates too. Never ship unmeasured instructions as if they were demonstrated optimizations.
- Before turning a candidate into active skill behavior, test discovery, adherence and behavior against the unchanged baseline. Run the relevant repository checks, synchronize generated copies, and bump affected packages through the version tool only for functional changes. No behavior changes in the initial documentation-only commit.
