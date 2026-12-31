---
name: workflow-observability
description: Use for agreed long or iterative engineering workflows, multiple-worker handoffs, or explicit requests to diagnose workflow timing from observed records. Collect lightweight operation evidence without changing the task, and identify measured bottlenecks if asked. Not for short one-off tasks or unsolicited self-optimization.
---

# Workflow observability

Observation is part of delivery, not a new optimization objective. This standalone skill needs no account, connector, daemon, profiling service or new runtime.

## Work normally and record only what is available

- For an eligible long or iterative workflow, use existing observable tool/host timing and result metadata by default where available. At meaningful completed operation, failure, blocked-step or handoff boundaries, append a compact record in the authorized project store. In team work return one actual record or pointer at the first meaningful handoff (or a specific reason unavailable); do not wait for an explicit performance request. Reuse existing equivalent records; do not log every tiny call, launch profiling runs, inspect unrelated files or interrupt the assigned work to improve the logger.
- Prefer a worker-owned append-only JSONL file or equivalent project records. Use a small bounded record/size/time budget within the agreed scope and one writer per file; stop adding detail at the limit and mark the coverage gap. Do not interrupt delivery to negotiate ordinary logging; obtain agreement only for expanding the scope or materially increasing overhead. If storage/metadata is unavailable, record that fact when possible and continue the main work. No new sharing, services, credentials or external transfers are implied.
- Use the [record format](references/record-format.md) for task, revision, worker, sanitized tool/version and safe code/artifact/evidence identity, dependencies, outcome and observable elapsed time. Record known CPU, RSS, I/O, queue/wait and cache information only when already provided or cheap at a boundary. Distinguish wall time from process CPU and high-water RSS from per-operation memory. A reused result is not a fresh computation. Refer to code by authorized project pointer and exact revision or hash, not a code dump.
- Record only visible model turn/response or coding/tool elapsed time when the host actually exposes it; unknown means null. Do not infer hidden reasoning, claim unobserved gaps are model thinking, read private session internals, or persist raw prompts, arguments, credentials or unnecessary content. Store only approved pseudonymous IDs, sanitized names and pointers/hashes; never assume arbitrary text can be made safe by filtering.
- Observations are not acceptance evidence by themselves. Keep independent roles, revised input identity, required analysis/tests, approvals and delivery criteria intact. Link real evidence separately and report failures honestly.

For multi-day labs, use [long-running-lab](../long-running-lab/SKILL.md). Batch small observations at handoffs. Distinguish the frozen workload, stage, revision and independent acceptance. Keep a comparable baseline before enabling an optimization in an agreed pilot. Report daily local coverage and downtime where observed.

## Diagnose when asked

Only diagnose optimization candidates on an explicit user request or where performance optimization is already an agreed part of scope. Otherwise report the normal delivery outcome; leave the records for later. A slow operation alone does not authorize unrequested changes to the agent, model, tools, workflow or product.

- Start from the current already-optimized workflow and authoritative records. Read only the relevant rows and use a bounded summary with exact record pointers; do not load/dump whole telemetry logs into context. Report observed operation and handoff wall time, blocked conditions and coverage, and the largest **proven** contributor to elapsed time. Distinguish summed work durations from wall time with parallel overlap; use comparable clock intervals only within a known shared clock domain. For separate clocks, use dependencies and orchestrator-observed handoffs; leave unknown gaps unknown. A longest dependency chain of known durations is a lower bound, not automatically the measured critical path.
- Name a concrete candidate, expected net time gain after overhead, confidence and unknowns; if the evidence is insufficient, say so rather than recommend a speculative optimization. Do not change the workflow merely because a record exists. If the user authorizes an optimization (or it was already explicitly delegated with demonstrated net benefit), use a bounded comparison of equivalent workload against the current baseline, preserve all goal/evidence checks, and stop when the scope is met or no benefit is established. No indefinite self-optimization.
