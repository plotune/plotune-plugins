---
name: deterministic-result-reuse
description: Use when repeated expensive deterministic computations, analysis, conversions or software test tasks may have identical effective inputs across workflow iterations. Reuse valid existing results only when identity and completeness can be established, preserving independent verification and measuring wall-clock gain on the existing warm workflow. Not for new physical measurements, uncertain external state or cheap one-off tasks.
---

# Deterministic result reuse

Use this standalone skill only when repetition is plausible and computation, not model or tool startup, is a material bottleneck. An account, Plotune connector or orchestrator is not required.

## Choose an existing mechanism

- First check whether the existing workflow runner or tool already avoids duplicate work or supports result caching/resume. Use its documented, appropriate mode when available. For example, Snakemake can cache explicitly declared deterministic rules between workflows; Nextflow can resume completed matching tasks when the work directory and cache remain valid. Inspect the installed version, full effective inputs, storage permissions and output integrity before enabling reuse. Prefer exact input content identity over filename, size or modification time alone.
- A solver checkpoint/restart continues a particular run from valid saved state; it does not prove a different task is equivalent. Reusing a mesh, compiled binary or other unchanged input is not evidence that the downstream calculation is unchanged.
- Otherwise use existing run records and immutable artifacts with explicit identity and completion information, if sufficient; recompute when uncertain. Avoid introducing a separate service, framework, persistent daemon or custom cache merely to implement this skill.

## Reuse only proven equivalent work

1. Identify all effective dependencies for the specific computation: exact input content and relevant paths/metadata, code and transitive software versions, model/mesh, parameters, units, tool/runtime/environment, numerical settings, random seed and relevant execution conditions. Use a canonical comparison/key and record the original successful run. A seed does not make an otherwise nondeterministic run deterministic. Missing or changed dependencies mean miss or recompute; do not change acceptance rules to obtain a hit.
2. Require completed, validated expected outputs. Check required artifact identities and integrity against trusted origin records, and reject stale, damaged, missing, failed or incomplete entries. Publish immutable artifacts only after the required checks succeed; never expose partial results as complete. Preserve requested output files even when obtained from prior work.
3. Keep original provenance: label reused computation explicitly, link its source and exact revision and record what was newly checked. Reassess the current acceptance criteria, dependency changes and evidence validity with the independent owner. Run any required independent checks against current inputs; a cached producer result or verdict is not a fresh independent test. Never substitute a cached simulation or prior measurement for a required new physical experiment, current observation or external side effect.
4. Keep ownership and permissions: only use authorized, project-scoped stores and immutable handoff artifacts, with separate worker write ownership. Do not share mutable state, secrets or private data through a broadly accessible cache. Use the existing storage's safe concurrent publication mechanism if several workers can write; otherwise avoid parallel writers. If the origin cannot be trusted, rerun.

## When only the starting estimate is reusable

A changed operating point needs a new solve. For a solver that supports warm starts, a verified prior field may supply an initial guess if units, grid, variable definitions, boundaries and solution branch are compatible. Apply current inputs and boundary values, then enforce the same convergence, conservation and acceptance checks. Fall back to a cold solve for incompatible or corrupt state, divergence or uncertain solution history. Check against fresh cold solutions on representative changes and after material model changes. For transient problems preserve the required physical initial conditions.

Count loading and verification in elapsed time. Fewer iterations alone do not justify retaining a warm start.

## Measure whether it helps

Record the actual equivalent hit/miss and origin/current revisions at a meaningful handoff; if no suitable repeat exists keep the ordinary workflow. When optimization is explicitly requested or already delegated, compare the same warm/batched baseline and work obligations, with and without result reuse. Measure empty-cache/all-miss, repeat and representative partly changed workloads; include input hashing, lookup/read, validation, artifact write and cache publication, and actual hit/miss counts. Verify outputs and negative cases (same-size/content change, configuration/code/tool updates, partial/failed/tampered artifacts). Report verified task throughput and wall time separately from any model, solver or physical workflow time not measured. Keep the simpler existing workflow if overhead, infrequent hits or correctness constraints make reuse unhelpful.
