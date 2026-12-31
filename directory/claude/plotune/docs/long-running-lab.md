# Operating a long-running lab

Start with [the lab skill](../skills/long-running-lab/SKILL.md). The lead takes a deliverable or selected requirements, follows the existing governance process and keeps the work moving. No queue setup is required for drafting or review. A tool runner cannot host model sessions, grant approvals or wake a stopped agent.

## First handoff

- Record the goal, named product, authority, stop conditions, resource envelope, workflow stage, expected deliverable and next check in the existing loop state. Keep the agent's context short. The live project records win over the checkpoint.
- For requirements work, report each parent ID and revision, existing and newly saved child IDs, matching case IDs and revisions, uncovered outcomes and the next owner. Read the links back. Do not count Drafts as accepted progress. Keep approved and frozen items intact.
- For delivery work, report the artifact identity, what was independently checked and what remains blocked. Capture readiness, actual dispatch, start, finish and acceptance separately where available. Keep worker clocks distinct unless known comparable.
- On a new session, reconcile open jobs and artifact identities against the live scope before continuing. Keep a single lead for the shared checkpoint. A worker owns only its outputs and observation stream.


## Private pilot

Use one private local directory per project outside source control. Keep artifacts and observation data on that machine. Do not include logs, policy files, arguments, code, user text, model transcripts, customer names or internal paths in exports. Choose opaque identifiers before collecting records. Do not copy lab contents to a repository or analytics service.

Use fixed task families of comparable size, acceptance obligations and hardware across stages. Log the installed version and any changes in available capacity or model allowance. The main metric is distinct independently accepted outcomes per UTC day at the same quality. Record comparable failures, incomplete work, rework and downtime too. Do not optimize the count of small tasks or claim an improvement from a change of workload.

| Days | Intervention added to the prior stage |
|---|---|
| 1–5 | Observe existing work. No scheduling changes. |
| 6–10 | Exercise compact handoff and recovery. |
| 11–15 | Reuse validated unaffected deterministic work. |
| 16–20 | Schedule within CPU, memory and exclusive resource limits. |
| 21–25 | Release independent review as each output becomes ready. |
| 26–30 | Test compatible solver initialization and assess the combination. |

This is a study design. Keep the same role, safety and approval rules throughout. The lead switches stages at safe boundaries, records which interventions actually ran and skips inapplicable ones. Where a scheduler already releases checks immediately, classify them together or hold the review jobs behind a common dependency until the review stage. Do not force staged changes into already running work. Report descriptive results and insufficient coverage explicitly.


## Ending a shift

Leave the current revision, evidence references, partial results, unresolved questions and next owner in the handover. Preserve the current requirements baseline. Report separately what was drafted, what tools checked, what was independently verified and what the user accepted.
