---
title: "Supported Tools Registry"
category: reference
service: ai-toolkit
tags: [editors, platforms, generators, integration, ecosystem]
version: "1.28.0"
created: "2026-04-23"
last_updated: "2026-12-29"
description: "Human-readable view of scripts/ecosystem_tools.json: Claude Code, Claude Chat/Cowork, and 11 editors."
---

# Supported Tools Registry

The canonical data lives in **`scripts/ecosystem_tools.json`** and is consumed by `scripts/ecosystem_doctor.py`. This document is a derived view. Update it whenever the JSON changes. The [2026-09-23 review](../history/completed/ecosystem-sync-20260923.md) records source-backed classifications for every target; local CLI versions are observations, not claims about the latest upstream release.

## Tool Count: 13

The [2026-12-06 review](../history/completed/ecosystem-sync-20261206.md) compares each
integration with its publisher's release feed and configuration reference
since the [2026-12-02 sync](../history/completed/ecosystem-sync-20261202.md). Codex hook
merges now follow the 0.173.0–0.174.0 handler contract (`onFailure`, MCP
`additionalContextLimit`) and generated guards fail closed; every other target
is unchanged or gains only host-side features. Existing user
configuration and host model choices remain preserved. The review rows link to
each distribution channel; local doctor probes describe only the workstation
where they ran.

Completed sync records live in `kb/history/completed/`. The latest is
[December 29](../history/completed/ecosystem-sync-20261229.md) (vendor releases since the
previous one; no generator changed), after
[December 26](../history/completed/ecosystem-sync-20261226.md) (release notes of the ten
tools that drifted),
[December 21](../history/completed/ecosystem-sync-20261221.md) (Claude Code, Codex and
Antigravity release notes; the other tools by documentation diff only),
[December 18](../history/completed/ecosystem-sync-20261218.md),
[December 6](../history/completed/ecosystem-sync-20261206.md) and the full
[December 2](../history/completed/ecosystem-sync-20261202.md) sync. Earlier reviews
are available for [November 6](../history/completed/ecosystem-sync-20261106.md)
and [October 2](../history/completed/ecosystem-sync-20261002.md).

The recommended primary working set is Claude Code, Codex and Antigravity.
Other listed integrations remain supported and opt-in. This changes neither
`--editors all` nor recorded editor selections, and does not uninstall software.
For current model defaults and optional Claude-to-Codex execution, see
[Model Compatibility](model-compatibility.md#conditional-claude-to-codex-delegation).

1 primary runtime, 1 Claude app target, and 11 editor integrations.

---

## Primary Runtime

### Claude Code

| Field | Value |
|-------|-------|
| ID | `claude-code` |
| Review 2026-12-26 | Classes A/C/D. The changelog and npm `latest` report 2.1.358; npm `stable` reports 2.1.352. 2.1.355 to 2.1.358 change no contract. The [advisor](https://claude.com/changelog/claude-code-advisor-turns-off-by-default) turns off on 2027-01-05, and from 2027-02-16 [auto mode](https://claude.com/changelog/auto-mode-changes-february-16) needs 2.1.345 or later; the toolkit configures neither. Since 2.1.347 a session with `CLAUDE_CONFIG_DIR` set no longer loads instructions from `~/.claude`: `claude-switch` profiles made with `--share-config` keep them through their links, the others need the links described in the [account profile guide](../howto/claude-account-profiles.md). 2.1.354 moves the `opus` and `sonnet` aliases to Opus 5.6 and Sonnet 5.6. The hooks reference now documents `Interrupt`; the toolkit accepts it and wires no script to it. The `PreSkillShellCommand` guard (2.1.332 minimum) is unchanged. [2.1.354](https://github.com/anthropics/claude-code/releases/tag/v2.1.354) · [changelog](https://code.claude.com/docs/en/changelog) · [memory](https://code.claude.com/docs/en/memory) · [hooks](https://code.claude.com/docs/en/hooks) |
| Docs | https://code.claude.com/docs (platform.claude.com/docs 307-redirects here) |
| Release notes | https://github.com/anthropics/claude-code/releases |
| Changelog | https://code.claude.com/docs/en/changelog; GitHub release feed is authoritative when the generated page lags (local version observed 2026-09-23: 2.1.280; documentation contracts were reviewed independently of the local version) |
| Config paths | Settings and direct content: `~/.claude/settings.json`, `.claude/settings.json` (project, committed), `.claude/settings.local.json`, `CLAUDE.md`, `.claude/rules/*.md`, `.claude/agents/*.md`, `.claude/skills/*/SKILL.md`, `~/.claude/themes/*.json` (v2.1.118+). Native plugin root: `.claude-plugin/plugin.json`, `skills/*/SKILL.md`, `commands/*.md`, `agents/*.md`, `workflows/`, `output-styles/`, `themes/`, `hooks/hooks.json`, `.mcp.json`, `.lsp.json`, `monitors/monitors.json`, `bin/*`, `settings.json` |
| Our generators | — (Claude Code is the primary target; toolkit content ships directly as `.md` files and `settings.json` merges) |
| Tracked hook events | Core: `SessionStart`, `SessionEnd`, `UserPromptSubmit`, `Notification`, `MessageDisplay`. Skill loading: `PreSkillShellCommand`. Tool: `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`. Turn: `Stop`, `StopFailure`, `UserPromptExpansion`. Subagent: `SubagentStart`, `SubagentStop`. Compaction: `PreCompact`, `PostCompact`. Permissions: `PermissionRequest`, `PermissionDenied`. Elicitation: `Elicitation`, `ElicitationResult`. Teams: `TaskCreated`, `TaskCompleted`, `TeammateIdle`. Worktrees/env: `WorktreeCreate`, `WorktreeRemove`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `ConfigChange`. Setup: `Setup`, `InstructionsLoaded`. Model changes: `PreModelSwitch`, `PostModelSwitch` |
| Tracked handler types | `command`, `prompt`, `agent`, `mcp_tool`, `http` (POST event JSON to allowlisted URLs via `allowedHttpHookUrls`) |
| Other capabilities | slash commands, MCP server/client, sub-agent, output style, `SKILL.md` (≥500 lines warn) |
| Plugin component coverage | Existing plugin packaging uses skills and hooks. Native workflows, output styles, LSP servers, experimental themes and monitors, MCP-backed channels, and root plugin `settings.json` are recognized class C surfaces and are not generated. Claude Code accepts only `agent` and `subagentStatusLine` in root plugin settings. |
| Version probe | `claude --version` |
| Notes | v2.1.169 added `disableBundledSkills` setting + `CLAUDE_CODE_DISABLE_BUNDLED_SKILLS` env var (hides bundled skills/built-in slash commands from the model; toolkit skills in `.claude/skills/` are unaffected — useful when toolkit skills overlap built-ins) and `claude --safe-mode` / `CLAUDE_CODE_SAFE_MODE` (starts with hooks, skills, agents, and CLAUDE.md disabled — first isolation step when debugging toolkit rule enforcement). `fallbackModel` settings key (v2.1.166) noted as not-adopted (class C, the toolkit does not set Claude Code model fallback). |

---

## Claude App Target

### Claude Chat / Cowork

| Field | Value |
|-------|-------|
| ID | `claude-app` |
| Review 2026-12-26 | Classes A/C. Hosted Chat and Cowork still have no single public runtime version. Entries from 2026-12-18 to 2026-12-22 (projects that message each other, connector file transfer, saved browser logins) name no change to the plugin ZIP, Cowork hooks or subagents. Entries from 2026-12-05 to 2026-12-17 could not be read. [Release notes](https://claude.com/changelog) · [Plugin distribution](https://support.claude.com/en/articles/13837440-use-plugins-in-claude) |
| Docs | https://support.claude.com/en/articles/13345190-get-started-with-claude-cowork |
| Release notes | [Claude changelog](https://claude.com/changelog) (the former support article redirects here) |
| Plugin docs | https://support.claude.com/en/articles/13837440-use-plugins-in-claude |
| Config surfaces | `Settings > Cowork > Global instructions`, Cowork folder instructions, `Customize > Skills`, `Customize > Plugins`, plus the one file-based surface: `claude_desktop_config.json` (macOS `~/Library/Application Support/Claude/`, Windows `%APPDATA%/Claude/`, Linux `~/.config/Claude/`; `CLAUDE_USER_DATA_DIR` overrides the root) |
| Plugin layout | `.claude-plugin/plugin.json`, `skills/*/SKILL.md`, `agents/*.md`, `hooks/hooks.json`; ai-toolkit uses manifest paths under `claude-app/` for its generated app-only rules and hooks |
| Our generator | `scripts/claude_app.py` (`ai-toolkit claude-app export`); `scripts/mcp_editors.py` for the `claude-app` MCP adapter |
| Runtime split | Skills work in Chat (web/Desktop) and Cowork. App hooks and sub-agents run in Cowork. Plugins enabled on the account also sync to Claude Code terminal sessions from 2.1.273, under `~/.claude/plugins/synced/` with `@synced` IDs. Claude app does **not** scan Claude Code's `~/.claude/rules/`, `CLAUDE.md`, or `~/.claude/settings.json`. |
| MCP | `ai-toolkit mcp install --editor claude-app --scope global <template>` writes `claude_desktop_config.json` directly -- no plugin involved. Entries are validated by the app as `{command, args, env}`; remote endpoints belong to the separate UI-managed `remoteMcpServers` surface, so HTTP/SSE templates are bridged through `mcp-remote`. Restart the app to load a change. |
| Install/update | Export the ZIP, upload it from `Customize > Plugins`, then paste the generated global-instructions file into `Settings > Cowork > Global instructions`. Re-export/re-upload after toolkit updates. Account sync does not upload local toolkit updates; the doctor diagnoses possible duplicate loading without automatically disabling organization-required plugins. MCP config is the exception -- it updates from the CLI like any other editor. |

---

## Editor Integrations

### Cursor

| Field | Value |
|-------|-------|
| ID | `cursor` |
| Review 2026-12-29 | Class C. Terminal UI 2.0.15 to 2.0.30 (up to 2026-12-28): hooks also run in worktrees and subfolders of trusted repositories, and invalid hook files or Claude settings rules show a warning. No event or file format the adapters write has changed. Since 2.0.13 the Terminal UI also loads `.cursor/rules/*.mdc` by frontmatter, which the generated files carry. Desktop 3.36.4 and both hook references were last read on 2026-12-26. Agents Window retains `.cursor/*`; Terminal UI uses distinct `.grok/*` hooks, agents and skills. Both preserve host model selection. [Release notes](https://grok.com/product/build/changelog) · [Stable manifest](https://api2.cursor.sh/updates/api/download/stable/darwin-arm64/cursor) · [Agents Window hooks](https://docs.grok.com/build/agents-window/hooks.md) · [Terminal UI hooks](https://docs.grok.com/build/features/hooks) |
| Docs | https://cursor.com/docs |
| Changelog | https://cursor.com/changelog |
| Stable docs mirror | https://cursor.com/llms.txt (all doc pages have .md twins) |
| Config paths | **Agents Window:** `.cursorrules` (legacy), `.cursor/rules/*.mdc`, `AGENTS.md`, `.cursor/mcp.json`, `~/.cursor/mcp.json`, `.cursor/hooks.json`, `~/.cursor/hooks.json`, `.cursor/skills/*/SKILL.md`, `~/.cursor/skills/*/SKILL.md`, `.cursor/agents/*.md`, `~/.cursor/agents/*.md`. **Terminal UI:** `.grok/hooks/*.json`, `~/.grok/hooks/*.json`, `.grok/skills/*/SKILL.md`, `~/.grok/skills/*/SKILL.md`, `.grok/agents/*.md`, `~/.grok/agents/*.md`. The two hook schemas are not interchangeable. |
| Compat read paths | skills: `.agents/skills/`, `~/.agents/skills/`, `.claude/skills/`, `~/.claude/skills/`, `.codex/skills/`, `~/.codex/skills/`; subagents: `.claude/agents/`, `~/.claude/agents/`, `.codex/agents/`, `~/.codex/agents/` (`.cursor/` wins on name conflicts) |
| Our generators | Agents Window: `scripts/generate_cursor_rules.py`, `scripts/generate_cursor_mdc.py`, `scripts/generate_cursor_hooks.py`, `scripts/generate_cursor_agents.py`, `scripts/generate_cursor_skills.py`. Terminal UI: `scripts/generate_grok_hooks.py` (native fail-closed guard), `scripts/generate_grok_agents.py`, `scripts/generate_grok_skills.py`. Full profile installs both surfaces through the existing `cursor` selection. |
| Global install | The `cursor` selection writes Agents Window `~/.cursor/hooks.json` and Terminal UI `~/.grok/hooks`, with Grok agents and skills in the full profile. Rules stay project-local. |
| Tracked capabilities | `cursorrules`, `.cursor/rules`, `AGENTS.md`, `mcp.json`, Agents Window hooks/subagents/skills/plugins, and Terminal UI `.grok/hooks`, `.grok/agents`, `.grok/skills` |
| Hook compatibility | Cursor 3.27 project hooks run locally and in cloud agents from repository `.cursor/hooks.json`; cloud VMs do not load `~/.cursor/hooks.json`. The generated project manifest uses only documented command-entry keys, calls a repo-relative runtime, covers conversation hooks including `afterAgentResponse` and `afterAgentThought`, preserves user entries, returns explicit `permission: allow` on successful permission checks, and caps `stop`/`subagentStop` follow-up loops at 5. |

### Windsurf

| Field | Value |
|-------|-------|
| ID | `windsurf` |
| Review 2026-12-26 | Classes A/C/F. Devin Desktop is 3.18.13 and the independent CLI manifest reports 3000.18.13. Since CLI 3000.18.2 a project's `.claude/CLAUDE.md` loads as an always-on rule, so toolkit rules in it reach Devin and can repeat `.devin/rules/`. The lifecycle reference lists ten events. Toolkit keeps its `SessionStart` and `SessionEnd` handlers; `PermissionRequest`, `PreCompact`, `PostCompaction` and `SessionTitle` are recorded, not wired. [Desktop notes](https://docs.devin.ai/desktop/changelog.md) · [CLI notes](https://docs.devin.ai/cli/changelog/stable.md) · [CLI manifest](https://static.devin.ai/cli/current/manifest.json) · [Hook API](https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks.md) |
| Docs | https://docs.devin.ai/desktop (Windsurf rebranded to Devin Desktop ~2026-06-02; docs.windsurf.com resolves here) |
| Changelog | https://docs.devin.ai/desktop/changelog (windsurf.com/changelog 308-permanent-redirects here) |
| Stable docs mirror | https://docs.devin.ai/desktop/... per-page .md twins. Current Devin loads both `.devin/rules/` and `.windsurf/rules/`; only the global rule file has native-over-legacy precedence. Dual emission supports older clients and may repeat rules on current clients. |
| Config paths | **Primary (Devin Desktop):** `.devin/rules/*.md`, `.devin/workflows/*.md`, `.devin/hooks.v1.json` (Devin CLI hooks, Claude format), `.devin/config.json`, `.devin/config.local.json`, `~/.config/devin/config.json` (Devin Local MCP/permissions). **Skills:** the current reference documents project `.agents/skills/`, `.devin/skills/`, and `.windsurf/skills/`. ai-toolkit emits a single canonical pointer under `.windsurf/skills` to avoid duplicate registration. **Legacy fallback:** `.windsurfrules`, `.windsurf/rules/*.md`, `.windsurf/workflows/*.md`, `~/.codeium/windsurf/memories/global_rules.md`, `~/.codeium/windsurf/skills/*/SKILL.md`, `~/.codeium/windsurf/mcp_config.json`. Current Devin also documents `~/.config/devin/skills/*/SKILL.md`. Plus `AGENTS.md`. |
| Compat read paths | Current skill docs list project `.agents/skills/`, `.devin/skills/`, `.windsurf/skills/`, and global `~/.agents/skills/`, `~/.config/devin/skills/`, `~/.codeium/<channel>/skills/`. **Hooks:** Devin CLI reads `.claude/settings.json` + `~/.claude/settings.json` hooks when `read_config_from.claude` is enabled, so globally-installed toolkit hooks also work under Devin. |
| Our generators | `scripts/generate_windsurf.py`, `scripts/generate_windsurf_rules.py` (dual-emits `.devin/` + `.windsurf/` rules/workflows), `scripts/generate_devin_hooks.py` (profile=full; `.devin/hooks.v1.json`), `scripts/generate_windsurf_skills.py` (`.windsurf/skills` pointer) |
| Global install | `ai-toolkit install --editors windsurf` writes `~/.codeium/windsurf/memories/global_rules.md` + skills pointer **and** `~/.config/devin/AGENTS.md` (Devin CLI global rules — the Desktop `global_rules.md` path is absent from `read_config_from.windsurf`, so editor-only Devin CLI installs need this). |
| Tracked capabilities | Cascade, `windsurfrules`, `AGENTS.md`, activation triggers (`always_on`/`glob`/`model_decision`), workflows, skills, MCP, memories, hooks |
| Activation modes emitted | always_on (agents/security/quality), glob (testing + language rules), model_decision (code-style/workflow) |
| Hooks migration | **Complete.** Cascade and `.windsurf/hooks.json` ended on 2026-07-01. `generate_devin_hooks.py` is now the only Windsurf-family hook generator and emits `.devin/hooks.v1.json` with Claude-style events, Devin tool-name matchers, and the flat Devin block contract. |
| Earlier reviewed release | Devin Desktop v3.10.31 (2026-09-16), a historical baseline rather than a latest-version claim. Workflows have been deprecated in favor of skills since v3.6.22; generation reports this while retaining compatibility files. v3.4.22 made skill `permissions:` frontmatter affect auto-approvals; ai-toolkit does not emit permissions because its pointer skill executes no privileged workflow. |

### GitHub Copilot

| Field | Value |
|-------|-------|
| ID | `github-copilot` |
| Review 2026-12-26 | Classes A/C/D. CLI 1.0.129 is stable; 1.0.130-12 is prerelease. Releases 1.0.122–1.0.129 change no schema the toolkit writes; 1.0.129 also reads project skills from `.copilot/skills/`. Prerelease 1.0.130-0 renames MCP tools in `permissionRequest` hooks from `server/tool` to `server-tool`; the toolkit registers no such hook. Toolkit agents omit model overrides. [1.0.129](https://github.com/github/copilot-cli/releases/tag/v1.0.129) · [1.0.130-0](https://github.com/github/copilot-cli/releases/tag/v1.0.130-0) |
| Docs | https://docs.github.com/en/copilot |
| Release notes | https://github.blog/changelog/label/copilot/ |
| Native docs | [VS Code hooks](https://code.visualstudio.com/docs/agent-customization/hooks), [VS Code skills](https://code.visualstudio.com/docs/agent-customization/agent-skills), [Hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference), [skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills), [CLI config directory](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-config-dir-reference) |
| Config paths | **Repo (`.github/`):** `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md`, `.github/prompts/*.prompt.md`, `.github/agents/*.agent.md`, `.github/skills/<name>/SKILL.md`, `.github/hooks/*.json`, `.github/copilot/settings.json`, `.github/copilot/settings.local.json`, `AGENTS.md`. **Copilot CLI user-level (`~/.copilot/`, `COPILOT_HOME` override):** `copilot-instructions.md`, `instructions/*.instructions.md`, `agents/*.agent.md`, `skills/<name>/SKILL.md`, `hooks/*.json`, `settings.json`, `mcp-config.json`. Administrator policy hooks use `/etc/github-copilot/policy.d/*.json` on Unix or the documented Windows policy store. |
| Compat read paths | Copilot also discovers project `.claude/skills` and `.agents/skills`, and personal `~/.agents/skills`. ai-toolkit nevertheless materializes self-contained native skills under `.github/skills` and the active Copilot config root so assets and helper scripts remain available and `COPILOT_HOME` sessions do not depend on fallback discovery. |
| Our generators | `scripts/generate_copilot.py` (instructions, prompts, agents, and portable skill directories), `scripts/generate_copilot_hooks.py` (native version-1 hook config plus self-contained runtime) |
| Global install | `ai-toolkit install --editors copilot` writes instructions, agents, skills, and, for profile ≥ `standard`, native hooks below `$COPILOT_HOME` when set or `~/.copilot` otherwise. VS Code Copilot and GitHub.com use repo `.github/` files, so local emission remains required. |
| Tracked capabilities | `copilot-instructions.md`, Copilot Chat, Copilot Workspace, Copilot cloud agent, `applyTo`, custom agents, prompt files, `instructions.md`, `AGENTS.md`, MCP, skills, CLI hooks, `~/.copilot/` |
| Compatibility notes | Skills preserve `user-invocable` and `disable-model-invocation` for clients supporting those controls. Custom agents use native `.agent.md` files with `name` and `description` and a 30,000-character limit; `tools` is omitted instead of guessing editor-specific aliases. Prompt and skill bodies remove Claude-only interpolation and delegation APIs. Hooks use the GitHub version-1 schema and camelCase event names, with separate CLI/cloud and VS Code native decision payloads, and a repository/config-root-contained Python runtime instead of Claude hook scripts. Project MCP remains owned by the editor MCP sync path. Copilot code review also reads the nearest `AGENTS.md`; local install keeps its generated section separate from Codex/OpenCode sections. Surface loading semantics and the prompt/skill duplication are documented in `kb/reference/copilot-compatibility.md`. |

### Gemini CLI

| Field | Value |
|-------|-------|
| ID | `gemini-cli` |
| Review 2026-12-26 | Class A. Stable 0.74.1 (2026-12-17) is the latest release. 0.73.0 to 0.74.1 are fixes, and the hook type file is identical in 0.72.0 and 0.74.1, so the eleven events stand. Browser/remote subagents and model steering remain host surfaces; generated native agents use `kind: local` and omit model overrides. [Release](https://github.com/google-gemini/gemini-cli/releases/tag/v0.74.1) · [Tagged hook contract](https://github.com/google-gemini/gemini-cli/blob/v0.74.1/packages/core/src/hooks/types.ts) |
| Docs | https://github.com/google-gemini/gemini-cli/tree/main/docs |
| Release notes | https://github.com/google-gemini/gemini-cli/releases |
| Config paths | `GEMINI.md`, `.gemini/settings.json`, `~/.gemini/settings.json`, `.gemini/commands/*.toml`, `.gemini/skills/*/SKILL.md`, `.gemini/agents/*.md`, `.agents/skills/*/SKILL.md`, `~/.gemini/skills/*/SKILL.md`, `~/.gemini/agents/*.md`, `~/.agents/skills/*/SKILL.md` (the `.agents/skills` alias wins over `.gemini/skills` within the same tier). Extension packages keep `gemini-extension.json` at the package root and install below `~/.gemini/extensions/<name>/`. |
| Our generators | `scripts/generate_gemini.py`, `scripts/generate_gemini_hooks.py` (profile>=standard), `scripts/generate_gemini_commands.py` (profile=full), `scripts/generate_gemini_skills.py` (profile=full), `scripts/generate_gemini_agents.py` (profile=full) |
| Global install | `ai-toolkit install --editors gemini` writes `~/.gemini/GEMINI.md` **plus** hooks at `~/.gemini/settings.json` (profile ≥ standard) and `~/.gemini/{commands,skills,agents}/` (profile=full). Agents use native `name`, `description`, and `kind: local` metadata; incompatible Claude `model` and `tools` fields are omitted. |
| Tracked capabilities | `GEMINI.md`, `mcpServers`, tools, `settings.json`, `BeforeTool`, `AfterTool`, `BeforeToolSelection`, `BeforeAgent`, `AfterAgent`, `BeforeModel`, `AfterModel`, `Notification`, `PreCompress`, `SessionStart`, `SessionEnd`, `SKILL.md`, `activate_skill`, custom commands, `.gemini/agents/*.md` subagents, `gemini-extension.json` (no native `Stop` event — generator maps Stop-equivalent to `AfterAgent`; 11 documented hook events total) |
| Version probe | `gemini --version` |
| Extension coverage | Current Gemini extensions can bundle root `GEMINI.md`, `commands/`, `hooks/hooks.json`, `skills/`, `agents/`, and `policies/`. ai-toolkit does not export a Gemini extension package; this distribution surface is class C / not adopted. |
| Earlier baseline / notes | v0.49.0 (2026-06-25) completed the `coreTools` to `tools.core` migration; the toolkit emits neither key. Gemini CLI dropped free/paid individual tiers on 2026-06-18 in favor of Antigravity CLI; enterprise Code Assist and paid API keys keep Gemini CLI, so the integration remains supported. Native project and user-tier subagents are emitted by `generate_gemini_agents.py` for profile `full`. |

### Cline

| Field | Value |
|-------|-------|
| ID | `cline` |
| Review 2026-12-26 | Classes A/C. Extension 4.1.30, CLI 3.0.77 and Desktop 0.0.52 (2026-12-16) are the latest releases in their separate streams. Cline now asks before starting in an untrusted folder; until the user trusts it, project hooks do not load, and a non-interactive CLI run exits 1 unless `CLINE_TRUST_WORKSPACE=1` is set. Skill, rule and hook file contracts are unchanged; toolkit output inherits the host provider and model. [4.1.29](https://github.com/cline/cline/releases/tag/v4.1.29) · [CLI 3.0.77](https://github.com/cline/cline/releases/tag/cli-v3.0.77) |
| Docs | https://docs.cline.bot |
| Release notes | https://github.com/cline/cline/releases |
| Config paths | **Extension compatibility:** `.clinerules/*.md`, `.clinerules/workflows/*.md`, `.clinerules/skills/*/SKILL.md`, `.clinerules/hooks/` (project), `~/Documents/Cline/Rules/` (global rules), `~/Documents/Cline/Hooks/` (global hooks), `~/.cline/data/settings/cline_mcp_settings.json`. **CLI/SDK primary layout:** `.cline/{rules,hooks,agents,plugins,skills}/`, `~/.cline/{rules,hooks,agents,plugins,skills}/`; CLI `--hooks-dir` defaults to `~/.cline/hooks`. **Cross-tool:** `AGENTS.md` + `~/.agents/AGENTS.md` (rules sources), `.claude/skills/*/SKILL.md` (native skill discovery). |
| Our generators | `scripts/generate_cline.py`, `scripts/generate_cline_rules.py` (native + compatibility rules), `scripts/generate_cline_skills.py`, `scripts/generate_cline_hooks.py` (exact eight extensionless events with a self-contained adapter) |
| Tracked capabilities | `clinerules`, Plan Mode, Act Mode, MCP, custom modes, workflows, hooks, skills, subagents, conditional rules, `AGENTS.md`, plugins |
| Plugins | `.cline/plugins/` + `~/.cline/plugins/` and the `package.json` `cline.plugins` manifest belong to Cline CLI/SDK and Kanban plugin flows. They are not a plugin-loading surface for the VS Code or JetBrains extension, so ai-toolkit does not auto-package or install a Cline plugin. |
| Notes | Current Cline docs announce `.clineignore` deprecation; ai-toolkit does not emit it. [Upstream hook documentation](https://github.com/cline/cline/blob/main/.clinerules/hooks/README.md) confirms the executable-hook schema but still marks `TaskComplete` and `PreCompact` as coming soon; emitted files do not guarantee these events fire. Conditional rules (`paths:` YAML frontmatter) are emitted for testing and language-specific rules. Project installs write `.cline/rules/` as the native primary plus `.clinerules/` compatibility, and dual-emit hooks to `.cline/hooks/` plus extension-native `.clinerules/hooks/`. The documented `.cline/agents/` and `~/.cline/agents/` paths are tracked, but ai-toolkit does not emit agents until a portable file schema is verified. Hook input validates `preToolUse.toolName` and command parameters, including CLI `run_commands`; output uses only `cancel`, `contextModification`, and `errorMessage`, with bounded input and runtime. |
| Global install | `ai-toolkit install --editors cline` writes `~/.cline/{rules,hooks}/` as the CLI primary and `~/Documents/Cline/{Rules,Hooks}/` for extension compatibility. Hooks are absent in `minimal` and present in `standard`, `strict`, and `full`. A skill pointer is emitted under `~/.cline/skills/` only when real Claude skills are not already discoverable. MCP remains managed by `ai-toolkit mcp install --editor cline`. |

### Roo Code

| Field | Value |
|-------|-------|
| ID | `roo-code` |
| Review 2026-12-29 | Classes A/C. Zoo Code 3.104.1 (2026-12-21) retains project `.roomodes`. Since 3.100.0 it adds models and providers and ranks MCP tools per task; 3.104.0 removes its CLI, the custom tools experiment (`.roo/tools`) and the settings import at startup. The toolkit uses none of them. Roo Code's archived repository remains at 3.54.0. [Successor release](https://github.com/Zoo-Code-Org/Zoo-Code/releases/tag/v3.104.0) · [Custom modes](https://docs.zoocode.dev/features/custom-modes) |
| Docs | https://roocodeinc.github.io/Roo-Code (frozen; docs.roocode.com 301-redirects here). Successor docs: https://docs.zoocode.dev |
| Release notes | https://github.com/Zoo-Code-Org/Zoo-Code/releases (authoritative). Original RooCodeInc/Roo-Code is archived/read-only since 2026-05-15, frozen at v3.54.0. Follow the successor **Zoo-Code-Org/Zoo-Code** (marketplace `ZooCodeOrganization.zoo-code`); the reviewed release is recorded above. |
| Config paths | `.roomodes` (JSON still fully supported), `.roo/rules/*.md`, `.roo/rules-{slug}/*.md`, `.roo/skills/*/SKILL.md`, `~/.roo/skills/*/SKILL.md`, `.agents/skills/*/SKILL.md`, `~/.agents/skills/*`, `.roo/commands/*.md`, `~/.roo/commands/*.md`, `.roo/mcp.json`, `~/.roo/rules/`, `mcp_settings.json` + global custom modes live in VS Code globalStorage (`<globalStorage>/rooveterinaryinc.roo-cline/settings/custom_modes.yaml`), NOT `~/.roo/custom_modes.yaml` |
| Our generators | `scripts/generate_roo_modes.py`, `scripts/generate_roo_rules.py` |
| Tracked capabilities | `roomodes`, custom modes, Code Actions, MCP, Orchestrator mode, `whenToUse`, `description`, `roleDefinition`, `groups`, skills, slash commands |
| Notes | The emitted custom-mode and rules contracts remain compatible with Zoo; this does not establish parity for every product feature. `.roomodes` includes `description`/`whenToUse` for every mode; JSON remains supported while new UI-created modes default to YAML. Global install writes `~/.roo/rules/` plus `~/.agents/skills/*` (skipped when `codex` is also selected). `~/.roo/commands/` is a documented surface not yet generated. |

### Aider

| Field | Value |
|-------|-------|
| ID | `aider` |
| Review 2026-12-06 | Class A. Aider 0.86.2 remains current and is affected by CVE-2026-10175 in Architect Mode; the advisory still lists no patched version, so the 2026-12-02 mitigation stays. Fresh toolkit files set `architect: false` and `auto-accept-architect: false`; existing YAML and model selections remain untouched. [PyPI](https://pypi.org/project/aider-chat/0.86.2/) · [GitHub advisory](https://github.com/advisories/GHSA-7w7m-v5vp-w699) · [PyPA advisory](https://github.com/pypa/advisory-database/blob/main/vulns/aider-chat/PYSEC-2026-2335.yaml) |
| Docs | https://aider.chat/docs |
| Changelog | https://aider.chat/HISTORY.html |
| Config paths | `.aider.conf.yml`, `CONVENTIONS.md`, `~/.aider.conf.yml` |
| Our generators | `scripts/generate_aider_conf.py`, `scripts/generate_conventions.py` |
| Tracked capabilities | `.aider.conf.yml`, `CONVENTIONS.md`, `architect`, `auto-accept-architect`, `read`, `lint-cmd`, `test-cmd`, `commit-prompt`, `attribute-co-authored-by`, `chat-language`, `commit-language`, `watch-files`, `auto-commits` |
| Global install | `ai-toolkit install --editors aider` creates `~/.aider.conf.yml` only when absent and always refreshes `~/.aider-ai-toolkit-CONVENTIONS.md`; existing YAML is preserved. |
| Version probe | `aider --version` |
| Earlier reviewed release | v0.86.1 (Aug 2025); this review checks the current options contract, not latest-release availability. |

### Augment

| Field | Value |
|-------|-------|
| ID | `augment` |
| Review 2026-12-29 | Classes A/C/D. npm `latest` is Auggie 1.3.1 (2026-12-20). Since 1.3.0 a local MCP server's `command` starts directly, not through a shell, and each `args` entry is one argument. The toolkit's templates already have that form; split a server you added by hand as one string, such as `"command": "node server.js"`. Auggie also asks for trust before it runs hooks or MCP servers in a new workspace. Hook events and the subagent `tools` field are unchanged; the 0.x vocabulary is retained. [npm channels](https://registry.npmjs.org/-/package/@augmentcode/auggie/dist-tags) · [changelog](https://www.augmentcode.com/changelog) · [1.x subagents](https://docs.augmentcode.com/cli/subagents.md) · [hooks](https://docs.augmentcode.com/cli/hooks.md) · [settings](https://docs.augmentcode.com/cli/settings.md) |
| Docs | [Auggie CLI 1.x](https://docs.augmentcode.com/cli/overview.md) · [Auggie CLI 0.x](https://docs.augmentcode.com/cli/v0/overview.md) |
| Changelog | https://www.augmentcode.com/changelog |
| Config paths | `.augment/rules/*.md`, `.augment-guidelines` (workspace root, legacy single-file), `~/.augment/user-guidelines.md`, `.augment/agents/*.md`, `.augment/commands/*.md`, `.augment/skills/*/SKILL.md`, `.augment/settings.json`, `.augment/settings.local.json`, `~/.augment/rules/*.md`, `~/.augment/settings.json`, `/etc/augment/settings.json`. Auggie CLI also discovers skills/commands from `.claude/` and `.agents/` (`.augment/` wins on precedence). |
| Our generators | `scripts/generate_augment.py`, `scripts/generate_augment_rules.py`, `scripts/generate_augment_agents.py` (profile=full), `scripts/generate_augment_commands.py` (profile=full), `scripts/generate_augment_hooks.py` (profile=full, HOME-scoped), `scripts/generate_augment_skills.py` (profile=full) |
| Agent permissions | In 1.x the `tools` allowlist uses `read`, `grep`, `find`, `edit`, `write` and `bash`; the current schema does not document the former `extensions` field. The 0.x generator retains `view`, `codebase-retrieval`, `str-replace-editor`, `save-file` and `launch-process`. Both omit `model`: 1.x inherits the current model and 0.x uses the CLI default. With no local CLI, existing owned files determine the format, and fresh installations use 1.x. Unknown installed major versions fail before agent writes. [1.x contract](https://docs.augmentcode.com/cli/subagents.md) · [0.x contract](https://docs.augmentcode.com/cli/v0/subagents.md) |
| Global install | `ai-toolkit install --editors augment` writes `~/.augment/rules/ai-toolkit.md` **plus** (profile=full) `~/.augment/agents/`, `~/.augment/commands/`, and hooks in `~/.augment/settings.json` — all documented user-tier surfaces. A global-only Augment user previously got no hooks/agents/commands. Skills need no global emission: Auggie natively reads `~/.claude/skills/`. |
| Tracked capabilities | `.augment`, Agent mode, Next Edit, MCP, project `mcpServers`, JSONC settings, context engine, Auggie CLI, `always_apply`, `agent_requested`, subagents, custom commands, `SKILL.md`, `PreToolUse`, `PostToolUse`, `SessionStart`, `SessionEnd`, `Stop`, `PromptSubmit`, `Notification`, ACP Mode, plugins/marketplace |
| Hook compatibility | Matchers support native tool names from both families. The shared adapter reads Augment's `conversation_id` to isolate session state. Version 1.x documents `PromptSubmit` and `Notification`. [Hooks](https://docs.augmentcode.com/cli/hooks.md) · [1.x changes](https://docs.augmentcode.com/cli/whats-new.md) |
| SPA caveat | Mintlify Next.js SPA; use `https://docs.augmentcode.com/<path>.md` siblings (discoverable via `/llms.txt`) for machine reads |

### Google Antigravity

Google continues to document legacy workflow execution. Keep all 13 workspace
workflow files and their same-named skills. A skill takes precedence when the
client discovers both. The generator preserves user-owned skill collisions and
extra resources. Workspace installs with `emit_skill_pointer=False` and native
Windows installs that skip protected skill writes retain the workflow fallback.
Doctor reports local and global workflows missing a replacement. Use
`/migrate-workflows` in App 2.12.0 or later, or migrate manually in the IDE or
CLI. [Official migration guide](https://antigravity.google/docs/migration/workflows-to-skills/)

Removal has no target release. Review the fallback when Google documents
removal for a supported client. [Decision for issue #34](../../DECISIONS.md#keep-antigravitys-13-legacy-workflow-files-2026-11-17)

| Field | Value |
|-------|-------|
| ID | `google-antigravity` |
| Review 2026-12-29 | Classes A/B/C. CLI 1.6.5 and App 2.43.1. 1.6.5 (2026-12-29) changes no contract the toolkit uses. `agy plugin validate` showed that the exported plugin's rules had no `trigger` and never applied; the export now writes it and passes. An exported plugin from an earlier version must be exported and installed again. Since CLI 1.5.25 a user or workspace `PreToolUse` hook that exits non-zero lets the call through, so the generated adapter answers `deny` for input it cannot read. The bridge returned a valid structured result on 1.6.2; `agy models` offers Opus 5.5 and Sonnet 5.5, not the 5.6 models. Current Terms permit the unmodified harness as a tool/subagent from Claude while forbidding credential export and raw-proxy use (read 2026-12-06). [Changelog](https://antigravity.google/docs/changelog) · [Terms](https://antigravity.google/terms) · [FAQ](https://antigravity.google/docs/faq) · [headless](https://antigravity.google/docs/cli/headless/) |
| Docs | https://antigravity.google/docs (official hook and configuration pages are now readable through the web index; use feature pages to verify) |
| Changelog | https://antigravity.google/docs/changelog |
| Config paths | Rules/workflows: `.agents/rules/*.md` (each needs `trigger:` frontmatter or Antigravity silently discards it; 24,000-byte per-file cap; always-on and global rules share a 20,000-token budget), `.agents/workflows/*.md`. Skills: canonical `.agents/skills/*/SKILL.md`; `.agent/skills/*/SKILL.md` is legacy, no longer written, and the old pointer copy is removed on reinstall. Agents: `.agents/agents/ai-toolkit-*/agent.md`. Hooks: `.agents/hooks.json` plus `.agents/hooks/ai-toolkit-antigravity-hook.py`, invoked as `python3 hooks/…` because handlers run from the `hooks.json` directory. Plugins: `.agents/plugins/<plugin>/plugin.json`. MCP: `.agents/mcp_config.json`. Cross-tool instructions: `AGENTS.md`, `GEMINI.md`. |
| Global config paths | Shared App/CLI skills use `~/.gemini/config/skills/*/SKILL.md`; App 2.36+ and CLI 1.5.16 also discover `~/.agents/skills/*/SKILL.md`, with the Gemini path winning name conflicts. CLI also accepts legacy `~/.gemini/antigravity-cli/skills/*/SKILL.md` and `~/.gemini/skills/*/SKILL.md`. Toolkit keeps one canonical Gemini installation rather than duplicating names. CLI plugins use `~/.gemini/antigravity-cli/plugins/<plugin>/plugin.json`; shared plugins use `~/.gemini/config/plugins/<plugin>/plugin.json`. Shared agents, hooks and MCP remain below `~/.gemini/config/`. |
| Our generators | `scripts/generate_antigravity.py` (rules/workflows/skill pointer), `scripts/generate_antigravity_hooks.py` (native hooks), `scripts/generate_antigravity_agents.py` (typed subagents), `scripts/antigravity_plugin.py` (opt-in plugin), `scripts/mcp_editors.py` (MCP), and `scripts/antigravity_harness.py` (audited Claude external-executor bridge). |
| Install profiles | `minimal`: rules/workflows/skills only. `standard` and `strict`: add native hooks. `full`: additionally adds native agents. Global install follows the same gates under `~/.gemini/config/`; it never auto-installs the plugin. |
| Plugin flow | `ai-toolkit antigravity-plugin export [output]` creates a self-contained ZIP with exact manifest fields `$schema`, `name`, `description`, rules, skills, agents, hooks, runtime, and LICENSE. Verify offline with `ai-toolkit antigravity-plugin verify <archive-or-dir>` and, where `agy` is installed, `agy plugin validate <dir>`, then install manually under `.agents/plugins/<plugin>/` for a workspace, `~/.gemini/antigravity-cli/plugins/<plugin>/` for CLI, or `~/.gemini/config/plugins/<plugin>/` for the IDE/shared product. Hook commands resolve from `${extensionPath}`. |
| Tracked capabilities | Antigravity, agent manager, artifacts, MCP, workflows, rules, skills, hooks, six native hook events (three wired), subagents, agent permissions, plugins, global skills/hooks/agents, `AGENTS.md`, `GEMINI.md`, `serverUrl`, headless `stream-json`, exact model/agent selection, Gemini 4 Neon, third-party harness delegation |
| Reviewed baseline / notes | Native agent frontmatter models remain `inherit`/`flash`/`pro`; Neon is selected separately by the headless `--model` slug. The Claude bridge passes a complete bounded task through stdin, never exports credentials, never uses dangerous permission bypass, and validates live model inventory, a trusted managed agent definition (sent as prompt role guidance, not `--agent`, which returns no structured result on 1.5.22), structured success, isolated worktree cleanliness, hidden index flags, ignored paths and owned paths. It is available on Linux, macOS and WSL and fails closed on native Windows. Antigravity's native hook and MCP contracts remain unchanged. |
| Doc access note | Docs are a JavaScript SPA, but the official search index exposes the current MCP guide and changelog text. Verify changelog claims against the dated official entry because the MCP guide's warning can lag schema releases. |

### Codex CLI

| Field | Value |
|-------|-------|
| ID | `codex-cli` |
| Review 2026-12-26 | Classes A/C/D. npm and GitHub list CLI 0.180.0 (2026-12-23) as stable. It adds `codex exec` and `codex review` flags such as `--effort` and makes automatic approval review the default for eligible `workspace-write` sessions; the toolkit sets no approval reviewer. 0.175.0 deprecated `-c`/`--config` and refuses keys outside a legacy list. `codex-switch run` and the usage reader pass `-c sqlite_home`, which 0.180.0 still accepts. No hook event or handler contract changed: `onFailure` (0.173.0) and MCP `additionalContextLimit` (0.174.0) stay as adopted, with `onFailure: "block"` on the generated guards. [0.175.0](https://github.com/openai/codex/releases/tag/rust-v0.175.0) · [PR 65357](https://github.com/openai/codex/pull/65357) · [0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0) · [PR 62831](https://github.com/openai/codex/pull/62831) |
| Docs | https://learn.chatgpt.com/docs/codex/cli (official Codex CLI documentation; local version observed during the 2026-09-23 review: codex-cli 0.155.1) |
| Release notes | https://github.com/openai/codex/releases |
| Config paths | **Instructions:** project `AGENTS.md` (root→cwd chain, closest wins) and global `~/.codex/AGENTS.md` (`$CODEX_HOME/AGENTS.md`; `~/.codex/AGENTS.override.md` takes precedence). NOTE: `~/AGENTS.md` is NOT a global-instruction surface — Codex only reads it if a session's cwd is exactly `$HOME`. Plus `.agents/skills/*/SKILL.md`, `.codex/agents/*.toml`, `~/.codex/agents/*.toml`, `.codex/hooks.json`, `~/.codex/hooks.json`, `.codex/config.toml` (project layers, root→cwd, closest wins, trusted projects only), `~/.codex/config.toml`. **Native plugins:** root `plugin.json` (portable Agent Plugins manifest), `.codex-plugin/plugin.json` (compatibility overlay), root `skills/*/SKILL.md`, default `hooks/hooks.json`, and `.agents/plugins/marketplace.json`. |
| Our generators | `scripts/generate_codex.py`, `scripts/generate_codex_agents.py` (native custom-agent TOML), `scripts/generate_codex_hooks.py`, `scripts/generate_codex_skills.py` (opt-in via `--codex-skills`), `scripts/codex_plugin.py` (deterministic native plugin exporter/validator) |
| Rules delivery | Universal coding rules are inlined into `AGENTS.md` (Codex reads instructions only from AGENTS.md, not `.agents/rules/`); language rules ship as `<lang>-rules` skills under `.agents/skills/`. Global install writes `~/.codex/AGENTS.md` (not `~/AGENTS.md`, which Codex never loads globally); plugin-pack rules are marker-injected into the same file. `project_doc_max_bytes` default is 32 KiB and Codex silently truncates AGENTS.md past that (see codex-cli-compatibility.md). |
| Tracked hook events | Fourteen documented events, including `PreModelRequest` and `PostModelRequest` diagnostics. We wire 10 through the Codex map, including `SessionEnd` and guards on Bash `PreToolUse`/`PermissionRequest`. `PostCompact`, `Interrupt`, and both model-request events are accepted but not emitted. MCP search tools trigger the search tracker; Stop continuation uses `decision: block` with a reason. |
| Tracked handler types | `command` (generated by ai-toolkit) and `mcp_tool` (validated and preserved for user configuration). MCP handlers use `server`, `tool` and optional `input`; `SessionEnd` remains command-only. `prompt` and `agent` are not generated. |
| Other capabilities | `AGENTS.md`, `config.toml`, `mcp_servers`, sandbox policies, `.agents/skills/*/SKILL.md` (native Codex skill discovery path), `.codex/agents/*.toml` (native custom agents) |
| Native plugin distribution | `ai-toolkit codex-plugin export` packages root `plugin.json` plus `.codex-plugin/plugin.json`, plugin-adapted skills, default lifecycle hooks, executable assets, and LICENSE. Hook commands resolve through `${PLUGIN_ROOT}`. Installation uses a local marketplace and `/plugins`; Codex IDE does not support plugins. |
| Version probe | `codex --version` |

### opencode

| Field | Value |
|-------|-------|
| ID | `opencode` |
| Review 2026-12-29 | Classes C/D. V2 is `@opencode/cli` 2.7.0 (2026-12-29); V1 remains 1.19.6. 2.7.0 replaces the `webfetch` tool with `fetch()` in Code Mode, still under the `webfetch` permission, and adds the `opencode_api` permission. Generated agents set neither, so agents, commands and the dual V2/V1 plugin are unchanged. A custom agent that denies `execute` can no longer fetch pages. [2.7.0](https://github.com/anomalyco/opencode/releases/tag/v2.7.0) · [agents](https://opencode.ai/docs/agents/) · [MCP](https://opencode.ai/docs/mcp-servers/) |
| Docs | https://opencode.ai/docs/ |
| Release notes | https://github.com/sst/opencode/releases (redirects to anomalyco/opencode) |
| Config paths | `opencode.json`, `opencode.jsonc`, `.opencode/agents/*.md`, `~/.config/opencode/agents/**/*.md`, `.opencode/commands/*.md`, `.opencode/plugins/*`, `.opencode/skills/*/SKILL.md`, `AGENTS.md`; skill fallback discovery: `.claude/skills/`, `.agents/skills/`, `~/.config/opencode/skills/`, `~/.claude/skills/`, `~/.agents/skills/`; V2 package/config surfaces: `skills/*.md`, `skills/**/SKILL.md`, `skills` array with local paths or HTTP URLs |
| Our generators | `scripts/generate_opencode.py`, `scripts/generate_opencode_agents.py`, `scripts/generate_opencode_commands.py`, `scripts/generate_opencode_json.py`, `scripts/generate_opencode_plugin.py`, `scripts/generate_opencode_skills.py` |
| Native skills delivery | `profile=full` copies complete skill directories to the native project/global roots. Lower profiles use compatibility discovery and remove only toolkit-managed native copies. |
| Hook isolation | Tool hooks preserve native `sessionID` as normalized `session_id`; exit code 2 from a blocking pre-tool guard is raised back to OpenCode instead of being ignored. |
| Tracked plugin events | `session.created`, `session.compacted`, `session.deleted`, `message.updated`, `message.part.updated`, `tool.execute.before`, `tool.execute.after`, `permission.asked`, `command.executed` |
| Other capabilities | `opencode.json` config, primary + subagent modes, `@`-mention subagents, `/`-invocation commands, MCP (local + remote), plugin hooks in JS/TS, native `SKILL.md` discovery with Claude-compatible fallback, `permission.skill.*` matrix |
| Version probe | `opencode --version` |
| Migration | V2 invokes `setup`; V1 1.18.29+ invokes `server` from one default export. The managed path is unchanged; update regenerates it while retaining user plugins. Older V1 clients must upgrade. See [issue #44](https://github.com/softspark/ai-toolkit/issues/44) and [compatibility](opencode-compatibility.md). |

---

## How the Registry is Consumed

```
┌─────────────────────────┐
│  ecosystem_tools.json   │  ← authoritative config (this doc mirrors it)
└──────────┬──────────────┘
           │ read
           ▼
┌─────────────────────────┐     ┌─────────────────────────────────┐
│  ecosystem_doctor.py    │◄───►│  ecosystem-doctor-snapshot.json │  (last-seen state)
└──────────┬──────────────┘     └─────────────────────────────────┘
           │ emits
           ▼
    Drift report  (JSON or text)  →  human review  →  generator updates  →  commit
```

---

## Adding a New Tool

1. Append an entry to `scripts/ecosystem_tools.json` with all required fields (schema: `schema_version: 1`).
2. Add a generator under `scripts/generate_<tool>_*.py` (or link to an existing one).
3. Update this registry doc with a new section matching the format above.
4. Baseline the snapshot: `python3 scripts/ecosystem_doctor.py --update --tool <id>`.
5. Run the doctor again to confirm clean state: `python3 scripts/ecosystem_doctor.py --tool <id> --format text`.
6. Update tool count at the top of this document.

---

## Removing a Tool

1. Delete the tool's entry from `scripts/ecosystem_tools.json`.
2. Delete its section from this document.
3. Delete its snapshot entry from `benchmarks/ecosystem-doctor-snapshot.json` (or let the next `--update` prune it — currently not pruned automatically).
4. Decide whether to keep the generator (`scripts/generate_<tool>_*.py`) for backwards compatibility or delete it.
5. Remove references from `README.md`, `manifest.json` `description` field, and `kb/procedures/sop-maintenance.md` `Supported editors` line.

---

## Related

- [Ecosystem Sync SOP](../procedures/sop-ecosystem-sync.md) — how to use the doctor
- [MCP Editor Compatibility](./mcp-editor-compatibility.md) — MCP-specific subset
- `scripts/ecosystem_tools.json` — source of truth
- `scripts/ecosystem_doctor.py` — drift detector
- `benchmarks/ecosystem-doctor-snapshot.json` — last-seen state
