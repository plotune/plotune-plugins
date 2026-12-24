---
name: change-impact
description: Use when an existing requirement, or something that depends on it, is to change. Finds the affected requirements, Actors, Use Cases, tests, evidence and baselines, and prepares a change proposal for the user to decide.
---

# Controlled changes and impact analysis

A request to "change this requirement" first means understanding the current record and what depends on it. Work in the user's store and Guide. The user may ask for a read-only analysis, a draft change request or a precise edit. The rules on approval, evidence and frozen baselines are in `requirements-governance`.

## Impact discovery

1. Capture change driver and exact affected requirement IDs/revisions, current lifecycle, approval, release/baseline context, source and requested outcome. If the request starts from a finding, link that actual finding ID. If specific revision is missing, resolve it from live records, never guess.
2. Traverse requirement parent/child DAG **both directions**, relevant typed traceability edges, Actors and Use Cases, interfaces, external architecture/safety artifacts, tests, implemented components/PRs and exact `baseline_items`. Identify upstream obligations, dependent requirements, applicable products, and downstream acceptance/test impacts. Inspect both direct and plausible transitive effects, labeling each as confirmed, candidate or unknown.
3. Check normative text change, acceptance criteria, target revisions, re-approval, baseline successor/release needs, existing verification evidence's applicability, safety impact and potential ASPICE process work products. A changed requirement revision does **not** automatically invalidate every historical PASS; mark evidence against its original revision, and assess whether it covers the new revision.
4. Return a reviewable diff/alternative with effort/risk tradeoff, precise change impacts, evidence gaps, affected owner decisions and safe implementation order. Distinguish reversible draft proposals from approved obligations.

## Durable records

Plotune RMS has no change request or finding record; `../../docs/rms-mapping.md` says where they go instead. There, start the analysis with the tool `requirements_impact`. In a store with these tables:

- `change_requests` records who asked, why, current status, proposed alteration, summarized verification/safety impacts, owner, evidence and explicit decision. Typical lifecycle: Proposed → Under Analysis → Awaiting Decision → Approved or Rejected; when Approved, Implementing → Verification Pending → Closed. Cancellation can happen with reason. Mapping to customer's own lifecycle is valid.
- `change_impacts` records one impacted target per row with exact revision when a requirement is involved, impact kind, specific reason, evidence, disposition, owner. Do not flatten many impacts into a comma-separated string or reinterpret non-hierarchical links as parents.
- `review_findings` can link to a `change_request` via exact ID; `traceability` can connect change records to other supported artifacts. Audit substantive state/decision edits with actual actors and timestamps.
- A change is approved by a specific decision of the user or of whoever the project names. Safety, budget, scope and release decisions stay separate when the project's policy separates them.

## Apply and reconcile

Once the user has authorised the change, update the requirement revision, adjust the affected links and tests, and read back. Ask separately before freezing a successor baseline. Work running on an earlier frozen snapshot continues, unless the analysis shows a blocking interface or safety conflict; pass scoped changes on through `work-orchestration`.

Do not close a change merely because the requirement text was edited. Identify required work and re-verification, retain `Verification Pending` until real evidence is accepted; `Closed` requires documented disposition for all material impacts and required owner sign-offs. Without writable authority, return a proposed change record (not “saved”).
