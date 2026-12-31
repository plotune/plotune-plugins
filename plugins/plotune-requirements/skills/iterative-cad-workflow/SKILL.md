---
name: iterative-cad-workflow
description: Use for repeated, dependent CAD or geometry operations, especially iterative design, analysis and software changes where tool startup or repeated geometry reads are costly. Reuse existing supported sessions or batch operations without losing reproducible artifacts, revision validity or independent verification. Not needed for a one-off export or non-CAD task.
---

# Iterative CAD workflow

Keep the user's CAD tools and deliverable formats. This skill works standalone; it requires no Plotune account, MCP server or other skill.

## Choose how to work

- At the first meaningful repeated operation record observed startup/elapsed time if available, or why it is unavailable. Choose an appropriate existing session, batch or independent run; if already batched or no benefit is established, keep it. Do not start a separate profiling project merely because this skill applies. Keep single operations simple. Batch known dependent steps when you do not need a decision between them. For interactive iteration, use an already available persistent Python, CAD console or notebook, if the host supports it; confirm the next operation really runs in the same session. Otherwise use independent runs with durable inputs and outputs. This skill does not create a persistent runtime.
- Keep a session scoped to one authorized worker and task, with input revisions or hashes, units, tool and software/configuration versions, and a checkpoint. Load expensive libraries once, and reuse unchanged inputs where appropriate. Record planned steps separately; do not batch away intermediate decisions, checks or required evidence.
- Native CAD objects or native serialized geometry may be useful for repeated exact operations. Meshes are not exact CAD geometry; only use the representation the operation needs. Profile conversions and prove any required geometric, assembly, metadata and round-trip invariants first. Keep requested STEP/STL or other exchange files; do not replace them by default or introduce a new format just to avoid a parser.

## Across iterations and workers

1. Determine which inputs each output used: geometry, software/configuration, analysis setup, units and tool versions. Read the authoritative revisions before the next operation. Use these identities in output records; keep required artifacts and results durably, not just in session memory.
2. On any input change, invalidate outputs and retained objects that depend on it. Reuse unaffected inputs only when the dependency record proves it. Recompute affected analysis and tests, including downstream software/analysis after geometry changes and analysis after software changes. If dependencies or the current state are uncertain, restart from a known checkpoint and recompute; never return a stale output as current.
3. Checkpoint only completed operations. If an operation fails, the session dies, the task changes or a state check fails, discard questionable mutable state, reload the last known checkpoint, compare against the current revisions and resume or rerun. Close the session at the end; use bounded memory and duration.
4. Keep worker writers and mutable sessions separate. Handoff the exact revisions, durable artifacts, validation results, unresolved findings and pointers to the authoritative state; don't rely on another worker seeing your interpreter. Independent verification uses current inputs and its own evidence, not the designer's or builder's cached conclusions.

## Local edits

For a repeated assembly or simulation, map each output to the parts, interfaces and settings it reads. Follow changed dependencies through the whole chain. For example, resizing a passage invalidates its solid, mesh, flow result and any shared downstream analysis. A separate passage can retain verified artifacts only when its inputs and boundary conditions are demonstrably independent. Shared pressure, contact or load constraints can couple both. If the dependency map is incomplete, rebuild the uncertain scope. Check the assembled result on the current revision every time.

## Verify the gain

When optimization is explicitly requested or already delegated, compare the same work and output obligations with and without reuse: wall time, startup/parse time where measurable, memory and failures. Check output equivalence or pre-agreed tolerances, input changes, stale-result rejection and restart. Do not skip a required analysis or change acceptance criteria for speed. Report measured local savings separately from total design/analysis/software-loop performance.
