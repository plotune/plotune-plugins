# Portable operation records

Use already available equivalent project metadata, or append one JSON object per meaningful boundary
to a worker-owned JSONL file in the authorized project scope. No dedicated telemetry service is
required. Record only safe generated/project IDs and permitted artifact pointers; prefer hashes or
repository-relative references at exact revisions when paths contain private details. Keep distinct
worker writers, record limits and retention within the project agreement. Do not store full code,
source content, arbitrary process arguments, environment dumps, user messages or tokens.

Example (synthetic identifiers and observations; null indicates not observed):

```json
{"schema":1,"run_id":"run-01","worker_id":"worker-a","task_id":"analysis-03","revision_ref":"design-r2","operation":"numeric-analysis","tool":"local-solver","tool_version":"1.2","code_ref":"analysis.py@approved-revision","artifact_ref":"artifact-19","dependency_ids":["design-02"],"clock_domain":"worker-a-session-01","start_offset_ns":1000000000,"elapsed_ns":2400000000,"outcome":"completed","evidence_ref":"verification-8","observed_scope":"worker-process","queue_wait_ns":null,"producer_cpu_ns":1200000000,"producer_rss_high_water_bytes":null,"os_io_bytes":null,"cache_status":"miss","model_turn_ns":null}
```

Use a permitted `*_ref` or a `*_sha256` digest of the actual revision/artifact/evidence (code and input as applicable); no need to duplicate both. An unknown identifier stays null. `artifact_bytes` can describe the artifact size but is not OS I/O. Record the UTC start/end if supplied by the host instead of local monotonic offsets, but do not
assume independently timed machines share a synchronized clock. Use start/end/elapsed or only
elapsed if that is all that is observed; leave the unknown fields null. A clock domain identifies
a known comparable timeline, not a hostname or private session ID. Units and observation scope
must be explicit. A caller-observed tool/subprocess wall interval is not the child's internal CPU,
model duration or queue time. A model turn duration is visible end-to-end response timing only,
not thought time. A failure can record a bounded known error category, not the exception body or
command arguments. An output prepared before verification is not PASS. An evidence reference links
the authoritative recorded test/verification result; an artifact hash alone is not verification.

If asked to analyze the file, separate missing coverage, observed operation durations, observed
blocked/queue periods and measured whole-workflow wall time. For parallel intervals on a common
clock, union overlapping intervals rather than summing them as elapsed wall time. Across clocks,
use known dependencies and orchestrator-observed handoffs; report any computed duration-chain
lower bound as such. Do not assign an unidentified gap to model reasoning. Keep records bounded,
skip incomplete/truncated records with an explicit unknown count, and avoid speculative estimates.

## Optional lab fields

For private day-by-day reporting add `event_id` (stable across retries), `family` (comparable workload), and `utc_ns` (UTC completion time in integer nanoseconds since the Unix epoch). Use short pseudonymous labels with letters, digits, underscores, dots or hyphens. Use hash IDs instead of full paths. Keep a separate label for every distinct clock domain. The local importer retains only supported fields. Never pass sensitive values in label fields.

Ready, dispatch, start and finish can use `ready_ns`, `dispatch_ns`, `start_ns`, `finish_ns` on a shared UTC clock. Record observed lead and waiting intervals without attributing unknown gaps. Use `outcome` values completed, failed, blocked, interrupted, cancelled, timeout, stale, checked, rejected, recovered, superseded, started, gap or unavailable. For example a known quota interruption can use unavailable with a bounded reason code and actual elapsed time. A separate accepted record requires the exact revision and evidence reference for an independently confirmed project decision. Never derive acceptance from a tool return code.

```json
{"schema":1,"event_id":"event-1","family":"fixture","run_id":"run-1","task_id":"case-2","revision_ref":"r2","operation":"review","outcome":"checked","elapsed_ns":50000000,"utc_ns":1767225600000000000}
```
