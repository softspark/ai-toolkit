---
title: "MCP templates, Dart LSP pack and upstream skill ports: 2026-12-07"
category: planning
status: completed
service: ai-toolkit
tags: [mcp, templates, plugin-packs, lsp, dart, skills, superpowers, mattpocock, release-sop]
version: "1.0.0"
created: "2026-12-07"
last_updated: "2026-12-07"
description: "Archive the Antigravity routing plan, fix the release SOP ecosystem-sync range, add chrome-devtools/playwright/mysql MCP templates and deprecate puppeteer, ship a Dart LSP plugin pack, and port selected skill elements from obra/superpowers and mattpocock/skills."
---

# MCP templates, Dart LSP pack and upstream skill ports: 2026-12-07

Follows the [2026-12-06 ecosystem sync](ecosystem-sync-20261206.md).
Completed 2026-12-07: all six items done, every gate green except the one
expected failure below. The user commits and pushes. Archived under Phase 7.

## Scope and success criteria

| # | Work | Done when |
|---|------|-----------|
| 1 | Archive `antigravity-harness-routing-20261202.md` | Execution result recorded; `status: completed` under `kb/history/completed/` |
| 2 | `sop-release.md` Phase 0 | Points at ecosystem-sync Phases 2-7; version and date bumped |
| 3 | MCP templates | `chrome-devtools`, `playwright`, `mysql` pinned; MySQL password only in `env`, read-only by default; `puppeteer` deprecated per policy; counts, docs, tests, CHANGELOG, DECISIONS |
| 4 | Dart LSP pack | Claude Code plugin with `lspServers` for `.dart`; manifest validation and install/remove tests |
| 5 | Skill ports | Selected elements from `obra/superpowers` and `mattpocock/skills` in our own words, with MIT attribution in `NOTICE`; `audit_skills.py --ci` and `evaluate_skills.py` pass |
| 6 | Gates | `validate.py --strict`, `audit_skills.py --ci`, `evaluate_skills.py`, `ecosystem_doctor.py --check`, `npm test` |

## Decisions

- **MySQL server:** `@benborla29/mcp-server-mysql@2.0.9`, the only candidate that
  is read-only by default, reads the password only from the environment and
  launches pinned through `npx`. Comparison: `kb/reference/mcp-templates.md`.
- **Puppeteer:** upstream archived it and npm marks it deprecated. The template
  is marked `deprecated` (warns, still installs) and is removed in the next
  minor release, per `BACKWARD_COMPATIBILITY.md`.
- **Dart LSP delivery:** Claude Code loads a plugin directory found under
  `~/.claude/skills/` as `<name>@skills-dir`. `plugin install` links the pack's
  plugin there, so no marketplace or settings change is needed. Verified with
  Claude Code 2.1.337 (`claude plugin validate` passed; `claude plugin list`
  shows `dart-lsp@skills-dir` loaded).

## Pre-mortem

- An unknown `lspServers` key disables the plugin in Claude Code: the validator
  accepts only the documented keys.
- A user directory at `~/.claude/skills/dart-lsp` would be overwritten: install
  preserves it with a warning, remove only deletes a link into the pack.
- Ported skill text could copy upstream wording: ports are paraphrased and
  `NOTICE` carries both MIT notices.

## Progress

- [x] 1. Antigravity plan archived
- [x] 2. Release SOP Phase 0
- [x] 3. MCP templates
- [x] 4. Dart LSP pack
- [x] 5. Skill ports: review, debug, subagent-development, tdd, plan,
  architecture-audit, ubiquitous-language; `NOTICE` carries both MIT notices
- [x] 6. Gates

## Gate results

| Gate | Result |
|------|--------|
| `validate.py --strict` | 0 errors, 0 warnings (3 plugin packs, 2076 tests on top of v6.3.6) |
| `audit_skills.py --ci` | pass (INFO only) |
| `evaluate_skills.py` | all skills pass |
| `ecosystem_doctor.py --check` | pass |
| ruff / mypy --strict / pytest (Python 3.11 container) | pass |
| `shellcheck --severity=warning app/hooks/*.sh` | pass |
| `npm test` | 2075/2076 after rebasing the work onto v6.3.6 (`e36d046`); #1483 fails only because this plan and `ecosystem-sync-20261206.md` are untracked until the user adds them |
| `claude plugin validate` (Claude Code 2.1.337) | pass; `dart-lsp@skills-dir` loaded |
