---
title: "Hooks Catalog"
category: reference
section: reference
service: ai-toolkit
tags: [hooks, quality, safety, enforcement, settings.json]
version: "1.30.1"
created: "2026-03-27"
last_updated: "2026-12-29"
description: "Complete reference of all ai-toolkit hooks: events, scripts, installation, and runtime behavior."
---

# Hooks Catalog

## Overview

Reviewed 2026-12-02 against the versions recorded in the supported-tools registry.
Claude's destructive-command, home-path and configuration guards now set
`onFailure: "block"`, so command startup failures, crashes and timeouts block the
protected action on Claude Code 2.1.295 and later. Claude Code 2.1.332 adds
`PreSkillShellCommand`; the toolkit applies the same destructive-command guard
with `onFailure: "block"` and publishes `requiredMinimumVersion: "2.1.332"`.
The exported Claude app manifest carries the same policy; its native
schema is validated locally, but the hosted Cowork runtime version and live
enforcement are not independently verified.

ai-toolkit provides 29 global hook entries across 15 lifecycle events that enforce quality, safety, and workflow rules across all Claude Code sessions, plus a separate `statusLine` command. Hooks are merged into `~/.claude/settings.json` on install, with logic in standalone scripts at `~/.softspark/ai-toolkit/hooks/`.

The toolkit status line only renders its input; it does not collect or write
subscription quota snapshots. `ai-toolkit claude-switch status` and `ai-toolkit llm-status` fetch
current limits directly when invoked, independently of status-line rendering.
No usage collector is deployed alongside the hooks. Custom status lines remain unchanged.
See [account profile statistics](../howto/claude-account-profiles.md).

## Supported Surface

`scripts/validate.py` validates both event names and handler shapes before release. The accepted lifecycle surface includes `PostToolUseFailure`, `PostToolBatch`, and `UserPromptExpansion` in addition to the installed ai-toolkit events below. Claude Code 2.1.335 adds `Interrupt`, which fires when an interrupt ends the main conversation's turn; the [hooks reference](https://code.claude.com/docs/en/hooks#interrupt) documents its input (`source`, `reason`, optional `via`) and ignores its output and exit code, except `terminalSequence`. Event-name validation accepts it, so user and plugin hooks can subscribe. The toolkit wires no script to it, because it has nothing to log or clean up there.

Supported handler types are `command`, `http`, `prompt`, `agent`, and `mcp_tool`. ai-toolkit ships command hooks by default; non-command handlers are validated so external consumers can safely inject richer hook definitions through `inject-hook`.

The 2026-09-23 schema review adds `PreModelSwitch` and `PostModelSwitch`
(Claude Code 2.1.251+), without installing model-switch handlers. These accept
command, HTTP and MCP handlers. `PreModelSwitch` can block a requested switch;
`PostModelSwitch` observes the resulting model change. The validator rejects
`agent` handlers on `PermissionRequest`, where `prompt` remains supported.
MCP handlers require `server` and `tool`, with an optional `input` object;
the incorrect `arguments` field is rejected. See the
[official hook contract](https://code.claude.com/docs/en/hooks).

## Installation

```bash
ai-toolkit install    # copies scripts to ~/.softspark/ai-toolkit/hooks/, merges into settings.json
ai-toolkit update     # re-copies scripts, re-merges (idempotent)
```

**File locations:**

- Scripts: `~/.softspark/ai-toolkit/hooks/*.sh`
- Config: `~/.claude/settings.json` → `hooks` key
- Source: `ai-toolkit/app/hooks/*.sh` + `app/hooks.json`

## Hook Events

### SessionStart — `session-start.sh`

| Field | Value |
|-------|-------|
| Event | `SessionStart` |
| Matcher | `startup\|compact` |
| Script | `~/.softspark/ai-toolkit/hooks/session-start.sh` |
| Fires | Session start + after context compaction |

**Actions:**
1. Injects MANDATORY reminder to follow CLAUDE.md rules
2. Injects REMINDER about tests and documentation
3. Loads session context from the per-repo session store (if exists)
4. Loads active instincts from `.claude/instincts/*.md` (if any)

By default the hook resets edit state for a new native session, preserves it
when the source is `compact`, performs stale search-flag cleanup, and checks
for updates without printing informational stdout. Set
`AI_TOOLKIT_HOOK_VERBOSE=1` to print the startup reminders and loaded context
for debugging; `AI_TOOLKIT_HOOK_QUIET=1` keeps it silent explicitly.

When the project's `.ai-toolkit/config.json` pins another toolkit version or is
invalid, the hook prints that at normal verbosity too. See [Project Settings](project-settings.md).

In Claude Code, normal verbosity additionally emits short external-executor
hints. `scripts/claude_codex_capability.py` reads installed plugin metadata and
local enablement without launching Codex. `scripts/claude_antigravity_capability.py`
checks only the trusted `agy` executable and installed bridge locations; it
never launches Antigravity or reads credentials. Either hint identifies only a
candidate. The supervisor must still confirm the runtime agent/model inventory
and task authorization. When Codex is missing, disabled or its metadata is
malformed, the hook says nothing about it. The hints do not change models, install plugins or authenticate.
Quiet/minimal profiles and recognized non-Claude hook contexts suppress it.
The deployed hook prefers its adjacent runtime helper, so an older npm-global
package does not hide the detector after a hook update. Positive hints point to
`model-routing-patterns` before selecting an executor.

> **Session storage:** auto-generated session artifacts (context, handoff note,
> checkpoints, decisions) are stored **outside the project repo** under
> `~/.softspark/ai-toolkit/sessions/<repo-key>/`, where `<repo-key>` is the git
> work-tree root path (fallback: cwd) with `/` replaced by `-` (mirrors Claude
> Code's own `~/.claude/projects/` convention). This keeps generated files from
> piling up in every project's `.claude/` directory. Path resolution lives in the
> shared helper `app/hooks/_session-paths.sh`.

### Notification — `notify-waiting.sh`

| Field | Value |
|-------|-------|
| Event | `Notification` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/notify-waiting.sh` |
| Fires | Claude Code waiting for user input |

**Action:** Cross-platform desktop notification ("Claude Code needs your attention"):
- macOS: `osascript` (native)
- Linux: `notify-send` (libnotify)
- Windows/WSL: `powershell.exe` WScript popup (5s auto-close)

### PreSkillShellCommand — `guard-destructive.sh`

| Field | Value |
|-------|-------|
| Event | `PreSkillShellCommand` |
| Matcher | `Bash\|PowerShell` |
| Script | `~/.softspark/ai-toolkit/hooks/guard-destructive.sh` |
| Failure policy | `onFailure: "block"` |

Runs before an injected shell command in a loading skill or command. The hook
uses the same `tool_input.command` contract and deny response as `PreToolUse`.
Claude Code versions older than 2.1.332 do not recognize this event, so the
merged settings and Claude app export carry `requiredMinimumVersion: "2.1.332"`.
Global installation records ownership outside settings, so uninstall removes
only a minimum the toolkit can prove it introduced and preserves an identical
user-authored value.

### PreToolUse (Bash) — `guard-destructive.sh`

| Field | Value |
|-------|-------|
| Event | `PreToolUse` |
| Matcher | `Bash` |
| Script | `~/.softspark/ai-toolkit/hooks/guard-destructive.sh` |
| Fires | Before any Bash command |

**Action:** Blocks (exit 2) commands matching destructive patterns:
- `rm -rf`, `sudo rm`
- `DROP TABLE`, `DROP DATABASE`, `TRUNCATE`
- `format /`, `dd if=`
- `git push --force`
- `chmod -R 777`

**Case sensitivity:** patterns are matched in two passes. Command names and flags
are matched case-**sensitively**, because `-d` and `-D` are different flags —
`git branch -D` blocks, `git branch -d` does not. SQL keywords and the Windows
`format` command are matched case-**insensitively**, so `drop table` blocks the
same as `DROP TABLE`.

**Exemptions (avoid false positives):**
- `git push --force-with-lease` / `--force-if-includes` — the safe force-push variants are allowed.
- `git branch -d` — the safe delete refuses unmerged branches and is the post-merge cleanup the git-workflow rules prescribe. `git branch -D` still blocks.
- A single, non-chained `echo`/`printf`/`git commit`/`git tag` carrying a destructive token as *data* (e.g. a commit message mentioning `DROP TABLE`) is allowed. Chained commands (`&&`, `;`, `|`) are still inspected in full.

**Project rules:** after these checks the guard applies the `command` rules, and for files a command writes the `path` rules, of the project's `.claude/guards.json`. See [Project guard rules](#project-guard-rules--claudeguardsjson).

### PreToolUse (file ops) — `guard-path.sh`

| Field | Value |
|-------|-------|
| Event | `PreToolUse` |
| Matcher | `Bash\|Read\|Edit\|Write\|MultiEdit\|Glob\|Grep\|NotebookEdit\|mcp__filesystem__.*` |
| Script | `~/.softspark/ai-toolkit/hooks/guard-path.sh` |
| Fires | Before any file access tool (including Bash, MCP filesystem) |

**Action:** Blocks (exit 2) when a path contains `/Users/<wrong>` or `/home/<wrong>` that doesn't match the actual `$HOME`. Prevents Claude from hallucinating or confusing similar usernames (common with non-ASCII names like Polish names). A path whose user directory (`/Users/<name>`, `/home/<name>`) exists on disk passes: it is not a guess. This keeps containers working that mount host projects at the host path while running as another user.

**Feedback to Claude:** Tells it to use `~`, `$HOME`, or run `echo $HOME` instead of guessing.

**Project rules:** file tools that write are then checked against the `path` rules of the project's `.claude/guards.json`, and tools that read against its rules with `"access": "any"`. Shell commands are left to `guard-destructive.sh`.

### Project guard rules — `.claude/guards.json`

A project can add its own `deny` and `ask` rules to `guard-destructive.sh` and `guard-path.sh`, for example "ask before a push to `main`" or "no deploy from a git worktree". No hook entry is added: both guards read the file, and without it they behave as described above.

| Situation | Result |
|---|---|
| No rule matches, or no rule file | Allowed (exit 0, no output) |
| `deny` rule matches | Blocked (exit 2), the rule's message on stderr |
| `ask` rule matches, interactive Claude Code session | Exit 0 with `permissionDecision: "ask"` and the message as `permissionDecisionReason` |
| `ask` rule matches, Claude Code session under SoftSpark Dispatch | The same output; Dispatch shows it to the owner as a question card |
| `ask` rule matches, nobody can answer | Blocked (exit 2) |
| An existing rule file or a guard script would be changed, moved or deleted | Built-in `ask` rule `guard-files`, in every project |
| A change to the hooks or `disableAllHooks` in Claude Code's settings | Built-in `ask` rule `guard-settings`, in every project ([what counts](../procedures/sop-project-guard-rules.md#4-the-rules-protect-themselves)) |
| A shell command writes, moves or deletes `.ai-toolkit/config.json` | Built-in `ask` rule `guard-toolkit-settings`, in every project ([open routes](project-settings.md#who-may-change-the-file)) |
| Rule file invalid, or `python3` missing | Commands and file edits blocked (exit 2); editing the rule file with a file tool asks |

A session counts as interactive only when the event is `PreToolUse`, `CLAUDE_CODE_ENTRYPOINT` is `cli`, `claude-vscode` or `claude-desktop`, `CLAUDE_CODE_SESSION_ATTENDED` is `1`, and neither `CI` nor `dontAsk` mode says otherwise. A Dispatch session is recognized by `DISPATCH_SESSION_ID` ([contract](../procedures/sop-project-guard-rules.md#contract-with-softspark-dispatch)). Claude Code documents no such marker, so anything unknown is treated as headless.

State that cannot be determined (git fails, a branch switch that may not have run) counts as a match, never as permission.

`_project-guards.sh` looks for a rule file at the session directory and at the paths the command or file tool names, and starts Python only when one may apply. `_guard_shell.py` reads the command line into simple commands without running it, `_guard_state.py` keeps what branches, loops and subprocesses change, `_guard_commands.py` follows wrappers, nested shells, `ssh` and containers, `_guard_args.py` names the files a command reads, writes and removes, `_guard_make.py` tells which make variables are set for certain, `_guard_python.py` finds the module that python starts, `_guard_sql.py` tells reads from changes in SQL given to `psql`, and `_guard_rules.py` validates and matches the rules. Schema, examples, validation and limits: [SOP: Project Guard Rules](../procedures/sop-project-guard-rules.md).

### UserPromptSubmit — `user-prompt-submit.sh`

| Field | Value |
|-------|-------|
| Event | `UserPromptSubmit` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/user-prompt-submit.sh` |
| Fires | Before Claude starts working on a submitted prompt |

**Action:** Decides whether the prompt asks something the knowledge base might
answer. If it does, the hook arms the per-session search-first flag that the Stop
hook checks and asks for a search in one sentence. For every other prompt it says
nothing: no provider detected, `CLAUDE_SKIP_SEARCH_FIRST=1`, 30 characters or
fewer, a single token such as a path, or text that needs no search.

The adjacent `_prompt-intent.py` helper recognizes the last case: known
notification blocks, Markdown fences (including an unclosed fence) and blockquote
lines with nothing around them, and conversational handoffs. Unmarked pasted prose
cannot reliably be separated from a question, so it counts as one.

The helper runs as an isolated standard-library Python process (`-I -S`), with
no model, network, telemetry or private-history access. If it is missing or fails,
the hook asks for the search. Global, plugin-core, Codex and Claude-app
installations carry the helper next to the shell hook.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`. The bundled `app/hooks.json`
registers this command with `AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json`.
This keeps the hook visually quiet (`suppressOutput: true`) while still
injecting event-specific JSON context before Claude starts working in runtimes
that consume hidden context:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "..."
  },
  "suppressOutput": true
}
```

That context is the proactive half of search-first enforcement; the paired
`stop-search-check.sh` remains the corrective half. In plain-text mode,
the request is silent by default and requires `AI_TOOLKIT_HOOK_VERBOSE=1`.

Codex-generated hooks intentionally run this script without
`AI_TOOLKIT_HOOK_FORMAT=json` by default because Codex renders
`additionalContext` visibly in the TUI; the search-first flag side effect still
arms the corrective Stop hook.

Recognized conversational handoffs and hook-generated continuation text do not
arm search-first enforcement. The Stop guard honors `stop_hook_active`, preventing
a recovery prompt from repeatedly restarting the turn.

### UserPromptSubmit (usage tracking) — `track-usage.sh`

| Field | Value |
|-------|-------|
| Event | `UserPromptSubmit` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/track-usage.sh` |
| Fires | Before Claude starts working on a submitted prompt |

**Action:** Records skill invocations (slash commands like `/commit`, `/review`) to `~/.softspark/ai-toolkit/stats.json` for local usage analytics. A plugin prefix is dropped (`/my-plugin:review` counts as `review`). Prompts that start with a file path and all other prompts are ignored. Stats writes are best-effort and stay silent if the local state path is not writable.

### PostToolUse (edit feedback) — `post-tool-use.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | `Edit\|MultiEdit\|Write` |
| Script | `~/.softspark/ai-toolkit/hooks/post-tool-use.sh` |
| Fires | After file edit/write tool operations |

**Action:** Adds a lightweight reminder to run relevant validation, tests, and documentation updates after edits.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### Stop (quality check) — `quality-check.sh`

| Field | Value |
|-------|-------|
| Event | `Stop` in Augment, Codex and Devin; `AfterAgent` in Gemini CLI; delegated PHP-only pass in Claude Code |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/quality-check.sh` |
| Fires | After every agent response in those editors, through Claude's quality gate (`--php-only`), and from the git pre-commit fallback (`--blocking`) |

**No separate Claude Code Stop handler.** Claude Code's Stop event runs `quality-gate.sh`, which already runs the shared checkers (ruff, `npx tsc --noEmit`, `dart analyze`, `go vet`). Releases up to 5.4.2 also wired this script there in the background, running shared checkers twice. The gate now delegates `quality-check.sh --php-only` for Composer projects, preserving advisory PHPStan without repeating the other checkers. Python and TypeScript retain their existing precedence over PHP unless the project sets `gates.phpstan.mode` to `block`: PHPStan then runs next to them. PHP-only mode never falls back to Dart or Go. `ai-toolkit update` removes the old Stop entry from `~/.claude/settings.json`, with or without its `_source` tag.

The delegated PHP pass runs synchronously on both `Stop` and `TaskCompleted`: it adds PHPStan's runtime to the hook, but findings still do not block completion. It keeps Makefile target preference and the PHPStan memory setting. Minimal profile, disabling `quality-gate`, or disabling `quality-check` skips the delegated pass. This works in a standard global installation without requiring a git pre-commit hook.

**Action:** Runs language-appropriate linter:
- Python: `ruff check .`
- TypeScript: `npx tsc --noEmit`, only when `node_modules/.bin/tsc` exists in the project or a parent directory
- PHP: the repo's `make php-stan` / `phpstan` / `stan` target when the `Makefile` defines one, else `vendor/bin/phpstan analyse --memory-limit=${AI_TOOLKIT_PHPSTAN_MEMORY:-1G}`. The explicit limit replaces the host `php.ini` default (128M), on which parallel PHPStan workers crash
- Dart: `dart analyze`
- Go: `go vet ./...`

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

**Advisory and blocking modes.** The default mode and `--php-only` print the first 15 lines of output and always exit 0. The git pre-commit fallback (`scripts/install_git_hooks.py`) calls it as `quality-check.sh --blocking`, where a checker that failed, crashed or never ran cannot read as a pass:

| Exit | Meaning | Line printed |
|------|---------|--------------|
| `0` | The checker ran and passed | `[ai-toolkit] <tool>: passed` |
| `1` | The checker exited non-zero, or (PHPStan) printed a worker crash such as `Child process error` even with exit 0 | `[ai-toolkit] <tool>: FAILED (exit N)` |
| `3` | Nothing ran: no supported project, tool missing or not executable, TypeScript not installed in the project, ruff not configured (no `ruff.toml`, `.ruff.toml` or `[tool.ruff]`), profile `minimal`, or hook listed in `AI_TOOLKIT_DISABLED_HOOKS` | `[ai-toolkit] <tool>: skipped (reason)` |

`gates.<name>.mode` in the project's `.ai-toolkit/config.json` applies here too: `off` ends with `3`, and `warn` prints the failure and ends with `0`. For PHPStan, whose default is `warn`, only `off` changes a commit. With `block` in a Python or TypeScript project both checkers run: a failure of either one ends with `1`, else a skip of either one with `3`.

The pre-commit hook blocks the commit on `1` and on any status it does not know, and prints `Pre-commit gate: conflict scan passed, quality check skipped.` instead of `Pre-commit checks passed.` on `3` or when `quality-check.sh` is not installed. Earlier versions called the advisory mode, whose pipeline (`checker | head -15 || true`) dropped the checker's status, so a crashed PHPStan still ended in "Pre-commit checks passed". A project's `.git/hooks/pre-commit` is a generated copy: run `ai-toolkit update` to refresh it.

The fallback is a block between two markers, and a hook of someone else still runs after it. A hook that cannot take the block, such as a Python script or an older fallback with commands of your own, is refused and stays as it is. So is a `.git/hooks` that is a link, because other repositories may use it.

**Private names.** `ai-toolkit private-names install` adds a second block to the pre-commit and pre-push hooks of any repository, in the directory of `core.hooksPath` when one is set. It refuses names from `~/.softspark/ai-toolkit/private-names` and `.private-names`. Without a list the hook prints `NOT CHECKED` and lets the commit or push through; this is not a pass. With a list but no check it can run, it blocks. In ai-toolkit itself the fallback installer adds the block too, unless the hooks directory is shared. See [Private Names Check](private-names.md).

### Stop (session save) — `save-session.sh`

| Field | Value |
|-------|-------|
| Event | `Stop` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/save-session.sh` |
| Fires | After every Claude response |
| Mode | Background (`"async": true`): writes a file and exits 0, nothing to wait for |

**Action:** Replaces `~/.softspark/ai-toolkit/sessions/<repo-key>/session-context.md` with a private summary. It records a timestamp, a short fingerprint of the normalized session ID, and the Git commit and number of changed paths when available. Claude replies and Gemini response text are excluded.

For a handoff, append one labelled item per line below a `## Checkpoint <timestamp>` heading in the existing `session-context.md.checkpoints` file:

```text
Objective: Verify the installer update
Completed steps: Ran the previous-version fixture
Key decisions: Keep user-edited configuration
Next action: Run the upgrade test
Artifacts: tests/test_install.bats
```

The summary keeps the last value of each recognized field if it passes filtering in each of the last five checkpoints, including `Files modified` and `Pending steps`. Use repository-relative paths and short descriptions. Free-form lines, code fences, values over 400 characters and fields containing common credential or personal-address patterns are omitted. Authors must keep sensitive or identifying information out of their notes. Filtering applies to the derived summary; the source checkpoint file remains in place. Only regular checkpoint files with verifiable file identity are read. Startup and compaction omit older unstructured summaries until a subsequent Stop writes the current format.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### Stop (quality gate) — `quality-gate.sh`

| Field | Value |
|-------|-------|
| Event | `Stop` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/quality-gate.sh` |
| Fires | Before Claude is allowed to finish a response |

**Action:** Runs lint/typecheck. **Blocks stopping (exit 2)** if errors found, so Claude must continue and fix the issues. It blocks once: on the continuation it caused (`stop_hook_active: true`) a failure is reported as `QUALITY GATE STILL FAILED`, on stderr and in the user-visible `systemMessage` described below, and the stop goes through, so an agent whose tools cannot run the checker (a read-only reviewer without a shell) does not loop. Missing local tooling is reported as skipped rather than blocking the session. Ruff runs only when the project configured it (`ruff.toml`, `.ruff.toml`, or a `[tool.ruff]` table in `pyproject.toml`); a `pyproject.toml` that only carries build or pytest/mypy metadata does not trigger `ruff check .` under whatever configuration the machine resolves (v4.32.0). TypeScript is checked only when `node_modules/.bin/tsc` exists in the project or a parent directory. Without it, `npx tsc` downloads npm's placeholder package `tsc`, which exits 1; earlier versions reported that as `TypeScript compilation errors` in every checkout without installed dependencies.

In repositories with a test cohesion map, the gate first runs the tests mapped to files edited this session. A failing test command blocks (exit 2, `QUALITY GATE FAILED: cohesion tests failed.`). When the command's runner (its first word, for example `bats`) is not on `PATH`, or the command exits 127, the gate prints `QUALITY GATE SKIPPED: ... cohesion tests not run. Command: ...` on stderr and continues. Before 2026-12-07 a missing runner counted as failed tests and blocked every Stop in a loop.

**Skip warnings reach the user.** Claude never sees stderr from a hook that exits 0, so every `QUALITY GATE SKIPPED` line (a missing checker from `require_command` or a missing cohesion runner) and every `QUALITY GATE STILL FAILED` line (a failure on a Stop continuation) is also collected. When the gate exits 0 with at least one warning, it prints a single `{"systemMessage": "..."}` object on stdout; the [hooks reference](https://code.claude.com/docs/en/hooks) defines `systemMessage` as a warning shown to the user for synchronous hooks. Claude Code reads stdout as JSON only when it holds nothing else, so the gate buffers all other stdout (checker previews, the delegated PHPStan pass): with warnings the buffer goes to stderr, without them it is replayed on stdout unchanged. On exit 2 no JSON is printed and the failure stays on stderr. The JSON is emitted only when `AI_TOOLKIT_HOOK_FORMAT` is unset, i.e. for Claude Code and the Claude app plugin, the only runtimes that run this gate.

PHPStan is an advisory exception: the gate delegates `quality-check.sh --php-only` before its blocking checks. PHP findings are shown without blocking; the shared checkers still run once.

**Project settings.** `gates.<name>.mode` in `.ai-toolkit/config.json` sets each checker to `off`, `warn` or `block`, PHPStan included. A `warn` failure is reported as `QUALITY GATE WARNING`. With `gates.fileSize.mode` or `gates.lineLength.mode` on, the gate also checks the size of the files edited in this session (`scripts/project_gate.py`). A wrong pinned version is reported as `PROJECT SETTINGS`, and the size gates still run. An invalid file means the defaults, also in place of the project's stricter modes. When the other gates pass, it blocks the stop once (`QUALITY GATE FAILED: .ai-toolkit/config.json is invalid`) with the first 10 problems in the file. It blocks only when `hook_event_name` is `Stop` and `stop_hook_active` is `false`; on `TaskCompleted`, without `jq` or with input that is not one readable JSON object it only warns. Without the file nothing changes. See [Project Settings](project-settings.md).

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### TaskCompleted — `quality-gate.sh`

| Field | Value |
|-------|-------|
| Event | `TaskCompleted` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/quality-gate.sh` |
| Fires | When an Agent Teams task is marked complete |

**Action:** Runs the same checks as Stop, including advisory PHPStan. **Blocks completion (exit 2)** on errors from its blocking checkers. Strict profile also runs `mypy --strict`. An invalid `.ai-toolkit/config.json` is only a warning here, because this event does not tell a second attempt from the first.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### SubagentStart — `subagent-start.sh`

| Field | Value |
|-------|-------|
| Event | `SubagentStart` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/subagent-start.sh` |
| Fires | When a subagent is spawned |

**Action:** Reminds subagents to stay narrow in scope, gather evidence first, and return explicit validation notes.

For Claude's `codex:codex-rescue` forwarding wrapper, the reminder instead
preserves its forwarding-only contract: the actual Codex worker gathers evidence
and the supervisor collects and verifies the result. Ordinary agents are unchanged.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### SubagentStop — `subagent-stop.sh`

| Field | Value |
|-------|-------|
| Event | `SubagentStop` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/subagent-stop.sh` |
| Fires | When a subagent completes |

**Action:** Enforces a concise handoff checklist: findings, files touched, tests run, risks, and docs follow-up.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### PreCompact — `pre-compact.sh`

| Field | Value |
|-------|-------|
| Event | `PreCompact` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/pre-compact.sh` |
| Fires | Before context compaction |

**Actions (prioritized — higher priority items survive tighter token budgets):**
1. **Mandatory reload reminder** — always emitted, instructs Claude to re-read CLAUDE.md and active tasks
2. **Active instincts** — lists each instinct with confidence score and pattern name from `.claude/instincts/*.md`
3. **Session context** — preserves task state from the per-repo session store (if exists)
4. **Git working state** — branch name, uncommitted change count, last commit (if inside a git repo)
5. **Key decisions** — reports the presence of the per-repo `decisions.md` file for explicit follow-up.

Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### SessionEnd — `session-end.sh`

| Field | Value |
|-------|-------|
| Event | `SessionEnd` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/session-end.sh` |
| Fires | When a Claude session ends |

**Action:** Removes isolated edit state for the ending native session, then writes `session-end.md` to the per-repo session store
(`~/.softspark/ai-toolkit/sessions/<repo-key>/`) with a lightweight handoff note
for the next session.

The handoff note is skipped when `TOOLKIT_HOOK_PROFILE=minimal`; recovery and
edit-state cleanup still run.

### TeammateIdle — inline

| Field | Value |
|-------|-------|
| Event | `TeammateIdle` |
| Matcher | *(all)* |
| Fires | Agent Teams teammate going idle |

**Action:** Reminds teammate to verify: files modified, tests written, docs updated. Reminds the coordinator to stop the agent (`TaskStop`) once it has the agent's final report, unless more work will be sent to it (constitution Article V.3).

---

## New Hooks (v1.1.0)

### PreToolUse (config guard) — `guard-config.sh`

| Field | Value |
|-------|-------|
| Event | `PreToolUse` |
| Matcher | `Edit\|Write\|MultiEdit` and MCP tools with a writing verb in the name (`mcp__.*(write\|edit\|create\|move\|...).*`) |
| Script | `~/.softspark/ai-toolkit/hooks/guard-config.sh` |
| Fires | Before any file write/edit operation |

**Action:** Always blocks (exit 2) edits to protected linter and formatter configuration: ESLint, Prettier, TypeScript, Stylelint, Biome, `ruff.toml`, and Ruff sections in `pyproject.toml`. Prompt text and acknowledgment phrases do not bypass the guard. A user who explicitly authorizes a protected edit must deliberately remove the guard for that operation.

It also blocks edits to `.ai-toolkit/config.json`, which sets the project's gates and toolkit version. Only the owner changes that file. The real path counts, so a link, `..` or a path relative to the session's folder does not get around it. A tool that deletes, moves or renames a folder that holds the file is blocked too, and so is any path with a line break. See [Project Settings](project-settings.md#who-may-change-the-file) for the routes that stay open.

### SessionStart — `mcp-health.sh`

| Field | Value |
|-------|-------|
| Event | `SessionStart` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/mcp-health.sh` |
| Fires | Session start |

**Action:** Non-blocking (always exits 0). Reads MCP server definitions from `~/.claude/settings.json` and any local `.mcp.json`. For each configured server, checks whether the required runtime command (`npx`, `uvx`, `docker`, etc.) is available in `$PATH`. Emits warnings for any missing runtimes, including install hints (e.g. "npm install -g npx"). Helps surface MCP misconfiguration early without interrupting the session.

### PostToolUse (governance) — `governance-capture.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/governance-capture.sh` |
| Fires | After any tool use |

**Action:** Non-blocking (always exits 0). Logs recognized
dangerous-command categories and writes to sensitive filenames to
`~/.softspark/ai-toolkit/governance.log` with an ISO timestamp, normalized
session ID, tool name, and a bounded category or path detail. It does not
store the full command or file content. Skipped when
`TOOLKIT_HOOK_PROFILE=minimal`.

### PreCompact — `pre-compact-save.sh`

| Field | Value |
|-------|-------|
| Event | `PreCompact` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/pre-compact-save.sh` |
| Fires | Before context compaction |

**Action:** Saves a timestamped context snapshot to
`~/.softspark/ai-toolkit/compactions/YYYY-MM-DD_HH-MM-SS_<session>.txt`.
Captures the bounded normalized session ID, working directory, and git branch.
Provides an audit trail for compaction boundaries. Skipped when
`TOOLKIT_HOOK_PROFILE=minimal`.

### PreToolUse (commit quality) — `commit-quality.sh`

| Field | Value |
|-------|-------|
| Event | `PreToolUse` |
| Matcher | `Bash` |
| Script | `~/.softspark/ai-toolkit/hooks/commit-quality.sh` |
| Fires | Before any Bash command |

**Action:** Non-blocking (always exits 0). Inspects Bash commands containing `git commit`. Extracts the commit message from the `-m` flag and checks it against Conventional Commits format (`type: description`, where type is one of feat/fix/docs/refactor/test/chore/ci/perf/style/revert). Emits an advisory warning if the message does not match — the commit is not blocked, only nudged. Commands without `git commit` or without a `-m` message (e.g. interactive commits) are ignored.

---

## New Hooks (Constitution Art. VI Enforcement)

These six hooks turn Constitution Article VI ("Repair Discipline") from prose into executable enforcement. Each one closes a specific gap that previously relied on agent goodwill.

### PreToolUse (revert protection) — `revert-guard.sh`

| Field | Value |
|-------|-------|
| Event | `PreToolUse` |
| Matcher | `Bash` |
| Script | `~/.softspark/ai-toolkit/hooks/revert-guard.sh` |
| Fires | Before any Bash command |

**Action:** Blocks (exit 2) `git checkout/restore -- <file>`, `git reset --hard`, or `git clean -fd` when the affected files were edited in the current session (per `session_state.py` log). Forces the agent to fix root causes instead of reverting work-in-progress (Art. VI.2). Branch switches (`git checkout main`) and reverts on untouched files pass through unchanged.

**Override (one-off):** `CLAUDE_REVERT_OK=1`. Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### PostToolUse (test cohesion) — `test-cohesion.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | `Edit\|MultiEdit\|Write` |
| Script | `~/.softspark/ai-toolkit/hooks/test-cohesion.sh` |
| Fires | After every file edit |

**Action:** Runs the test commands mapped to the edited path via `test-cohesion-map.json`. Lookup order: project-local `.claude/test-cohesion-map.json`, then toolkit default `app/hooks/test-cohesion-map.json`. Blocks (exit 2) when the related test command fails. Runs **only** related tests, not the full suite (one of the user-stated requirements).

**Missing runner (since 2026-12-07).** When a command's runner (its first word, for example `bats`) is not on `PATH`, or the command exits 127, the hook prints `test-cohesion: SKIPPED — ... Command: ...` on stderr, does not block the edit and continues with the remaining commands. Previously this counted as failed tests and blocked every edit of a mapped file. Because Claude never sees stderr from a hook that exits 0, the warnings are also printed together as one `{"systemMessage": "..."}` object on stdout, in place of the plain "related tests passed" line. A failing test still exits 2 with no JSON. The JSON is emitted only when `AI_TOOLKIT_HOOK_FORMAT` is unset (Claude Code and the Claude app plugin). Augment, Gemini CLI and Devin run this hook with `AI_TOOLKIT_HOOK_FORMAT=json` and keep their own output contracts, so they get the stderr warning only; Devin's wrapper also forwards each per-file run's stdout, which would concatenate several JSON objects.

Map schema:
```json
[
  {
    "match": "src/auth/*.py",
    "tests": ["tests/test_auth.py"],
    "runner": "pytest",
    "command": null
  }
]
```
First-match-wins per file. Built-in runners: `bats`, `pytest`, `vitest`, `jest`. Use `"command"` for full overrides.

**Overrides:** `CLAUDE_SKIP_COHESION=1` (one-off), `CLAUDE_HOOK_BOOTSTRAP=1` (when editing the hook itself). Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### PostToolUse (loop guard) — `loop-guard.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | `Bash\|Edit\|MultiEdit\|Write` |
| Script | `~/.softspark/ai-toolkit/hooks/loop-guard.sh` |
| Fires | After every Bash command or file edit |

**Action:** Advisory only, never blocks. Hashes a `tool|identity` signature of each action (command for Bash; file path + new content for edits) and keeps the last `AI_TOOLKIT_LOOP_WINDOW` (default 6) hashes per session. When the same signature repeats `AI_TOOLKIT_LOOP_THRESHOLD` times (default 3) it emits a `PostToolUse` `additionalContext` advisory telling Claude to reassess instead of retrying. Catches successful-but-identical loops that the `/repeat` circuit breaker (which only counts failures) does not. Edits track content, so normal iterative editing of one file does not trip it. Only short hashes are stored — never raw payloads.

**Tunables:** `AI_TOOLKIT_LOOP_WINDOW`, `AI_TOOLKIT_LOOP_THRESHOLD`, else `loopGuard.window` and `loopGuard.threshold` in `.ai-toolkit/config.json`. A variable that is not a number from 2 to 100 counts as not set. Skipped when `TOOLKIT_HOOK_PROFILE=minimal`; honours `AI_TOOLKIT_DISABLED_HOOKS`.

The Claude registration runs it with `AI_TOOLKIT_HOOK_FORMAT=json`, because the
plain-text advisory is silent without `AI_TOOLKIT_HOOK_VERBOSE=1`. From the
release that stopped the script forcing JSON (for Codex) until v4.37.0 the
Claude registration lacked that prefix, so the advisory never reached Claude.

### PostToolUse (secrets at rest) — `secret-column-check.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | `Edit\|MultiEdit\|Write` |
| Script | `~/.softspark/ai-toolkit/hooks/secret-column-check.sh` (runs with `AI_TOOLKIT_HOOK_FORMAT=json`) |
| Fires | After every file edit |

**Action:** Advisory only, never blocks. When an edit to a schema, model or
migration file declares a column whose name looks like a token, secret,
password or key, and nothing on or directly above the declaration marks it
encrypted or hashed, it injects a `PostToolUse` `additionalContext` reminder of
the secrets-at-rest rule (`app/rules/common/security.md`, recipes in the
`security-patterns` skill's `reference/secrets-at-rest.md`).

Detection lives in `scripts/secret_column_check.py` (stdlib, unit-tested in
`tests/python/test_secret_column_check.py`) and covers SQL DDL in `.sql` and
migration files, Doctrine, Laravel, SQLAlchemy, Django, Prisma, Rails,
TypeORM/Drizzle/Sequelize and JPA declarations. Only the text the edit wrote is
scanned. Derived names (`*_hash`, `*_expires_at`, `*_length`) and a bare
`password` column (a framework password hash) are ignored; a marker such as
`EncryptedText`, `#[HashedToken]`, `#[BlindIndexOf]`, a TypeORM `transformer`
or a JPA `@Convert` counts only within the same declaration. A shell prefilter
skips Python for edits that mention no secret word. Each file + column is
reported once per session; the state file keeps only 16-character hashes.

It is a name-based reminder: a credential under a neutral name is not found.
Project gates (a test over the ORM mapping) are the enforcement.

**Overrides:** `CLAUDE_SKIP_SECRET_COLUMNS=1` (one-off). Skipped when
`TOOLKIT_HOOK_PROFILE=minimal`; honours `AI_TOOLKIT_DISABLED_HOOKS`. Claude Code
global hooks and the Claude app plugin only; editor-native hook generators do
not emit it.

### PostToolUse (search-first tracker) — `search-tracker.sh`

| Field | Value |
|-------|-------|
| Event | `PostToolUse` |
| Matcher | `mcp__.*__(smart_query\|hybrid_search_kb\|crag_search\|multi_hop_search\|verify_answer)\|WebSearch\|WebFetch` |
| Script | `~/.softspark/ai-toolkit/hooks/search-tracker.sh` |
| Fires | After any search-style tool call |

**Action:** Clears `~/.softspark/ai-toolkit/state/search-required-<session_id>.flag`
for the bounded normalized native session. Identity lookup accepts
`session_id`, Augment `conversation_id` / `conversationId`,
`CLAUDE_SESSION_ID`, or the transcript basename before falling back to
`default`. It pairs with `user-prompt-submit.sh` (sets the flag on long
technical prompts only when a search provider is detected or strict mode is
enabled) and `stop-search-check.sh` (blocks Stop if the calling session's flag
is still set). Search provider detection parses actual MCP server names from
`mcpServers`, `mcp_servers`, or `mcp` config blocks; hook matchers and
permission allowlists do not count as providers. Codex Stop enforcement also
scans the recent `$CODEX_HOME/log/codex-tui.log` window (default
`~/.codex/log/codex-tui.log`) for `ToolCall:
mcp__...__smart_query` and `tool.name="smart_query"`-style entries because
older clients may omit native MCP `PostToolUse` events. Current Codex output
also wires MCP searches directly to this tracker. Together
the hooks enforce the global CLAUDE.md GOLDEN RULE without breaking
offline/no-RAG installs and without cross-session interference when multiple
runtime windows run in parallel.

Non-blocking (exit 0). Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### Stop (search-first enforcement) — `stop-search-check.sh`

| Field | Value |
|-------|-------|
| Event | `Stop` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/stop-search-check.sh` |
| Fires | When Claude finishes a response |

**Action:** If `search-required-<session_id>.flag` for the calling session is still present (no search tool ran during this turn) and a search provider is still detectable, emits `{"decision":"block","reason":"..."}` to continue the conversation with a search-first reminder. If no RAG/Web provider is detected, it clears the stale flag and exits 0, so offline/no-MCP users are not blocked. On Codex, where MCP search tools may not trigger the shared `PostToolUse` tracker, the hook also checks `$CODEX_HOME/log/codex-tui.log` (default `~/.codex/log/codex-tui.log`) for search tool calls after the flag timestamp before blocking. Flags are scoped by `session_id` from the hook stdin payload so a Stop in session B never consumes session A's flag (and vice versa). Stale per-session flags older than 60 minutes are GC'd on the next `SessionStart`. When a global and a project install run the hook at the same moment, only the one that removes the flag blocks. If the flag cannot be removed, or the hook cannot tell whether it is still there (permissions, file system), it still blocks. Only a flag that is certainly gone keeps it silent. If the state directory cannot be read from the start, a flag may be hidden there, so the hook asks for the search and names the directory, even when the prompt needed no search. With `stop_hook_active: true` the hook never blocks. HUP, INT and TERM are ignored between removing the flag and printing the reminder.

**Known limitations:**

- **No reminder without `stop_hook_active`.** If the state directory cannot be read and the client does not send this field, the hook stays silent. Nothing would tell it that it already blocked this turn, so it could block again without end.
- **Two reminders instead of one.** If a global and a project install run at the same moment and neither can remove or check the flag, both block the same stop. A repeated reminder is better than none.
- **A killed hook loses the reminder.** This takes a SIGKILL or power loss between removing the flag and printing. No file with the prompt stays behind.

**Overrides:** `CLAUDE_SKIP_SEARCH_FIRST=1`, `AI_TOOLKIT_SEARCH_FIRST=off`, or `AI_TOOLKIT_SEARCH_FIRST=strict` to force enforcement. Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### InstructionsLoaded — `instructions-audit.sh`

| Field | Value |
|-------|-------|
| Event | `InstructionsLoaded` |
| Matcher | *(all)* |
| Script | `~/.softspark/ai-toolkit/hooks/instructions-audit.sh` |
| Fires | Whenever CLAUDE.md / `.claude/rules/*.md` is loaded into context |

**Action:** Appends `<ts>\t<memory_type>\t<load_reason>\t<file_path>` to `~/.softspark/ai-toolkit/state/loaded-instructions.log`. Provides audit visibility: when a rule does NOT enter context (silently dropped, token budget, glob miss), the absence is observable. Auto-rotates at 2000 lines.

Non-blocking (exit 0). Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### ConfigChange — `config-desync-guard.sh`

| Field | Value |
|-------|-------|
| Event | `ConfigChange` |
| Matcher | `user_settings` |
| Script | `~/.softspark/ai-toolkit/hooks/config-desync-guard.sh` |
| Fires | When `~/.claude/settings.json` changes |

**Action:** Compares `_source: ai-toolkit` entries between `~/.claude/settings.json` (installed) and the toolkit source `app/hooks.json`. If they diverge (missing/stale entries), emits an advisory to stderr suggesting `ai-toolkit update` or `ai-toolkit doctor --fix`. Non-blocking by design — user's legitimate settings edits never get rejected.

**Override (silence advisory):** `CLAUDE_SKIP_CONFIG_DESYNC=1`. Skipped when `TOOLKIT_HOOK_PROFILE=minimal`.

### Supporting Infrastructure

| Component | Purpose |
|-----------|---------|
| `scripts/claude_codex_capability.py` | Read-only Claude plugin metadata hint; runtime agent availability remains authoritative. |
| `scripts/claude_antigravity_capability.py` | Read-only Claude Antigravity bridge hint; never launches `agy` or reads credentials. |
| `scripts/antigravity_harness.py` | Audited one-task stream-json bridge to the unmodified Antigravity CLI. |
| `scripts/session_state.py` | Isolated edit state keyed by a hash of the normalized native session ID. Reset on SessionStart and cleaned on SessionEnd. Read by revert-guard and quality-gate. |
| `scripts/test_cohesion.py` | Resolves changed paths → test commands via cohesion map. First-match-wins. Stdlib-only. |
| `app/hooks/test-cohesion-map.json` | Toolkit-default path → tests mapping (used when no project map exists). |
| `app/hooks/_locate-toolkit.sh` | Shared bash helper that exports `$TOOLKIT_DIR` for hooks needing scripts/. |
| `app/hooks/_hook-io.sh` | Shared bash helper that normalizes hook payloads across Claude, Augment, Gemini, Windsurf, and Cursor-style JSON. JSON context output takes precedence over `AI_TOOLKIT_HOOK_QUIET=1`, so quiet hooks can still emit `additionalContext` with `suppressOutput: true`; plain-text output requires `AI_TOOLKIT_HOOK_VERBOSE=1`. |
| `app/hooks/_project-guards.sh`, `_project-guards.py` | Apply `.claude/guards.json` for `guard-destructive.sh` and `guard-path.sh`; `_project-guards.py --check FILE` validates a rule file. |
| `app/hooks/_project-settings.sh`, `scripts/project_settings.py`, `scripts/project_gate.py` | Read `.ai-toolkit/config.json` and run the size gates. Without the file no process is started. |
| `app/hooks/_guard_shell.py`, `_guard_state.py`, `_guard_commands.py`, `_guard_args.py`, `_guard_make.py`, `_guard_python.py`, `_guard_sql.py`, `_guard_rules.py` | Shell reader, state of branches and subprocesses, command resolver, argument reader, make variable reader, python module reader, SQL reader and rule matcher used by `_project-guards.py`. |
| `app/hooks/_search-capability.sh` | Shared bash helper that enables search-first blocking only when RAG/Web is configured or strict mode is requested. |

## Runtime Profiles

Set in `.claude/settings.local.json`:

```json
{ "env": { "TOOLKIT_HOOK_PROFILE": "standard" } }
```

| Profile | Behavior |
|---------|----------|
| `minimal` | Only destructive guard + SessionStart |
| `standard` | All hooks (default) |
| `strict` | Standard + mypy --strict on task completion |

**Disabling individual hooks:** set `AI_TOOLKIT_DISABLED_HOOKS` to a comma-separated list of hook names (with or without `.sh`), e.g. `{ "env": { "AI_TOOLKIT_DISABLED_HOOKS": "loop-guard,quality-check" } }`. Listed hooks become no-ops. This covers profile-gated hooks only; the safety guards (`guard-destructive`/`guard-path`/`guard-config`) intentionally cannot be env-disabled — remove them deliberately with `ai-toolkit remove-hook`.

Non-blocking informational context is silent in plain-text mode by default while
side effects and blocking decisions still run. Set `AI_TOOLKIT_HOOK_VERBOSE=1`
only when debugging hook context locally. `AI_TOOLKIT_HOOK_QUIET=1` keeps hook
commands explicitly silent, and Codex-generated hooks plus Claude's bundled
`UserPromptSubmit` entry use it to avoid visible prompt hook context.

## Architecture

```text
~/.softspark/ai-toolkit/
├── rules/          # Registered rules (add-rule.sh)
├── state/          # Per-session runtime state
│   ├── session-edits-<hash>.json  # Isolated edit state, removed at SessionEnd
│   ├── session-edits.json         # Compatibility alias for the active session
│   ├── search-required-<sid>.flag # Per-session: set by user-prompt-submit, cleared by search-tracker/stop-search-check, GC'd at SessionStart (>60min)
│   ├── loaded-instructions.log    # Audit trail of which rules entered context
│   └── test-cohesion-last.log     # Last cohesion test command output
└── hooks/          # Hook scripts (copied on install)
    ├── _profile-check.sh         # Shared: profile skip logic (sourced by hooks)
    ├── _locate-toolkit.sh        # NEW: shared $TOOLKIT_DIR locator
    ├── _hook-io.sh               # NEW: shared multi-editor payload/output adapter
    ├── _search-capability.sh     # NEW: capability-aware search-first enforcement
    ├── _project-guards.sh        # Project rules from .claude/guards.json (+ _project-guards.py)
    ├── _project-settings.sh      # Project values from .ai-toolkit/config.json
    ├── _guard_shell.py           # Shell reader (+ _guard_state.py, _guard_commands.py, _guard_args.py, _guard_make.py, _guard_python.py, _guard_sql.py, _guard_rules.py)
    ├── _session-paths.sh         # NEW: per-repo session storage path resolver
    ├── session-start.sh
    ├── guard-destructive.sh
    ├── guard-path.sh
    ├── guard-config.sh
    ├── revert-guard.sh           # NEW: block revert on session-edited files (Art. VI.2)
    ├── mcp-health.sh
    ├── user-prompt-submit.sh     # extended: arms search-required flag
    ├── post-tool-use.sh          # extended: appends edits to session state
    ├── loop-guard.sh             # advisory: repeated identical actions
    ├── secret-column-check.sh    # advisory: secret-looking column stored in plaintext
    ├── governance-capture.sh
    ├── test-cohesion.sh          # NEW: runs mapped tests after edits (Art. VI.3)
    ├── test-cohesion-map.json    # NEW: path → tests mapping
    ├── search-tracker.sh         # NEW: clears search-required flag
    ├── quality-check.sh
    ├── quality-gate.sh           # extended: cohesion-tests session edits
    ├── stop-search-check.sh      # NEW: enforces search-first on Stop
    ├── save-session.sh
    ├── subagent-start.sh
    ├── subagent-stop.sh
    ├── track-usage.sh
    ├── pre-compact.sh
    ├── pre-compact-save.sh
    ├── commit-quality.sh
    ├── instructions-audit.sh     # NEW: logs CLAUDE.md / rules loads
    ├── config-desync-guard.sh    # NEW: warns on settings ↔ source drift
    └── session-end.sh

~/.claude/settings.json
└── hooks:          # Hook definitions referencing ~/.softspark/ai-toolkit/hooks/
    ├── SessionStart       → session-start.sh, mcp-health.sh
    ├── Notification       → notify-waiting.sh
    ├── PreSkillShellCommand → guard-destructive.sh
    ├── PreToolUse         → guard-destructive.sh, guard-path.sh, guard-config.sh, commit-quality.sh, revert-guard.sh
    ├── UserPromptSubmit   → user-prompt-submit.sh, track-usage.sh
    ├── PostToolUse        → post-tool-use.sh, governance-capture.sh, loop-guard.sh, test-cohesion.sh, secret-column-check.sh, search-tracker.sh
    ├── Stop               → save-session.sh, quality-gate.sh, stop-search-check.sh
    ├── TaskCompleted      → quality-gate.sh
    ├── TeammateIdle       → echo (inline)
    ├── SubagentStart      → subagent-start.sh
    ├── SubagentStop       → subagent-stop.sh
    ├── PreCompact         → pre-compact.sh, pre-compact-save.sh
    ├── SessionEnd         → session-end.sh
    ├── InstructionsLoaded → instructions-audit.sh
    └── ConfigChange       → config-desync-guard.sh
```

**Claude Code design decisions:**
- Scripts **copied** (not symlinked) — user can customize without breaking git
- Hooks in `settings.json` (not `hooks.json`) — Claude Code only reads settings files
- `_source: "ai-toolkit"` tag on every entry — allows idempotent merge/strip
- Claude hooks are **global only** — `--local` does not install them into project settings

## Per-Editor Native Hooks

Beyond the global Claude Code hooks above, editor profiles emit native hook files for runtimes that support their own lifecycle. The profile threshold and command/output contract are editor-specific; generators must not assume Claude event names or exit semantics.

| Editor | File | Generator | Format |
|--------|------|-----------|--------|
| Cursor | `.cursor/hooks.json` | `generate_cursor_hooks.py` | Cursor hooks schema |
| Grok Build Terminal UI | `.grok/hooks/ai-toolkit.json` | `generate_grok_hooks.py` | Native PascalCase event schema with `failClosed: true` |
| Devin CLI | `.devin/hooks.v1.json` | `generate_devin_hooks.py` | Claude-compatible (the replacement for Cascade) |
| Gemini CLI | `.gemini/settings.json` (hooks block) | `generate_gemini_hooks.py` | Native 11-event contract: `BeforeTool`, `AfterTool`, `BeforeToolSelection`, `BeforeAgent`, `AfterAgent`, `BeforeModel`, `AfterModel`, `Notification`, `PreCompress`, `SessionStart`, `SessionEnd`; toolkit handlers use the applicable subset and never emit `Stop` |
| Augment | `.augment/settings.json` (hooks block) | `generate_augment_hooks.py` | Claude-style events |
| Cline | `.cline/hooks/<Event>` plus `.clinerules/hooks/<Event>`; user `~/.cline/hooks/<Event>`; extension compatibility `~/Documents/Cline/Hooks/<Event>` | `generate_cline_hooks.py` | Eight extensionless executable files using Cline's native stdin/stdout contract (profile ≥ `standard`) |
| GitHub Copilot | `.github/hooks/ai-toolkit.json`; user `$COPILOT_HOME/hooks/ai-toolkit.json` | `generate_copilot_hooks.py` | GitHub version 1, camelCase events (profile ≥ `standard`) |
| Codex CLI | `.codex/hooks.json`; user `$CODEX_HOME/hooks.json` | `generate_codex_hooks.py` | Native Codex schema, PascalCase events, command ownership markers |
| Google Antigravity | `.agents/hooks.json`; user `~/.gemini/config/hooks.json` | `generate_antigravity_hooks.py` | Native schema (`PreToolUse` on `run_command`, `PreInvocation`, `Stop`) plus adjacent Python adapter, run relative to the `hooks.json` directory |
| OpenCode | `.opencode/plugins/ai-toolkit-hooks.js`; user `~/.config/opencode/plugins/ai-toolkit-hooks.js` | `generate_opencode_plugin.py` | Native JavaScript plugin hooks |

Gemini's text-only advisory handlers are wrapped as JSON. `SessionStart` adds
native `additionalContext`; checker, MCP health, commit and session-end messages
use `systemMessage`. Wrappers preserve infrastructure failure status, and
blocking/JSON-native handlers retain their contracts. `AfterAgent` writes the
same metadata and structured checkpoint fields as Claude's Stop event.

OpenCode uses one default `id/setup/server` export for V2 and V1 1.18.29+.
Both entrypoints use an argument-separated subprocess transport. The V2 bridge
uses native tool, prompt and compaction hooks plus location-filtered session
events with subscription cleanup. Doctor warns about the old managed export.
Global/project IDs differ to avoid native plugin collisions; a shared
directory/workspace registry elects one advisory executor and transfers ownership
when that copy unloads or its stream fails. Advisory deduplication is best effort
during reload; safety guards run in every registered layer. Policy denial and
guard infrastructure failures block tools.

### Cline hooks (`.cline/hooks/<Event>` and `.clinerules/hooks/<Event>`)

Cline CLI/SDK loads `.cline/hooks`, while the VS Code and JetBrains extension
loads project hooks from `.clinerules/hooks`; project generation emits both.
Cline loads extensionless executable files named `TaskStart`, `TaskResume`,
`TaskCancel`, `TaskComplete`, `PreToolUse`, `PostToolUse`, `UserPromptSubmit`,
and `PreCompact`. The toolkit adapter is self-contained, reads bounded JSON
from stdin, and emits only Cline's documented `cancel`, `contextModification`,
and `errorMessage` keys. `PreToolUse` validates the documented
`preToolUse.toolName` plus `parameters` shape and cancels recognized destructive
shell operations, including `run_commands` arrays; start, resume, prompt, and compaction events may inject safe
context. Input size and runtime are bounded, and regeneration replaces only
marked toolkit files while preserving user-owned hooks.

### Google Antigravity hooks (`.agents/hooks.json`)

The current native contract has six events, including `SessionStart`. The
toolkit intentionally wires the three handlers below; it does not claim that
every documented event needs a toolkit handler.

The toolkit owns only the top-level `ai-toolkit` namespace and preserves
unrelated namespaces. It registers only the events whose adapter output does
something: `PreToolUse` with the matcher `run_command`, `PreInvocation`, and
`Stop`. `PreToolUse` uses a matcher group; the other events use direct
command-handler lists. Every handler has a bounded timeout. `PostToolUse` and
`PostInvocation` are not registered because their output was always empty, and
a matcher wider than `run_command` would let a broken hook block `view_file` and
file writes the adapter never inspects.

**Working directory.** Antigravity runs each handler through `sh -c` (`cmd /c`
on Windows) with the working directory set to the directory that contains
`hooks.json`, for every event type. Source: the hook reference shipped in agy
1.3.1 ("The working directory is set to the directory containing
`hooks.json`"); the public page at
<https://antigravity.google/docs/hooks/> does not state it. Measured on
2026-10-07 with agy 1.3.1: a project command `python3 .agents/hooks/…` failed
for `PreToolUse`, `PreInvocation`, `PostInvocation`, and `Stop` alike with
`can't open file '<project>/.agents/.agents/hooks/…'`. The command is therefore
`python3 hooks/ai-toolkit-antigravity-hook.py <Event>` for both
`.agents/hooks.json` and `~/.gemini/config/hooks.json`. It survives a moved
repository, a worktree, and a nested `.agents/`, and needs no shell variables, so
it also runs under `cmd /c`. Alternatives rejected: `git rev-parse` (repositories
without git and nested `.agents/` resolve the wrong directory), an absolute
install-time path (breaks on move and in worktrees, leaks the home path into the
repository), and an environment variable (Antigravity exposes no workspace
variable to hooks; only stdin carries `workspacePaths`).

The adjacent Python runtime maps `.toolCall.name` and
`.toolCall.args.CommandLine` to native camelCase responses. `PreToolUse`
returns `allow`, `deny`, or `ask`. Input it cannot read (malformed, over 1 MiB,
or past its 4-second deadline) gets `deny` with a reason and exit 0, because agy
1.5.25 and later run the command when a user or workspace `PreToolUse` hook
exits non-zero (`agy changelog`, 1.5.25). A hook that cannot start at all, for
example without `python3`, still lets the command through on those versions.
`PreInvocation` uses object-shaped
`injectSteps`; `Stop` reads the official `executionNum`, `terminationReason`,
optional `error`, and `fullyIdle` inputs. It returns `decision: continue` only
when the invocation is not fully idle and has not passed its first execution;
later executions and fully idle invocations stop, which bounds re-entry.
Exported plugin commands resolve through `${extensionPath}`.

`ai-toolkit doctor` resolves every managed handler from its `hooks.json`
directory and fails when the runtime cannot be found, and warns when the
namespace predates the current release; reinstalling repairs both.

### Cursor hooks (`.cursor/hooks.json`)

Cursor hooks follow the native [version-1 hooks contract](https://cursor.com/docs/hooks):

- **Cloud:** cloud agents load only repository `.cursor/hooks.json`; they cannot read user-level `~/.cursor/hooks.json`. Project commands call the adjacent self-contained `.cursor/hooks/ai-toolkit/cursor_hook.py` runtime and contain no host `~/.softspark` dependency.
- **Events:** the generator emits the complete documented Agent, Tab, and workspace lifecycle event set, including Cursor 3.11 conversation events `beforeSubmitPrompt`, `afterAgentResponse`, `afterAgentThought`, `subagentStart`, `subagentStop`, `preCompact`, and `stop`.
- **Schema:** managed entries use only documented `command`, `timeout`, and `loop_limit` fields. Regeneration recognizes the runtime command as its ownership marker and removes legacy `_source: ai-toolkit` entries without emitting that non-standard key again.
- **Safety:** destructive shell commands return Cursor's native `permission: deny` response and exit 2. All six permission hooks return explicit `permission: allow` for accepted requests, because invalid or empty JSON can block a permitted action. A failed detected quality gate returns a bounded `followup_message`; `stop` and `subagentStop` declare `loop_limit: 5`, with an earlier three-failure circuit breaker in the runtime.
- **Preservation:** unrelated top-level settings and user hook entries survive regeneration. Config and runtime replacement is staged and rejects symlinked destinations or a user-owned runtime collision.

### Grok Build Terminal UI hooks (`.grok/hooks/ai-toolkit.json`)

The Terminal UI contract is separate from the Agents Window contract above:

- **Layout:** native hook manifests are independent JSON files under project or
  user `.grok/hooks/` directories.
- **Events:** the toolkit emits only `PreToolUse`; passive Cursor hooks are not
  duplicated when the Terminal UI also reads `.cursor/hooks.json`.
- **Safety:** the handler runs a self-contained adjacent Python runtime, checks
  shell input for destructive commands, exits 2 on denial, and sets
  `failClosed: true` with a five-second timeout.
- **Ownership:** `ai-toolkit.json` and its runtime are replaced or removed only
  when their managed signatures match. User hook files and foreign runtimes are
  preserved.
- **Models:** generated `.grok/agents/*.md` files omit model metadata and inherit
  the Terminal UI selection.

### GitHub Copilot hooks (`.github/hooks/ai-toolkit.json`)

Copilot hooks follow GitHub's native [hooks reference](https://docs.github.com/en/copilot/reference/hooks-reference), not Claude's settings schema:

- **Locations:** repository hooks live in `.github/hooks/*.json`; user hooks live in `hooks/*.json` below `$COPILOT_HOME` or `~/.copilot`.
- **File shape:** top-level `version: 1` plus a `hooks` object containing camelCase events.
- **Runtime:** `ai-toolkit.json` calls the adjacent self-contained `ai-toolkit/copilot_hook.py`; local hooks do not depend on a package checkout or `~/.softspark` scripts.
- **Native decisions:** `preToolUse` returns `permissionDecision`, `permissionDecisionReason`, and optional `modifiedArgs`. `agentStop` returns `decision` plus `reason`. Context events use `additionalContext`.
- **VS Code compatibility:** PascalCase payloads carry the same flat result plus a `hookSpecificOutput` envelope. Copilot CLI can send the same input shape, so the runtime does not infer the host from casing. It recognizes native editor terminal/file tools and honors `stop_hook_active`.
- **Failure semantics:** the runtime uses GitHub's event-specific stdout and exit-code contracts. It does not reuse Claude's generic exit-2 blocking behavior.
- **Loop safety:** a failing `agentStop` quality gate can block twice; the third consecutive failure opens the circuit so the session cannot loop forever.
- **Ownership:** generated configs carry `AI_TOOLKIT_HOOK_OWNER=ai-toolkit`; unrelated hook files are not edited.

### Codex CLI hooks (`.codex/hooks.json`)

The generated `SubagentStop` handler emits native JSON with an advisory
`systemMessage`. Equivalent toolkit advisory/state handlers can deduplicate
one invocation across global and project layers when native session/turn and
agent/tool-call identity is available. Distinct versions, same-layer repeated
calls, missing identity, permission guards and user hooks continue to run.
`SessionStart` is not deduplicated without a reliable turn identity.

Codex hooks follow the native [Codex hooks contract](https://learn.chatgpt.com/docs/hooks):

- **Locations:** repository hooks live in `.codex/hooks.json`; user hooks live in `$CODEX_HOME/hooks.json` (default `~/.codex/hooks.json`). Project hooks load only for a trusted `.codex` layer.
- **Assets:** repository commands use self-contained `.codex/hooks/*`; user commands use `$CODEX_HOME/ai-toolkit-hooks/*`. They do not call Claude's `~/.softspark/ai-toolkit/hooks/` paths.
- **Events:** Codex documents 14 events. ai-toolkit wires 10: `SessionStart`, `SessionEnd`, `PreToolUse`, `PostToolUse`, `PermissionRequest`, `UserPromptSubmit`, `SubagentStart`, `SubagentStop`, `PreCompact`, and `Stop`. `PostCompact`, `Interrupt`, `PreModelRequest`, and `PostModelRequest` are accepted but intentionally unwired in the base bundle. Model-request hooks are diagnostic and cannot block requests or modify context. Existing string matchers on `Stop`, `UserPromptSubmit`, and `Interrupt` are preserved even though Codex ignores them.
- **Handler compatibility:** generated hooks remain commands. User `mcp_tool` handlers are preserved with required `server`/`tool` and optional object `input`; `SessionEnd` remains command-only. User `onFailure` values `continue` and `block` (Codex 0.173.0+) are preserved on command and `mcp_tool` handlers; `block` is rejected on `SessionEnd`, `PreModelRequest`, `PostModelRequest` and async command handlers, as Codex does. Generated `PreToolUse` `guard-destructive.sh` and `guard-path.sh` handlers set `onFailure: "block"`; earlier Codex releases ignore the key. User `mcp_tool` handlers may carry `additionalContextLimit` (Codex 0.174.0+). `Interrupt` and `SessionEnd` timeouts cannot exceed three seconds.
- **Search and continuation:** MCP search calls trigger `search-tracker.sh` through native `PostToolUse`. The bounded TUI-log fallback remains for clients without that event. The Stop adapter returns `decision: block` plus `reason` to request another turn; `continue: false` would stop execution instead.
- **Session end:** `SessionEnd` runs the self-contained `session-end.sh` asset with a three-second timeout. Its result is advisory, so the adapter records the handoff without emitting steering output.
- **Compaction:** `PreCompact` runs `codex-pre-compact.sh`, a Codex-native reminder that refers to the active `AGENTS.md` chain, plan, and git state. It does not run Claude's `pre-compact.sh` or `pre-compact-save.sh` payload adapters.
- **Ownership:** native JSON contains no private `_source` keys. Core handlers carry `AI_TOOLKIT_HOOK_OWNER=ai-toolkit` in their command; plugin and external handlers use exact source-specific command markers.
- **Preservation:** generation replaces only toolkit-owned handlers and assets. Unrelated user handlers, plugin-owned handlers, an optional top-level `description`, and valid handler-level `additionalContextLimit` values remain intact.
- **Trust:** installation never bypasses trust. Review the active definitions with `/hooks` after install or update.

### Devin CLI hooks (`.devin/hooks.v1.json`)

Windsurf rebranded to Devin Desktop (2026-06-02). The Cascade hook surface ended on 2026-07-01; ai-toolkit now emits only the live Devin CLI format.

Devin CLI uses a **Claude-compatible** hook format (docs.devin.ai/cli/extensibility/hooks). Key facts driving the generator:

- **Standalone file shape:** in `.devin/hooks.v1.json` the entire file IS the hooks object — no top-level `"hooks"` wrapper key (unlike `.claude/settings.json`).
- **Events:** Claude-style PascalCase — `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`. `post_cascade_response` maps to `Stop` (which carries no response text on stdin).
- **File tools.** Path checks cover `read`, `notebook_read`, `grep`, `glob`, `edit`, `write`, `notebook_edit` and `apply_patch`. The four editing tools also run config protection before an edit and the usual context, governance and test-cohesion hooks afterwards. Separate matchers handle `exec` and MCP. [Devin lifecycle hook reference](https://docs.devin.ai/cli/extensibility/hooks/lifecycle-hooks#tool-names-you-can-match)
- **Block contract:** the guard scripts retain flat verdicts or stderr plus exit 2. Context-only `user-prompt-submit.sh` and `post-tool-use.sh` commands use `AI_TOOLKIT_HOOK_FORMAT=json` so Devin receives `hookSpecificOutput.additionalContext` with the explicit `UserPromptSubmit` or `PostToolUse` event. Blocking guards keep their existing format.
- **File arguments.** The Devin adapter reads `tool_input`, translates `notebook_path`, and splits each patch by file. Guards check every add, update, deletion and move destination before Devin applies the patch. Unrecognized patch input returns exit code 2. After a multi-file edit, Devin receives one context response covering all affected paths. A failed tool response skips edit notifications and audit entries.
- **Installation.** `ai-toolkit install --local --editors windsurf --profile full` writes the native matchers to the project and installs their runtime globally. Regeneration preserves user hook groups and refuses malformed or symlinked hook configuration. Devin can also load Claude settings when `read_config_from.claude` is enabled.

## Troubleshooting

**Hooks not loading:**
1. Run `/hooks` in Claude Code — lists all active hooks
2. Check `claude --debug hooks` — shows matcher resolution
3. Verify JSON: `python3 -c "import json; json.load(open('$HOME/.claude/settings.json'))"`

**Hook script not found:**
```bash
ls ~/.softspark/ai-toolkit/hooks/     # should list 28 .sh files (plus _profile-check.sh + _locate-toolkit.sh + _hook-io.sh + _search-capability.sh + _session-paths.sh helpers + test-cohesion-map.json)
ai-toolkit update            # re-copies scripts
```

**Legacy cleanup:**
```bash
rm ~/.claude/hooks.json      # old format, no longer used
rm -rf ~/.claude/hooks       # old symlink, no longer used
```
