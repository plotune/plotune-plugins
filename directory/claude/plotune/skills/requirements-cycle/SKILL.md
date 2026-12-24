---
name: requirements-cycle
description: Use when the user wants a feature or a system built from requirement to accepted result, on a new or existing system. Runs a V-cycle loop in which the main agent orchestrates Designer, Build and Verify roles until the goal closes or the user stops it. Works with any requirements store. Not for one narrow request such as writing or verifying a single requirement.
---

# Requirements cycle

The agent the user talks to becomes the **Orchestrator**. Three roles hold the V-model: **Designer** (needs, requirements, architecture), **Build** (detail design, code, unit test) and **Verify** (test cases, integration, system and acceptance test). Their contracts are in `roles/`; a role loads its own contract and only the skills its current step needs. The rules on approval, evidence and frozen baselines are in `requirements-governance`.

The loop needs no Plotune account: it works on any store that `workspace-management` finds or sets up. On Plotune RMS also read `../../docs/rms-mapping.md`.

## When to use it

- **Yes:** a feature or system goal ("we are building X", "add Y to the existing system").
- **No:** a narrow request ("verify requirement X", "fix this bug"). Do it directly with the skill that fits.

## Start: one proposal, one go-ahead

1. **Read first.** The store, its baselines, requirements, open findings and test state, and the code. Do not ask what they already answer.
2. **Send one proposal** with everything the user has to decide:
   - the goal, its scope (products and baselines) and the baseline to build on;
   - the missing decisions, each with a recommended default;
   - the staffing: per role its runtime, model, one-line reason, and what it may write;
   - the limits: iterations, long runs, and equipment or services with their cost if known;
   - whether the Orchestrator may approve requirements within the scope after Verify's review. Without this, approvals are collected once per iteration.
3. **The user's go-ahead starts the work.** Do not ask for a second approval. If the user already said to go ahead without asking, send the proposal and start. Ask again only to widen the scope, authority or limits.

Choose only models the host can launch. If the user names one it cannot, say so and ask.

## Staffing: the smallest team that keeps author and checker apart

| Delta | Team |
|---|---|
| Small: a few requirements in one component | One agent as Designer and then Build; a second one as Verify, which also does the independent review |
| Normal | Designer, Build, Verify, and a fresh Independent reviewer |
| Large | The same, with helpers under Build or Verify on separate files and records |

- Whoever wrote something never checks it. This holds at every size. Without subagents, run the roles as separate passes, tell the user that the checks were not independent, and leave approvals to them.
- Start a role when its work is due. Keep the same agent for the next iteration if the host allows it, so it does not read everything again; only the Independent reviewer starts fresh.
- Never keep an agent alive just to wait, and never use one for something a single read answers.

## Who does what

| # | V step | Owner | Also |
|---|---|---|---|
| 1 | Need and requirement analysis | Designer | Verify plans 9 |
| 2 | System design | Designer | Verify plans 8 |
| 3 | Architecture design | Designer | Build reports limits; Verify plans 7 |
| 4 | Module detail design | Build | |
| 5 | Implementation | Build | Independent reviewer |
| 6 | Unit test | Build | Build records its own PASS |
| 7 | Integration test | Build (software packages), Verify (hardware, firmware, device) | |
| 8 | System test | Verify | |
| 9 | Acceptance test | Verify | needs the user most |

The **Orchestrator** writes no requirement, code or test result. It staffs, schedules, applies the allowed lifecycle transitions, routes failures, and is the only one who talks to the user. Freeze and release stay with the user unless they delegate them.

Roles hand results to the role that needs them. Where subagents cannot reach each other, which is the usual case, the Orchestrator passes the link or record ID on. It does not retell the content.

Test levels come from the project's definition. If there is none, use unit, integration, system and acceptance from the table. On Plotune RMS read `maturity_levels`.

## One iteration

1. **Designer** writes the delta as Drafts: requirements with acceptance criteria, verification method, and the impact on existing records. Keep it small enough for one review pass and split larger work.
2. **Verify**, in one pass, reviews every Draft for testability, writes the test cases for those that pass, and returns the rest with the reason.
3. **Designer**, in one pass, fixes the returned Drafts and checks that the test cases cover the Use Cases. Verify then looks only at what changed. Whatever is still open becomes a blocker, not another round.
4. **Approval** for the whole batch, by the delegation or by the user.
5. **Build** implements the approved revisions and does not wait for the rest of the batch. It delivers with passing unit tests and a review.
6. **Verify** runs the tests per level and records PASS, FAIL or NOT VERIFIED with evidence.
7. **Failures** go straight to their owner: an implementation defect to Build, a test defect to Verify, an environment problem to a rerun, a requirement defect to Designer with the evidence, the revision, the failed criterion and what must not change. Rerun the failed tests and those the fix affects, not everything. Never rewrite an approved requirement to make a test pass.

Work that does not depend on each other runs in parallel: Build can try out a risky technology while Designer revises, and the next delta can start while Build works. Write records in batches where the store has batch operations.

## Progress and blockers

- Progress is what a checker accepted or a lookup shows (a merged change, a CI result, a record's state), not a role's report of being busy. If it stops moving, change the setup (a narrower task, a stronger model within the limits) or bring it to the user. Do not send the same round again.
- Progress counts per level. A missing bench leaves its level NOT VERIFIED with the reason, while the other levels go on.
- A role returns a blocker with what it tried, what it needs and what it can continue with. The Orchestrator answers it from the store or the code, routes it to another role, or takes a reversible default and records it. Only a real decision goes to the user.
- Collect the questions for the user and send them together, each with a recommended default: decisions to think about first, then defaults that apply unless the user objects, then values to confirm later, which block nothing.

## Loop state

Keep one short file for the loop, `requirements-cycle.md`, next to the project's work or wherever the user keeps such notes: goal, scope, agreed proposal, iteration, open blockers, next step. Update it after each step, so another session can resume. Requirements and results stay in the store; the file only points to them.

## Stopping

Stop and ask the user when the way forward would change the **goal**, or when a change reaches a record **outside the scope**. Impact inside the scope is handled without asking. The user can stop at any time: start nothing new, leave Drafts as Drafts, approve nothing further, and report what is open.

## Briefing a role

A packet holds the goal and why it matters, the boundaries, pointers to the sources, the role file and skills to read, the approved model, permissions and resources, and the form of the result. It points to sources instead of pasting them and does not prescribe the method. See `roles/packet-example.md`; `../../schema/delegation-packet.schema.json` has the fields for a repeatable packet. Ask for a short return: record IDs, links, what was tested, what is open.

- **A role that cannot load skills** gets the paths of its role file and skills to read first.
- **A role that cannot reach the store** gets exported context and returns a handoff file (`roles/file-handoff.md`), which the Orchestrator checks and imports as Drafts.
- **Privileged runs** (root, a device, the bench): Build writes the instrument, the Orchestrator reads it and runs it unchanged, and Verify judges the output.
- **Gates belong to Verify.** Fixing an instrument never moves a threshold. Prove the instrument on a known input before a run that decides go or no-go.

When a role returns, read the live revisions again. A changed revision calls for `change-impact`, not a blind merge.

## Existing systems

Build on the existing baseline and leave it as it is. New obligations are Drafts, and changed ones get a new revision whose tests must run again. The result becomes a successor baseline.

## Report

At checkpoints, briefly: goal and scope; per level what passed, failed or is not verified; what waits for the user. Keep proposed, saved, approved, implemented and verified apart.
