---
title: "Ecosystem sync: 2026-12-29"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, release]
version: "1.0.0"
created: "2026-12-29"
last_updated: "2026-12-29"
description: "Phase 0 check before v6.11.0: 9 of 13 tools drifted three days after the last sync; five vendors released new versions and no generator has to change."
---

# Ecosystem sync: 2026-12-29

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md) as
the Phase 0 check of the v6.11.0 release, three days after the
[2026-12-26 sync](ecosystem-sync-20261226.md). Scope: the nine tools that drifted,
and every tool whose vendor released a version newer than the reviewed one.

## Phase 1: doctor baseline

The online doctor ran in a Linux container on 2026-12-29: 13 tools checked, 9
drifted, 4 clean, none errored. Eight drifts were content changes without a heading
change. Google Antigravity rebuilt its landing page: 8 headings added, 14 removed,
and the `Stop` marker gone from that page. The two version changes, Claude Code
2.1.354 and Codex 0.179.0, are the versions installed in the container.

## Phase 2: classification

| Tool | Finding (vendor date) | Class | Disposition |
|------|-----------------------|-------|-------------|
| Claude Code, Codex CLI, Gemini CLI, Cline, GitHub Copilot, aider | No stable release since the last review | A | None. |
| Claude Chat/Cowork | [Changelog](https://claude.com/changelog): no entry after 2026-12-22 | A | None. |
| Devin (windsurf) | Desktop 3.18.13 and CLI 3000.18.13 (2026-12-25) are the reviewed versions | A | None. |
| Cursor (Grok Build) | [Terminal UI 2.0.15 to 2.0.30](https://grok.com/product/build/changelog) (2026-12-07 to 2026-12-28): hooks run in worktrees and subfolders, warnings for invalid hook files | C | The `.grok/` files stay valid. |
| Zoo Code (roo-code) | [3.102.0 to 3.104.1](https://github.com/Zoo-Code-Org/Zoo-Code/releases/tag/v3.104.0) remove the CLI, the custom tools experiment and the settings import at startup (2026-12-12 to 2026-12-21) | A, C | The toolkit writes `.roomodes` and rules only. |
| Augment | [Auggie 1.3.0](https://www.augmentcode.com/changelog) starts an MCP `command` without a shell and takes each `args` entry as one argument (2026-12-17) | D | The MCP templates already have that form: no template has a space in `command` or `args`. |
| Augment | Auggie 1.3.0 asks for trust before hooks and MCP servers run in a new workspace | C | The user decides on trust. |
| Google Antigravity | [CLI 1.6.5](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.6.5) names the hook that denied a call without a reason (2026-12-29) | C | None. |
| Google Antigravity | Landing page rebuilt | A | The [hooks page](https://antigravity.google/docs/hooks) still lists `Stop` and the other generated events. |
| opencode | [2.7.0](https://github.com/anomalyco/opencode/releases/tag/v2.7.0) replaces the `webfetch` tool, adds the `opencode_api` permission and removes experimental flags (2026-12-29) | D | Generated agents set none of them. |

### Limits

- The notes of Auggie, Zoo Code and opencode were filtered for the surfaces the
  toolkit uses, not read line by line.
- No editor was started; the dispositions come from release notes, documentation
  and the generator code.
- What moved the other documentation hashes is unknown: the snapshot stores hashes,
  not the earlier text.

## Phases 3 to 7

No generator, skill or template changed. The registry entries of the five tools with
a new version are updated. The documentation part of the snapshot
(`ecosystem_doctor.py --update`) is refreshed. The version probes keep the values
from the maintainer's Mac: they describe one workstation, and the container this
review ran in has other versions installed (an older Claude Code, a newer Codex), which
the next drift check would report as changes on the Mac. Archived here on completion.
