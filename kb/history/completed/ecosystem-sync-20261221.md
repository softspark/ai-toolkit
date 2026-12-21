---
title: "Ecosystem sync: 2026-12-21"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, models, hooks, release]
version: "1.0.0"
created: "2026-12-21"
last_updated: "2026-12-21"
description: "Phase 0 check before v6.9.0: Claude Code 2.1.354 with Opus 5.6, Codex 0.179.0 and agy 1.6.1; one hook fix for Antigravity, 9 of 13 tools drifted."
---

# Ecosystem sync: 2026-12-21

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md) as
the Phase 0 check of the v6.9.0 release, after the
[2026-12-18 sync](ecosystem-sync-20261218.md). Scope: the doctor diff for all
tools, and the release notes of Claude Code (2.1.338 to 2.1.354), Codex (0.175.0
to 0.179.0) and the Antigravity CLI (1.5.23 to 1.6.1), filtered for the surfaces
the toolkit uses. Release notes of the other tools were not read.

## Phase 1: doctor baseline

The online doctor checked 13 tools: 9 drifted, 4 were clean, none errored.

## Phase 2: classification

| Tool | Finding | Class | Disposition |
|------|---------|-------|-------------|
| Claude Code | 2.1.347: with `CLAUDE_CONFIG_DIR` set, `~/.claude` instructions stop loading | D | `claude-switch add --share-config` links `CLAUDE.md` and `rules`, so those profiles keep them. The account profile guide shows how to link the others. |
| Claude Code | 2.1.354: `opus` and `sonnet` resolve to Opus 5.6 and Sonnet 5.6 | C | Agents and skills use the aliases. Model references updated, see below. |
| Claude Code | `Interrupt` hook now documented | A | `hook-creator` and the hooks catalog describe its input. No script wired. |
| Claude Chat/Cowork, Cursor, Devin (windsurf), GitHub Copilot, Gemini CLI, Cline | content changed, no heading or marker change | A | Snapshot only. |
| Google Antigravity | CLI 1.5.25: a `PreToolUse` hook that exits non-zero no longer blocks | B | Fixed, see Phase 3. |
| Google Antigravity | heading "Mobile controls and quick actions" added | C | Host feature. |
| Codex CLI | 0.175.0 deprecates `-c`, refuses unknown keys, removes `codex cloud` and `codex apply` | D | The toolkit passes only `-c sqlite_home`. 0.179.0 accepts it and refuses an unknown key (checked locally). No migration issue filed; check the key again in the next sync. |
| Codex CLI | hooks in a portable `plugin.json`, workspace roots in hook inputs | C | Not adopted. |

### Models

Claude Opus 5.6 was released on 2026-12-21. Its ID, limits, prices, effort and
cache rules were read from Anthropic's pages, listed per row in
[model compatibility](../../reference/model-compatibility.md#claude-opus-56-and-55).
Opus 5.5 stays supported. Sonnet 5.6, released the same day, is added to the
reference tables; new Aider configurations keep `claude-sonnet-5-5`, because a
new release does not decide a default. agy 1.6.1 does not offer the 5.6 models.

## Phase 3: changes

- `scripts/generate_antigravity_hooks.py`: the adapter exited 1 for malformed,
  oversized or slow `PreToolUse` input, which agy 1.5.25 and later let through. It
  now exits 0 with `{"decision": "deny"}` and a reason. Covered by
  `tests/test_antigravity_hooks.bats`.
- The Claude-to-Antigravity bridge ran one read-only task on agy 1.6.1 and
  returned a valid structured result. No change needed.

## Phases 4 to 7

The registry entries of the three tools and the snapshot
(`ecosystem_doctor.py --update`) are part of the v6.9.0 release preparation.
Archived here on completion.
