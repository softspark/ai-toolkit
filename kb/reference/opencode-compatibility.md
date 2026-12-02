---
title: "AI Toolkit - opencode Compatibility"
category: reference
service: ai-toolkit
tags: [opencode, compatibility, install, skills, hooks, mcp, plugins]
version: "1.4.0"
created: "2026-04-16"
last_updated: "2026-12-02"
description: "Reference for how ai-toolkit integrates with opencode — AGENTS.md, Agent Skills, subagents, slash commands, JS plugin hooks, and MCP config."
---

# AI Toolkit - opencode Compatibility

## Summary

Reviewed against OpenCode V2 2.4.3 and the V1 1.19.6 compatibility line.
The generated plugin requires V2 or V1 1.18.29 and later. V2 is published as
`@opencode/cli`; the older `opencode-ai` package and GitHub latest-release
endpoint still identify V1, so they are not the latest-product authority.

opencode (https://opencode.ai) is the 11th supported editor. `ai-toolkit install --editors opencode` (or `--editors all`) lays down toolkit rules in `~/.config/opencode/AGENTS.md`, per-agent `.opencode/agents/` files, per-command `.opencode/commands/` files, a JS plugin bridging toolkit Bash hooks to opencode lifecycle events, and MCP server merge into `opencode.json`. The `full` profile also installs complete native Agent Skills.

opencode also reads `CLAUDE.md` as a fallback, so a user without the native integration still gets baseline rules. The native path adds subagents, slash commands, hooks, and MCP.

## Local Install Outputs

`ai-toolkit install --local --editors opencode` generates the files below.
The project `AGENTS.md` is project-owned and holds no toolkit sections; toolkit
rules come from the global `~/.config/opencode/AGENTS.md`, and the install
prints a note when that file has none.

- `.opencode/agents/ai-toolkit-*.md` (one per ai-toolkit agent, `mode: subagent`)
- `.opencode/commands/ai-toolkit-*.md` (one per user-invocable skill; the prompt lives in the markdown body)
- `.opencode/skills/<name>/SKILL.md` plus its resources (`profile=full`)
- `.opencode/plugins/ai-toolkit-hooks.js` (JS plugin bridging Bash hooks)
- `opencode.json` (MCP key merged from `.mcp.json`, user keys preserved)

## Global Install Outputs

`ai-toolkit install --editors opencode` (no `--local`) lays down:

- `~/.config/opencode/AGENTS.md`
- `~/.config/opencode/agents/ai-toolkit-*.md`
- `~/.config/opencode/commands/ai-toolkit-*.md`
- `~/.config/opencode/skills/<name>/SKILL.md` plus resources (`profile=full`)
- `~/.config/opencode/plugins/ai-toolkit-hooks.js`
- `~/.config/opencode/opencode.json` (MCP merge, user keys preserved)

Files land directly under `~/.config/opencode/` (no `.opencode/` nesting) because that is the global layout opencode expects per https://opencode.ai/docs/config/. Shared hook scripts stay in `~/.softspark/ai-toolkit/hooks/` and are referenced by the global JS plugin.

## Editor Surface Comparison

| Feature            | Claude Code | Codex CLI       | opencode                                  |
|--------------------|-------------|-----------------|-------------------------------------------|
| Rules file         | `CLAUDE.md` | `AGENTS.md`     | `AGENTS.md` + `CLAUDE.md` fallback        |
| Subagents          | Yes         | Yes (`.codex/agents/*.toml`) | Yes (`mode: subagent`)          |
| Slash commands     | Skills      | Adapted skills  | Native commands with frontmatter          |
| Agent Skills       | Yes         | Yes             | Yes (`.opencode/skills/*/SKILL.md`)        |
| MCP                | Yes         | Yes             | Yes (`opencode.json`)                     |
| Lifecycle hooks    | JSON config | `.codex/hooks`  | JS/TS plugins (~30+ events)               |
| Global config dir  | `~/.claude` | `$CODEX_HOME` (default `~/.codex`) | `~/.config/opencode`       |
| Project config dir | `.claude`   | `.codex` + `.agents/skills` | `.opencode`                    |

## Shared AGENTS.md

opencode, Codex CLI, Copilot, Antigravity and Claude Code (through the `@AGENTS.md` import in `CLAUDE.md`) all read the project's `AGENTS.md`, so it holds the project's own instructions and nothing generated (see [Project Instructions](global-install-model.md#project-instructions-agentsmd)). Toolkit sections an older release put there are removed on install. `generate_opencode.py` renders the opencode section of the global `~/.config/opencode/AGENTS.md`. OpenCode commands use a platform-specific portable renderer for Claude-only orchestration primitives, so generated content uses OpenCode-native wording.

## Subagent Translation Model

Each file in `app/agents/*.md` emits a corresponding `.opencode/agents/ai-toolkit-<name>.md` with:

- `description` — copied from the source agent frontmatter
- `mode: subagent` (required)
- `color` uses a quoted six-digit hex value. The generator translates toolkit
  color names, preserves valid hex colors and omits unrecognized values.
  [OpenCode 2.4.3 agent documentation](https://opencode.ai/docs/agents/)

The `model` field is deliberately omitted. opencode requires the `provider/model-id` form; ai-toolkit only stores a short alias (`opus`/`sonnet`/`haiku`) which cannot be mapped without assuming a provider. opencode falls back to the user's `default_agent` / top-level `model` config.

Opencode treats these files as auto-completable with `@` and can delegate to them from the primary agent.
V2 also discovers nested global agents from
`~/.config/opencode/agents/**/*.md`; the toolkit's flat generated names remain
valid and keep stable subagent identifiers.

## Slash Command Translation Model

Only user-invocable skills (`user-invocable: true` or no `disable-model-invocation`) emit to `.opencode/commands/`. Knowledge skills (`user-invocable: false`) are intentionally skipped — they are not intended as commands.

Each command file carries the prompt in its markdown body (built from the SKILL.md body). opencode reads the body as the prompt; the `template` field is JSON-config-only and is ignored in `.md` command files.

OpenCode natively interpolates `$ARGUMENTS` and positional placeholders `$1`
through `$9` in command bodies. The renderer preserves those placeholders for
OpenCode while translating Claude-only skill-directory variables and runtime
APIs. Codex output uses a separate renderer and converts prompt placeholders to
durable user-input prose.

## Native Agent Skills

OpenCode's stable Agent Skills surface discovers one directory per skill at
`.opencode/skills/<name>/SKILL.md` or
`~/.config/opencode/skills/<name>/SKILL.md`. The `full` profile copies each
complete ai-toolkit skill directory so relative scripts, references,
templates, and assets remain available. Lower profiles use OpenCode's
documented `.claude/skills/` and `.agents/skills/` compatibility discovery and
remove only toolkit-managed native copies when downgrading.

`generate_opencode_skills.py` preserves the stable portable fields `name`,
`description`, `license`, `compatibility`, and `metadata`. Claude-only runtime
fields and orchestration primitives are not emitted. The adapter maps
`user-invocable: false` to the v2-compatible `slash: false` hint and
`disable-model-invocation: true` to metadata
`opencode/autoinvoke: false`. Stable OpenCode ignores unknown frontmatter and
loads Agent Skills on demand through the `skill` tool; slash commands continue
to come only from `.opencode/commands/`.

Managed manifests let profile downgrade and uninstall remove generated files
while preserving user-owned skill directories and files added beside managed
resources. Source and destination symlinks are rejected before writes. Pinned
destination descriptors remain active through generation, cleanup, and
rollback, so an ancestor swap cannot redirect mutations outside the target.

## Hook Bridge (JS Plugin)

`.opencode/plugins/ai-toolkit-hooks.js` is a single-file plugin that maps opencode events to the shared Bash hooks in `~/.softspark/ai-toolkit/hooks/`:

| opencode event             | Bash hook(s)                                                       |
|----------------------------|--------------------------------------------------------------------|
| `session.created`          | `session-start.sh` + `mcp-health.sh`                               |
| `session.compacted`        | `pre-compact.sh` + `pre-compact-save.sh` (PreCompact equivalent)   |
| `session.deleted`          | `session-end.sh` + `save-session.sh`                               |
| `message.updated`          | `user-prompt-submit.sh` + `track-usage.sh`                         |
| `message.part.updated`     | `user-prompt-submit.sh` + `track-usage.sh`                         |
| `tool.execute.before` (bash) | `guard-destructive.sh` + `commit-quality.sh`                     |
| `tool.execute.after`       | `post-tool-use.sh`                                                 |
| `permission.asked`         | `guard-destructive.sh` (approval-gate bridge)                      |
| `command.executed`         | `post-tool-use.sh`                                                 |

The plugin exports one default object with `id`, V2 `setup`, and V1 `server`,
following the [documented dual-version contract](https://opencode.ai/v2/docs/build/plugins/server/#support-v1).
Global and project copies use distinct IDs (`ai-toolkit.global` and
`ai-toolkit.project`). They share an executor registry per directory/workspace
so advisory hooks execute once in steady state; unloading the active copy hands
work to the survivor. Advisory deduplication is best effort during hot reload.
Safety guards always execute in every registered layer, including standby and
captured callbacks after unload. A failed lifecycle subscription releases its
advisory ownership so a surviving instance can take over.
The table above describes the V1 bridge. V2 registers native tool execution,
prompt and compaction hooks, plus location-filtered session lifecycle events.
Subscription cleanup aborts and awaits its event consumer.

Both entrypoints invoke shared scripts through `node:child_process.spawn` with
a fixed script argument and JSON on stdin, supported by Node and Bun. Payload
data is never interpolated into shell code. Exit 2 from the pre-tool guard
rejects the tool invocation. The plugin keeps its project/global path;
regeneration replaces only toolkit-owned output. Doctor warns about managed
V1-only exports and points to the update command; unrelated user plugins are
left alone. Migration tracking: [issue #44](https://github.com/softspark/ai-toolkit/issues/44).

**Intentionally unmapped events**: `tui.*`, `lsp.*`, `installation.*`, `session.idle/status/updated/error/diff`, `file.edited`, `file.watcher.updated`, `todo.updated`, `shell.env`, `server.connected`, `message.*.removed`, `experimental.*` — no matching Bash hook in the toolkit, or the event is opencode-UI-only.

## MCP Merge (opencode.json)

`generate_opencode_json.py` reads `.mcp.json` and merges its servers under the `mcp` key in `opencode.json`:

- `local` shape entries are translated to opencode's local command shape.
- `remote` shape entries are translated to opencode's remote URL shape.
- User-authored keys in `opencode.json` (outside `mcp`) are preserved.
- Re-running the generator is idempotent.

## Auto-Detection

The installer detects opencode as configured when any of these markers exist:

- `opencode.json`
- `.opencode/` directory
- `.opencode/agents/`
- `.opencode/commands/`
- `~/.config/opencode/`

`ai-toolkit update` picks up opencode automatically when detection fires.

## Uninstall & Reset

`ai-toolkit uninstall` calls each generator's `cleanup()` (`--local` for the
project, global for `~/.config/opencode/`). They remove only ai-toolkit-owned
artifacts:

- Generated `agents/ai-toolkit-*.md` and `commands/ai-toolkit-*.md`
- Manifest-owned files under generated `skills/<name>/` directories
- `plugins/ai-toolkit-hooks.js`, when it still carries the generated header
- Managed marker sections an older release left in `AGENTS.md` (the file is deleted only when nothing else is left)
- `opencode.json`, only when it holds nothing but the toolkit's `$schema` (and an empty `mcp`)

`mcp` entries are copies of the user's own `.mcp.json` and stay.
User-authored opencode files and user-authored `opencode.json` keys are never deleted.
`reset --local` removes the generated agents, commands and plugin.

Native skill cleanup removes only manifest-owned files. A user-owned skill or
an extra file inside a formerly managed directory is preserved. The native
skills tree participates in the uninstall transaction, so a later cleanup
failure restores managed files without discarding those user additions.

## Current Config and V2 Migration

Stable OpenCode supports both `opencode.json` and `opencode.jsonc`. Its current
config directory uses plural `agents/`, `commands/`, `plugins/`, and `skills/`
subdirectories. The V2 plugin API additionally recognizes
root-package `skills/*.md`, nested `skills/**/SKILL.md`, and a `skills` config
array containing local paths or HTTP URLs.

Run `ai-toolkit update` (or regenerate the OpenCode plugin) to replace the former
V1-only named export with the compatible default object. Upgrade clients older
than V1 1.18.29 before using this output. User plugins and their declarations are
preserved. See [upstream migration](https://opencode.ai/v2/docs/migrate-v1/).

## Behavioral Limits

- opencode does not expose the full Claude hook event surface; only the events in the mapping table above are bridged. Claude-only events (`TaskCompleted`, `TeammateIdle`, `SubagentStart`, `SubagentStop`, `PreCompact`) are silently skipped.
- Multi-agent orchestration skills (`/orchestrate`, `/workflow`, `/swarm`, `/subagent-development`) run through the OpenCode renderer and use OpenCode-native subagents with explicit file ownership.

## Verification

The opencode integration is verified by:

1. Generator contract tests for the six `generate_opencode*.py` scripts (bats)
2. MCP merge idempotency and user-key preservation tests
3. Plugin export shape, actual subprocess execution and global/project lifetime tests
4. Auto-detection tests for install / update flow
5. `validate.py --strict` + `audit_skills.py --ci` in the local quality gates

## CLI Commands

| Command | Description |
|---------|-------------|
| `ai-toolkit opencode-md` | Generate `AGENTS.md` body for opencode |
| `ai-toolkit opencode-agents` | Generate `.opencode/agents/ai-toolkit-*.md` |
| `ai-toolkit opencode-commands` | Generate `.opencode/commands/ai-toolkit-*.md` |
| `ai-toolkit opencode-skills` | Generate complete `.opencode/skills/<name>/` directories |
| `ai-toolkit opencode-plugin` | Generate `.opencode/plugins/ai-toolkit-hooks.js` |
| `ai-toolkit opencode-json` | Merge MCP servers into `opencode.json` |

## Related

- `kb/reference/skills-catalog.md`
- `kb/reference/agents-catalog.md`
- `kb/reference/codex-cli-compatibility.md`
- `kb/reference/copilot-compatibility.md`
- `kb/reference/architecture-overview.md`
- `kb/reference/global-install-model.md`
- `kb/reference/mcp-editor-compatibility.md`
