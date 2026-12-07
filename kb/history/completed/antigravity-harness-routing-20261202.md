---
title: "Claude to Antigravity harness routing"
category: planning
status: completed
service: ai-toolkit
tags: [antigravity, claude, delegation, routing, neon, security]
version: "1.1.0"
created: "2026-12-02"
last_updated: "2026-12-07"
description: "Approved plan for bounded task delegation from Claude Code to the unmodified Antigravity CLI alongside Codex."
---

# Claude to Antigravity harness routing

## Context

Google's current Antigravity terms permit running the unmodified harness through
supported interfaces, including calling it as a tool or subagent from another
harness. They still prohibit exporting Antigravity credentials, modifying or
bypassing the runtime, sharing entitlements, or repurposing the harness as a raw
model proxy.

The user approved an audited task-level bridge before the pending 6.3.0 release.
The existing Claude-to-Codex route remains available and independent.

## Success criteria

- Claude can delegate one bounded task to unmodified `agy` through a stdlib-only
  wrapper without a shell or prompt text in the `agy` argument vector.
- Requests separate `runtime`, `model`, `agent`, access mode, owned paths,
  acceptance criteria and timeout. Provider aliases are never translated.
- Only supported Neon or Orchestrator-Neon slugs are accepted and must appear in
  the current account's `agy models` inventory.
- A requested agent must be a canonical toolkit role with a trusted,
  toolkit-managed user-level Antigravity definition. Unknown agents fail closed.
  The role travels as prompt guidance, never as `--agent`: a live agy 1.5.22
  run with `--agent` answered in prose and never returned the structured
  result, while the same task without it did. Slash commands stay enabled:
  `--disable-slash-commands` makes agy 1.5.22 ignore `--mode plan`.
- `agy` runs with streaming JSON input/output, sandbox enabled, bounded output,
  no dangerous permission bypass and a fixed structured-result schema.
- The wrapper rejects dirty worktrees, malformed output, non-success status,
  soft permission denial, timeout, changes outside owned paths, and read-only
  changes. Result text and stderr remain untrusted data and are redacted/bounded.
- The bridge runs only on POSIX or WSL process isolation, rejects hidden Git
  index flags and ignored content, fingerprints the runtime by content, and
  enforces one ordered init-to-result event stream.
- Orchestration skills can split independent tasks between native agents, Codex
  and Antigravity, while identifying Antigravity as an external harness executor.
- Current Antigravity terms, CLI version, models and limitations are documented;
  all generated surfaces, counts and release artifacts remain synchronized.

## Pre-mortem

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Harness is accidentally used as a raw inference proxy | Medium | High | Accept complete bounded tasks only; document the Terms boundary in code and skills. |
| Project plants a fake `agy` executable | Medium | High | Resolve an absolute executable, reject project-contained and writable binaries, execute without a shell. |
| Model output injects supervisor instructions | High | High | Closed JSON result, output treated as data, independent diff/test verification. |
| Headless soft-denies a tool but exits zero | Medium | High | Require terminal `SUCCESS`, structured completion, no denial diagnostics, and acceptance evidence. |
| Agent/model availability changes by account | High | Medium | Live inventory, exact slugs, no silent fallback. |
| Parallel workers overwrite each other | Medium | High | Isolated clean worktrees and disjoint owned paths. |
| Credentials or PII leak through stderr | Medium | High | Bounded redaction and no raw diagnostic forwarding. |
| Retry loops spend quota | Medium | Medium | One attempt by default, hard timeout, no automatic model substitution. |

## Phases

### Phase 1: Harness boundary

- Add failing public-contract tests for validation, exact argv, inventory,
  timeout, bounded output, redaction, status parsing and path ownership.
- Implement the stdlib-only `antigravity_harness.py` wrapper and install it with
  the existing hook runtime assets.
- Scope cut: ship inventory-only diagnostics if the run contract cannot remain
  fail-closed.

### Phase 2: Claude routing policy

- Extend model routing and orchestration Claude-only blocks with the external
  Antigravity executor contract and role/model separation.
- Add a read-only SessionStart capability hint without launching Antigravity or
  reading credentials.
- Scope cut: keep explicit manual dispatch only; do not auto-route by heuristics.

### Phase 3: Documentation and release integration

- Refresh Antigravity 1.5.22, Terms, headless, Neon and agent-selection records.
- Synchronize README, AGENTS, architecture, package/plugin metadata, skill
  catalog, generated llms files and the ecosystem snapshot.
- Resume the 6.3.0 release only after full gates and packed install smoke pass.

## Dependencies

```text
Phase 1 -> Phase 2 -> Phase 3 -> release 6.3.0
```

## Verification

```bash
python3 scripts/validate.py --strict
python3 scripts/audit_skills.py --ci
npm run lint:py
.venv/bin/python -m mypy
shellcheck --severity=warning app/hooks/*.sh
npm run test:py
npm test
python3 scripts/ecosystem_doctor.py --check
npm pack --dry-run
git diff --check
```

## Execution result

Checked 2026-12-07 against `git log` and `CHANGELOG.md`; every success
criterion is met and nothing from the phases is outstanding.

- **Phase 1:** `scripts/antigravity_harness.py` shipped in v6.3.0 (`1408e32`)
  with `tests/python/test_antigravity_harness.py` (29 public-contract tests). It
  validates the closed request (runtime, model, agent, access, owned paths,
  acceptance criteria, 10–1800 s timeout), accepts only the Neon and
  Orchestrator-Neon slugs, executes without a shell in its own session, rejects
  untrusted or writable executables, dirty worktrees, hidden index flags and
  unowned changes, and never enables the permission bypass.
- **Phase 2:** `scripts/claude_antigravity_capability.py` supplies the read-only
  SessionStart hint; `model-routing-patterns`, `orchestrate`, `swarm` and
  `subagent-development` describe Antigravity as an external harness executor.
- **Phase 3:** v6.3.0 released after the full gate run, including packed
  install smoke.
- **Follow-up fixes:** v6.3.2 (`7973dff`) sends the agent role as prompt
  guidance instead of `--agent`, because agy 1.5.22 answered in prose under
  `--agent`. v6.3.3 (`a1b9cbf`) stops passing `--disable-slash-commands`,
  which disabled `--mode plan` and let read-only tasks run shell commands. Both
  behaviours are now stated in the success criteria above.

## Primary sources

- [Antigravity Terms](https://antigravity.google/terms)
- [Antigravity FAQ](https://antigravity.google/docs/faq)
- [Headless CLI](https://antigravity.google/docs/cli/headless/)
- [Models and Neon](https://antigravity.google/docs/models)
- [Custom subagents](https://antigravity.google/docs/subagents/)
