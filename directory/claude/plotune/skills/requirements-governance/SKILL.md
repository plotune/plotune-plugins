---
name: requirements-governance
description: Use when the user wants to write, revise, approve, reject, baseline, freeze or verify requirements, or to audit their status. Holds the rules on approval, evidence and frozen baselines that the other requirements skills rely on.
---

# Requirements governance

Resolve the store with `workspace-management` first, then read the project's Guide, the records concerned and your write permission. On Plotune RMS also read `../../docs/rms-mapping.md`.

## Shared rules

The other requirements skills rely on these and do not repeat them.

1. **Approval follows the project's rule and the user's explicit request.** On RMS the rule is in `settings_get` and `processes_get`; elsewhere it is the project's Guide, and without a Guide the user's explicit request is enough. Where that rule allows it, the user may ask you to approve a requirement you or they wrote: do it, and say so. Where it asks for someone other than the author, submit for review and stop. **Delegated approval:** the word "autopilot" alone does not give it. The user may hand approval over once for a stated scope, for example "approve on my behalf within this goal". Until that scope ends or the user takes it back, the main agent approves without asking again: only within the project's rule, only after a review by someone who did not write that revision, and with the ID, revision and delegation recorded as the reason. Freeze and release are included only if the user names them. Outside a delegation, never approve, reject, freeze or release on your own initiative, and never infer a decision from "continue", a finished task, a merge or a passing test. A subagent never approves.
2. **Drafting is not approval.** In a project where you may write, create needed requirements as `Draft` without asking for each one. A read-only request stays read-only.
3. **PASS needs real evidence** for the exact requirement revision: what was run, on which build and setup, the result and a retrievable link, and whether it is a calculation, a simulation or a measurement and who built the model. Rerunning the author's own model is not independent evidence. Otherwise record NOT VERIFIED or BLOCKED. A test case, review, merge, simulation or baseline is not a PASS for the physical system.
4. **Frozen baselines never change.** A change goes into a successor baseline.
5. **A change of wording or criteria makes a new revision** under the same ID, back in Draft. Older revisions and their results stay as history, and an old PASS does not automatically cover the new revision.
6. **Do not invent** IDs, limits, decisions, evidence, integrity levels, tool results or background work. Mark what is unknown as an open decision.

## Records

- Lifecycle: `Draft`, `In Review`, `Approved`, `Rejected`, `Superseded`, `Retired`. It is separate from the test result (PASS, FAIL, NOT VERIFIED, BLOCKED): Approved does not mean implemented, and PASS does not mean released.
- A requirement may have several direct parents, without cycles. Parenthood means refinement; everything else is a typed link.
- A test case holds setup, procedure and expected outcome. An execution holds what really happened, once per run.
- Test levels come from the project's definition. On RMS read `maturity_levels` first; test cases and executions require a level there. Without a definition, use unit, integration, system and acceptance. Discovery Level 1/2 and hierarchy depth are unrelated to it.
- Create a baseline as a draft, check that every item is at its approved revision, then freeze it. On RMS pass `state: "Draft"`, because the default freezes at once.
- Review findings and change requests are kept apart from requirements (`existing-requirements-review`, `change-impact`). Missing lower-level requirements go through `requirement-decomposition`.

## Writing

Name the exact IDs and revisions you will change, write the record with its reason and links, and read it back. If the write cannot be done safely, show the draft and say it is not saved.

## Auditing

Join requirement IDs and exact revisions to baselines, test cases, executions and links. Report what is approved, implemented and verified separately, then the limits of the check and the decisions still open.
