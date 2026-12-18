---
title: "Ecosystem sync: 2026-12-18"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, release]
version: "1.0.0"
created: "2026-12-18"
last_updated: "2026-12-18"
description: "Incremental Phase 0 check before v6.5.0: 11 of 13 tools drifted since 2026-12-07, all class A or C (docs reshuffles, version probes, Cline's move to Replit); no generator change."
---

# Ecosystem sync: 2026-12-18

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md) as
the Phase 0 check of the v6.5.0 release, incremental after the
[2026-12-06 sync](ecosystem-sync-20261206.md). Scope: the doctor diff and the
public notices behind it. Release notes of each tool were not re-read line by
line; nothing in the diff points at a hook, rule, skill or MCP contract change.

## Phase 1: doctor baseline

The online doctor checked 13 tools: 11 drifted, 2 were clean, none errored.

## Phase 2: classification

| Tool | Doctor finding | Class | Disposition |
|------|----------------|-------|-------------|
| Claude Code | content changed, local probe 2.1.337 -> 2.1.348 | A | No heading change in the hooks or settings pages. |
| Claude Chat/Cowork | content changed | A | No heading change. |
| Grok Build (cursor) | docs landing page rebuilt around the Agents Window, 12 headings removed, 2 added | A | Navigation rework; the Agents Window and `.cursor/*` adapters are already covered. |
| Devin (windsurf) | content changed | A | No heading change. |
| GitHub Copilot | content changed | A | No heading change. |
| Gemini CLI | content changed, local probe moved to 0.73.0 | A | No heading change in the docs tree. |
| Cline | landing page replaced by the notice that Cline joins Replit | C | The extension stays Apache-2.0 open source; the hosted accounts and subscriptions wind down. No configuration contract changed. Watch the repository for rule, hook or skill format changes in the next sync. |
| Augment | content changed | A | No heading change. |
| Google Antigravity | 20 headings and every marker now detected | A | The page renders for the doctor now; on 2026-12-07 it returned no readable content, so every marker read false. The features it names (hooks, skills, subagents, workflows, MCP, headless mode) are already integrated. |
| Codex CLI | 3 training and product headings swapped, local probe 0.174.0 -> 0.177.4 | A | General docs navigation, not a configuration contract. |
| opencode | heading "System requirements" added | A | Install prerequisites only. |

No class B, D, E or F change: no version impact and no `Ecosystem` subsection
in the changelog.

## Phases 3 to 6

No generator or install flow change was needed. The snapshot was refreshed
with `ecosystem_doctor.py --update` and committed with the release.

## Phase 7

Archived here on completion.
