# Operating a long-running lab

Start with [the lab skill](../skills/long-running-lab/SKILL.md). The lead takes a deliverable or selected requirements, follows the existing governance process and keeps the work moving. No queue setup is required for drafting or review. A tool runner cannot host model sessions, grant approvals or wake a stopped agent.

## First handoff

- Record the goal, named product, authority, stop conditions, resource envelope, workflow stage, expected deliverable and next check in the existing loop state. Keep the agent's context short. The live project records win over the checkpoint.
- For requirements work, report each parent ID and revision, existing and newly saved child IDs, matching case IDs and revisions, uncovered outcomes and the next owner. Read the links back. Do not count Drafts as accepted progress. Keep approved and frozen items intact.
- For delivery work, report the artifact identity, what was independently checked and what remains blocked. Capture readiness, actual dispatch, start, finish and acceptance separately where available. Keep worker clocks distinct unless known comparable.
- On a new session, reconcile open jobs and artifact identities against the live scope before continuing. Keep a single lead for the shared checkpoint. A worker owns only its outputs and observation stream.

<!-- full-plugin-only -->
For a local requirements workspace run `python scripts/review.py gaps --backend sqlite --path requirements.db --product-id DEMO` before drafting and after readback. Use `--backend csv` for a CSV directory or add `--requirement-id` for one current parent and its descendants. Inspect existing cases before writing. The report flags blank criteria, missing exact-revision cases and empty method, procedure or target level. A leaf without children may already be testable. For a frozen baseline use `review.py coverage --baseline-id` with the same workspace arguments and inspect the snapshot. Keep all IDs in this inventory private.
<!-- /full-plugin-only -->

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

<!-- full-plugin-only -->
## Local CLI

Python 3.10+ standard library. Run the following from the full plugin directory. Execution requires Linux with procfs. Reading and aggregating records works without Linux. Select a trusted, owner-only local filesystem with SQLite locking. Avoid network mounts. Keep the directory after a restart. The example creates a new private lab and proposes a synthetic demo policy.

```sh
LAB="$HOME/.plotune-demo-lab"
python scripts/lab.py --root "$LAB" init
python scripts/lab_demo.py > "$LAB/policy.json"
sha256sum "$LAB/policy.json"
```

The user approves a policy, or names who may approve it for them. An agent never approves a policy it wrote or will run under without that. Inspect the policy, both scripts, their tools and their resource limits once. Store the approved SHA-256 in trusted configuration outside agent job submissions. Do not recompute approval from a mutable file every time. For the demonstration set APPROVED to that reviewed digest. Production labs use their own reviewed policy and job plans.

```sh
python scripts/lab.py --root "$LAB" submit --policy "$LAB/policy.json" --approve-sha256 "$APPROVED" --job examples/lab-job.json
python scripts/lab.py --root "$LAB" assist --policy "$LAB/policy.json" --approve-sha256 "$APPROVED"
python scripts/lab.py --root "$LAB" run --policy "$LAB/policy.json" --approve-sha256 "$APPROVED" --duration 120
python scripts/lab.py --root "$LAB" status
python scripts/lab.py --root "$LAB" checkpoint
```

The example sums integers and checks the result independently. No other project is touched. In a standing lab the supervisor can run before submissions with `--watch`. Existing authorized host supervision must keep it alive. There is no installed service. Use a bounded duration in seconds (at most 31 days per invocation) inside the authorized window. Recalculate remaining time on resume. Without watch the runner drains available work and exits. `--serial` limits dispatch to one job. `--reuse` opts into eligible deterministic builds. Assistance uses previous operation medians and an empty-host resource estimate. It never starts jobs.

## Trusted job contract

The example policy generator shows the exact format. The private policy names a Python interpreter and a trusted standalone Python adapter by absolute path and SHA-256. Use fixed versions, libraries and settings. Reapprove when any effective dependency changes. The supervisor pins one policy per invocation and only processes matching submissions. A digest identifies reviewed bytes. It does not authenticate the approver. This is a cooperative single-user tool, **not a sandbox**. Do not give untrusted jobs, code or users access to the account or lab directory.

- Submit a graph in topological order using the [job format](../schema/lab-job.schema.json). Use separate families for unrelated concurrent work. First submission has a null predecessor. Subsequent revisions require the latest run ID from status as `previous`. A new revision supersedes outstanding work for that family. Conflicting submissions must reconcile first. Never reuse a revision ID.
- Every job selects a fixed template and one bounded integer. Use `put FILE` to copy authorized data into the private input store and list its SHA-256 in `inputs`. Include all effective design, requirements, criteria, code, environment and configuration identities, using immutable input manifests as needed. A changed dependency invalidates downstream keys, even if its output bytes happen to match.
- The adapter runs with isolated Python in a fresh attempt directory. The integer is its only positional argument. Read `input0`, `input1` and so on, explicit inputs followed by dependency outputs in declared order. Write a nonempty file named `result`. Every branch ends in a check. Check adapters must exit zero and write exactly `PASS` followed by a newline to succeed. Failures return nonzero or a different result. Keep detailed evidence separately. Tool output streams are discarded. Retrieve committed results from `artifacts/<artifact_id>/result`. Verify hashes before use.
- Trust only deterministic, idempotent local adapters that terminate with their children. Never interpret input data as executable code. Do not queue external actions, model calls or physical operations. Only enable reuse for fully specified builds. A matching previous checked run in the same family is required. Checks always run again. A checked graph still requires the project's independent review and acceptance.
- Set template CPU slots, address-space limit in MiB, timeout in seconds, optional exclusive resource label and integer range. Reservations fit the policy and observed host capacity. CPU affinity and per-process address-space limits do not bound aggregate descendant memory or disk usage. Use host limits for hard isolation. One supervisor owns a lab. Multiple agents may submit. Jobs waiting for 60 seconds get age priority. Resource starvation leaves work queued.
- `stop` requests cancellation of this lab's running process groups and holds future dispatch. Use `resume` with the same options as run after reconciling the checkpoint. It clears the stop request, requeues interrupted work and invalidates damaged or dependent results of unfinished runs. A committed failed check needs a corrected revision. Retries can repeat computation after abrupt loss. Only one result is committed per successful claim. Do not use this for exactly-once external effects. Exit 1 on unresolved latest graphs or command failure. Status is a snapshot. Never accept an old artifact without checking the live revision.

## Observing an existing workflow

```sh
python scripts/lab.py --root "$LAB" observe --stage baseline --file worker.jsonl
python scripts/lab.py --root "$LAB" report --period daily
python scripts/lab.py --root "$LAB" report --period weekly
python scripts/lab.py --root "$LAB" report --period all
python scripts/lab.py --root "$LAB" compare --baseline baseline
```

Use the [portable format](../skills/workflow-observability/references/record-format.md) with a stable event ID and UTC completion timestamp. Import completed batches at handoffs. With no file, pass a finite stream on stdin. Missing UTC is retained for cumulative reporting only. A malformed or truncated record increments the invalid count. Resolve gaps with the worker. Default deduplication uses sanitized content, stage and timestamp. Use unique event IDs when identical operations recur. Keep old records from a prior stage in that stage.

Observe, supervisor exit and UTC day rollover during watch generate local Markdown, CSV and JSON summaries. Use `report --date YYYY-MM-DD` to regenerate a historical day after late imports. Weekly means the selected UTC day and preceding six days. Observed days count days with any dated records, which may have partial coverage. Timings are grouped by stage and family and assigned to their completion day. The JSON includes outcomes, cache activity, resource measurements, reasons, per-clock interval unions and operation medians. CPU and downtime sums may overlap. An unknown gap is never assumed to be thinking or waiting. Compare matches operation names within families and does not adjust for different workloads or stage duration.

Keep small observations in batches. Job claims, completed artifacts and status changes still use durable transactions. Set a private storage budget and review disk use at daily handoff. Archive only under the project's retention rules. No automatic pruning or external transfer occurs.
<!-- /full-plugin-only -->

## Ending a shift

Leave the current revision, evidence references, partial results, unresolved questions and next owner in the handover. Preserve the current requirements baseline. Report separately what was drafted, what tools checked, what was independently verified and what the user accepted.
