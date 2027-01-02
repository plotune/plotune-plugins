---
name: work-orchestration
description: Use when one conversation holds several requirements or delivery goals at once, when work is handed to subagents, or when earlier work is resumed. Covers which requirements skill fits each goal, tracking tasks, handoff packets and merging results. For one feature run through design, build and verification use requirements-cycle.
---

# Several goals, tasks and handoffs

The rules on approval, evidence and frozen baselines are in `requirements-governance`.

## Route each goal, not the whole chat

| Goal | Skill |
|---|---|
| Autopilot delivery, standing teams and unattended engineering labs | `long-running-lab` |
| A product idea, needs, Actors, Use Cases, first requirements | `idea-to-requirements` |
| Write, revise, approve, baseline or verify | `requirements-governance` |
| Review an inherited set | `existing-requirements-review` |
| Change something that exists | `change-impact` |
| A lower-level requirement is missing | `requirement-decomposition` |
| Test coverage and gaps | `verification-coverage` |
| Implement or test against requirements | `traceable-delivery` |
| One feature or system goal from requirement to acceptance | `requirements-cycle` |

Goals can run side by side. Delivery works against a fixed requirement revision or frozen baseline while new Drafts develop next to it. A blocked goal stops only what depends on it, and so does a change of scope. Never make the user finish one goal, or open a new chat, before another.

## Tasks

- One task ID per outcome that can be tracked on its own, not per chat, message or subagent step. One session may own several tasks.
- Keep tasks in the project's own store or issue tracker. RMS has no task record (`../../docs/rms-mapping.md`). If nothing durable is available, say that the list is not stored.
- Look for an existing task before you create one, and do not take over one that another lead is working on.
- Resume by task ID, goal and owner. A new session may continue an old task.
- States: Backlog, Running, Blocked (name what it waits for), Review (the result is ready to look at), Done (the outcome is complete, integrated and has its evidence), Cancelled. An open pull request or a subagent's report is not Done.
- Record enough to resume: requirement IDs and revisions, scope and exclusions, what may be changed, links, open decisions and the next step. For long tasks, context pressure or handoffs, use [compact work context](../../docs/compact-work-context.md): preserve authority, criteria, latest state, dependencies and evidence pointers, reread live records, and load only relevant skill sections. Do not paste repeated transcripts or telemetry.

## Delegation

- Check that the host really offers subagents. If not, do the work in sequence. Never report a worker, schedule or background run that does not exist.
- Split by independent outcome, with separate files and records for each writer. Two agents never revise the same requirement.
- When independent review is authorized and the host supports it, dispatch a completed immutable output as soon as its prerequisites are ready. Overlap only unrelated work within existing resource limits. Track readiness, dispatch, actual start and completion when available. At integration check each returned revision and artifact identity again. Reject missing, failed or superseded evidence and keep final cross-component checks. Use sequential execution when dependencies or contention prevent useful overlap.
- A subagent does not inherit this text. Its packet gives the goal and exclusions, exact requirement IDs and revisions, the workspace and its limits, the skills or files to read, what it may change, decisions already made, and what to return. A packet grants no permission and contains no secrets.
- For a repeatable packet use `../../schema/delegation-packet.schema.json`; `../../examples/sample-handoff.json` is synthetic.<!-- full-plugin-only --> For a local SQLite or CSV workspace, `../../scripts/handoff.py --packet <file> --backend sqlite|csv --path <workspace>` in this plugin's folder checks a packet without writing.<!-- /full-plugin-only -->
- A packet may name a frozen revision that is older than the live one. The work continues on the frozen scope only.
- The subagent returns changes, affected IDs and revisions, tests run with their results, open problems and conflicts.
- For agreed long or iterative team work, decide applicability before the first role dispatch, even without an optimization request. In the existing work/loop state put a short per-role row: outcome and current revision, owner, applicable skills or N/A with reason. Name the relevant skill/file in each packet (including later role changes); tell the worker to read it, not assume it inherited it. Do not load all skills by default.
  - Repeated dependent geometry: route `iterative-cad-workflow`. Keep worker-owned session or batch where safe and supported; otherwise record why independent runs are appropriate. Transfer durable revision-tagged artifacts, not mutable state; invalidate changed dependencies.
  - Costly repeated potentially equivalent deterministic work: route `deterministic-result-reuse`. Keep immutable origin artifacts, verify identity/completeness and require fresh independent checks. If no suitable work or benefit, record N/A; never reuse a result as a new measurement.
  - Long/iterative work or multi-worker handoffs: route `workflow-observability` to each relevant worker for passive existing metadata. Ask for at least one meaningful actual operation or handoff record by the first return, with revision, safe evidence pointer and observed elapsed time if available. Reuse existing records; unknown/unavailable capability or storage gets a brief reason, not invented timing. No additional optimization experiments unless delegated.
- At the first handoff, check the applicable skill use, actual record/pointer (or specific unavailable/N/A reason), current revision and the next open outcome. For example: `Build | geometry rev 2 | CAD batched (no repeated startup); reuse N/A (changed inputs); observation: operation elapsed + artifact pointer`. Correct missing routing in the next packet without blocking valid delivery; never treat this record as acceptance evidence. At subsequent handoffs update the compact row only when needed. Reassign available workers within the agreed plan instead of leaving them idle during eligible work; close those without an eligible task and record the next owner. Do not compromise independent review or authority.

## Merging results

Re-read the live revisions, task state and baseline when work returns. If a revision changed meanwhile, treat the result as possibly stale and run `change-impact` before accepting it. A requirement problem found during delivery becomes a finding or change proposal; do not rewrite an approved requirement to make a test pass.

## Reporting

Give the deliverables first. With several tasks open, add a short list of what is delivered, running, blocked and waiting for the user. Keep proposed, saved, approved, implemented and verified apart. `../../docs/work-patterns.md` has worked examples.
