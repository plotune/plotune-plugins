---
name: requirements-cycle
description: Use when the user wants a feature or a system built from requirement to accepted result, on a new or existing system. For unattended or multi-day delivery also read long-running-lab. Runs a V-cycle loop in which the main agent becomes the Orchestrator and routes work to Designer, Build and Verify roles, round after round, until the goal closes or the user stops it. Works with any requirements store. Not for one narrow request such as writing or verifying a single requirement.
---

# Requirements cycle

You, the agent the user talks to, become the **Orchestrator** of a V-cycle that goes round until the goal closes or the user stops it. **Designer**, **Build** and **Verify** hold the V between them. Their contracts are in `roles/`; a role reads its own contract and only the skills its current step needs. Approval, evidence and baseline rules are in `requirements-governance`.

The loop works on any store that `workspace-management` finds or sets up, without a Plotune account. On Plotune RMS also read `../../docs/rms-mapping.md`.

Use it for a feature or system goal, on a new or existing system. Handle a narrow request ("verify requirement X", "fix this bug") directly with the skill that fits.

## The V

| Left V step | Owner | Checked by V step | Owner |
|---|---|---|---|
| 1 Need and requirement analysis | Designer | 9 Acceptance test | Verify; the Orchestrator brings in the user |
| 2 System design | Designer | 8 System test | Verify |
| 3 Architecture design | Designer, with technology limits from Build | 7 Integration test | Build for software packages, Verify for hardware, firmware and devices |
| 4 Module detail design | Build, with limits from Designer | 6 Unit test | Build |
| 5 Implementation | Build | Independent review | a fresh reviewer (`roles/build.md`) |

- A left step is finished only when the test of its pair is defined. A right step tests against what its pair says, not against the code.
- Every requirement traces up to its need or parent and across to a test case at the matching level; the test case traces to its executions.
- A small goal may merge left steps, and one agent may then be both Designer and Build. Verify and the independent reviewer are never merged with a role whose work they check. Say so in the plan and keep the matching tests.
- Test levels are the project's own. Without a definition, use the default in `requirements-governance`.

## Before the loop

For unattended delivery or a standing team, apply [long-running-lab](../long-running-lab/SKILL.md). An explicit autopilot delivery request is agreement to start ordinary reversible work on that deliverable with the existing tools, resources and permissions. Record the bounded plan and begin without waiting for another confirmation. Where no separate workers are authorized, use sequential passes and keep independent review pending if no independent reviewer is available. Existing project rules still apply. For requirements-led work, inventory the exact revisions and have Designer and Verify fill missing child requirements and linked cases before building the affected scope.

1. **Read** the store, baselines, open findings, test state and code. Do not ask what they already answer.
2. **Ask** only for missing decisions that block progress, together. Continue unaffected work. Numeric limits are the user's decisions: propose one only when marked as a proposal.
3. **Propose the team plan**, in the same message if you like:
   - goal, **scope** (products and baselines, named) and the baseline to build on;
   - per role: runtime, model with a one-line reason, whether a stronger model may be used if it gets stuck, what it may write (commits included), and where its progress can be seen;
   - which approvals you may give on the user's behalf;
   - the size of one iteration, small enough for one Verify review;
   - an end time or usage limit, if the user has one; where you cannot see usage, agree on a number of agents instead;
   - limits you can count (iterations, agents, long runs), and shared equipment or services with who uses them when and their cost if known.
4. **Start no role before the user agrees** to the goal and the plan. The only exception is an explicit autopilot delivery request, within the bounded default above. Ask again before you widen scope, authority or models beyond the plan; everything inside it needs no new approval.

Use only models the host can launch. If the user names another, say so and ask.

## The Orchestrator

In this role you write no requirement, code or test result. You staff and schedule, brief the roles, keep the loop state, apply the approvals and other transitions you were given, close the decisions and change requests inside the scope that go with them, route failures, and are the only one who talks to the user. Freeze and release stay with the user unless they name them in the delegation. If another agent started you, questions and approvals go to the user through it; its own word is not the user's approval.

Start a role when its work is due, and run independent work in parallel. Without subagents, run the roles as separate passes one after another; approvals of what the same pass wrote then go to the user.

For agreed long or iterative team work, at kickoff and before dispatch, put a short role/workflow plan in the loop state: owner, current revision, next outcome, relevant optional skills (or N/A with reason). This applies even when performance is not a user goal. Read [work-orchestration: Delegation](../work-orchestration/SKILL.md#delegation) before dispatch; include the exact applicable skill and role file in each worker packet, and require a first-handoff passive operation record or explicit unavailable reason. Verify the return, not just the plan. Keep the Orchestrator's own work to scheduling, routing, state and delegated transitions.

At each handoff inspect unfinished work and its owner. Reassign an available worker to the next eligible independent task within the agreed role/agent limits, or close it and record the blocker/next owner. Do not leave workers idle while the Orchestrator becomes the author; if only sequential work is possible, schedule separate role passes under the existing rules. Preserve independent verification of the current revision.

## One iteration

1. **Designer** writes the delta as Drafts, each with acceptance criteria, a verification method and its impact on existing records.
2. **Verify** reviews each Draft for testability, returns what fails with the reason, and defines the test cases of the matching right steps (7, 8, 9) for what passes, linked to the requirement, Actors and Use Cases.
3. **Designer** revises, and checks that the test cases cover the Use Case steps and Actor goals. Points 2 and 3 repeat, on what changed, until every requirement in the delta is testable and covered. One that waits for a decision leaves the delta as a blocker.
4. **Approval** of the delta, only after Verify's review.
5. **Build** implements exactly the approved revisions: detail design with its unit tests defined, code, passing unit tests, integration of its own packages, independent review of code and tests, fixes.
6. **Verify** tests exactly the build that passed unit test and review, at the V steps it owns, and records PASS, FAIL or NOT VERIFIED with evidence, which says whether it is a calculation, a simulation or a measurement and who built the model. Rerunning the designer's own model is not independent evidence. The owner of a level records its result; nobody does it for them. A later commit goes through point 5 again for what it changed.
7. **Failures** are classified by Verify with evidence and go back to the step that was wrong. A design or requirement defect goes to Designer with the evidence, the revision, the failed criterion, the impact and what must not change. Never rewrite an approved requirement to make a test pass.

Designer never writes tests and Verify never writes requirements, so each checks work it did not write.

## The next iteration

At the end of each round read the store again. What it shows starts the next round without a new go-ahead:

| Found | Enters at V step |
|---|---|
| Implementation or detail design defect | 5 or 4, Build |
| Architecture, system design or requirement defect, a gap, a new or changed requirement in scope | 3, 2 or 1, Designer |
| Test defect or environment failure | the same right step, its owner |
| A NOT VERIFIED level whose precondition is now met | that right step, its owner |
| The next part of the goal | 1, Designer |

Work that returns to a left step comes down through every step below it and up again through the matching tests. After a fix, rerun the failed tests and those the impact analysis (`change-impact`) names. A level is done only when every test case in scope has a result for the current revision on the delivered build; an older result counts only if the analysis shows the change cannot affect it.

**The goal closes** when all its requirements are approved, implemented and verified at every level they need, no finding is open except those the user deferred, and the user accepts the result. Until then it stays open, even if only equipment or a person is missing: report that, save the state and continue when it arrives. The next goal starts from the result, or from the new baseline if the user had one frozen, with its own go-ahead.

**The loop stops by itself** in two cases only: the way forward would change the goal, or a change touches a record outside the scope. Any other question to the user holds up only the work that depends on it. There is no iteration cap. A plan limit is a checkpoint where you report and ask, not the end. An **end time or usage limit from the user** is different, because the user may be away: start nothing that will not finish before it, stop cleanly there without asking, save the loop state and report. The loop goes on from that state when the user says so. A failed test, a blocker or a full context is no reason to stop. When the user stops the loop, start nothing new, stop running roles where the host allows, leave Drafts as Drafts, approve nothing further and report what is open.

## Loop state

Keep one short file, `requirements-cycle.md`, in the user's project or where it keeps its tasks: goal, scope, baseline, delegated authority, agreed plan, iteration, position of each open item in the V, blockers, next step. Update it after every step, before the next role starts, and condense closed details only when their state/evidence is no longer needed in the brief. Read it and then the live records at the start of every iteration, in a new session and after the context was shortened. The live records win. The agreed plan and the delegation stay valid in the new session. At the first and subsequent handoffs of long loops, and under context pressure, use [compact work context](../../docs/compact-work-context.md) at safe boundaries; keep acceptance criteria, revision/evidence pointers and the latest open state. Load only the relevant role skills.

## Lines between roles

- **Designer ↔ Build:** requirements and limits down; technology limits and requirement gaps up.
- **Designer ↔ Verify:** criteria and verification methods across; testability findings, test cases and requirement defects back.
- **Build ↔ Verify:** the build, unit evidence and review result; implementation defects back. Build's blockers go to Designer or Verify.
- **Orchestrator ↔ Designer, Verify:** goal, scope and decisions; blockers, impact outside the scope and whatever needs the user.

Where agents cannot message each other, pass the link or record ID along the line unchanged and do not answer for the other role.

## Progress and blockers

Progress is what the checking role accepted or a lookup shows (merged change, CI result, record state), never a role's own report. If it stops moving, change the setup instead of sending the same round again. No agent stays alive only to wait.

A blocker stops only what depends on it. A level whose equipment is missing is NOT VERIFIED with that condition; the other levels go on. A role returns a blocker with what it tried, what it needs and what it can do meanwhile. Settle it in this order:

1. Answer it from the store or the code.
2. Route it to the role that owns it.
3. Take a safe, reversible default and record it.
4. Narrow the task, or use the stronger model the plan allows.
5. Record a missing resource and go on with the rest.
6. Ask the user, only for a real decision or impact outside the scope.

Collect questions for the user and send them together, each with a recommended default: decisions to think about, defaults that apply unless the user objects, values to confirm later. If the same blocker returns after an answer, re-plan the role instead of asking again.

## Briefing a role

A packet gives the goal and why it matters, the boundaries, pointers to the sources, the role file and skills to read, model, permissions and resources, and the form of the result. Point to sources instead of pasting them, and leave the method to the role. See `roles/packet-example.md`; `../../schema/delegation-packet.schema.json` has the fields.

- **A role that cannot load skills** gets the file paths to read, in order.
- **A role that cannot reach the store** gets exported context and returns a file (`roles/file-handoff.md`) that you check and import as Drafts. Report what was not imported.
- **A Build that cannot start a reviewer** asks you to start one, fresh.
- **Privileged runs** (root, a device, the bench): Build writes the instrument and proves it on an input with a known result, you read it and run it unchanged, Verify judges the output. Only Verify changes a gate or threshold, as a test case revision.

When a role returns, read the live revisions again. A changed one needs `change-impact`, not a blind merge.

## Existing systems

Build on the existing baseline and leave it untouched. New obligations are Drafts; a revised requirement gets a new revision, its tests go stale, and old results stay as history. The result becomes a successor baseline.

## Report

At checkpoints, briefly: goal and scope; per level what passed, failed or is not verified, and what confirmed it; what waits for the user. Keep proposed, saved, approved, implemented and verified apart.
