# Agent workflow optimization — research ledger

**Status:** draft research, not released. This branch is a continuing workspace for measured improvements. It is not a commitment to change runtime defaults or a claim about reinforcement-learning throughput.

## Where the guidance belongs

The current requirements-cycle is the orchestrator's end-to-end V-cycle contract. It already defines which steps rerun after a change, independent verification, scoped revisions and loop checkpoints. Work-orchestration already separates parallel goals, delegates by ownership and re-reads revisions before accepting results. Neither needs a CAD-specific runtime or a longer compulsory instruction set.

| Candidate | Placement | Reason |
|---|---|---|
| Reuse unchanged work safely across steps and roles | Small conditional cross-reference in the two orchestration skills, **if** a cross-disciplinary eval shows benefit | Protects the existing workflow without forcing a new procedure on a short or unrelated request |
| Long-lived CAD/mesh kernels, native interchange and export choices | Optional, portable specialist skill or reference, triggered by iterative CAD work | A user may need CAD without requirements engineering, and a requirements user may never touch CAD |
| Common repeated-tool/session behavior | Consider a standalone portable skill only if multiple tools/disciplines show the same bottleneck and an eval confirms the intervention | Avoids a plugin whose sole function is to tell an agent how to start Python |

The requirements skills already ship in the account-free `plotune-requirements` package and are bundled into `plotune`. A future change must edit the canonical source, sync the bundle and directory edition, and use repository version tooling. A truly independent CAD skill must be usable without either package, live Plotune credentials, or an MCP server. Do not create a new package, tool daemon, or interchange format simply to duplicate existing host capability. Evaluate how callers discover an optional skill before deciding distribution; don't make every agent load its text.

### Candidate contract (proposal, not active instructions)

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

## Next independent experiments (unmeasured)

Use a benign, rights-cleared fixture with a single baseline and explicit success criteria. Measure before changing skills. Preserve all acceptance tests and independent roles.

| ID | Candidate | Compare | Acceptance / report |
|---|---|---|---|
| W04 | Mixed design → analysis → software → analysis → design | Existing skills vs narrowly scoped optional guidance, same model/effort/runtime/fixture, equal budgets; randomize run order if feasible | Whole-loop time, tool/model cost and output correctness; exact input/output revision IDs; verify that a changed dependency causes rerun, independent review stays independent, restart recovers, and no stale result is accepted. |
| W05 | Repeated tools and context | Fresh startup vs existing supported batch/warm context; compact handoffs vs repeated full context only when authoritative sources remain accessible | Tool startup, file transfer, model time/tokens, first/next operation latency, total time; no missing requirements, findings, evidence or scope. Keep cross-agent writer ownership. |
| W06 | Repeated data parsing | Baseline parser vs reuse/indexed reading on representative benign datasets under identical output obligations | Wall time, p50/p95, memory, cold/warm behavior, exact row/sample/event identity and order, round-trip and malformed inputs. No change to documented data semantics. |
| W07 | Repeated analysis | Full recomputation vs reuse of proven unchanged inputs/results; keep separate fresh verification | Same required results, units/tolerance and versions; changed dependency, failed run and restart tests. Time separately from solver/model work; report retained versus recomputed evidence. |

A candidate may be rejected even if faster when correctness, provenance, portability, memory, resource contention or independent verification regress. Do not set a universal percentage target before seeing the workload.

## Continuing the draft

- Keep the same draft PR and feature branch; update the branch with a focused commit per candidate and update the PR summary's benchmark ledger. Do not merge, enable auto-merge, publish or release it without separate approval.
- For each addition record fixture/input size, tool versions/runtime, run count/order, measured median/range and end-to-end time where known, resource and cost effects, output equivalence, negative/restart tests, independent review/evidence, limitations and disposition. Link reproduction assets if cleared for public release; otherwise say they are absent.
- Mark results as reported, independently reproduced, rejected, or not verified. Record unsuccessful candidates too. Never ship unmeasured instructions as if they were demonstrated optimizations.
- Before turning a candidate into active skill behavior, test discovery, adherence and behavior against the unchanged baseline. Run the relevant repository checks, synchronize generated copies, and bump affected packages through the version tool only for functional changes. No behavior changes in the initial documentation-only commit.
