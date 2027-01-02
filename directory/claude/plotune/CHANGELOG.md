# Changelog

## 0.1.0 — initial release: one MCP server (mcp.plotune.net) with plotune-orientation, stream-orientation, nexus-cloud-orientation and the 13 requirements skills bundled from plotune-requirements

## 0.1.1 — plotune-orientation: RMS is the requirements store; local workspaces and the AI pool need the full plugin (the Claude directory edition has no scripts/).

## 0.1.2 — follow the gateway after the OpenAI review of 2026-11-28: test sequences stay, and every step type has a tool of its own (`ramp_value`, `wait_measurement`, `wait_duration`, `dds_ramp`, `dds_assert`, `dds_causal_wait`, `dds_fault_inject`, `dds_record_and_assert`), described in nexus-cloud-orientation; stopping work, containers and watch restarts are destructive; `insights_run` replaces a shared result, so it is not a read; `nexus_exec` described as it runs; this connection offers no firmware flashing. The OpenAI package leaves out `scripts/pool_hook.py` (hooks only), and the bundled `pool.md` says the hook ships only with the full plugin; its negative case 1 no longer depends on the connection mode. gateway-tools.json from the monorepo catalog at 82bd4a5 (main, #316).

## 0.1.3 — nexus-cloud-orientation: run_test_sequence's definition schema lists every step type; describe_test_sequence_steps is no longer offered through mcp.plotune.net (OpenAI review, 6.2b). gateway-tools.json from the monorepo catalog at d94d1bc (main, #329; 297 tools).

## 0.1.4 — Removed the nexus-cloud-orientation skill: it repeated the gateway's own Nexus instructions and added rules the product does not have (that flashing is not offered, that confirmations cannot be skipped, conditions on nexus_exec). The requirements and V-cycle skills never used it. Also removed the AI-pool hook (hooks/hooks.json and scripts/pool_hook.py), bundled from plotune-requirements 0.10.3.

## 0.1.5 — Claude directory listing icon moves to .claude-plugin/icon.png (the directory reads it there); the directory edition no longer ships assets/. Removed the AI pool from the bundled requirements-cycle skill (roles/pool.md, scripts/pool.py), from plotune-requirements 0.10.4. The directory edition leaves out the local-workspace steps that need scripts, templates or migrations (marked full-plugin-only), and its build refuses text that names those folders.

## 0.1.6 — requirements-cycle follows plotune-requirements 0.11.0: roles on other runtimes, file handoff format, confirmed progress, declared parameters and measurement rules.

## 0.2.0 — Covers the Files product (project files, test evidence) and the current gateway tools. Requirements skills updated from plotune-requirements 0.12.0: Plotune RMS mapping, approval by the project's setting, 11 skills instead of 13. stream-orientation waits for analysis jobs with wait_s. requirements-cycle keeps its roles, gates and lines in about 40% fewer words, and now says what starts the next iteration, when a goal closes, what to retest after a fix, and how the loop resumes from a state file. An end time or usage limit from the user means a clean stop. Evidence names calculation, simulation or measurement and who built the model; rejected designs are recorded. The requirements skills work without a Plotune account. New skill pltx-recordings: when an agent that records or analyses measurement data should use PLTX, and how.

## 0.2.1 — pltx-recordings follows PLTX 0.5.0: tolerance_percent makes files smaller by rounding, only when the user asks.

## 0.3.0 — New skill bench-calibration: fits the maps, curves and single values of an ECU function with a memory (a thermal or battery model) to bench recordings with a bundled Python script, checks them on recordings the fit never used, and writes a DCM file for the Calibration panel plus a report that marks every value the engineer must check. The Claude directory edition leaves it out, because it cannot ship scripts.

## 0.3.1 — Add Antigravity plugin manifest (.antigravity-plugin/plugin.json) and mcp_config.json

## 0.3.2 — Gateway tool list brought up to date: Bridge I/O and Bridge DAQ, firmware loading, Lab requests, project copy

## 0.3.3 — bench-calibration: a long fit prints how many start values it has tried for a limit without effect and about how long the rest takes. The fitted values do not change.

## 0.4.0 — bench-calibration also fits functions without a memory, such as torque maps, sensor curves and limit curves (predict in model.py). In those every sample counts, also the first and short stretches between pauses. A model file with both predict and start or step is refused. New for all models: a table value that stands just at a limit, where more costs next to nothing and less a lot, is marked for the engineer, and cells that kept their start value no longer hide an unsure small cell. The search itself does not change.

## 0.5.0 — Four new optional skills for long engineering work, bundled from plotune-requirements 0.14.0: long-running-lab, iterative-cad-workflow, deterministic-result-reuse and workflow-observability, with a local job runner for Linux (scripts/lab.py). requirements-cycle and work-orchestration point to them.
