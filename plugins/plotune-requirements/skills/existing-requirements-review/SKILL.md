---
name: existing-requirements-review
description: Use when the user wants an existing set of requirements reviewed, assessed or improved - quality, consistency, source and traceability. Returns findings with real IDs and revisions, and changes nothing unless asked.
---

# Existing requirements: review and improvement

Start from what exists instead of starting discovery again. Compose `workspace-management`, `change-impact` and `verification-coverage` as needed. The requirement texts, policies and standard editions come from the user's project. The rules on approval, evidence and frozen baselines are in `requirements-governance`.

## Start from the existing truth

1. Read active user's accessible workspace and local Guide, baseline membership, source evidence, revision history, system boundary, product applicability and meaningful Actor/Use Case records. Inventory actual IDs/revisions, including unapproved items. If unavailable, review supplied documents as unsaved drafts; don't pretend imported data or persistence exists.
2. Review **without editing** by default. Sample or analyze as many real items as useful; include coverage (all or exact subset) and limitations. Preserve existing IDs and revision text. Do not rewrite frozen snapshots or demote substantiated historical PASS.
3. Use ISO/IEC/IEEE 29148 principles and the user's actual Guide. Assess each requirement for a clear obligation, unambiguous subject, feasible and verifiable outcome, boundaries/conditions, trace to stakeholder need or authoritative design/constraint, consistent acceptance criteria, and potential overlaps/conflicts. A single sentence is a helpful default, **not an automatic rejection**; structured acceptance criteria and domain-specific conventions may be legitimate.
4. Compare across requirements: contradictory limits, duplicate obligations, scope/applicability conflicts, parent-refinement quality, wrong/invalid parent links, missing but material Actor/Use Case scenarios, missing interfaces and orphan trace links. Run system-level coverage and trace analysis before asserting a record is truly missing.
5. For safety-related candidates, use `automotive-profiles` when the standard is in the project's approved profile; do not infer ASIL or demand HARA for every non-safety requirement.

## Review result: evidence, not a guessed quality score

Each actionable finding must identify original `record_type`, `record_id`, exact revision if available, check ID, specific quoted/paraphrased problem, evidence/source, practical risk, proposed improvement, severity and confidence (grounded; don't fabricate) and suggested owner/decision. Distinguish `Defect` (supported contradiction or broken link), `Review candidate` (plausible ambiguity or missing coverage), and `Unknown` (insufficient source). A semantic check by LLM is a **review suggestion**, not certification or a measured conformity pass. No generic bulk rejection or automatic numeric “compliance %” without declared denominator and rules.

A finding remains reviewable through `Open → Under Review → Accepted/Rejected → Resolved → Closed` or the user's mapped lifecycle. Don't open duplicate findings for same record/revision/check without comparing existing ones; recheck when the requirement revision or related evidence changes. If a proposed remedy changes normative text or tests, route it via `change-impact` and owner decision; never auto-revise a Frozen baseline.

In a store with these tables, `review_findings.change_request_id` connects an accepted finding to its change request, and `change_impacts` holds the affected revisions. Plotune RMS has none of them: deliver the findings as a report or in the project's issue tracker (`../../docs/rms-mapping.md`), and do not set up a second store for them.

When a requirement is too broad to verify, or a lower-level one is missing, propose children with `requirement-decomposition`. In a read-only audit they stay unsaved proposals.

## Work with real subagents

For a large set, split the review into independent parts (quality, interfaces, traceability, safety gaps, coverage) with `work-orchestration`, if the host offers subagents, and merge duplicates and conflicts centrally.
