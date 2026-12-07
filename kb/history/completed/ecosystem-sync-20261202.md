---
title: "Ecosystem sync: 2026-12-02"
category: planning
status: completed
service: ai-toolkit
tags: [ecosystem, editors, compatibility, hooks, models, security]
version: "1.0.0"
created: "2026-12-02"
last_updated: "2026-12-07"
description: "Approved full compatibility refresh for all 13 registry tools, Grok Build Terminal UI, current model contracts, and the aider Architect Mode advisory."
---

# Ecosystem sync: 2026-12-02

Executed under [SOP: Ecosystem Sync](../../procedures/sop-ecosystem-sync.md).
The user approved the full sync, including the Grok Build Terminal UI under the
existing `cursor` integration. This work does not publish a release, commit, push,
or change the operator's active editor configuration.

## Baseline

The initial online doctor checked 13 tools: 10 reported drift, 3 were clean, and
none failed to fetch. The repository worktree was clean. The last registry review
was dated 2026-11-18.

The review separates latest vendor releases from local version probes. Hosted
products without a public runtime version retain a dated documentation review.

## Success criteria

- All 13 registry entries have a 2026-12-02 disposition with official sources,
  reviewed versions where the vendor publishes them, and explicit source gaps.
- Claude Code 2.1.332+ runs the destructive-command guard for injected skill shell
  commands with fail-closed handling, while the minimum-version contract prevents
  an invalid event on older clients.
- The existing `cursor` editor selection supports both Grok Build Agents Window
  `.cursor/*` files and the distinct Terminal UI `.grok/*` contracts without
  overwriting user-owned files.
- Fresh aider configuration disables Architect Mode while CVE-2026-10175 has no
  patched stable release. Existing user configuration remains untouched.
- Augment project settings support JSONC without removing comments or trailing
  commas, project MCP configuration, the current 1.x agent schema, and
  `PromptSubmit` usage tracking.
- Generated clients inherit the host model unless an existing product-specific
  contract explicitly requires a model. No user model, tier, permission, or
  budget is changed.
- Generated artifacts, all affected documentation, strict validation, security
  audit, ShellCheck, Python gates, the full Bats suite, build, ecosystem doctor,
  and isolated package smoke tests pass.

## Pre-mortem

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Grok Build rollout changes names while `.cursor` remains active | High | High | Treat `.cursor` and `.grok` as separate adapters under one editor selection; remove neither surface. |
| A JSONC merge destroys comments or user formatting | Medium | High | Use span-based managed edits, golden byte-preservation tests, symlink checks, and compare-before-replace. |
| `PreSkillShellCommand` breaks Claude Code older than 2.1.332 | Medium | High | Set and test the required minimum version before emitting the hook. |
| Fail-closed hooks block safe commands after a parser error | Medium | High | Reuse the reviewed `tool_input.command` contract, add benign and destructive integration fixtures, and keep bounded timeouts. |
| Disabling aider Architect Mode surprises fresh-install users | Medium | Medium | Document the advisory and scope the mitigation to newly generated files; preserve existing YAML. |
| Provider labels are copied into another client's model namespace | Medium | High | Preserve host inheritance and keep API IDs, picker labels, and aliases in separate dated tables. |
| Regenerated documentation counts drift | Medium | High | Run the standard generators and strict count validation after every agent, skill, hook, or editor change. |

## Tasks

### Phase 1: Safety and current hook contracts

- Add and test Claude Code `PreSkillShellCommand` validation, documentation,
  minimum version, and fail-closed destructive-command wiring.
- Change only newly generated aider defaults to disable Architect Mode and record
  the two independent advisory sources.
- Rollback or scope cut: revert this isolated slice without changing editor
  metadata; existing user configuration remains preserved either way.

### Phase 2: Editor adapters

- Extend the existing cursor integration with distinct `.grok/hooks/*.json`,
  `.grok/agents/`, and `.grok/skills/` outputs, ownership-safe install/update,
  cleanup, MCP handling, and tests.
- Update Devin hooks and documented system paths for the current stable contract.
- Update Augment agent schema, `PromptSubmit`, project MCP, and lossless JSONC
  handling with unit and integration coverage.
- Rollback or scope cut: each editor adapter is an independent patch; `.cursor`
  remains supported even if the Terminal UI adapter is reverted.

### Phase 3: Registry, models, and documentation

- Refresh versions, source notes, classifications, paths, and capability markers
  for all 13 tools and update the human-readable registry.
- Refresh model compatibility sources without changing active model choices.
- Synchronize README, AGENTS, `app/ARCHITECTURE.md`, package metadata, plugin
  metadata, skill catalog, architecture overview, compatibility references, and
  generated `llms.txt` files.
- Rollback or scope cut: retain dated findings in this plan even if a class C
  surface is not generated; never claim an unverified feature as supported.

### Phase 4: Verification and evidence

- Regenerate artifacts and the ecosystem snapshot.
- Run all repository gates and re-read the complete diff for orphaned references,
  missing behavior coverage, stale docs, and dead code.
- Pack and install the candidate with all editors in an isolated home, reinstall,
  and prove user-owned configuration remains unchanged.
- Rollback or scope cut: stop before publication on any red gate. No release action
  is part of this task.

## Dependencies

```text
Phase 1 -> Phase 2 -> Phase 3 -> Phase 4
```

Claude/aider, Augment, and Grok/Devin implementation slices may run in parallel
inside Phases 1 and 2. Registry and generated documentation wait for their merged
results.

## Verification

```bash
npm run generate:all
python3 scripts/validate.py --strict
python3 scripts/audit_skills.py --ci
shellcheck --severity=warning app/hooks/*.sh
npm run lint:py
.venv/bin/python -m mypy
npm run test:py
npm test
python3 scripts/ecosystem_doctor.py --update
python3 scripts/ecosystem_doctor.py --check
npm pack --dry-run
```

The final smoke test uses a disposable home and the packed npm artifact. It must
install all editors, pass `doctor`, preserve selected user files across reinstall,
and leave the operator's live editor installations untouched.

## Agent assignments

| Slice | Owner | Role | Owned paths |
|-------|-------|------|-------------|
| Claude Code and aider safety | worker | security-auditor | Claude hook validation/tests, aider generator/tests, directly affected references |
| Augment current contract | worker | backend-specialist | Augment generators, JSONC support, MCP editor integration, Augment tests |
| Grok Build and Devin | worker | backend-specialist | Cursor/Grok and Devin generators, installer integration, cleanup and tests |
| Registry, models, synthesis, gates | root | tech-lead | ecosystem registry/snapshot, cross-cutting docs, generated artifacts, final verification |

## Primary sources

- [Claude Code hooks](https://code.claude.com/docs/en/hooks)
- [Grok Build Agents Window hooks](https://docs.grok.com/build/agents-window/hooks.md)
- [Grok Build Terminal UI hooks](https://docs.grok.com/build/features/hooks)
- [Augment subagents](https://docs.augmentcode.com/cli/subagents.md)
- [Augment hooks](https://docs.augmentcode.com/cli/hooks.md)
- [Augment settings](https://docs.augmentcode.com/cli/settings.md)
- [GitHub advisory GHSA-7w7m-v5vp-w699](https://github.com/advisories/GHSA-7w7m-v5vp-w699)
- [PyPA advisory PYSEC-2026-2335](https://github.com/pypa/advisory-database/blob/main/vulns/aider-chat/PYSEC-2026-2335.yaml)
- [OpenAI model catalog](https://learn.chatgpt.com/docs/models)
- [Anthropic model overview](https://platform.claude.com/docs/en/models/overview)

## Execution result

The approved full sync was implemented without a commit, push, tag or release.

Adopted behavior:

- Claude Code uses the fail-closed destructive-command guard for
  `PreSkillShellCommand`, with `requiredMinimumVersion: "2.1.332"` preserved in
  merged settings and the Claude app export.
- The `cursor` selection keeps Agents Window output and adds separate Grok Build
  Terminal UI hooks, agents and skills. Global hooks execute only HOME-owned
  runtimes; project hooks use repository-owned runtimes. Read-only source agents
  remain read-only and model selection stays inherited.
- Fresh aider configurations disable Architect Mode while existing YAML remains
  untouched.
- Augment updates JSONC losslessly, supports project MCP settings, tracks
  `PromptSubmit`, and emits the current 1.x agent schema without `extensions`.
- Devin adds `SessionStart` and `SessionEnd`; unsupported lifecycle events remain
  documented class C surfaces rather than receiving invented handlers.

Verification evidence:

- 1173 Python tests passed.
- 2047 Bats tests passed.
- Strict validation passed with 44 agents, 116 skills, zero errors and zero
  warnings. Security audit reported zero HIGH and zero WARN findings.
- Ruff, mypy strict over 26 files, ShellCheck and `git diff --check` passed.
- Online ecosystem doctor refreshed all 13 baselines; `--check` passed with no
  structural drift or fetch errors.
- The packed 6.2.0 candidate installed globally and locally with profile `full`
  and every editor in `/private/tmp/ai-toolkit-ecosync-smoke-final-20261202/`.
  Reinstall preserved the SHA-1 hashes of a user Augment JSONC file, Grok agent
  and Grok hook file. Installed `doctor` reported zero errors and warnings.
  Packaged uninstall restored a preexisting lower Claude minimum version and
  preserved those user files.
