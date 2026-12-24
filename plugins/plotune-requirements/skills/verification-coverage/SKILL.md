---
name: verification-coverage
description: Use when the user asks which requirements are tested or verified, what is missing, or whether existing evidence still holds. Compares requirement revisions with test cases, executions and baselines.
---

# Verification coverage and evidence validity

Coverage analysis is **read-only by default**. Report the scope, revisions, baseline and mapping rules, so the totals can be reproduced. On Plotune RMS start with `verification_summary` and `verification_evaluate`; `../../docs/rms-mapping.md` says what RMS counts. The rules on approval, evidence and frozen baselines are in `requirements-governance`.

## Distinct layers

1. Requirement in scope: exact ID and revision from live record or selected Frozen `baseline_items` snapshot; preserve statuses and historical revisions. A baseline inclusion does not prove implementation.
2. Test design coverage: does a real `test_case` or equivalent traceability edge address this ID/revision and its acceptance outcomes? Separate `No linked case`, `Cases linked`, and `Cases incomplete/unknown`.
3. Execution evidence: actual `test_executions`, `verification_runs`, or `verification` with exact revision, tested configuration, method, result, coverage, dated artifacts and provenance; a test case definition or PR is not a run.
4. Applicability of PASS: verify evidence exists, stated acceptance was completely covered (or scope is explicitly partial), test environment/maturity is suitable for the claimed decision and required cases actually passed. A historical PASS remains historical fact even if no longer sufficient for the current revision.
5. Qualification claim: test levels are distinct and come from the project's own definition; on RMS read `maturity_levels`. They are not ASPICE capability levels, and a PASS at a higher level does not silently cover the criteria of a lower one.

For each requirement report `No case / Defined, not exercised / Partial evidence / FAIL or BLOCKED / Evidence-supported at stated scope / Unknown`. Provide counts by exact denominator and links to missing artifacts, target levels and reviewers. A read-only heuristic can flag possible evidence gaps but must not write `FAIL`, `NOT VERIFIED` or overwrite previous PASS without authorized record review. When acceptance changed, investigate reuse vs re-verification rather than blanket clearing legacy evidence.

<!-- full-plugin-only -->Run `../../scripts/review.py` in this plugin's folder for deterministic **structural** analysis on accessible local SQLite/CSV if helpful; its output is advisory and not a standards assessment. <!-- /full-plugin-only -->With RMS/Sheets use available connector reads and the same conceptual joins. Persist authorized findings and test corrections through `requirements-governance` with audit.
