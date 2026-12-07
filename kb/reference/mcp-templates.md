---
title: "MCP Server Templates"
category: reference
service: ai-toolkit
tags: [mcp, templates, servers, configuration, editors, inject-mcp, external-templates]
version: "1.9.0"
created: "2026-04-07"
last_updated: "2026-12-07"
description: "Reference for 31 built-in MCP server templates, external template injection via inject-mcp, and native editor MCP installation support."
---

# MCP Server Templates

## Overview

ai-toolkit ships 31 ready-to-use MCP server configuration templates in `app/mcp-templates/`. Each template is a JSON file that defines the canonical `mcpServers` block for a specific service. Templates can be merged into the project's `.mcp.json` and rendered into editor-native MCP config files via the `ai-toolkit mcp` CLI subcommand.

**External templates:** Tools outside the toolkit (MCP servers, plugins, custom integrations) can register their own MCP templates via `ai-toolkit inject-mcp <file|url>` -- the toolkit caches the template, tags every server with a `_source` field, and propagates the config to every editor that exposes a `global_path`. URL-sourced templates are auto-refreshed on every `ai-toolkit update`. See [PATH: kb/reference/extension-api.md] for the inject-mcp / remove-mcp reference.

## CLI

```bash
ai-toolkit mcp list               # List all available templates
ai-toolkit mcp editors            # List editors with native MCP adapters
ai-toolkit mcp show <name>        # Print a template's JSON config
ai-toolkit mcp add <name>         # Merge a template into .mcp.json
ai-toolkit mcp add <n1> <n2>      # Add multiple templates at once
ai-toolkit mcp install --editor cursor --scope project github --target .
ai-toolkit mcp install --editor antigravity --scope project context7 --target .
ai-toolkit mcp install --editor codex --scope project context7 --target .
ai-toolkit mcp install --editor codex context7
ai-toolkit mcp remove <name>      # Remove from .mcp.json or native editor config
```

**Implementation:** `scripts/mcp_manager.py`

The `add` command merges the `mcpServers` block from the template into `.mcp.json`. If `.mcp.json` does not exist it is created. If the server name already exists in `.mcp.json`, the entry is overwritten with the template version.

The `install` command renders the same canonical template into an editor-native config format:
- JSON clients with `mcpServers` blocks: Claude Code, Cursor, Gemini CLI, Google Antigravity, Roo Code, Windsurf, Cline, Augment
- JSON clients with additional transport metadata: GitHub Copilot
- JSON clients restricted to stdio: Claude Chat/Cowork (`claude-app`) -- remote servers are bridged through `mcp-remote`
- TOML clients: Codex CLI (`[mcp_servers.<name>]`)

When `install` runs with `--scope project`, ai-toolkit also updates the project's `.mcp.json` so it remains the source of truth for later syncs.

## Editor Support Matrix

| Editor | Scope | Native Config Path | Notes |
|--------|-------|--------------------|-------|
| `claude` | project + global | `.mcp.json`, `~/.claude.json` | Preserves unrelated top-level keys |
| `claude-app` | global | `~/Library/Application Support/Claude/claude_desktop_config.json` (macOS), `%APPDATA%/Claude/claude_desktop_config.json` (Windows), `~/.config/Claude/claude_desktop_config.json` (Linux) | Claude Chat/Cowork; stdio-only schema, bridges HTTP/SSE through `mcp-remote`, preserves `preferences` and `coworkUserFilesPath`; `CLAUDE_USER_DATA_DIR` overrides the root |
| `cursor` | project + global | `.cursor/mcp.json`, `~/.cursor/mcp.json` | Mirrors canonical `mcpServers` |
| `copilot` | project + global | `.github/mcp.json`, `$COPILOT_HOME/mcp-config.json` (default `~/.copilot/mcp-config.json`) | Adds `type` and `tools: ["*"]` automatically |
| `gemini` | project + global | `.gemini/settings.json`, `~/.gemini/settings.json` | Uses Gemini CLI `mcpServers` format |
| `antigravity` | project + global | `.agents/mcp_config.json`, `~/.gemini/config/mcp_config.json` | Emits `serverUrl` for remote transports, consumes portable `transport` metadata, normalizes legacy input `url`, rejects `httpUrl`, and preserves Antigravity authentication/tool-control fields |
| `roo` | project | `.roo/mcp.json` | Mirrors canonical `mcpServers` into Roo's project MCP file |
| `windsurf` | global | `~/.codeium/windsurf/mcp_config.json` | Global-only official config |
| `cline` | global | `~/.cline/data/settings/cline_mcp_settings.json` | Global-only official config |
| `augment` | global | `~/.augment/settings.json` | Global-only settings file |
| `codex` | project + global | `.codex/config.toml`, `$CODEX_HOME/config.toml` (default `~/.codex/config.toml`) | Validated TOML `mcp_servers` tables in a marker-bounded managed block; unrelated TOML/comments and omitted local tool policies for unchanged connections preserved |

Project-local `ai-toolkit install --local` also mirrors `.mcp.json` into Claude
project settings plus selected project editors that have official
repository/workspace MCP files (`cursor`, `copilot`, `antigravity`, `roo`, `codex`). Codex
loads `.codex/config.toml` only for trusted project layers.

Refreshing an unchanged Codex MCP connection retains locally configured
`enabled`, `enabled_tools`, `disabled_tools`, `default_tools_approval_mode`, and
per-tool `tools` policies when the incoming template omits them. Explicit
template policies replace those fields, including an empty allowlist. A changed
transport, endpoint, credentials, environment, working directory or OAuth scopes
does not inherit the previous connection's approval. This keeps a local trust
decision from being transferred to a different server.

## Template List

| Name | Description | Required Env Vars |
|------|-------------|-------------------|
| `brave-search` | Web and local search powered by Brave Search API | `BRAVE_API_KEY` |
| `chrome-devtools` | Chrome DevTools (`chrome-devtools-mcp@1.15.0`): automation, network/console inspection, performance traces; headless, isolated profile, telemetry and CrUX off | — |
| `cloudflare` | Cloudflare Workers, KV, D1, R2, and DNS management | `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID` |
| `context7` | Up-to-date library documentation lookup via Context7 | — |
| `custom-template` | Empty template for building a custom MCP server | `API_KEY` (placeholder) |
| `datadog` | Datadog monitoring: metrics, logs, traces, dashboard queries | `DD_API_KEY`, `DD_APP_KEY`, `DD_SITE` |
| `docker` | Docker container and image management, logs, compose operations | — |
| `fetch` | HTTP fetch for web pages and API responses as markdown or raw content | — |
| `filesystem` | Local filesystem access for reading, writing, and searching files | — |
| `git` | Git repository inspection: diffs, logs, branches | — |
| `github` | GitHub API: issues, PRs, repos, code search | `GITHUB_PERSONAL_ACCESS_TOKEN` |
| `jira` | Jira multi-instance routing, ADF, caching, and comment templates | — |
| `google-drive` | Google Drive file search, reading, and management | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` |
| `google-maps` | Google Maps geocoding, directions, place search | `GOOGLE_MAPS_API_KEY` |
| `grafana` | Grafana dashboard queries, alerting, and data source management | `GRAFANA_URL`, `GRAFANA_API_KEY` |
| `linear` | Linear issue tracker: issues, projects, team workflows | `LINEAR_API_KEY` |
| `memory` | Persistent memory store using a local knowledge graph | — |
| `mysql` | MySQL access via `@benborla29/mcp-server-mysql@2.0.9`, read-only by default (writes off, read-only session transactions) | `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASS`, `MYSQL_DB` |
| `notion` | Notion workspace: pages, databases, content management | `NOTION_API_KEY` |
| `postgres` | PostgreSQL database access, schema inspection, analysis | — |
| `playwright` | Playwright browser automation (`@playwright/mcp@0.0.86`), headless with an in-memory profile | — |
| `puppeteer` | **Deprecated** (archived upstream, no security guarantees): use `chrome-devtools` or `playwright`. Removed in the next minor release | — |
| `rag-mcp` | General knowledge-base RAG over HTTP MCP (localhost port 8081 by default) | — |
| `rag-mcp-legal` | Polish legal RAG over HTTP MCP (localhost port 8082 by default) | — |
| `redis` | Redis cache inspection, data management, and monitoring | `REDIS_URL` |
| `sentry` | Sentry error tracking: issue search, event details, alerting | `SENTRY_AUTH_TOKEN`, `SENTRY_ORG` |
| `sequential-thinking` | Step-by-step reasoning and problem decomposition | — |
| `slack` | Slack workspace: channels, messages, users | `SLACK_BOT_TOKEN`, `SLACK_TEAM_ID` |
| `sqlite` | SQLite database access, queries, schema management | — |
| `supabase` | Supabase project management, database queries, edge functions | `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` |
| `vercel` | Vercel deployment management, project settings, environment variables | `VERCEL_TOKEN` |

## Template Format

Each template is a JSON file with the following structure:

```json
{
  "name": "example",
  "description": "Human-readable description of what this server provides",
  "mcpServers": {
    "example": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-example"],
      "env": {
        "EXAMPLE_API_KEY": "${EXAMPLE_API_KEY}"
      }
    }
  }
}
```

- `name` — identifier used with `mcp add <name>`
- `description` — shown by `mcp list` and `mcp show`
- `mcpServers` — the block merged verbatim into `.mcp.json`
- `env` values use `${VAR_NAME}` placeholders that must be set in the shell environment or `.env` file before Claude Code starts

`rag-mcp` and `rag-mcp-legal` expose unauthenticated HTTP MCP endpoints by
design. Keep the default localhost binding, use a VPN, or protect remote access
with a restricted reverse proxy.

### Portable endpoint variables

Native config generation resolves `${NAME}` and `${NAME:-default}` in endpoint
fields (`url`, `serverUrl`, `httpUrl`), including the Claude app bridge and
OpenCode. Resolution uses the environment of the install/update process.
An unset or empty variable uses its default; without a default, rendering fails
with the variable name and does not write that editor's config. Expansion is a
single text substitution, with no shell execution or recursive expansion.

For example, `${RAG_MCP_LEGAL_URL:-http://localhost:8082/mcp/sse}` becomes
`http://localhost:8082/mcp/sse` when the variable is unset. Set
`RAG_MCP_LEGAL_URL` before installing or updating to use another endpoint.
The canonical `.mcp.json` and source templates retain the expression so later
updates can resolve it again. Client-specific expressions such as `${env:NAME}`
are preserved, as are placeholders in arguments, environment maps and headers.

`ai-toolkit update` re-reads registered local MCP templates as well as URL
sources. A missing local file emits a warning and preserves installed config;
local refresh does not force ownership conflicts with another source.

## Example: Adding GitHub and PostgreSQL

```bash
# Add templates
ai-toolkit mcp add github postgres

# Set required env vars (e.g., in .env or shell profile)
export GITHUB_PERSONAL_ACCESS_TOKEN=ghp_...

# Resulting .mcp.json contains both mcpServers entries
```

## Contributing a New Template

1. Create `app/mcp-templates/<name>.json` following the format above.
2. Use `${ENV_VAR}` placeholders for secrets, in `env` only — never hardcode values and never pass a password or token in `args`, where it shows up in process listings.
3. Pin the package version (`package@x.y.z`); `@latest` makes the installed server change under the user.
4. Default to the least privilege the server offers (read-only database mode, isolated browser profile, telemetry off) and say in `postInstall` how to widen it.
5. Keep the `name` field identical to the filename stem.
6. Run `python3 scripts/validate.py` to verify the file is valid JSON.
7. Add an entry to this document's template list table and to `app/mcp-templates/README.md`, update the template count everywhere it appears (`validate.py --strict` does not count templates; `tests/test_mcp_manager.bats` does), and regenerate `llms*.txt`.

### MySQL server choice (2026-12-07)

| Candidate | Licence | Read-only by default | Password | Launch |
|-----------|---------|----------------------|----------|--------|
| `@benborla29/mcp-server-mysql` 2.0.9 | MIT | yes: `ALLOW_*_OPERATION` default false, `SET SESSION TRANSACTION READ ONLY` | `MYSQL_PASS` env | `npx`, pinned |
| `mysql-mcp-server` (designcomputer) 0.4.5 | MIT | no switch; `execute_sql` runs DML | `MYSQL_PASSWORD` env or `.env` in cwd | `uvx` |
| `MariaDB/mcp` v0.2.6 | MIT | yes: `MCP_READ_ONLY` default true | `DB_PASSWORD` env or `.env` | clone + `uv run`, or Docker; no package |
| `@toolbox-sdk/server` (MCP Toolbox) 1.19.0 | Apache-2.0 | no; only database grants limit it | `MYSQL_PASSWORD` env | `npx`, pinned |

benborla is the only candidate that is read-only by default, takes the password
only from the environment and launches pinned through `npx`. Its last commit
(2026-07-27) is the oldest of the four, and its guard is a SQL parser plus a
read-only transaction, so the boundary is still a database user with
SELECT-only grants. Revisit at the next ecosystem sync.

### Deprecating a template

Add `"deprecated": "<reason and replacement>"` to the template. `mcp list`
appends `[deprecated]`, and `mcp show`, `add` and `install` print a `WARN` line
to stderr but still succeed, so existing projects keep working. Remove the file
in the next minor release at the earliest, per the deprecation path in
`BACKWARD_COMPATIBILITY.md`. `puppeteer` is deprecated since 2026-12-07:
`@modelcontextprotocol/server-puppeteer` is archived in
`modelcontextprotocol/servers-archived` and marked deprecated on npm.

## Related Documentation

- [PATH: kb/reference/extension-api.md] — `mcp add` as part of the extension API
- [PATH: kb/reference/architecture-overview.md] — overall install model
- [PATH: kb/reference/mcp-editor-compatibility.md] — native editor MCP support matrix
