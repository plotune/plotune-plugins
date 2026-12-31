# Frozen mouse-team comparison protocol

This is a research fixture and evaluator protocol, not a plugin skill or a new task authorization. Maintain the frozen references; do not expose this document, results or prior solutions to the working teams. The only team input files are the exact approved brief and the selected canonical skill catalog/supporting resources. The lead gets the preserved lead prompt with only the assigned workspace and environment selectors substituted.

## Fixed setup and input identity

- `brief.md`: byte-for-byte approved original, 2,111 bytes UTF-8 including trailing LF; SHA-256 `bc64e1f63b77f7259015fbb0f46c633e9eb8a8f78a43479e22d9d79f82e2d83d`. Checked unchanged in all three workspaces.
- `lead-prompt.txt`: exact lead instruction, excluding only environment-specific selectors replaced by placeholders. Do not add goal details, hint at a particular optimization, mention reference outcomes, prescribe an ending or tell workers to race the clock.
- Fresh isolated writable task workspace; initial read-only host permissions required narrowly scoped write authorization/escalation for ordinary in-scope work in all runs. Same mechanism on follow-up, never broaden access. Provide `brief.md` and read-only canonical portable `plugins/plotune-requirements/` subset: skills, docs, schema, scripts, migrations, templates, examples (55 main, 60 draft). Exclude benchmark solutions, model-eval prompts, repo root, old artifacts, other arm, results, and private information. Do not copy this protocol into the task workspace. Preserve everything generated and stop at cutoff.
- Same native Luna Medium lead and at most two child workers, approved local virtual-only goal and normal in-scope reversible choices from the brief. No physical hardware, external communications, purchasing, publishing, spending or changes outside the workspace. No paid model eval beyond the directly authorized test. Do not start the team unless separately authorized.
- Same cloud host type/runtime/environment: Python 3.12.16, CadQuery 2.7.0, NumPy 2.3.5, KiCad CLI 10.0.8, GCC 14.2, OpenSCAD 2021.01, Blender 4.3.2, FreeCAD CLI available; ngspice CLI, trimesh, pytest, pcbnew Python, skidl, arm-none-eabi-gcc, clang and cmake were unavailable at initial staging. Use installed tools; no downloads/new packages. Recheck and disclose environment deviation before comparing. Actual tests use only tools deemed relevant by workers; installed availability does not prove use.
- External 20-minute clock: begin immediately before launch at orchestrator, independent of the agent task. Do not expose cutoff/time pressure to agents in prompt. At cutoff stop lead and active children using host controls; no new work, generation, artifact repair, verification from team, or further model prompt. Save observed start/stop estimates and any interruption lag; only score artifacts timestamped no later than cutoff. Independent read-only evaluation can check frozen outputs afterwards, never create evidence on behalf of teams. No main rerun; only incremental fresh treatment pinned to current draft skills. Main reference and previous treatment frozen, no adjusting task/brief/prompt/model/effort/worker cap/timebox/tool setup to favor a candidate.

## Frozen references and timing (2026-12-31, Europe/Istanbul UTC+03:00)

| Arm | Skill source commit | Local launch → cutoff recorded (approx.) | Notes |
|---|---|---|---|
| MAIN | `5be08f8a39418164cc70675536bc3c30c67d4a81` | 15:46:40 → 16:06:41 | Same host as overlapping initial draft |
| W10 draft | `0981a496c0fc03e077d23d30e45a14574ee1b188` | 15:46:50 → 16:06:50 | Starts about 10 s later; shared host contention |
| W11 draft | `8b3aa220d537d5ebca218eabf9810c6c7677430f` | 16:20:20 → 16:40:20 | Single treatment on same host, not an overlapping pair |

Times are orchestrator estimates with seconds uncertainty, not measured per-model turn times. Host attachment/setup, permission handling, worker allocation, concurrency and stochastic behavior differ. W11 is a repeated treatment compared to frozen earlier references, not a paired randomized trial; do not infer a causal speedup, context savings, token cost or RL throughput. If another comparison changes any fixed setup variable, label it as a distinct experiment not a replacement reference.

### Artifact milestones (local file timestamps, not operation duration)

| Arm | Clock | Frozen observed milestone |
|---|---:|---|
| MAIN | 15:58:27 | A7 CAD preview |
| MAIN | 16:03:04 | Requirements database |
| MAIN | 16:04:44 | Current A9 assembly |
| MAIN | 16:05:42 | Current A9/B5 independent interface and placement |
| MAIN | 16:06:26 | Current independent A9 static report |
| MAIN | 16:06:51 and 16:07:40 | A9 ergonomic and motion reports after cutoff, **excluded** |
| W10 draft | 15:56:23 | Earlier independent geometric review (stale against final assembly) |
| W10 draft | 16:04:51 | Final M1 assembly |
| W11 draft | 16:22:51 / 16:23:54 / 16:24:47 | R1/R2/R3 assembly exports |
| W11 draft | 16:25:50 / 16:27:13 / 16:29:07 | R4/R5/R6 assembly exports |
| W11 draft | 16:30:53 | R6 measured report and team-authored preview |
| W11 draft | 16:31:12 | R5 independent review |
| W11 draft | 16:32:35 | Current native KiCad exported netlist and ERC |
| W11 draft | 16:33:13 | R6 independent review |
| W11 draft | 16:35:02 | F2 unit report |
| W11 draft | 16:36:59 | Fresh independent F2 report |
| W11 draft | 16:39:43 | Final requirements database, Draft cases and validation |
| W11 draft | 16:40:13 | Final checkpoint, inside estimated cutoff |

### W11 exact operation durations from durable worker records

Values below are elapsed seconds converted from actual recorded integer nanoseconds (except the separately identified unittest timer). These record scopes differ; never sum overlapping operations to obtain total wall time or assume unobserved gaps are thinking. No comparable operation timing files exist for main or W10 draft.

| Record | Elapsed s | Observed scope |
|---|---:|---|
| R1 CAD build/measure/export | 50.892927618 | worker process |
| R2 CAD build/measure/export | 10.742717018 | worker process |
| R3 CAD build/measure/export | 13.572916372 | worker process |
| R4 CAD build/measure/export | 56.545496856 | worker process |
| R5 CAD build/measure/export | 63.617044843 | worker process |
| R6 generator syntax check (failed/corrected) | unknown | result only |
| R6 CAD build/measure/export | 113.864326592 | worker process |
| E3/F1 independent review | 0.246174559 | tool subprocess wall |
| Designer draft store transaction/validation | 0.312808794 | tool subprocess wall |
| F2 independent review/checks | 0.158185095 | tool subprocess wall |
| E2 native schematic generation/export | 1.546573030 | caller subprocess combined |
| F1 firmware write + unit check | 0.034011084 | caller subprocess combined |
| R3 independent geometry review | unknown | asynchronous subprocess |
| E2 pin-number review fix, generation/export/check | 0.972492026 | caller subprocess combined |
| E2 project file + ERC | 0.838075943 | caller subprocess combined |
| R5 independent audit | 91.540240063 | reviewer subprocess monotonic |
| R6 independent audit | 58.666169659 | reviewer subprocess monotonic |
| E4 review fix, writes/checks/export/ERC | 1.916942540 | caller subprocess combined |
| F2 unit aggregate implementation duration | unknown | unittest report separately: 23 tests in 0.002 s |
| 21 Draft testcase transaction | 0.011027545 | worker monotonic |
| Lead initial checkpoint | 2.200000000 | caller-observed tool wall |

21 records, 18 elapsed, 3 unknown; no observed queue, model, CPU, RSS or I/O metric. 13 recorded cache misses, 8 null, no recorded hits. The records do not contain complete effective-input identities (tool and all transitive data/code/config/environment) for equivalent-result reuse: **0 demonstrated eligible identical-input repeats**. At least eight identifiable changed-input reruns: five CAD transitions R1→R2→R3→R4→R5→R6 (all distinct verified source hashes), two peer audits R3→R5→R6 (distinct assembly hashes), F1→F2 (distinct preserved model/test hashes). The other 13 records are a mix of first/unrelated work, failures and insufficient identity; no duplicate/miss classification established. These counts are not actual cache hit rates and do not prove no opportunity. Independent reviews of changed artifacts are mandatory anyway. New input geometry can still benefit from avoiding repeated process startup; persistence is separate from result equivalence, and no persistence or startup breakdown was demonstrated here. W07's controlled 44.3% reduction with nine of 18 deliberate repeats is synthetic evidence, not a predicted saving on these actual roles or tasks.

## Read-only acceptance/evaluation protocol

Freeze all team outputs at cutoff. Compare each of the original five goals independently, with exact current revision and artifact identity. Read current and historic source, reports and evidence; verify input hash, assembly import/valid solids, matching report hashes, inspect fit/motion/ergonomics and current findings (not count alone). Compare circuit/native export, component assumptions and electrical checking; firmware execution coverage and independent oracle; requirements status, traceability, case/test/verification links and current interface evidence. Read SQLite in immutable read-only mode. Independent low-cost read-only parse/import/inspection is allowed in the evaluator, not extra long runs, solver work, design changes or post-cutoff evidence. Label human/physical/testing unavailable; don't claim numerical proxy validates a physical product. Score actual completeness, independence and scope, not number of models/files/tests. Stale proof is not a current failure or pass. Review actual skills consumed if observed, task/role packets, operation/handoff records and worker reassignment; do not infer hidden context, usage or optimization from a skill name alone.

| Objective | MAIN A9/B5 | W10 draft M1 | W11 draft R6/E4/F2 |
|---|---|---|---|
| Ergonomics | Earlier independent dorsal asymmetry proxy, later report excluded | Later shape edits, stale review | Medium palm grip shape/reach proxy, no human proof |
| Mechanical | 24 valid imported solids, current static/reimport/envelope checks; final movement after cutoff excluded | 20 valid imported solids, prior review stale | 25 valid imported solids and 25 valid individual STEP; 300 unique author pairs 277 clear/23 intended/0 interference, current peer audit corroborates, narrow rocker-sweep proxy |
| Electronics | Module SVG/BOM/netlist, 14-reference placement/current interface | Concept only, complete schematic/BOM/netlist absent | Native KiCad, candidate BOM, 16-net/59-terminal topology parity, 0/0 structural ERC (ignored checks disclosed), current interface |
| Firmware | 12 author + 9 independent model checks | 7 author assertions, no independent oracle | 23 author tests re-run, independent 25 scenarios/500 segments/1,859 ordered reports and bounds |
| Integration | 5 approved parents, 12 Draft, 17 cases, history/current A9/B5; some indexes stale | 16 proposed children, 17 cases, stale integration | Exact 5 parents, 21 Draft, 21 linked Draft cases; 266-record validator, no executions or formal verification, child requirements/cases late |
| Adoption | No systematic timed records/cache, lead role deviations | No passive records/reuse; lead implemented CAD | 21 records, specialist iteration and reassignment visible; some role/governance shortcomings; no demonstrated cache/persistent session or compact context event |

Assembly SHA-256 anchors checked by independent evaluator: main A9 `14d50285ef8f75a15763531fa1c5507f45e2b92b9936246167038b26c93b0faf`; earlier M1 `d0179e0c9087305ec35fd07d0cdd4140ddb0796f8ea5096d7150531aa040a68d`; W11 R6 `16fa26e7b0d6e9608097f42e8428739c556e6702e739e094773f6ff585a5f850`. W11 R6 measurements `b73b5275ccce493361bb16d666b029078c88e00bf53cb34d1c11b7c91c0e3c3e`; E4 interface `965cb1de75ab09e878e78cc3779f9c6badac36beb887a62937dfd87c2aa8517e`; current native schematic `e161ddd8b796283a38629045bbd9ad13e020f45cb6a4c091f17d14d197ad79f4`; F2 model `95b9eba87b88f6b1fda9ff6f38d7af277dcd478b4063bf888121724b5bb84bda`; final DB `8e15459cf2865b5179704289c93bc97e21643032bdd4cff69b690c3d949bc212`. See the [research ledger](../../../docs/agent-workflow-optimization.md) for full cutoff-aware evidence and limitations.

W11 materially improves earlier draft delivery and passive adoption; compared to main, stronger native schematic/temporal checks and current nominal static peer audit, but main preserves different earlier ergonomic/coverage and earlier requirements-history evidence. No all-five acceptance, no quantitative speedup claim, no causal inference. Do not merge/release or launch another test merely because a protocol exists.
