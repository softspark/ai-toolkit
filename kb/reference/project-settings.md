---
title: "Project Settings"
category: reference
service: ai-toolkit
tags: [configuration, project-settings, gates, version-pin, thresholds, ci]
version: "1.1.0"
created: "2026-12-29"
last_updated: "2026-12-31"
description: "How a project overrides single toolkit values in .ai-toolkit/config.json, pins an exact toolkit version, runs the file size and line length gates, and sees the effective values with their source."
---

# Project Settings

A project uses the gates, skills and agents of the toolkit and overrides single
values in `.ai-toolkit/config.json`. Commit the file. Without it every value is
the toolkit default. The one thing hooks do without it is refuse an agent that
creates it.

```json
{
  "version": 1,
  "toolkit": "6.11.0",
  "settings": {
    "files.maxLines": 1200,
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
| `toolkit` | The one toolkit version this project works with, written `6.11.0`. Optional. Ranges and `v6.11.0` are refused |
| `settings` | The overridden values. Keys outside the table below are an error |
| `reasons` | Why a value is looser than the default, at least 20 visible characters and 3 words separated by spaces. Required for each such value |

The file is read from the working directory up to the git root. The nearest one
counts and files are not merged. A file in the home directory is ignored.

## Settings

| Key | Default | Meaning | Looser when |
|-----|---------|---------|-------------|
| `files.maxLines` | `1000` | Longest source file, in lines. `/refactor` uses it too | higher |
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
| `gates.phpstan.mode` | `warn` | PHPStan at the end of a turn. A commit is blocked unless the mode is `off`. In a project that also has Python or TypeScript, PHPStan runs only with `block` | `off` |
| `phpstan.memory` | `1G` | `--memory-limit` for PHPStan run on the host | |
| `loopGuard.window` | `6` | Recent actions the loop guard compares | lower |
| `loopGuard.threshold` | `3` | Identical actions before it warns | higher |

A mode is `off`, `warn` (reported, never blocks) or `block`.

**Precedence:** toolkit default, then the project file, then the environment.
Three settings have a variable, which wins on that machine:
`AI_TOOLKIT_PHPSTAN_MEMORY`, `AI_TOOLKIT_LOOP_WINDOW` and
`AI_TOOLKIT_LOOP_THRESHOLD`. For the two loop guard variables a value outside 2 to
100 counts as not set. `TOOLKIT_HOOK_PROFILE` and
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

The agent proposes a change and the owner makes it. Two hooks see to that in
Claude Code:

| Route | Result |
|-------|--------|
| Edit, Write and MultiEdit | Denied by `guard-config.sh` |
| MCP tools whose name says they write (`write`, `edit`, `create`, `move`, `replace`, `delete` and the like) | Denied by `guard-config.sh`. Tools that read stay free |
| Shell commands that write, move or delete the file (`>`, `sed -i`, `tee`, `cp`, `mv`, `rm`, `git checkout --`) | The built-in [`ask`](../procedures/sop-project-guard-rules.md#4-the-rules-protect-themselves) `guard-toolkit-settings`. Where nobody can answer it is a denial |

`guard-config.sh` compares the real path: `..`, another letter case, a link or a
hard link to the file and a path relative to the session's folder count as well.
It also denies:

- a call that names the folder `.ai-toolkit` itself under any path key (`path`,
  `file_path`, `directory`, `paths` and so on). Only creating the folder is free;
- a tool that deletes, moves, renames or replaces in a folder above the file, such as
  the project's root. Keys that say which project a call belongs to, for example
  `projectPath` or `repo_path`, do not count here;
- any path with a line break, in every project, because such a path cannot be checked.
  Several lines under `source`, `target`, `from` or `to` count as text, unless the tool
  moves, copies, renames or deletes.

These routes stay open, so review a change to the file like any other code:

- a program the shell starts: `python3 -c`, a script, `make`, `npm run`;
- in the shell, a link with another name, or a path the guard cannot read from the
  command, such as a variable set earlier;
- Git commands that name a folder or no file: `git checkout .`,
  `git checkout main -- .ai-toolkit`, `git pull`, `git merge`, `git apply`;
- an MCP tool with another name, one that runs commands, or one that names the
  file under an unusual key;
- moving or deleting a folder above `.ai-toolkit` in the shell, or with a file tool
  one that holds another project than the session's somewhere below it;
- other editors. Gemini CLI, Augment and Devin check their edit tools and shell
  commands. Codex and opencode check shell commands only, so `apply_patch` in Codex
  can change the file. In the remaining editors nothing guards it.

## Commands

| Command | Result |
|---------|--------|
| `ai-toolkit config show [--json]` | Every setting: value, source, default, and the reason when loosened. Exit 2 when the file is unusable |
| `ai-toolkit config get <key>` | One effective value, for scripts and skills. Exit 2 when the file is invalid |
| `ai-toolkit config check`, `config validate` | Also check this file and the pin. Exit 1 on a problem |
| `ai-toolkit gate run [fileSize] [lineLength] [--changed] [--json]` | Runs the size gates and says how many source files it checked and skipped. Exit 0 passed, 1 a blocking gate failed, 2 unusable settings, wrong version or bad usage |

`gate run` checks tracked and new files; `--changed` takes only those that differ
from `HEAD`. It covers hand-written source files. Generated files, `vendor`,
`node_modules`, migrations and data files are left out, as in `/refactor`. A line
of one or two words, such as a comment with a long address, is not counted.

At the end of a turn `quality-gate.sh` runs the same gates on the files edited in
that session. That hook runs in Claude Code and the Claude app plugin only. For
other editors and for commits made by hand, call `gate run` from the project's Makefile, git hook or CI.

## Pinning the toolkit version

`toolkit` names one exact version. One machine has one global toolkit, so
projects on the same machine have to pin the same version.

| Where | When another version runs |
|-------|--------------------------|
| `gate run`, `config check`, `config validate` | Error |
| `install --local`, `update --local` | Error before anything is written |
| `ai-toolkit update` | That project is skipped and named, the others are updated |
| Session start and the end of a turn | Warning. The settings apply, the size gates included |

To upgrade, install the new version, change `toolkit` in each project, then run
`ai-toolkit update`. The other order also works: projects still on the old pin
are skipped until the next `update`.

A version this file cannot hold, such as `v6.11.0` or `^6.0.0`, makes the file
invalid. `ai-toolkit update` then reports that project as failed, updates the
others and ends with exit 1.

In CI, take the same version without a global install:

```bash
npx --yes @softspark/ai-toolkit@6.11.0 config check
npx --yes @softspark/ai-toolkit@6.11.0 gate run
```

Releases up to 6.10.0 do not know the file and ignore it, the pin included.

## When the file is invalid

Commands fail and list every problem. Hooks use the toolkit defaults for all
settings, and a half-valid file is never applied in part. The project's stricter
values are lost with the rest:

- The size gates are off by default, so they do not run.
- `gates.mypy.mode: block` falls back to `profile`, which runs `mypy` only in the
  strict hook profile.
- `gates.phpstan.mode: block` falls back to `warn`.

That is why the file does not pass in silence:

| When | Result |
|------|--------|
| Session start | Warning that names the problems |
| End of a turn in Claude Code and the Claude app plugin | Blocked once, with the problems as the reason. The other gates run first, and the first one that fails blocks instead. The agent tells the owner, who corrects the file. The second attempt of the same turn goes through with a warning |
| A task is marked completed | Warning, because a block there would repeat until the file is corrected. A checker that fails still blocks the task |
| A commit checked by the toolkit's commit hook | The problems are printed and the default checks decide |
| End of a turn in other editors | Nothing is shown. They run `quality-check.sh`, which uses the defaults. Run `ai-toolkit config check` in CI to catch the file there |

The end of a turn is blocked only when the hook can tell that this is the first
attempt: the input is one readable JSON object, `hook_event_name` is `Stop` and `stop_hook_active`
is `false`. In any other case, such as a machine without `jq`, it warns. The agent
must not edit the file, so a block that repeats would never end.

A hook names the first 10 problems and says how many more there are.
`ai-toolkit config show` lists them all. Keys are cut to 80 characters, and values
are not shown.

A file written for a newer toolkit can be invalid here too, when it uses a setting
this version does not know. Install the pinned version first and do not remove the
setting. The message says so when another version is pinned. Without a pin it says
that an unknown setting may come from a newer version.

A missing file never blocks. If the check itself cannot run, for example without
`python3`, that is a warning.

## Overriding more than a value

| To change | Do this |
|-----------|---------|
| An agent | Put a file with the same name in the project's `.claude/agents/`. It wins over the global one |
| A skill | Use a setting, or a project skill with another name. For the same name [Claude Code prefers the personal skill](https://code.claude.com/docs/en/skills), which is where the toolkit installs |
| Shared rules for many repositories | `extends` in `.softspark-toolkit.json`, see the [Enterprise Config Guide](enterprise-config-guide.md) |

`agents` and `overrides` in `.softspark-toolkit.json` are validated and merged,
but the installer does not act on them. `config validate` says so.
