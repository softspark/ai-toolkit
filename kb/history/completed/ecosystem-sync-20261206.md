---
title: "Ecosystem sync: 2026-12-06"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, hooks, codex]
version: "1.0.0"
created: "2026-12-06"
last_updated: "2026-12-07"
description: "Incremental sync of all 13 registry tools since 2026-12-02: Codex onFailure preservation, refreshed versions and dated dispositions."
---

# Ecosystem sync: 2026-12-06

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md) as an
incremental review after the [2026-12-02 full sync](ecosystem-sync-20261202.md).
Completed 2026-12-07: all phases done and every Phase 5 gate green. The user
commits and pushes the changes; tag and release stay a separate decision.
Archived under Phase 7.

## Phase 1: doctor baseline

The online doctor checked 13 tools: 10 drifted, 3 were clean, none errored.
Every drift was `content_changed_no_heading_delta`, except Codex CLI (heading
"Training" added, local probe 0.173.0 -> 0.174.0) and Claude Code (local probe
2.1.334 -> 2.1.337). The Codex heading belongs to a general docs section, not
to a configuration contract (class A).

## Phase 2: classification

| Tool | Reviewed -> latest stable | Class | Disposition |
|------|---------------------------|-------|-------------|
| Claude Code | 2.1.334 -> 2.1.337 | A/B/C | `Interrupt` event announced in 2.1.335 but absent from the hooks reference: the event name is accepted by hook validation, but no script is wired to it. Skill `background` already documented. Plugin ZIP has no `bin/`; hooks stay in `CLAUDE_PLUGIN_ROOT`. |
| Claude Chat/Cowork | no public semver | A/C | Release notes moved to claude.com/changelog; registry URL updated. No plugin, hook or subagent contract change. |
| Grok Build (cursor) | 3.32.24 -> 3.33.23 | A | Release notes end at 3.31; 3.32-3.33 changes unverified. No hook heading change. |
| Devin (windsurf) | 3.16.11 -> 3.16.16 | A/C | Cloud MCP name fix and UI fixes only. |
| GitHub Copilot | 1.0.118 -> 1.0.121 | A/C | No schema change; plugin hooks run in untrusted folders again. |
| Gemini CLI | 0.72.0 -> 0.72.0 | A | No stable release. |
| Cline | 4.1.28 -> 4.1.28 | A | No release. |
| Roo/Zoo Code | 3.98.3 -> 3.100.0 | A/C | Provider and memory changes only. |
| aider | 0.86.2 -> 0.86.2 | A | Advisory still unpatched; mitigation unchanged. |
| Augment | 1.2.3 -> 1.2.3 | A | npm latest unchanged; 1.3.0 prerelease not reviewed. |
| Google Antigravity | App 2.37.0 -> 2.38.0 | A | Host fixes for plugin MCP, pre-tool hooks and rule exclusion. |
| Codex CLI | 0.172.0 -> 0.174.0 | A/B/C | 0.173.0 adds handler `onFailure`; 0.174.0 adds MCP `additionalContextLimit`. Merges rejected both. Fixed; guards now fail closed. |
| opencode | 2.4.3 -> 2.4.5 | A/C/D | Renamed `outputPath` and removed flags are unused by the toolkit. Decision: no migration issue is filed, because the toolkit reads none of `outputPath`, `recommended_api` or `mcp_resilience`. |

## Phase 3: changes

- `scripts/generate_codex_hooks.py` accepts `onFailure` (`continue` or `block`)
  on command and `mcp_tool` handlers and rejects other values before writing.
  Before this change a user `hooks.json` with the key made install fail.
- Like Codex 0.173.0 discovery, the merge rejects `block` on `SessionEnd`,
  `PreModelRequest`, `PostModelRequest` and async command handlers.
- `mcp_tool` handlers accept a non-negative integer `additionalContextLimit`
  (Codex 0.174.0); merges previously rejected it.
- Generated `PreToolUse` `guard-destructive.sh` and `guard-path.sh` handlers set
  `onFailure: "block"`, matching Claude Code's fail-closed guards. Codex
  0.172.0 `HookHandlerConfig` has no `deny_unknown_fields`, so older clients
  ignore the key and keep their default; regenerated project hooks may need to
  be trusted again because their content changes.
- `tests/test_codex_hooks_native.bats` covers generation, preservation and
  rejection.
- Codex compatibility, hooks catalog and the registry document the contract.
- Claude Code `Interrupt` (2.1.335) is accepted by `VALID_HOOK_EVENTS` in
  `scripts/validate.py` and `scripts/plugin_schema.py`, and documented in
  `hook-creator`. The payload is undocumented, so no toolkit script is wired
  to the event; `tests/test_claude_code.bats` pins the allowlist.
- Validation fix outside the editor contract: the full Bats run failed
  `plugin init timeout kills the whole process group` because the process
  group probe counted the killed, not yet reaped grandchild zombie as alive.
  `scripts/plugin.py` now ignores zombie members via `/proc`, keeping the
  signal probe where `/proc` is absent; `tests/test_plugin.bats` covers it.
- Validation fix outside the editor contract: `app/hooks/quality-gate.sh`
  treated a missing cohesion test runner (`bats` absent, exit 127) as failed
  tests and blocked every Stop in a loop. It now prints `QUALITY GATE
  SKIPPED` with the command on stderr and continues, like `require_command`;
  failing tests still block with exit 2. `tests/test_hooks.bats` covers both
  paths and the hooks catalog documents them.
- Validation fix outside the editor contract: `app/hooks/test-cohesion.sh`
  had the same defect and blocked every edit of a mapped file when `bats` was
  missing. It now warns `test-cohesion: SKIPPED` and does not block; failing
  tests still exit 2. `tests/test_test_cohesion_hook.bats` covers both paths.
- Skip warnings in both hooks now reach the user: on exit 0 they print one
  `{"systemMessage": ...}` object on stdout (Claude never sees exit-0
  stderr), and stderr keeps the warning for logs. `quality-gate.sh` buffers
  its other stdout so the JSON stands alone. The JSON is limited to
  Claude-native runs (`AI_TOOLKIT_HOOK_FORMAT` unset); Augment, Gemini CLI and
  Devin set that variable for `test-cohesion.sh` and keep stderr only.
  `quality-gate.sh` runs only in Claude Code and the Claude app plugin.

## Phase 4: registry

`scripts/ecosystem_tools.json`, `kb/reference/supported-tools-registry.md` and
the doctor snapshot carry the 2026-12-06 versions, dispositions, sources and
access notes.

## Source gaps

- Claude Code `Interrupt` and the MCP `built_in` hook field: release notes only.
- Codex `onFailure` and MCP `additionalContextLimit`: release notes, merged PR
  62831 and tagged Rust sources only; hooks page silent as of 2026-12-07.
- Grok Build: `cursor.com/docs/release-notes/ide.md` returns 404; no notes for
  3.32 or 3.33.
- Augment whats-new page is undated.
- Antigravity public changelog lists CLI 1.5.16; 1.5.22 is a local inventory.

## Primary sources

- [Claude Code 2.1.335](https://github.com/anthropics/claude-code/releases/tag/v2.1.335), [2.1.336](https://github.com/anthropics/claude-code/releases/tag/v2.1.336), [2.1.337](https://github.com/anthropics/claude-code/releases/tag/v2.1.337), [hooks](https://code.claude.com/docs/en/hooks), [skills](https://code.claude.com/docs/en/skills)
- [Claude changelog](https://claude.com/changelog)
- [Grok Build stable manifest](https://api2.cursor.sh/updates/api/download/stable/darwin-arm64/cursor), [release notes](https://cursor.com/docs/release-notes)
- [Devin Desktop changelog](https://docs.devin.ai/desktop/changelog.md), [CLI manifest](https://static.devin.ai/cli/current/manifest.json)
- [Copilot CLI 1.0.119](https://github.com/github/copilot-cli/releases/tag/v1.0.119), [1.0.120](https://github.com/github/copilot-cli/releases/tag/v1.0.120), [1.0.121](https://github.com/github/copilot-cli/releases/tag/v1.0.121)
- [Gemini CLI releases](https://github.com/google-gemini/gemini-cli/releases), [Cline releases](https://github.com/cline/cline/releases)
- [Zoo Code 3.100.0](https://github.com/Zoo-Code-Org/Zoo-Code/releases/tag/v3.100.0)
- [aider-chat on PyPI](https://pypi.org/project/aider-chat/), [GHSA-7w7m-v5vp-w699](https://github.com/advisories/GHSA-7w7m-v5vp-w699)
- [Auggie npm dist-tags](https://registry.npmjs.org/-/package/@augmentcode/auggie/dist-tags)
- [Antigravity changelog](https://antigravity.google/docs/changelog)
- [Codex 0.173.0](https://github.com/openai/codex/releases/tag/rust-v0.173.0), [0.174.0](https://github.com/openai/codex/releases/tag/rust-v0.174.0), [PR 62831](https://github.com/openai/codex/pull/62831), [hooks.rs 0.174.0](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/protocol/src/hooks.rs), [discovery.rs 0.174.0](https://github.com/openai/codex/blob/rust-v0.174.0/codex-rs/hooks/src/engine/discovery.rs), [hooks.rs 0.172.0](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/protocol/src/hooks.rs)
- [opencode 2.4.4](https://github.com/anomalyco/opencode/releases/tag/v2.4.4), [2.4.5](https://github.com/anomalyco/opencode/releases/tag/v2.4.5)
