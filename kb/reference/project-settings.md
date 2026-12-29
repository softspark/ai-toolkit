---
title: "Project Settings"
category: reference
service: ai-toolkit
tags: [configuration, project-settings, gates, version-pin, thresholds, ci]
version: "1.0.0"
created: "2026-12-29"
last_updated: "2026-12-29"
description: "How a project overrides single toolkit values in .ai-toolkit/config.json, pins an exact toolkit version, runs the file size and line length gates, and sees the effective values with their source."
---

# Project Settings

A project uses the gates, skills and agents of the toolkit and overrides single
values in `.ai-toolkit/config.json`. Commit the file. Without it every value is
the toolkit default and all hooks behave as before.

```json
{
  "version": 1,
  "toolkit": "6.11.0",
  "settings": {
    "files.maxLines": 700,
    "files.perPath": {"src/Legacy/Invoice.php": 1400},
    "lines.maxLength": 140,
    "gates.fileSize.mode": "block",
    "gates.lineLength.mode": "warn"
  },
  "reasons": {
    "files.maxLines": "Generated form classes stay in one file.",
    "files.perPath": "Invoice.php is split after the tax change.",
    "lines.maxLength": "The team's formatter wraps at 140."
  }
}
```

| Key | Meaning |
|-----|---------|
| `version` | Format of the file, always `1` |
| `toolkit` | The one toolkit version this project works with. Optional. Ranges are refused |
| `settings` | The overridden values. Keys outside the table below are an error |
| `reasons` | Why a value is looser than the default, at least 20 characters. Required for each such value |

The file is read from the working directory up to the git root. The nearest one
counts and files are not merged. A file in the home directory is ignored.

## Settings

| Key | Default | Meaning | Looser when |
|-----|---------|---------|-------------|
| `files.maxLines` | `500` | Longest source file, in lines. `/refactor` uses it too | higher |
| `files.perPath` | `{}` | Own line limit for single files: `{"path": lines}` | above `files.maxLines` |
| `files.exclude` | `[]` | Glob patterns both size gates skip. `*` also matches `/` | not empty |
| `lines.maxLength` | `120` | Longest source line, in characters | higher |
| `gates.fileSize.mode` | `off` | Gate for `files.maxLines` | |
| `gates.lineLength.mode` | `off` | Gate for `lines.maxLength` | |
| `gates.ruff.mode` | `block` | ruff, when the project configures it | `warn`, `off` |
| `gates.mypy.mode` | `profile` | `mypy --strict src/`. `profile` blocks under the strict hook profile and is off otherwise | `warn`, `off` |
| `gates.typescript.mode` | `block` | `tsc --noEmit` | `warn`, `off` |
| `gates.dart.mode` | `block` | `dart analyze` | `warn`, `off` |
| `gates.go.mode` | `block` | `go vet ./...` | `warn`, `off` |
| `gates.phpstan.mode` | `warn` | PHPStan at the end of a turn. A commit is blocked unless the mode is `off` | `off` |
| `phpstan.memory` | `1G` | `--memory-limit` for PHPStan run on the host | |
| `loopGuard.window` | `6` | Recent actions the loop guard compares | lower |
| `loopGuard.threshold` | `3` | Identical actions before it warns | higher |

A mode is `off`, `warn` (reported, never blocks) or `block`.

**Precedence:** toolkit default, then the project file, then the environment.
Three settings have a variable, which wins on that machine:
`AI_TOOLKIT_PHPSTAN_MEMORY`, `AI_TOOLKIT_LOOP_WINDOW` and
`AI_TOOLKIT_LOOP_THRESHOLD`. `TOOLKIT_HOOK_PROFILE` and
`AI_TOOLKIT_DISABLED_HOOKS` still decide which hooks run at all.

The registry is `SETTINGS` in `scripts/project_settings.py`. A new setting is one
entry there, a line in this table and a reader.

## What a project cannot override

| Area | Why |
|------|-----|
| Guards (`guard-destructive`, `guard-path`, `guard-config`) and their rules | An agent could lift its own block. A project adds rules in [`.claude/guards.json`](../procedures/sop-project-guard-rules.md) |
| The constitution | Articles I-VII are fixed by design |
| The secret-column check and the security audit | A leaked secret cannot be taken back |
| The result of cohesion tests | A red test is not a threshold. A project has its own `.claude/test-cohesion-map.json` |
| The version check | A pin that can be switched off pins nothing |

These keys do not exist in the registry, so a file that names one is invalid.
The file holds data only: no key takes a command.

## Who may change the file

`guard-config.sh` refuses edits to `.ai-toolkit/config.json` through the Edit,
Write and MultiEdit tools. The agent proposes a change and the owner makes it.
Like the protection of linter files, this does not cover shell commands. A
project that wants those covered too adds a `path` rule to `.claude/guards.json`.

## Commands

| Command | Result |
|---------|--------|
| `ai-toolkit config show [--json]` | Every setting: value, source, default, and the reason when loosened. Exit 2 when the file is unusable |
| `ai-toolkit config get <key>` | One effective value, for scripts and skills. Exit 2 when the file is invalid |
| `ai-toolkit config check`, `config validate` | Also check this file and the pin. Exit 1 on a problem |
| `ai-toolkit gate run [fileSize] [lineLength] [--changed] [--json]` | Runs the size gates. Exit 0 passed, 1 a blocking gate failed, 2 unusable settings, wrong version or bad usage |

`gate run` checks tracked and new files; `--changed` takes only those that differ
from `HEAD`. It covers hand-written source files. Generated files, `vendor`,
`node_modules`, migrations and data files are left out, as in `/refactor`. A line
of one or two words, such as a comment with a long address, is not counted.

At the end of a turn `quality-gate.sh` runs the same gates on the files edited in
that session. That hook runs in Claude Code only. For other editors and for
commits made by hand, call `gate run` from the project's Makefile, git hook or CI.

## Pinning the toolkit version

`toolkit` names one exact version. One machine has one global toolkit, so
projects on the same machine have to pin the same version.

| Where | When another version runs |
|-------|--------------------------|
| `gate run`, `config check`, `config validate` | Error |
| `install --local`, `update --local` | Error before anything is written |
| `ai-toolkit update` | That project is skipped and named, the others are updated |
| Session start and the end of a turn | Warning. The settings that this version knows still apply |

To upgrade, install the new version, change `toolkit` in each project, then run
`ai-toolkit update`. The other order also works: projects still on the old pin
are skipped until the next `update`.

In CI, take the same version without a global install:

```bash
npx --yes @softspark/ai-toolkit@6.11.0 config check
npx --yes @softspark/ai-toolkit@6.11.0 gate run
```

Releases up to 6.10.0 do not know the file and ignore it, the pin included.

## When the file is invalid

Commands fail and list every problem. Hooks use the toolkit defaults for all
settings and say so, at session start and at the end of a turn. A half-valid file
is never applied in part.

## Overriding more than a value

| To change | Do this |
|-----------|---------|
| An agent | Put a file with the same name in the project's `.claude/agents/`. It wins over the global one |
| A skill | Use a setting, or a project skill with another name. For the same name [Claude Code prefers the personal skill](https://code.claude.com/docs/en/skills), which is where the toolkit installs |
| Shared rules for many repositories | `extends` in `.softspark-toolkit.json`, see the [Enterprise Config Guide](enterprise-config-guide.md) |

`agents` and `overrides` in `.softspark-toolkit.json` are validated and merged,
but the installer does not act on them. `config validate` says so.
