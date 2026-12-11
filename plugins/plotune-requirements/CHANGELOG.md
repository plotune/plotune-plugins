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
