# Plotune Plugins

Plugin marketplace for [Plotune](https://www.plotune.net). It packages each plugin for **Claude Code**, **Codex**, **OpenCode**, **GitHub Copilot CLI**, **Cursor** and **Antigravity** (`plotune` only); every tool except Cursor and Antigravity has been verified (see below). One repository, one shared body per plugin, thin per-tool manifests.

> **Trust notice.** Plugins can ship scripts your agent may run and MCP servers that reach external services or hardware. Install only what you trust, read what a plugin contains first, and see [SECURITY.md](SECURITY.md).

## The Plotune MCP server

Plotune is for engineers who build and test electronics and hardware. It links each requirement to the test that checks it and to the bench data behind the result. Its MCP server lets an AI assistant such as Claude or ChatGPT find past test runs, see which requirements are verified, failed or not verified, query device event history, and run tests on real hardware through a Nexus Edge device.

- **Server URL:** `https://mcp.plotune.net/mcp` (remote, streamable HTTP). Sign in through OAuth and choose Read only or Full access.
- **MCP Registry name:** `net.plotune/plotune`
- **Docs:** <https://www.plotune.net/docs/mcp>
- **Price:** free plan with 300 credits a month, no credit card. Nexus hardware is priced separately.
- **Contact:** contact@plotune.net

## Plugins

| Plugin | Version | What it does |
|---|---|---|
| [`plotune`](plugins/plotune) | 0.4.0 | One connection to Plotune (`mcp.plotune.net`): requirements (RMS), Stream event history, cloud Nexus sessions and project files, with orientation skills and the requirements-engineering skills. Replaces `plotune-stream` for gateway users. |
| [`plotune-requirements`](plugins/plotune-requirements) | 0.13.0 | Portable continuous requirements engineering: Draft decomposition, approval governance, review, change impact and multi-agent delivery. |
| [`plotune-nexus`](plugins/plotune-nexus) | 0.3.2 | Automotive engineering skills (CAN/DBC, A2L/XCP, UDS, AUTOSAR, safety and security work products) plus Plotune Nexus MCP workflows for hardware execution, artifacts and diagnostics. You enter your own Nexus device's MCP URL when enabling it. |
| [`plotune-stream`](plugins/plotune-stream) | 0.2.3 | Connects to the Plotune Stream MCP (`stream.plotune.net`) and teaches safe, bounded querying of engineering event history. |

## Install and update

Users add the marketplace once per tool, then install the plugins they want. A new release reaches you when you update (see each tool below); some versions are also tagged `<plugin>--v<version>`, by hand, so the [tags](../../tags) can be behind the table above.

| Tool | Status |
|---|---|
| Claude Code | verified: install and update |
| Codex | verified: install and update |
| OpenCode | verified: skills load, install and update by pinned tag |
| GitHub Copilot CLI | verified: install and marketplace update (Copilot CLI 1.0.107) |
| Cursor | **not verified** (manifests follow Cursor's documented format) |
| Antigravity | **install not verified** (`plotune` only; the manifest is checked with `agy plugin validate`) |

### Claude Code

```
/plugin marketplace add plotune/plotune-plugins
/plugin install plotune@plotune-plugins
/plugin install plotune-requirements@plotune-plugins
/plugin install plotune-nexus@plotune-plugins
/plugin install plotune-stream@plotune-plugins
```

Update: `/plugin marketplace update plotune-plugins`, then `claude plugin update <plugin>@plotune-plugins`, then restart. Background auto-update is off by default; turn it on under **Marketplaces** in `/plugin`.

`plotune` connects to the Plotune gateway at `https://mcp.plotune.net/mcp` (the same URL for everyone; sign in through OAuth and choose Read only or Full access). It bundles the requirements skills, so install it *instead of* `plotune-requirements`, not next to it. Without a Plotune account, install `plotune-requirements`: it connects to nothing and works on a Google Sheet, SQLite or CSV workspace.

`plotune-nexus` asks for **Your Nexus MCP URL** when you enable it (`http://<device-ip>/mcp` on your LAN, or `https://<device-uuid>.plotune.net/mcp`) and connects to *your* device. Change it later in `/config`.

### Codex

```
codex plugin marketplace add plotune/plotune-plugins
```

Then install the plugins you want from the *Plotune Plugins* marketplace in Codex. Update: `codex plugin marketplace upgrade plotune-plugins` (installed plugins are refreshed too).

Codex plugin manifests have no per-user settings, so connect Nexus yourself: `codex mcp add plotune-nexus --url <your Nexus MCP URL>` (the `plotune-mcp-setup` skill walks through it).

### GitHub Copilot CLI

```
copilot plugin marketplace add plotune/plotune-plugins
copilot plugin install plotune@plotune-plugins
copilot plugin install plotune-requirements@plotune-plugins
```

Update: `copilot plugin marketplace update plotune-plugins`. Tested with Copilot CLI 1.0.107: `plotune-requirements`, `plotune-nexus` and `plotune-stream` install with all their skills, `plotune-stream` registers its MCP server, and `plotune-nexus` correctly registers none (its per-user URL is Claude-only). Copilot reads the Claude manifests, so a Copilot user sees the same plugins and versions as a Claude Code user. `plotune` was added after that test and has not been installed with Copilot CLI yet.

### Cursor

Per Cursor's documentation, import this repository as a team marketplace (**Dashboard → Plugins & MCPs → Add Marketplace → Import from Repo**). `plotune` and `plotune-stream` ship an `mcp.json`; add your own Nexus server in Cursor's MCP settings. *(Not verified, see the table above: this follows Cursor's docs and has not been run.)*

### Antigravity

Only `plotune` has an Antigravity manifest, and its MCP server is in `mcp_config.json`. Checked with `agy plugin validate` (agy 1.6.4); installing it has not been tested. With `--strict`, that command fails on two expected warnings: Antigravity does not load `.mcp.json` and `mcp.json`, which are there for the other tools.

### OpenCode

OpenCode installs Git packages, so pin each plugin to one of its [tags](../../tags). Tags are made by hand and can be behind `main`; for a version without a tag, use the commit ID instead (not tested). This registers the plugin's skills:

```bash
opencode plugin add "git+https://github.com/plotune/plotune-plugins.git#plotune-stream--v0.2.1::path:plugins/plotune-stream"
```

Update to a new release by adding the new tag and removing the old one:

```bash
opencode plugin add    "git+https://github.com/plotune/plotune-plugins.git#plotune-stream--v<new>::path:plugins/plotune-stream"
opencode plugin remove "git+https://github.com/plotune/plotune-plugins.git#plotune-stream--v<old>::path:plugins/plotune-stream"
```

Notes: OpenCode's `plugin check` / `plugin update` did not recognise these Git entries in testing, and re-adding a moving branch stays on the cached version, so use tags. The adapter registers skills only; add MCP servers yourself in `opencode.json` (for `plotune`: a remote server at `https://mcp.plotune.net/mcp`). Tested with OpenCode 2.2.5: installing all three plugins from their GitHub release tags registered all their skills, and the tag-to-tag update flow was tested against a local clone.

## How releases work

1. Change a plugin; bump it with `python tools/bump_version.py <plugin> <version> --note "…"` (updates every manifest, this table and the changelog).
2. Run the checks in [AGENTS.md](AGENTS.md) by hand; `check_version_bumps.py` finds a changed plugin without a higher version. This repository has no CI.
3. Merge to `main`. That is the release for Claude Code, which only delivers an update when `version` changes.
4. For OpenCode, tag the version by hand: `python tools/release_plan.py` lists the versions without a tag, with their release notes.

See [CONTRIBUTING.md](CONTRIBUTING.md) and [docs/adding-a-plugin.md](docs/adding-a-plugin.md).

## Repository layout

```
.claude-plugin/marketplace.json     Claude Code + Copilot CLI catalog
.agents/plugins/marketplace.json    Codex catalog
.cursor-plugin/marketplace.json     Cursor catalog
plugins/<name>/
  .claude-plugin/plugin.json        Claude/Copilot manifest (source of truth for name + version)
  .codex-plugin/plugin.json         Codex manifest
  .cursor-plugin/plugin.json        Cursor manifest
  .antigravity-plugin/plugin.json   Antigravity manifest (plotune only; MCP server in mcp_config.json)
  package.json, index.js            OpenCode entry point (index.js is generated)
  skills/ …                         the shared body
  evals/                            behaviour tests for `claude plugin eval`
tools/                              checks, bump/release/sync scripts and their tests
                                    (bundles.json + sync_bundles.py: copies from one plugin into another)
```

## License

Apache-2.0, see [LICENSE](LICENSE).
