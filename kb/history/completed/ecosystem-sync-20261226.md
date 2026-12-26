---
title: "Ecosystem sync: 2026-12-26"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, plugins, antigravity, release]
version: "1.0.0"
created: "2026-12-26"
last_updated: "2026-12-26"
description: "Phase 0 check before v6.10.0: 10 of 13 tools drifted; the exported Antigravity plugin gets the rule triggers agy requires, and the JSON skill covers Structured Outputs v2."
---

# Ecosystem sync: 2026-12-26

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md) as
the Phase 0 check of the v6.10.0 release, after the
[2026-12-21 sync](ecosystem-sync-20261221.md). Scope: the ten tools that drifted.
The last sync read release notes only for Claude Code, Codex and Antigravity, so
for the other seven this one starts at their last review (2026-12-06 or
2026-12-07).

## Phase 1: doctor baseline

The online doctor ran on the maintainer's Mac on 2026-12-26 and checked 13 tools:
10 drifted, 3 were clean, none errored. Every drift was a content change without a
heading or marker change. Two version probes moved: Claude Code 2.1.354 to
2.1.358, and Codex 0.179.0 to 0.177.4. The Codex value is the version installed on
that Mac; the vendor's stable release is 0.180.0.

## Phase 2: classification

| Tool | Finding (vendor date) | Class | Disposition |
|------|-----------------------|-------|-------------|
| Claude Code | [2.1.355 to 2.1.358](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md): bug fixes and one auto mode check on Windows (the changelog gives no dates) | A | None. The documented hook events match the validator's list. |
| Claude Code | [Advisor turns off on 2027-01-05](https://claude.com/changelog/claude-code-advisor-turns-off-by-default) (2026-12-21) | D | The toolkit does not configure it. |
| Claude Code | [Auto mode needs 2.1.345 or later from 2027-02-16](https://claude.com/changelog/auto-mode-changes-february-16) (2026-12-18) | D | The toolkit does not set `CLAUDE_CODE_AUTO_MODE_SERVER`. |
| Claude API | [Structured Outputs v2](https://claude.com/changelog/structured-outputs-v2) on Opus 5.6 and Sonnet 5.6 no longer guarantees a schema match (2026-12-21) | D | Skill updated, see Phase 3. |
| Claude Chat/Cowork | [Changelog](https://claude.com/changelog) entries of 2026-12-18 to 2026-12-22: project messaging, connector file transfer, saved logins | C | Host features. |
| Cursor (Grok Build) | [Terminal UI 2.0.13](https://grok.com/product/build/changelog) loads `.cursor/rules/*.mdc` by frontmatter (2026-12-05) | F | The generated files already carry it. |
| Cursor (Grok Build) | [Desktop 3.34 and 3.35](https://grok.com/product/build/changelog): more fields for hooks on MCP calls, interface changes (2026-12-10, 2026-12-16) | C | Not needed by the generated hooks. |
| Devin (windsurf) | [CLI 3000.18.2](https://docs.devin.ai/cli/changelog/stable.md) loads a project's `.claude/CLAUDE.md` as an always-on rule (2026-12-22) | F | Nothing to generate. Rules can repeat those in `.devin/rules/`. |
| Devin (windsurf) | [`SessionTitle` hook](https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks.md) (2026-12-20), `PreCompact` payload, plugin `hooks` field | C | Recorded, not wired. |
| GitHub Copilot | [1.0.122 to 1.0.129](https://github.com/github/copilot-cli/releases/tag/v1.0.129): Agent Plugins 1.1, skills from `.copilot/skills/` (2026-12-07 to 2026-12-18) | C | `.github/` output stays valid. |
| GitHub Copilot | [Prerelease 1.0.130-0](https://github.com/github/copilot-cli/releases/tag/v1.0.130-0) renames MCP tools in `permissionRequest` hooks (2026-12-21) | D | The toolkit registers no such hook. |
| Gemini CLI | [0.73.0 to 0.74.1](https://github.com/google-gemini/gemini-cli/releases/tag/v0.74.1): fixes; hook types identical to 0.72.0 (2026-12-08 to 2026-12-17) | A | None. |
| Cline | [4.1.29](https://github.com/cline/cline/releases/tag/v4.1.29) and [CLI 3.0.77](https://github.com/cline/cline/releases/tag/cli-v3.0.77) ask before starting in an untrusted folder (2026-12-16) | C | The user decides on trust. Project hooks do not load before that. |
| Google Antigravity | `agy plugin validate` rejects plugin rules without a `trigger`, and cuts rules above 24,000 bytes ([rules page](https://antigravity.google/docs/rules/), read 2026-12-26) | B | Fixed, see Phase 3. |
| Google Antigravity | CLI [1.6.2](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.6.2) to [1.6.4](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.6.4): `ask` wins over a saved `allow`, subagents nest 5 deep, skill summaries leave the token budget first (2026-12-22 to 2026-12-24) | C | No generated file depends on them. |
| Google Antigravity | [App 2.39.0 to 2.43.1](https://antigravity.google/docs/changelog) (2026-12-08 to 2026-12-24) | C | Host features. |
| Codex CLI | [0.180.0](https://github.com/openai/codex/releases/tag/rust-v0.180.0): new `codex exec` flags, automatic approval review by default for eligible `workspace-write` sessions (2026-12-23) | C | The toolkit sets no approval reviewer. The 14 hook events are unchanged. |
| Codex CLI | `-c` stays deprecated since 0.175.0 | D | 0.180.0 accepts `-c sqlite_home` and refuses an unknown key (checked locally). Check again in the next sync. |
| opencode | [2.6.0](https://github.com/anomalyco/opencode/releases/tag/v2.6.0) breaks GUI plugins and `@opencode/ai` (2026-12-17); [2.6.7](https://github.com/anomalyco/opencode/releases/tag/v2.6.7) removes three experiments (2026-12-22) | D | The toolkit writes a server plugin, whose contract is unchanged. |

### Sources that could not be read

- Claude changelog: entries from 2026-12-05 to 2026-12-17 sit behind a "View more"
  control. The Cowork support articles carry no change dates.
- Grok Build: the stable manifest reports Desktop 3.36.4, but the published notes
  end at 3.35.
- Cline: the hooks page now only points to the SDK plugin page. The hook README in
  the repository is the remaining source for file hooks.
- The VS Code hooks page for Copilot was fetched but not compared field by field.
- What moved each documentation hash is unknown: the snapshot stores hashes, not
  the earlier text.

The notes of Copilot and opencode were filtered for the surfaces the toolkit uses.
The Antigravity CLI notes were read in full, the App notes only as the summary of
each release.

## Phase 3: changes

- `scripts/antigravity_plugin.py` and `scripts/generate_antigravity.py`: the
  exported plugin copied its seven rules without frontmatter, so Antigravity
  dropped all of them. They now carry the same triggers as the workspace rules.
  The agent index, 39,712 bytes with the trigger, would have been cut at 24,000;
  the plugin now ships the compact index. `agy plugin validate` 1.6.4 reports 7
  rules instead of 0 and no error. Its remaining warning, a missing `version`,
  matters only for the marketplace, where the toolkit is not listed. The fault is
  older than this sync. A plugin exported earlier must be exported and installed
  again. Covered by two tests in `tests/test_antigravity_plugin.bats`.
- `app/skills/json-mode-patterns/SKILL.md`: names the stop reason
  `schema_enforcement_failed` and says that 5.6 models need local validation. The
  example code already rejected such a response. Covered by
  `tests/test_claude_api_patterns.bats`.
- The Claude-to-Antigravity bridge ran one read-only task on agy 1.6.2 and
  returned a valid structured result. It was not run on 1.6.4.

## Phases 4 to 7

The registry entries of the ten tools are updated here. The snapshot
(`ecosystem_doctor.py --update`) is refreshed on the maintainer's Mac as part of
the v6.10.0 release preparation. Archived here on completion.
