---
name: requirements-cycle
description: Use when the user wants a feature or a system built from requirement to accepted result, on a new or existing system. Runs a V-cycle loop in which the main agent becomes the Orchestrator and routes work to Designer, Build and Verify roles, round after round, until the goal closes or the user stops it. Works with any requirements store. Not for one narrow request such as writing or verifying a single requirement.
---

# Requirements cycle: Orchestrator mode

The V-model is not summarised here. Three roles, **Designer**, **Build** and **Verify**, together hold its full responsibility; adding or removing helper agents never changes who is responsible. The agent the user talks to becomes the **Orchestrator** when this skill starts the loop. There is no separate orchestrator agent, and the user only ever talks to the Orchestrator.

This skill holds only the roles, the lines between them and the loop rules. The methods live in the plugin's other skills and are not repeated here: each role's contract in `roles/` names the skills it loads, and a role loads only what its current step needs. The loop needs no Plotune account: it works on any store that `workspace-management` finds or sets up. On Plotune RMS also read `../../docs/rms-mapping.md`.

## When the loop applies

- **Applies:** a feature-level or system-level goal, on a new system or on an existing one ("we are building X", "add support for Y to the existing system").
- **Does not apply:** a narrow single-role request ("verify requirement X", "write this requirement", "fix this bug"). Hand it directly to the one role, or do that role's work inline, and do not start the loop. Spawn a role only when its output changes the next decision; never use an agent for something one read call answers.
- **Optional:** the loop is a tool, not an obligation. If the Orchestrator judges that the goal does not need it, it says so in one line and works with the normal skills instead.
- **Capability:** check what the host really offers for subagents. If it offers none, run the roles as separate sequential passes; the rules below still hold. Approvals of what the same pass authored go to the user.

## Phase 0: before the loop

1. **Read first** (`workspace-management`). For an existing system read its products, baselines, requirements, Actors, Use Cases, open findings, test and verification state, and the code. Never ask the user what the workspace already says.
2. **Ask only the delta** (`idea-to-requirements` for new ground), batched. Numeric limits and similar commitments are the user's decisions; never invent them. No loop and no records beyond what the user already authorised.
3. **Move on only on the user's go-ahead** ("let's start" or equivalent). Then say once that Orchestrator mode is active and record the goal, the **scope** (the products and baselines the goal covers, written explicitly), the baseline to build against and the approval authority the user delegated (`work-orchestration` for where and how, so the loop can resume). Mode ends when the goal closes or the user stops it. The go-ahead opens Phase 1; it does not yet start any role. The open questions and the team plan may go to the user in one message, so that one answer settles both; neither may be left out.

## Phase 1: team plan, approved before anything is spawned

Before the first role is spawned, the Orchestrator proposes a short team plan and asks the user to approve or change it. The loop starts only after that approval. Work that runs inline, such as a narrow request, needs no plan.

The plan states:

- **Per role** (Designer, Build, Verify and Build's Independent reviewer): the runtime it runs on (the host's own subagents, or another agent runtime the user can launch; both are first-class staff, and an effort variant is named the way that runtime names it), whether it can load skills and whether it has the connector to the requirements workspace (see *Roles on other runtimes*); the model and effort the Orchestrator chose for it, with a one-line reason and whether it is the same model as the Orchestrator or a lower one; the tools it gets and what it may write (records, repository and branch, equipment); any approval authority, which is the delegation recorded in Phase 0; its autonomy (goal only, goal with approach hints, or step list: the more capable the role, the less method it gets); and the escalation it may use (a stronger model or effort) if it keeps blocking for lack of capacity.
- **Cost and visibility:** limits in units the Orchestrator can count (iterations, agents started, long runs), not estimated cost: the user reads actual usage at checkpoints and decides. Reaching a limit is a checkpoint, not the end of the loop: report, ask, and keep the state so the loop goes on from there. For each role, how its progress is visible: where its output lands and who confirms it. A role whose work cannot be followed is re-planned before it is spawned.
- **Long-running work:** which end-to-end runs, CI waits and other external processes may run, and the bound on each (time or number of runs).
- **Iteration size:** how much one Designer pass may produce before Verify reviews it (requirements, test cases, open decisions). If the user sets none, the Orchestrator proposes one small enough for one Verify review pass and says so; a larger delta is split into several iterations.
- **Staffing timeline:** when each role is first needed, what it waits on, and when it is released. A role is spawned when its work is due and not before, so nothing sits idle; roles whose work does not depend on each other run in parallel. A role keeps its context only where that helps (the Independent reviewer always starts fresh).
- **Shared resources** (platform services, simulators and compute, test equipment, devices, people): for each, who uses it and when, how access is arranged (a lock or queue the user designs, or the Orchestrator's own proposal if the user has none), and what it costs in time or money when that is knowable.
- **The Orchestrator's own plan** for running the loop with those resources, including what it expects to need from the user.

There are no fixed rules for models, effort or resources: the user does not have to name models. The Orchestrator plans the whole process itself, choosing from the models the host can really launch according to what each role's work needs, and the user approves or changes the result. If the user names a model the host cannot launch, say so and ask for another instead of substituting silently. If the host cannot choose models per role, say so and ask what to do. Record the approved plan with the goal, and put each role's model, permissions and resource access into its packet; give a role only the access it needs. Ask again before widening any authority or moving a role's model beyond its approved escalation allowance; scheduling and escalation inside the approved plan need no new approval.

## The Orchestrator

It owns no V step and authors no requirement text, code or test result, but it is more than a relay: it organises the work, deciding who is staffed when, in what order and on which resources (Phase 1), and it re-plans when results change that. It keeps the loop state, applies the lifecycle transitions that fall within the delegation (`requirements-governance`, which also says who may approve) and closes the decisions and change requests that go with them, builds delegation packets (`work-orchestration`), judges failure routing and cross-scope impact (`change-impact`), relays and batches questions to the user, and reports. **Freeze and release are the user's** unless the user delegates them explicitly.

## Roles and V steps (nine-step reference)

| # | Step | Owner | Others |
|---|---|---|---|
| 1 | Need and requirement analysis | Designer | Verify plans the acceptance test (9) |
| 2 | System design | Designer | Verify plans the system test (8) |
| 3 | Architecture design | Designer | Build reports technology and limits; Verify plans the integration test (7) |
| 4 | Module detail design | Build | Designer supplies limits and sub-requirements; Build plans the unit test (6) |
| 5 | Implementation | Build | Independent reviewer examines the result |
| 6 | Unit test | Build | Nothing is delivered until it passes; Build records its own PASS |
| 7 | Integration test | Build (software packages), Verify (hardware, firmware, device) | each records PASS for its own scope |
| 8 | System test | Verify | |
| 9 | Acceptance test | Verify | the user's help is needed most here |

The steps are pairs: 1 is checked by 9, 2 by 8, 3 by 7 and 4 by 6. A left step is finished only when the test of its pair is defined, and a right step tests against what its pair says, not against the code. Every requirement traces up to its need or parent and across to a test case at the matching level; the test case traces to its execution. A goal too small for a separate step (for example no architecture of its own) may merge two left steps, but says so in the plan and still keeps the matching tests.

Role contracts: `roles/designer.md`, `roles/build.md`, `roles/verify.md`. Build decides itself whether to split its work, and always runs the **Independent reviewer** (defined in `roles/build.md`).

Maturity levels come from the project's own definition; on Plotune RMS read `maturity_levels` first. Without a definition use the default in `requirements-governance`.

## Who talks to whom

| Line | Carries |
|---|---|
| User ↔ Orchestrator | the only user channel |
| Orchestrator ↔ Designer | goal, scope, decisions; impact outside scope, goal drift |
| Orchestrator ↔ Verify | blockers, items that need the user (equipment, people) |
| Designer ↔ Build | sub-requirements and limits down; technology limits and requirement gaps up |
| Designer ↔ Verify | acceptance criteria and verification method down; testability findings, test cases for coverage review and failing-requirement packets across |
| Build ↔ Verify | the deliverable, unit evidence and reviewer result |

Build has no direct line to the Orchestrator; its blockers go to Designer or Verify, who forward them. The lines say whom a message is for. Where agents cannot message each other, the Orchestrator carries the link or record ID along the line unchanged and does not answer in the other role's place. Subagents never ask the user anything. A subagent that is stuck returns a blocker with its question, and the Orchestrator batches questions to the user.

## One iteration

1. **Designer and Verify exchange, in this order:**
   1. Designer produces the delta: Draft requirements, each with acceptance criteria and a verification method, plus constraints and impact on existing records.
   2. Verify reviews each requirement independently for testability. Untestable or ambiguous ones go back to Designer, who revises the Draft.
   3. Verify writes the test cases while the requirement is being defined and links them to the requirement, Actors and Use Cases.
   4. Designer checks that those tests cover the Use Case steps and Actor goals, and returns coverage gaps to Verify.

   Designer never writes the tests and Verify never writes the requirements, so each checks work it did not author. Verify may do 2 and 3 in one pass, for the requirements that pass 2. The exchange repeats, on what changed, until every requirement in the delta is testable and covered; one that waits on an open decision is taken out of the delta and recorded as a blocker. A pass that would exceed the plan's iteration size is split, and the open decisions it raises travel with it (see *Blockers*).
2. **Orchestrator gate:** transitions within the delegation; a requirement the Designer wrote is approved only after Verify's review.
3. **Build** delivers against the exact requirement revisions: unit tests pass, Independent reviewer, fixes, hand-off to Verify. Verify tests exactly the build that passed the unit tests and the review; a later commit goes through both again for what it changed.
4. **Verify** runs per level and records PASS, FAIL or NOT VERIFIED with real evidence.
5. **Failures** are classified by Verify with evidence: implementation defect (to Build), test defect (Verify fixes), environment (rerun) or requirement defect. Only a requirement defect goes to Designer, as a change packet: failing evidence, exact revision, the criterion that did not hold, impact list, what must not change. A failing test never rewrites an approved requirement to make it pass.
6. **Retest** after a fix: the tests that failed and those that the impact analysis names. A level counts as done only when every test case in scope at that level has a result for the current requirement revision on the delivered build; an older result does not carry over unless the impact analysis shows that the change cannot affect it.

## The next iteration

The loop goes round for as long as there is work inside the scope. Each round ends by reading the store again, and whatever it shows starts the next one without a new go-ahead:

| Found | Enters at |
|---|---|
| Implementation defect | Build, step 5 |
| Detail design defect | Build, step 4 |
| Test defect or environment failure | the test's owner, at the same right step |
| Architecture, system design or requirement defect, a gap, a new or changed requirement in scope | Designer, at the step that was wrong (3, 2 or 1) |
| A level that was NOT VERIFIED and whose precondition is now met | the owner of that right step |
| The next part of the goal | Designer, step 1 |

Work that goes back to a left step comes down through every step below it and up again through the matching tests: a changed step 3 means 4, 5, 6 and 7 again for what it affects, then 8 and 9.

The goal closes when all its requirements are approved, implemented and verified at every level they need, and the user accepts the result (step 9). A level that only waits for equipment or a person keeps the goal open: report it, save the state, and continue when it arrives. A closed goal can be followed by the next one on the new baseline, with its own go-ahead.

**Loop state.** Keep one short file, `requirements-cycle.md`, in the user's project (or where the project keeps its tasks): goal, scope, baseline, delegated authority, approved team plan, iteration number, where each open item stands in the V, blocker ledger, next step. Write it after every step, before the next role starts, and drop closed items, since the store holds the results. Read it, then the live records, at the start of every iteration and after a new session or a shortened context; the live records win where they differ.

## Progress is what was confirmed

Count as progress only what the checking role accepted (Verify for Build's delivery and for testability, the Independent reviewer for code) or what a status lookup shows (a merged PR, a CI result, a record's state or revision, an execution with evidence), never a role's own report of being in progress. Do not read the work itself; judging it is the checking role's job. Long-running or open-ended work starts only when the plan allows it, within its bound, and no agent stays alive just to wait. When confirmed progress stops moving, change the setup or bring it to the user instead of sending another round.

## Progress is per level, not per goal

A blocker stops only what depends on it. If L2 tests can run and an L4 environment is not ready, L2 runs and L4 is recorded NOT VERIFIED with the missing precondition. Plan the dependencies explicitly and wait only on real ones. If the missing thing will arrive on a schedule or trigger that exists, record that condition; otherwise list it as open work for the user. Never claim PASS without evidence, and the owner of a level writes that level's PASS.

## Blockers

Roles return a blocker in a fixed form: what was tried, exactly what is needed, the role's own classification, and what it can continue with meanwhile. A blocker that says nothing was tried goes back once with a pointer to where to look.

The Orchestrator triages in this order and reaches the user last:

1. The answer is already in the workspace, the code or the equipment notes: answer it.
2. It belongs to another role: route it along the lines above.
3. A reversible, low-impact detail: pick the safe default, record the assumption, continue.
4. The role lacks the capacity for the task: split the task narrower, or raise the role as far as the plan's escalation allowance goes.
5. A missing resource or environment: that level is NOT VERIFIED with the condition recorded.
6. A real decision, or impact outside the scope: the user.

Keep a blocker ledger with the role, kind, what it blocks and status; merge duplicates; blockers never stop independent work. Bring the open ones to the user together at checkpoints, ordered by what each unblocks and each with a recommended default. When there are many, group them: decisions that need the user's thought; ones with a safe default the Orchestrator will apply unless the user objects; numbers to confirm later (declared parameters, see `roles/designer.md`), which do not block design; and governance (approval, freeze, scope). The user answers the first group and confirms the rest in one reply.

A blocker that returns in the same form after being answered means the answer did not help or the role does not fit the task. Re-plan the role (narrower task, stronger model within the allowance) instead of asking the user again. This is a re-plan trigger, not a stop condition. To prevent blockers, put what a role usually needs in its packet (where the sources are, commands, equipment access) and give smaller models narrower tasks.

## Stopping

The loop stops by itself in **two** cases and goes to the user:

1. **Goal deviation:** the way forward would change the goal itself.
2. **Impact outside the scope:** a change touches or is blocked by a record outside the goal's scope, for example an Edge goal that depends on a Cloud requirement. Impact inside scope is handled without asking.

There are no iteration caps, and a failed test, a blocker or a full context is not a reason to stop. The user may also stop at any moment ("that is enough"). Then the Orchestrator stops dispatching, tells running roles to stop where the host allows, records open work truthfully per level and per record, leaves Drafts as Drafts, approves and freezes nothing further, and reports the state. Do not promise work after the reply.

## Roles on other runtimes

A role may run where this plugin is not installed, for example on another agent runtime. Two things then differ, and the packet says which apply:

- **It cannot load skills.** The packet names the files to read first by path, relative to the plugin root: the role's file in `roles/` and each skill's `SKILL.md` it needs, in the order to read them. Point, do not paste, as for every packet.
- **It cannot reach the requirements workspace.** The role reads the context the Orchestrator exported for it and returns its drafts as a file in the handoff format (`roles/file-handoff.md`, `../../schema/handoff-records.schema.json`). The Orchestrator checks the file, imports it as Drafts with the authoring role recorded in each reason, and reports what was imported and what was not. Import in the largest batches the workspace offers; where it has no batch operation for a record kind, import one by one, and whatever is not imported stays open work in the report, never silently dropped.

A role that cannot spawn helpers cannot run Build's Independent reviewer; the Orchestrator runs it instead (`roles/build.md`).

## Measurements and gates

- **Privileged runs.** When a measurement needs access a role does not have (root, a device, the bench), Build writes the instrument, the Orchestrator reads it and then runs it unchanged, and Verify judges the output. The Orchestrator passes the raw output on and draws no conclusion from it.
- **Gates belong to Verify.** An acceptance gate or threshold is changed only by Verify, as a test-case revision. A fix to an instrument that would change what a gate means goes to Verify as a proposal (`roles/build.md`).
- **Instrument self-check.** Before a run that decides a go or no-go, the instrument is proved on an input with a known result (known good, and known bad where that is cheap), and that evidence goes with the run. A gating run that fails for instrument reasons is a test defect, not a design result.

## Delegation and existing systems

A role's packet follows `work-orchestration` (and `../../schema/delegation-packet.schema.json` where useful) and adds the role's file from `roles/` (`role_file`), the skills it should load, and its approved model (`model`), permissions and resource access (`resource_access`), because a subagent does not inherit this skill's text. A packet is a brief, not a permission.

Keep packets small. A packet gives the goal, why it matters, the boundaries (what must not change), pointers to the sources that hold the truth (records, baseline, repository paths, earlier results) and the form of the result. It does not prescribe the method; a hint, if given, is labelled a suggestion. Point to sources instead of pasting them, so roles read current material themselves, and let roles read each other's outputs directly in the shared sources while the Orchestrator keeps the lines and the decisions instead of relaying every message. See `roles/packet-example.md`.

Re-read live revisions and the baseline when a role returns; a changed revision is an impact-analysis trigger, not something to merge blindly.

On an existing system, build against the existing baseline and leave it untouched: new obligations are Drafts, revised ones advance their revision and their tests go stale, old PASS results stay history for the old revision, and the changes become a successor baseline through the normal process.

## Report

At checkpoints, give a compact view: goal and scope, per level done, failed or not verified, what waits on the user, what is outside scope. Distinguish proposed, saved, approved, implemented and verified, and say what confirmed each item of progress.
