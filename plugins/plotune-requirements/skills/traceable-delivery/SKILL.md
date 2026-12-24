---
name: traceable-delivery
description: Use when implementing, testing or opening a pull request for work that is based on requirements. Ties the work to exact requirement IDs and revisions and records real evidence.
---

# Traceable delivery

Resolve the store with `workspace-management`. The rules on approval, evidence and frozen baselines are in `requirements-governance`; tasks and handoffs are in `work-orchestration`.

1. Find the authorised scope: requirement IDs with their exact revisions, from the live store or a frozen baseline. Repository Markdown is a copy, not the source.
2. Check the open change requests and findings on those requirements, and what is already implemented.
3. Implement and test that scope only.
4. In the task and the pull request name what it covers, for example `Verifies: <requirement-id> rev <n>`. This states intent, not a PASS.
5. For every test that really ran, record the requirement ID and revision, build and setup, method, level, result, coverage, date and evidence link. What did not run is NOT VERIFIED or BLOCKED. Code tests do not replace physical tests, or the other way round.
6. Before you hand over or merge, read the live revisions again. A changed requirement calls for `change-impact`. Merge or release only as the project's policy and the user allow.

If delivery shows that a lower-level requirement is missing, save it as a `Draft` with `requirement-decomposition` and carry on with the agreed scope. The Draft does not widen that scope or change the frozen baseline.

When you receive delegated work, read the files its packet names and check the revisions again before editing.<!-- full-plugin-only --> For a local workspace, `../../scripts/handoff.py` in this plugin's folder does that check.<!-- /full-plugin-only --> On a `CONFLICT`, stop writing and return it to the lead.
