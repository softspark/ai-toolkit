---
title: "AI Toolkit - Codex CLI Compatibility"
category: reference
service: ai-toolkit
tags: [codex, compatibility, install, skills, hooks]
version: "1.5.0"
created: "2026-04-12"
last_updated: "2026-12-06"
description: "Reference for how ai-toolkit maps Claude-oriented skills, hooks, and plugin packs to Codex CLI."
---

# AI Toolkit - Codex CLI Compatibility

## Summary

Codex CLI now receives the full `ai-toolkit` skill catalog during local install.

Native Codex-compatible skills are linked directly into `.agents/skills/`.
Skills that contain Claude-only tools, prompt placeholders, or skill-directory
variables are generated as Codex wrappers. The wrappers preserve workflow intent
using semantic subagent and planning guidance instead of version-specific tool
signatures.

Experimental plugin packs can also target the Codex user surface with
`ai-toolkit plugin install --editor codex`, which layers plugin-specific skills,
rules, and hooks onto the active `CODEX_HOME` without changing project-local
configuration.

## Local Install Outputs

For multiple CLI logins, `ai-toolkit codex-switch run` selects a
separate `CODEX_HOME` by project directory and starts named profiles without
the shared daemon. The default profile retains the original native home.
`ai-toolkit codex-switch status` (also with `--refresh`) uses the documented
app-server rate-limit read on every invocation without a
model turn. See [Codex account profiles](../howto/codex-account-profiles.md)
for configuration sharing, isolation and the CLI-only scope.

`ai-toolkit install --local --editors codex` generates the files below. The
project `AGENTS.md` is project-owned and holds no toolkit rules: Codex has no
include syntax, so universal coding rules reach it through
`$CODEX_HOME/AGENTS.md`, which Codex reads before the project chain, and the
global install raises `project_doc_max_bytes` to 65,536 so neither file is cut
(see [Project Instructions](global-install-model.md#project-instructions-agentsmd)).

- `.agents/skills/*`
- `.codex/hooks.json`
- `.codex/hooks/*` (self-contained executable hook assets)
- `.codex/agents/*.toml`
- `.codex/config.toml` when project MCP servers are selected

Project-local Codex paths never follow `CODEX_HOME`; the variable selects the
user configuration root only.

## Global Core Install Outputs

`ai-toolkit install --editors codex` writes Codex-owned user files below the
active `CODEX_HOME` (default `~/.codex`):

- `$CODEX_HOME/AGENTS.md`
- `$CODEX_HOME/agents/*.toml`
- `$CODEX_HOME/hooks.json`
- `$CODEX_HOME/ai-toolkit-hooks/*`

The portable user skill catalog intentionally remains under
`$HOME/.agents/skills/*`. This is Codex's documented shared user-skill discovery
path, not a Codex-owned config-root path. A configured `CODEX_HOME` must be an
existing absolute directory; the installer preserves user guidance, custom
agents, and unrelated hook handlers inside it.

Sources: [Codex environment variables](https://learn.chatgpt.com/codex/config-file/environment-variables),
[AGENTS.md discovery](https://learn.chatgpt.com/codex/agent-configuration/agents-md),
[Codex skills](https://developers.openai.com/codex/skills).

## Global Plugin Outputs

`ai-toolkit plugin install --editor codex <pack>` bootstraps or reuses:

- `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`; pack rules are marker-injected here, not written as unread `.agents/rules/` files)
- `$HOME/.agents/skills/*`
- `$CODEX_HOME/hooks.json`
- `$CODEX_HOME/ai-toolkit-hooks/*`

Plugin packs only add their own runtime-specific layer on top of the generated
Codex base. Codex hooks no longer depend on executable paths under
`~/.softspark/ai-toolkit/`; project assets live beside `.codex/hooks.json`, and
user assets live under `$CODEX_HOME/ai-toolkit-hooks/`.

## Native Codex Plugin Export

The separate native distribution command packages the toolkit for Codex's
plugin marketplace flow without writing user configuration:

```bash
ai-toolkit codex-plugin export --output ai-toolkit-codex-plugin.zip
ai-toolkit codex-plugin verify
```

The deterministic archive has this root layout:

```text
plugin.json
.codex-plugin/plugin.json
skills/*/SKILL.md
skills/persona/personas/*.md
skills/briefing/scripts/session_token_stats.py
scripts/audit_skills.py
scripts/{_common,frontmatter,injection,emission,instruction_core}.py
hooks/hooks.json
hooks/*
constitution.md
LICENSE
```

Root `plugin.json` declares the Agent Plugins 1.0.0 schema and places presentation
metadata under `extensions.com.openai.interface`. Its name is `ai-toolkit` and
its version comes from `package.json`. Portable skills use the fixed `skills/`
directory. The archive retains `.codex-plugin/plugin.json` with
`skills: "./skills/"` for older clients; both manifests carry identical metadata.
The inline OpenAI extension replaces the compatibility overlay on current
clients, so verification rejects divergent manifests. Both omit a `hooks` field
to discover the default `hooks/hooks.json` file. Every bundled hook command
uses `${PLUGIN_ROOT}/hooks/...`; no command depends on a git root, `CODEX_HOME`,
or the toolkit's global-install hook directory. Executable modes, archive order,
and timestamps are fixed so identical sources produce identical ZIP bytes.
Skill references are adapted to plugin-local paths. Validation covers every
intentionally bundled cross-skill/runtime dependency, including persona
definitions, the briefing helper, the documentation standards skill, and the
constitution referenced by the security skill. Bare `scripts/...` references
are classified as plugin runtime, target-workspace, skill-local, or
source-toolkit references; unclassified paths fail validation. The skill-audit
command uses the staged helper, whose local imports are bundled at plugin root.

`verify` stages a clean plugin under a temporary directory and checks the
portable and compatibility manifests, component paths, skills, exact canonical
command-only hooks, executable assets, `SessionEnd` timeout, and symlink safety. The check is
self-contained: it does not execute mutable validators selected from `$HOME`
or environment-provided paths, add a marketplace, install a plugin, or write
under `~/.agents` or `~/.codex`.
Archive output uses the shared pinned-directory transaction and rejects a
symlink at the destination or in any requested ancestor, so a redirected path
cannot write outside the lexical destination.

To test the exported archive through a non-default local marketplace:

1. Extract it to `<marketplace-root>/plugins/ai-toolkit/`.
2. Add an `ai-toolkit` entry to
   `<marketplace-root>/.agents/plugins/marketplace.json` with
   `source.path: ./plugins/ai-toolkit`.
3. Run `codex plugin marketplace add <marketplace-root>` once for that
   non-default marketplace.
4. Open `/plugins` in Codex CLI, install `ai-toolkit`, review/trust its hooks,
   and start a new session.

Codex IDE does not support plugins. Use Codex CLI or the ChatGPT desktop app for
plugin browsing and installation.

Sources: [Codex plugin packaging](https://developers.openai.com/plugins/build/plugins),
[plugin availability](https://learn.chatgpt.com/docs/plugins).

## Models and Reasoning Effort

Generated custom-agent TOML contains only `name`, `description`, and
`developer_instructions`. It does not translate Claude `model` aliases or skill
`effort` into Codex settings. User-authored Codex agent files can override
`model` and `model_reasoning_effort`; otherwise Codex resolves explicit spawn
settings, `[agents]` defaults, and the parent session. The installer preserves
user-owned agent files.

Imperative Claude tier directives such as “Use Opus” are adapted to retain the
current client's model and effort in skills and agent bodies. Fenced API
examples and inline code remain literal. This prevents a workflow from silently
selecting a provider or increasing the user's model tier.

Portable native skills may retain source frontmatter. The official Codex skill
contract does not document Claude `model` or `effort` as runtime selectors; their
presence is not a model-selection guarantee. Already-adapted wrappers emit
`name` and `description`. No universal model ID or effort is pinned.

Sources: [Codex subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents),
[Codex skill contract](https://learn.chatgpt.com/docs/build-skills).

## Skill Translation Model

Two delivery modes are used for Codex:

| Mode | How it is installed | Use case |
|------|----------------------|----------|
| Native | Symlink to `app/skills/<name>/` | Skills with portable tools, prompts, and paths |
| Adapted | Generated wrapper directory in `.agents/skills/<name>/` | Skills with Claude-only tools, prompt placeholders, path variables, or orchestration APIs |

Adapted skills keep the same support assets (`reference/`, `scripts/`, `assets/`)
via symlinks, but rewrite `SKILL.md` to Codex-native guidance.

## Claude-to-Codex Semantic Mapping

The adapter deliberately avoids embedding runtime function names or guessed
signatures. Generated guidance describes stable intent:

| Claude-oriented concept | Codex guidance |
|-------------------------|----------------|
| Delegated agent call | Delegate a narrow task to a suitable Codex-native subagent |
| Agent redirection | Use the subagent controls available in the current client |
| Task bookkeeping | Use the planning mechanism available in the current client or an explicit checklist |
| Waiting for a task | Wait only when the next critical-path step depends on the delegated result |
| Agent teams | Coordinate subagents with explicit, non-overlapping ownership |
| Prompt input placeholder | Use the task details supplied by the user |
| Claude skill-directory variable | Use the installed skill directory containing `SKILL.md` |

## Adapted Skill Classes

The adapted group includes multi-agent orchestration:

- `/orchestrate`
- `/workflow`
- `/swarm`
- `/subagent-development`

It also includes any skill that contains Claude-only prompt or path variables,
even when its tool list is otherwise portable. Examples include:

- `/tdd`
- `/write-a-prd`
- `/qa-session`
- `/triage-issue`
- `/architecture-audit`
- `/build`
- `/cve-scan`

## Hook Compatibility

Codex does not expose the full Claude hook event surface. The current native
contract defines 14 events; the Codex hook generator wires 10 of them:

- `SessionStart`
- `PreToolUse`
- `PostToolUse`
- `PermissionRequest`
- `UserPromptSubmit`
- `SubagentStart`
- `SubagentStop`
- `PreCompact`
- `SessionEnd`
- `Stop`

`PostCompact`, `Interrupt`, `PreModelRequest`, and `PostModelRequest` remain
unwired; existing user handlers are preserved. The two model-request events are
diagnostic only and cannot block a request or modify its context. Their user
command and MCP handlers survive global and project hook refreshes.
`Interrupt` is advisory and accepts command timeouts of one to three seconds.
Claude-only events such as `TaskCompleted`,
`TeammateIdle`, and `Notification` have no Codex equivalent and are not
available in `.codex/hooks.json`.

The generated `SessionEnd` handler runs the self-contained `session-end.sh`
asset with `timeout: 3`, Codex's documented maximum. It runs only for the main
thread, always synchronously, and is advisory: its output cannot steer Codex or
keep the thread open. The asset therefore stays silent, cleans the session's
toolkit state when available, and writes the handoff snapshot outside the
repository with Codex-native `AGENTS.md` restart guidance.

Existing native hook documents may include an optional top-level string
`description`; merges preserve it unchanged. Command handlers may include a
non-negative integer `additionalContextLimit`, including zero, and valid user
values are also preserved. Booleans, negative values, and non-integers are
rejected before any file is changed. `SessionEnd` timeouts above three seconds
are rejected.

Generated toolkit hooks remain command-only. Merges also preserve documented
`mcp_tool` handlers with required `server` and `tool`, optional object `input`,
`timeout`, and `statusMessage`. MCP handlers are synchronous and unavailable for
`SessionEnd`. Command and `mcp_tool` handlers may set `onFailure` to `continue`
(the default) or `block` (Codex 0.173.0+); valid user values are preserved and any
other value is rejected. Like Codex, the merge rejects `block` on `SessionEnd`,
`PreModelRequest`, `PostModelRequest` and async command handlers. Generated
`PreToolUse` destructive-command and path guards set `onFailure: "block"`, matching
the Claude Code guards; Codex releases before 0.173.0 ignore the key. `mcp_tool`
handlers may also carry a non-negative integer `additionalContextLimit` (Codex
0.174.0+). Invalid handlers are rejected before writing; `prompt` and `agent`
handlers remain unsupported. The documented `*` match-all matcher is accepted.
String matchers on `UserPromptSubmit`, `Stop`, and `Interrupt` are preserved
without regex validation because Codex ignores them.

The Stop search adapter returns `decision: "block"` with `reason` to request a
continuation. It must not return `continue: false`, which stops the turn. The
search reminder remains one-shot and respects `stop_hook_active`. Hook-generated
continuation prompts and recognized conversational handoffs do not arm a new
search requirement. `SubagentStop` emits native JSON `systemMessage` output,
not plain text or a continuation request.

Codex loads global and project hook layers additively. Equivalent toolkit
advisory/state handlers pair duplicate invocations across those layers using
the session, turn, event, full payload and runtime content digest. Subagent/tool
events additionally require their native agent/tool-call identity. Same-layer
repeats and different runtime versions still execute. Missing identity leaves
both handlers active; this does not deduplicate `SessionStart` or permission
guards, and it never suppresses unrelated user hooks.

The generator merges these Codex-compatible events into project or user
`hooks.json`, preserving unrelated user handlers and replacing only commands
marked as ai-toolkit-owned. Project commands resolve their assets from the git
root; core user commands use `$CODEX_HOME/ai-toolkit-hooks/`.

Hook JSON is parsed from the snapshot held by the same secure transaction that
writes generated handlers, installs executable assets, and removes stale
managed assets. A failure in any of those stages rolls back the whole upgrade.
Existing file permissions are retained; new `hooks.json` files use a secure
`0600` base filtered by umask, while new executable hook assets are explicitly
installed as `0755`.

After installation or any hook change, open `/hooks` in Codex and review/trust
the exact definitions. Project hooks additionally require a trusted `.codex`
project layer. The installer never bypasses hook trust.

Source: [Codex hooks](https://learn.chatgpt.com/docs/hooks).

Generated Codex hook commands include `AI_TOOLKIT_HOOK_QUIET=1`. Native
`SessionStart`, `SessionEnd`, `PreCompact`, and MCP-health adapters use Codex
instruction and config terminology (`AGENTS.md`, `.codex/config.toml`) instead
of Claude-only paths. The generated
`UserPromptSubmit` governance hook does not set `AI_TOOLKIT_HOOK_FORMAT=json`
by default because Codex currently renders `additionalContext` as visible hook
context in the TUI. This keeps prompt-submit output quiet while preserving hook
side effects and blocking decisions such as search-first Stop enforcement.

Codex hooks must not force Claude-only JSON output fields such as
`suppressOutput`. In particular, advisory `PostToolUse` hooks like
`loop-guard.sh` run in quiet/plain mode under Codex; they keep side effects but
do not emit hidden Claude-style context unless a future Codex runtime explicitly
supports that schema.

The generated `SessionStart` matcher is `startup|resume`. Since codex-cli
0.155.0 a forked thread reports the source `fork` (openai/codex#44349) and
inherits its parent's context, so the toolkit's start-up context deliberately
does not run again for it. Not adopting `fork` is intentional; a spawned
subagent still gets `SubagentStart`.

If a future Codex runtime enables JSON context output for `UserPromptSubmit`,
the output must be event-specific and include the event name alongside the
context:

```json
{
  "hookSpecificOutput": {
    "hookEventName": "UserPromptSubmit",
    "additionalContext": "..."
  }
}
```

Older `{"hookSpecificOutput":{"additionalContext":"..."}}` output can be valid
JSON but fail newer Codex event-output validation.

Plain-text informational hook context is also silent by default in the shared
hook helper. Set `AI_TOOLKIT_HOOK_VERBOSE=1` only when debugging hook output
outside the Codex UI.

## MCP Configuration

Refreshing the same MCP connection preserves omitted local enable/disable,
allowlist/denylist and approval policy fields. Explicit template fields replace
them; changed transport/authentication context does not inherit prior trust.
See [MCP templates](mcp-templates.md) for the refresh contract.

Codex MCP servers are supported at both documented scopes:

- project: `.codex/config.toml` (trusted project layers only)
- user: `$CODEX_HOME/config.toml` (default `~/.codex/config.toml`)

The adapter renders `[mcp_servers.<name>]` for STDIO and Streamable HTTP
transports. It validates documented transport, timeout, tool-filter, and
approval fields, preserves unrelated TOML bytes/comments, and owns only its
marker-bounded block. Invalid TOML and symlinked roots are rejected unchanged.

## Behavioral Limits

Codex wrappers preserve workflow intent, but not every Claude runtime behavior
has a perfect one-to-one equivalent.

Known limits:

- No native Codex equivalent of tmux-backed Agent Teams lifecycle events
- No separate task object model equivalent to Claude `Task*` APIs
- Hook event coverage is narrower than Claude Code
- MCP `PostToolUse` hooks clear the pending search flag through the generated
  `search-tracker.sh` handler. Hosted tools such as WebSearch do not emit these
  events, and specialized tool paths may opt out. `stop-search-check.sh` retains
  a fallback check of `$CODEX_HOME/log/codex-tui.log` (default
  `~/.codex/log/codex-tui.log`) for
  `smart_query`, `hybrid_search_kb`, `crag_search`, `multi_hop_search`, and
  `verify_answer` calls after the search-first flag timestamp before blocking.
  The scan is bounded to a recent log window, but sized to tolerate noisy Codex
  skill-loader output between the search call and the Stop hook.

These are runtime platform limits, not installation defects.

## Verification

The Codex compatibility path is verified by:

1. Generator contract tests for `generate_codex.py`
2. Local install tests for `.agents/skills/` and `.codex/hooks.json`
3. Plugin install tests for global Codex rules, hooks, and cleanup paths
4. CLI tests for `codex-md` and `codex-hooks`
5. Native plugin export tests for layout, hooks, determinism, validation, CLI
   dispatch, and no-home-mutation behavior

## Related

- `kb/reference/skills-catalog.md`
- `kb/reference/architecture-overview.md`
- `kb/reference/global-install-model.md`
- `kb/reference/copilot-compatibility.md`
