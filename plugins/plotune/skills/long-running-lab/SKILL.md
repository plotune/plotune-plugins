---
name: long-running-lab
description: Use when engineering work is to run unattended or over several days - autopilot delivery of a named deliverable or a requirements set, a standing team of agents, or resuming such a run after a stop. Not for a feature built while the user is there (requirements-cycle), an idea worked out on autopilot (idea-to-requirements), a single build, a question or a read-only coverage review.
---

# Long-running engineering lab

Keep the user's engineering outcome primary. Work through routine, reversible decisions in the authority already granted. Do not require the user to operate a queue, write a policy, supply telemetry or answer a questionnaire before useful work starts.

## Choose the starting point

Read the project guide, live scope, current revisions, existing artifacts, team limits and last checkpoint first. Use [requirements-cycle](../requirements-cycle/SKILL.md) for delivery, including its role boundaries and approval gates.

- **Deliverable first.** Turn the named deliverable into a short working plan and observable acceptance outcomes. Find existing requirements before adding any. Have Designer capture missing needs and proposed criteria as Drafts and Verify define matching cases. Use reversible assumptions for exploratory work, label them and keep unresolved acceptance limits open. Continue authorized design, virtual checks and preparation while decisions are pending.
- **Requirements first.** Start from the user's selected revision set or frozen baseline. Inventory each parent, children, acceptance outcomes, linked cases and current evidence. For each gap, use [requirement-decomposition](../requirement-decomposition/SKILL.md) to derive only missing testable obligations. Designer saves Draft children with real parent links and reads back assigned IDs. Verify drafts or updates cases against the exact parent and child revisions, including already testable parents without children. Cover setup, steps, expected result, test level, evidence needed and relevant failure conditions. Designer checks coverage. Do this before the affected build. Reuse matching records on resume. A child case does not automatically cover the parent.
- If the user requested only decomposition and cases, stop after that deliverable. With write access use the authorized store and read back the links. Otherwise return unsaved proposals through the existing [file handoff](../requirements-cycle/roles/file-handoff.md) or equivalent. Never change frozen scope, silently create a second requirements store or report a saved Draft as approved.

Autopilot authorizes initiative within the requested scope. It does not itself delegate approval, purchases, hardware access, publishing, extra model sessions or release. Honor the host and project rules. Batch unresolved decisions at natural checkpoints. Keep independent work moving. If nothing eligible remains, leave an actionable handover instead of polling a model.

## Run a bounded iteration

1. Record the intended outcome, responsible roles, revision, prerequisites, remaining budget and next check in the existing loop state. Reconcile authoritative records on every restart. No full history reload is required.
2. Prefer existing project tools. Keep resource reservations below the host's actual limits. Dispatch the oldest ready independent checks promptly. Avoid concurrent writers, nested oversubscription and running jobs past the stop time. Under contention reduce concurrency.
3. Treat each completed output as immutable. Link its input identity and revision to the next step. Recompute downstream effects on edits, including shared interfaces. Compare returned identities again before use. A checker job is one tool result. Preserve independent role review, final integration, approvals and required physical evidence.
4. Record key boundaries through [workflow-observability](../workflow-observability/SKILL.md). Keep an unresolved item and its owner until the live record changes. Check decisions and evidence against the selected revisions with [verification-coverage](../verification-coverage/SKILL.md).
5. Checkpoint before handoff or a limit. Record completed outcomes, running or interrupted work, missing evidence, remaining authority and the next action. Resume completed steps only after checking identities. For uncertain side effects, inspect the actual result before any retry.

## Tool choices

- CAD and simulation: apply [iterative-cad-workflow](../iterative-cad-workflow/SKILL.md) and [deterministic-result-reuse](../deterministic-result-reuse/SKILL.md). Preserve exact clearances even if conservative bounds can rule out intersections. Warm solver fields only on compatible grids and operating regimes. Check convergence and compare representative cold solves.
- Electronics: on a frozen project, independent netlist export and electrical rules checks can overlap with isolated settings and separate outputs. Preserve all diagnostic severities, failure exit codes and both artifacts. Avoid sharing mutable project state.
- Software: use supported incremental builds and dependency-aware tests. Include generated sources, flags and toolchain in the identity. Always run required independent and integration suites.

## Optional local tools

<!-- full-plugin-only -->
For local SQLite/CSV requirements run `../../scripts/review.py gaps` before and after drafting to identify missing or incomplete case links. Use the [local guide](../../docs/long-running-lab.md) and `../../scripts/lab.py` only in an authorized private lab. Agents can prepare and submit approved jobs themselves. Reuse the approved policy digest from trusted project configuration. Never treat a digest supplied by an untrusted job as approval. Start the local supervisor only under actual execution authority and resource limits.
<!-- /full-plugin-only -->

Without local execution or an approved policy, use the host's existing authorized operations and private worker-owned records. Keep the same role and evidence checks. No background work exists unless the host actually runs it. Give the user the deliverable, what is verified, and outstanding decisions at the agreed reporting cadence.
