---
name: requirement-decomposition
description: Use when a requirement is too broad to verify, or when design, implementation, testing or review shows that a lower-level requirement is missing. Derives child requirements as Draft with parent links and says where to stop.
---

# Requirement decomposition

The rules on approval, evidence and frozen baselines are in `requirements-governance`. This works inside a running project, also while an earlier frozen revision is being implemented.

## When to derive a child

Look at the parent at its exact revision, its siblings and existing children, the interfaces, the tests and the open decisions. If an obligation that the parent needs is not written down anywhere, create it as a new `Draft rev 1`. Do not wait for approval to write a Draft. Without write permission, give the proposal as unsaved text.

- Check for duplicates among siblings first, and use the workspace's own ID allocation.
- Write the requirement, its acceptance criteria, rationale, source and parent IDs, then read the record back.
- A parent may have many children, and a child may refine multiple parents. No cycles. Parenthood means real refinement only; dependencies, Actors, Use Cases and tests are typed links.
- Unknown limits, protocols, hardware details and integrity levels are written as an **open decision**, never filled in.
- The parent and any Frozen baseline stay as they are. A new child does not extend the work already agreed.

## Where to stop

A leaf is one obligation with a clear subject, conditions, an observable outcome and a realistic way to verify it independently. Conditions inside one requirement are fine. Stop when a further split would only restate implementation steps, test steps or design choices. If the parent can already be verified, it needs no children. No depth is prescribed.

## Review and approval

- `Draft → In Review → Approved`. The reviewer checks wording, need, parent intent, siblings, criteria and safety impact, and sends the requirement back to Draft or marks it Rejected with a reason.
- Who may approve, and whether the author may, is rule 1 in `requirements-governance`.
- `Superseded` means replaced by a different requirement, `Retired` means withdrawn. An edit of the same requirement is neither; it is a new revision.
- Approving a parent does not approve its children, and a verified child does not verify its parent.
- Collect decisions for the user in small batches, and keep unrelated work moving meanwhile.
- Approved children join the next baseline, not the frozen one.

Example (synthetic): `CAN-REQ-010 rev 2 Approved` (communication recovery) leads to `CAN-REQ-041 rev 1 Draft` (detect the loss) and `CAN-REQ-042 rev 1 Draft` (observable recovery). The recovery time stays an open decision until someone justifies a number.

Safety-related children follow the project's own safety process (`automotive-profiles`).
