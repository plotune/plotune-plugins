# Changelog

## 0.8.2 — initial marketplace import

## 0.8.3 — display name "Plotune Requirements" (metadata only)

## 0.9.0 — listing metadata (license, homepage, logo, Codex prompts within limits), Cursor manifest, OpenCode entry point, eval suite

## 0.9.1 — Cursor manifest displayName (matches Cursor's own plugin format)

## 0.10.0 — Add requirements-cycle skill: Orchestrator mode with Designer, Build and Verify roles, communication lines, per-level progress and two stop conditions

## 0.10.1 — Release marker for the requirements-cycle skill, AI pool and Claude Code pool hook; no functional change since 0.10.0

## 0.10.2 — requirements-cycle pool.md: the Claude Code hook ships only with the full plugin; editions without hooks have neither it nor its script

## 0.10.3 — Removed the Claude Code hook (hooks/hooks.json and scripts/pool_hook.py): the AI pool meters through pool.py run and pool.py record only.

## 0.10.4 — Removed the AI pool from requirements-cycle (roles/pool.md, scripts/pool.py and its tests): roles use the host's own subagents directly, with no external meter or other AI runtimes. Steps that need local scripts, templates or migrations are marked <!-- full-plugin-only --> so editions without them leave those steps out.

## 0.11.0 — requirements-cycle: roles on other runtimes (brief by path, file-handoff format and schema, Orchestrator runs the Independent reviewer for an external Build); team plan states runtime, countable limits, progress visibility, long-running work and iteration size; grouped owner decisions, declared parameters, privileged runs, gates stay with Verify, instrument self-check before gating runs (issue #13). Progress counts only what the checking role accepted or a status lookup shows, never a role's own report; roles may stop as a valid result.

## 0.12.0 — New docs/rms-mapping.md says which Plotune RMS tool holds each record, what RMS does not store, and how levels, baselines, approval and evidence work there. Approval follows the project's rule and the user's explicit request. agent-execution and lead-task-tracking merged into work-orchestration; shared rules live once in requirements-governance; skill descriptions say when to use them. Resuming a task from another session is a warning in handoff.py, not a conflict; the delegation packet accepts role_file, model and resource_access. requirements-cycle keeps its roles, gates and lines in about 40% fewer words, and now says what starts the next iteration, when a goal closes, what to retest after a fix, and how the loop resumes from a state file. An end time or usage limit from the user means a clean stop. Evidence names calculation, simulation or measurement and who built the model; rejected designs are recorded. The requirements skills work without a Plotune account.

## 0.13.0 — Add optional, standalone guidance for revision-safe iterative CAD sessions, validated deterministic result reuse across workflows and passive workflow observability; keep long-task context/handoffs compact without losing current authority, state or evidence. Explicitly route relevant workflow skills in long-team kickoff packets with a first-handoff record or reason; schedule open work without changing role boundaries.
