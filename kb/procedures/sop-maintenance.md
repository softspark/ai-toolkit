---
title: "SOP: AI Toolkit Maintenance"
category: procedures
service: ai-toolkit
tags: [sop, maintenance, agents, skills, install]
version: "3.10.2"
created: "2026-03-23"
last_updated: "2026-12-29"
description: "Standard operating procedures for installing, maintaining, and evolving the ai-toolkit."
---

# SOP: AI Toolkit Maintenance

## Init Repository (New Project)

Use this when starting a new project that should use the toolkit.

**Prerequisites:** the npm package (`npm install -g @softspark/ai-toolkit`).

```bash
cd /path/to/new-project
ai-toolkit install --local
```

`--local` first installs the global layer, the same pass `ai-toolkit update`
runs (recorded global profile or modules; recorded global editors plus every
selected editor that has a global surface), so everything a client can load
from `$HOME` lives there once. `--no-global` skips that step. Then it installs
what only the project can hold; without `--editors` that is Claude Code:
- `AGENTS.md` — project instructions template, read by every agent (only when the project has no instructions yet)
- `CLAUDE.md` — `@AGENTS.md` import section next to Claude-only content
- `.claude/settings.local.json` — MCP servers, env vars, permissions (only if missing, initialized with MCP defaults)
- `.claude/CLAUDE.md` — compact language-rules index

Common rules and the constitution are not copied into the project: the global install writes them to `~/.claude/rules/`, which Claude Code loads in every project, and a project copy would load them twice (more under a registered parent directory). `--local` writes `.claude/rules/ai-toolkit-*.md` and `.claude/constitution.md` only for what the global install does not provide, and removes the copies an older install left.

To also install editor configs, use `--editors`:

```bash
ai-toolkit install --local --editors all                  # all supported editors
ai-toolkit install --local --editors cursor,aider         # specific editors only
```

Supported editors: `cursor`, `windsurf`, `cline`, `roo`, `aider`, `augment`, `copilot`, `antigravity`, `codex`, `gemini`, `opencode`.

The recommended primary set is Claude Code, Codex and Antigravity:
`ai-toolkit install --local --editors codex,antigravity` (Claude is installed by
default). Other adapters remain optional and supported; `all` still means all
supported editors and existing selections remain unchanged. This recommendation
does not uninstall applications or remove user configuration.

To restrict which language rules are injected, use `--lang`:

```bash
ai-toolkit install --local --lang python,typescript
ai-toolkit install --local --lang python --editors all  # language rules propagated to all editors
```

When `--editors` is combined with `--lang` (or auto-detected languages), language rules are propagated to all configured editors as `ai-toolkit-lang-<lang>` files — not just Claude's `CLAUDE.md`. Similarly, registered custom rules (`~/.softspark/ai-toolkit/rules/`) are propagated to directory-based editor configs as `ai-toolkit-custom-<name>` files.

**Note:** Claude Code hooks are global-only and merge into
`~/.claude/settings.json`; any legacy `.claude/hooks.json` is removed. Editors
with documented repository hook surfaces may receive local native files. Codex
uses `.codex/hooks.json` plus `.codex/hooks/*`; Copilot profile `standard` and
above uses `.github/hooks/ai-toolkit.json` plus its adjacent runtime.

**Input validation (v1.4.2):** `--only`, `--skip`, `--editors`, and `--lang` are validated on input; an invalid value exits with a clear error before any changes are made.

Then edit `CLAUDE.md`:
```markdown
# My Project

## Overview
What this project does.

## Tech Stack
- Language: TypeScript
- Framework: Next.js
- Database: PostgreSQL

## Commands
# Dev: npm run dev
# Test: npm test
# Build: npm run build
```

---

## Install Toolkit Globally

Run once per machine. Installs into `~/.claude/` — available in all projects.

```bash
npm install -g @softspark/ai-toolkit   # once per machine
ai-toolkit install                      # sets up ~/.claude/
```

What `install` and `update` do (merge-friendly — user content never overwritten):

| Component | Strategy | User collision |
|-----------|----------|---------------|
| `agents/*.md` | Per-file symlinks into `~/.claude/agents/` | User file with same name preserved (toolkit skipped) |
| `skills/*/` | Per-directory symlinks into `~/.claude/skills/` | User dir with same name preserved |
| `settings.json` hooks | JSON merge via `merge-hooks.py` | User hooks + settings preserved, toolkit entries tagged `_source: ai-toolkit` |
| `ARCHITECTURE.md` | Marker injection via `inject_section_cli.py` | User content outside `<!-- TOOLKIT:* -->` markers untouched |
| `CLAUDE.md` | Compact index for managed global rules | User content outside toolkit markers untouched |
| `rules/ai-toolkit-*.md` | File-based Claude Code user-level rules from `app/rules/*.md`, `app/rules/common/*.md` (with `paths`), registered rules, and `ai-toolkit-constitution.md` | `ai-toolkit-*` prefix reserved for installer-managed files |

Re-running updates only toolkit content. Old whole-directory symlinks are auto-upgraded to per-file on next run.

### Install in Claude Chat / Desktop / Cowork

The Claude app does not read Claude Code's `~/.claude/rules/`, `CLAUDE.md`,
agents, skills, or settings. Build the separate app-native plugin:

```bash
ai-toolkit claude-app export --verify
```

1. Open Claude and choose `Customize > Plugins > + > Upload plugin`.
2. Select `ai-toolkit-claude-app.zip`.
3. Paste `ai-toolkit-claude-app-global-instructions.md` into
   `Settings > Cowork > Global instructions`.

The export includes registered rules by default; use `--no-custom-rules` for a
shareable clean bundle. Re-export and re-upload after toolkit or registered-rule
updates. Skills work in Chat and Cowork. Hooks and sub-agents run only in Cowork.

### Install Profiles (v3.0.0)

| Profile | Claude Code core | Copilot | Codex | Other editor-native surfaces | Git hooks |
|---------|:---------------:|---------|-------|------------------------------|:---------:|
| `minimal` | yes | root instructions + agents + skills | instructions + agents + skills + hooks | pointer-only where required | no |
| `standard` (default) | yes | minimal + scoped instructions + prompts + hooks | same native bundle | Gemini hooks + editor rules | no |
| `strict` | yes | same as standard | same native bundle | same as standard | yes |
| `full` | yes | same as standard | same native bundle | all supported hooks, agents, commands, and skill pointers | optional |

Codex materializes the full skill catalog under `.agents/skills/` in every
profile. `--codex-skills` remains only as an explicit refresh compatibility
flag. See `kb/reference/global-install-model.md` for the full breakdown.

---

## Update Toolkit

After a new npm release:

```bash
npm install -g @softspark/ai-toolkit@latest
ai-toolkit update
```

`update` is a semantic alias for `install` — use it for all re-apply flows. Supports the same flags:

```bash
ai-toolkit update --only agents,hooks                  # re-apply only specific components
ai-toolkit update --local                              # refresh project-local Claude Code configs; auto-detects editors from existing project files (no --editors needed)
ai-toolkit update --local --editors cursor,windsurf   # override auto-detection and target specific editors
ai-toolkit update --list                               # dry-run: show what would change
```

When running `update --local`, the CLI inspects existing config files (e.g. `.cursor/rules`, `.aider.conf.yml`) to determine which editors are present and refreshes only those — no flags required.

---

## Register a Rule from Another Repo

Third-party repos (jira-mcp, rag-mcp, etc.) can register their own rules globally:

```bash
ai-toolkit add-rule ./my-project-rules.md
# → copies to ~/.softspark/ai-toolkit/rules/my-project-rules.md

ai-toolkit update
# → syncs the rule into ~/.claude/rules/ai-toolkit-registered-*.md and all global editor configs

ai-toolkit update --local
# → also propagates as ai-toolkit-custom-<name> to directory-based editors (Cursor, Windsurf, Cline, Roo, Augment, Antigravity)
```

To unregister (removes from registry **and** strips the block from CLAUDE.md):

```bash
ai-toolkit remove-rule my-project-rules
```

Rule names derive from the filename (`my-project-rules.md` → marker `TOOLKIT:my-project-rules`).

After adding or removing a registered rule, re-export the Claude app plugin if
that runtime should receive the change.

---

## Adding a New Agent

1. Create `app/agents/<agent-name>.md` with YAML frontmatter:
   ```yaml
   ---
   name: agent-name
   description: "When to use this agent. Triggers: keyword1, keyword2."
   tools: Read, Write, Edit, Bash
   model: opus
   skills: skill-1, skill-2
   ---
   ```
2. Write agent instructions below frontmatter. `tools` is a hard limit: every tool
   the instructions need must be listed, including MCP tools by name
   (`mcp__rag-mcp__smart_query`, not `mcp__rag-mcp__*`, which would also grant tools
   the server adds later). For a read-only role, have the agent report the command for the
   caller to run instead of adding Bash
3. Update `kb/reference/agents-catalog.md`
4. Update `app/ARCHITECTURE.md` counts
5. Run `scripts/validate.py`
6. Regenerate: `npm run generate:llms`

## Adding a New Skill

1. Create `app/skills/<skill-name>/SKILL.md` with frontmatter:
   ```yaml
   ---
   name: skill-name
   description: "Third-person description. Max 1024 chars."
   effort: medium
   disable-model-invocation: true   # task skill
   user-invocable: false            # knowledge skill
   ---
   ```
2. If the skill ships an executable, put it in `app/skills/<skill-name>/scripts/`
   and invoke it **only** as:
   ```bash
   python3 ${CLAUDE_SKILL_DIR}/scripts/<name>.py [args]
   ```
   `${CLAUDE_SKILL_DIR}` is the sole path that resolves once the skill is
   installed. `scripts/<name>.py` resolves against the user's working directory,
   `app/skills/<name>/scripts/…` against a repo they do not have, and
   `$(dirname "$0")` against the shell's directory — all three look right in the
   source and fail for every user. Nine skills shipped with one of them before
   `validate.py` started failing the build on it.

   Match the interpreter to the file (`python3` for `.py`, never `bash`, never
   bare `python`). The frontmatter `scripts:` list stays relative — it declares
   ownership rather than running anything.

   Add `--help` handling. A script that treats `--help` as a positional argument
   greets the user with a traceback, and one that reads stdin must answer an
   empty stdin with an error rather than blocking forever.
3. Update `kb/reference/skills-catalog.md` and `app/ARCHITECTURE.md`
4. Run `scripts/validate.py` — it checks the invocation, that `allowed-tools` and the
   forked `agent` have the tools the skill needs, the body budget, the
   description budget (warn over 400 characters, error over 1024; unquoted
   descriptions containing `: ` or ` #` are rejected, use `>-`), and
   `reference/` link resolution
5. Run `python3 scripts/surface_manifest.py` before the next release to adopt the
   new skill into the protected surface

## Adding a New Hook

Preferred path:

```bash
/hook-creator [event or hook description]
```

Manual path:

1. Create `app/hooks/<hook-name>.sh`
2. Register the hook under `app/hooks.json`
3. Run `scripts/validate.py`
4. Run `scripts/doctor.py`
5. Update `kb/reference/hooks-catalog.md`, `README.md`, and any affected architecture docs

Use `PreToolUse` for blocking validations, `PostToolUse` for non-blocking feedback, `UserPromptSubmit` for prompt governance, and `PreCompact` / `SessionEnd` for context preservation and handoff.

## Troubleshooting Rule Enforcement in Claude Code

Use this when Claude appears to ignore `CLAUDE.md`, `.claude/rules/*.md`, output styles, or search-first rules.

1. **Check current Claude docs first.** Confirm the live contract for memory, settings, output styles, and hooks:
   - `https://code.claude.com/docs/en/memory`
   - `https://code.claude.com/docs/en/settings`
   - `https://code.claude.com/docs/en/output-styles`
   - `https://code.claude.com/docs/en/hooks`
2. **Isolate with safe mode (v2.1.169+).** Start a session with `claude --safe-mode` (or `CLAUDE_CODE_SAFE_MODE=1`) — it disables hooks, skills, agents, and CLAUDE.md. If the problem persists in safe mode, the cause is upstream, not toolkit customization; if it disappears, bisect toolkit components with `ai-toolkit update --only <component>`.
3. **Verify instruction loading.** Run `/memory` in Claude Code and confirm the expected `CLAUDE.md`, `CLAUDE.local.md`, and `.claude/rules/*.md` files are listed. Remember that Claude Code reads `CLAUDE.md`, not `AGENTS.md`, unless `CLAUDE.md` imports it.
4. **Verify the active output style.** Check `.claude/settings.local.json` or `/config`. Output style changes apply after `/clear` or a new session.
5. **Inspect installed hooks.** Ensure `~/.claude/settings.json` contains the ai-toolkit `UserPromptSubmit` and `Stop` entries. The search-request hook (`user-prompt-submit.sh`) must run with `AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json` so it injects `additionalContext` without noisy transcript output.
6. **Reproduce the hook path directly.**
   ```bash
   printf '{"session_id":"debug","prompt":"debug this technical rule issue"}' \
     | AI_TOOLKIT_SEARCH_FIRST=strict AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json \
       ~/.softspark/ai-toolkit/hooks/user-prompt-submit.sh
   ```
   The output must be valid JSON with `hookSpecificOutput.additionalContext`.
7. **Check corrective enforcement.** If the assistant still skips required research, `stop-search-check.sh` should block Stop with the search-first message. If it does not, inspect `~/.softspark/ai-toolkit/state/search-required-*.flag` and the Codex/Claude transcript logs.
8. **Repair drift.** Run:
   ```bash
   ai-toolkit update --only hooks
   python3 scripts/ecosystem_doctor.py --tool claude-code --format text
   scripts/validate.py
   ```

## Troubleshooting Rule Enforcement in Claude Chat / Cowork

Do not use `/memory` or inspect `~/.claude/rules/` for the app runtime; those
checks apply only to Claude Code.

1. Run `ai-toolkit claude-app verify` and fix any manifest/component error.
2. Re-export the ZIP and upload it from `Customize > Plugins`.
3. Confirm `ai-toolkit-rules` appears in the `/` or `+` skill picker.
4. Confirm the generated standing instructions are saved under
   `Settings > Cowork > Global instructions`.
5. In regular Chat, expect skills only. Hooks and sub-agents are intentionally
   unavailable there; test those in Cowork.
6. Start a new chat/task after updating the plugin so the new component catalog
   is loaded.

## Verification

After changing rule-enforcement behavior, run at minimum:

```bash
bats tests/test_hooks.bats tests/test_search_first_flow.bats
bats tests/test_install.bats tests/test_codex.bats
bats tests/test_claude_app.bats tests/test_hooks_per_editor.bats
python3 scripts/claude_app.py verify
python3 scripts/validate.py --strict
npm run test:py   # pytest over scripts/ logic incl. the frontmatter corpus test (dev venv, see CONTRIBUTING.md)
```

## Managing Plugins

```bash
ai-toolkit plugin list                             # show available packs
ai-toolkit plugin install --editor claude <name>  # install for Claude Code global target
ai-toolkit plugin install --editor codex <name>   # install for Codex global target
ai-toolkit plugin install --editor all --all      # install all available packs for all supported editors
ai-toolkit plugin update --editor all --all       # re-apply all installed packs after toolkit updates
ai-toolkit plugin clean <name>                    # prune data older than 90 days
ai-toolkit plugin clean <name> --days 30  # custom retention
ai-toolkit plugin remove --editor codex <name>    # remove from one runtime only
ai-toolkit plugin status --editor all             # show installed packs with runtime details
```

Install copies runtime-owned hooks/scripts, ensures the required base skills are
available, merges native hook configuration, and runs init scripts. Codex uses
`$CODEX_HOME/AGENTS.md`, `$CODEX_HOME/hooks.json`, self-contained
`$CODEX_HOME/ai-toolkit-hooks/*`, and shared `$HOME/.agents/skills/*`; it never
uses `~/AGENTS.md` or `$HOME/.agents/rules/` as user configuration. Update
removes and reinstalls the selected pack while preserving plugin data. Remove
strips only exact pack-owned handlers, assets, and marker sections. Core
agents/skills and user handlers remain untouched.

Memory-pack auto-prunes observations older than 90 days on every session end (configurable via `MEMORY_RETENTION_DAYS`).

State is tracked per runtime in `~/.softspark/ai-toolkit/plugins.json`. After every `ai-toolkit update`, also run `ai-toolkit plugin update --editor all --all` if plugin packs are installed.

## Adding a KB Document

Follow the `documentation-standards` knowledge skill (`app/skills/documentation-standards/SKILL.md`) for full spec. Quick checklist:

1. **Choose category directory:** `kb/reference/`, `kb/howto/`, `kb/procedures/`, `kb/troubleshooting/`, `kb/best-practices/`, or `kb/planning/`
2. **Create file:** kebab-case name, no dates in filename
3. **Add frontmatter** with all 7 required fields: `title`, `category`, `service`, `tags`, `created`, `last_updated`, `description`
4. **Write in English**
5. **Plans:** a document in `kb/planning/` also needs `status: proposed`, `approved` or `in_progress`. When it is done, set `status: completed` (or `superseded`/`obsoleted`), `git mv` it to `kb/history/completed/` with `category: planning` unchanged, and fix the links to it. `validate.py` rejects a missing status and a status that does not match the directory.
6. **Validate:** `scripts/validate.py` (checks all `kb/**/*.md` frontmatter)

**Documents without valid frontmatter will fail `validate.py` and block CI.**

## Adding Scripts to Skills

1. Create `app/skills/<skill-name>/scripts/<script>.py` (stdlib only, JSON output)
2. `chmod +x` the script
3. Reference: `` python3 ${CLAUDE_SKILL_DIR}/scripts/script.py . ``

## Cross-Editor Verification (Mandatory)

**Every addition — skill, hook, MCP template, agent, rule — MUST be verified against all supported editors before merge.**

The ecosystem registry tracks 13 targets: Claude Code, the Claude Chat/Cowork app, and 11 editor integrations. Each has its own config format, file path conventions, and runtime capabilities. A feature that works in Claude Code may silently break in Cursor, Codex, or Copilot if the editor's official spec diverges.

### Verification checklist

When adding or modifying any toolkit component:

1. **Check official docs** — before implementing, fetch the editor's current documentation (web search or Context7) to confirm the config format, file path, and feature support haven't changed
2. **Validate output format** — ensure the generated file matches what the editor expects (JSON schema, TOML structure, MDC frontmatter, directory naming)
3. **Test scope rules** — verify project-local vs global behavior matches the editor's own scope model
4. **Confirm feature parity** — if the feature relies on runtime primitives (hooks, MCP, agent delegation), check whether the target editor supports them; document gaps in `kb/reference/` if not

### Editor documentation sources

| Editor | Where to verify |
|--------|----------------|
| Claude Code | `code.claude.com/docs` |
| Cursor | `docs.cursor.com` |
| Windsurf / Devin Desktop | `docs.devin.ai/desktop` |
| GitHub Copilot | `docs.github.com/copilot` |
| Gemini CLI | `github.com/google-gemini/gemini-cli` |
| Cline | `github.com/cline/cline` |
| Roo / Zoo Code | `github.com/Zoo-Code-Org/Zoo-Code` (Roo upstream is archived) |
| Aider | `aider.chat` |
| Augment | `docs.augmentcode.com` |
| Codex CLI | `github.com/openai/codex` |
| Google Antigravity | `antigravity.google/docs` and `antigravity.google/docs/changelog` |

### When to do this

- Adding a new skill → verify it renders correctly for Codex `.agents/skills/` and all directory-based editors
- Adding a new hook → verify event name is valid in Claude and check `.codex/hooks.json` compatibility
- Adding a new MCP template → verify it installs correctly for every native adapter in `mcp_editors.py`
- Modifying generator output → check that every editor-specific generator still produces valid output
- Adding a new editor → verify ALL existing features render correctly for the new target

### Anti-pattern

Do NOT assume an editor's format based on memory or past behavior. Editors ship breaking changes to their config surfaces. Always verify against current official docs before implementation.

---

## Quality Checks

```bash
scripts/validate.py           # agents, skills, hooks, core files, metadata counts
scripts/doctor.py             # install health, hooks, benchmark freshness, artifact drift diagnostics
scripts/benchmark_ecosystem.py --offline   # ecosystem benchmark snapshot
scripts/benchmark_ecosystem.py --dashboard-json --out benchmarks/ecosystem-dashboard.json
scripts/harvest_ecosystem.py --offline     # refresh machine-readable ecosystem harvest
scripts/evaluate_skills.py    # skill classification report
npm test                      # bats test suite (all workstreams)
```

Or via CLI:

```bash
ai-toolkit validate           # integrity check
ai-toolkit doctor             # install health diagnostics
ai-toolkit benchmark-ecosystem --offline   # benchmark snapshot
```

## Modifying Components

Changes propagate instantly to all machines via symlinks. After any change:

```bash
npm run generate:all          # FIRST: regenerate AGENTS.md, Codex rules, llms.txt, and platform configs
scripts/validate.py           # then validate — must pass before commit
npm test                      # then test — must pass before commit
```

Run `generate:all` before validate and test so that generated artifacts are current when
the metadata contract tests run. Directory-based rule generators now use ownership-aware
cleanup: repo regeneration manages only standard generated files, while `install/update`
manages standard, language, and custom overlays together. That keeps regeneration safe
without leaving stale standard artifacts behind. Committing without regenerating first
causes artifact drift and fails CI.

## Release Checklist

Follow this sequence before every `npm publish` / `git tag`:

### 1. Bump version

```bash
# Edit package.json version field (semver: X.Y.Z)
# Sync package-lock.json: npm install --package-lock-only
# Add entry to CHANGELOG.md
```

### 2. Regenerate all artifacts

```bash
npm run generate:all
```

### 3. Validate and test

```bash
npm run validate    # scripts/validate.py — agents, skills, counts
npm test            # full bats suite including metadata contracts and CLI tests
```

### 4. Verify counts are in sync

The metadata contract tests (`tests/test_metadata_contracts.bats`) catch drift
automatically. If they fail, fix the stale numbers before continuing.

### 5. Check for artifact drift

```bash
git diff --stat
```

Review the diff to confirm that all generated files (`AGENTS.md`, `llms.txt`, platform
configs) reflect the current state. If `generate:all` produced unexpected changes,
investigate before staging.

### 6. Commit and release

```bash
git add -A
git commit -m "chore: release vX.Y.Z"
npm run release -- X.Y.Z
```

`scripts/release.sh` runs every gate (macOS host plus Linux containers), tags,
pushes `main` and the single tag ref, and watches the publish. The publish
workflow (`.github/workflows/publish.yml`) only asserts the tag matches
`package.json`, regenerates the shipped files and publishes to npm; it runs no
tests. Never tag by hand and never `git push --tags`. Full procedure:
[sop-release.md](sop-release.md).

## Model Tiers

| Agent Type | Model | Examples |
|-----------|-------|---------|
| Coordination and complex decisions | opus | orchestrator (`high`), debugger (`xhigh`), security-auditor |
| Bounded implementation and tests | sonnet | backend-specialist, frontend-specialist, test-engineer (`high`) |
| Documentation and analysis | sonnet | documenter, data-analyst |
| Small read-only exploration | haiku | explorer-agent |

Claude can also delegate to the installed Codex plugin when it is enabled and
callable in the current session. Without it, use the native configured agents.
See [Model Compatibility](../reference/model-compatibility.md#conditional-claude-to-codex-delegation).

## Uninstall

```bash
ai-toolkit uninstall            # everything: registered projects, user level, data directory
ai-toolkit uninstall --local    # one project, then unregisters it
```

`uninstall` removes everything the toolkit installed. It lists every component
and asks once before changing anything (`--yes` skips the question).

Order of a global uninstall:
1. **Registered projects.** Each project in `projects.json` that still exists gets the local uninstall below, in its own rollback transaction. A project that cannot be handled safely (for example a symlinked `.claude/`) stops the run before anything changes.
2. **User level:**
   - agent and skill symlinks in `~/.claude/`
   - `~/.claude/rules/ai-toolkit-*.md`, a prefix reserved for the installer. The constitution and the always-on rules live there.
   - toolkit sections of `~/.claude/CLAUDE.md` and `ARCHITECTURE.md`. Your own content and plugin sections stay.
   - the shipped output styles
   - every editor surface the installer writes: Codex, Copilot, Cline, Cursor, Windsurf/Devin, Gemini, Antigravity, Augment, OpenCode, Roo, Aider
   - built-in MCP template servers recorded in `state.json`
   - plugin packs, through the plugin lifecycle's own `remove` for every recorded pack and runtime
   - hooks and MCP servers added with `inject-hook` / `inject-mcp`, matched by the source names in their registries. Their registries live in the data directory, so `remove-hook` / `remove-mcp` could not reach them afterwards. Editor config files keep their other content and are never deleted.
3. **`~/.claude/settings.json`:**
   - Hook entries and the status line are removed when tagged `_source: ai-toolkit`, when they match a toolkit hook signature, or when they run a script from `~/.softspark/ai-toolkit/hooks/`. Claude Code drops the tag when it rewrites the file, so the tag alone is not enough.
   - `outputStyle`, `env.CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`, `skillListingBudgetFraction` and the `skillOverrides` the toolkit recorded are removed only while they still hold the toolkit's value.
   - `enabledPlugins` stays. Removing it would re-enable the Claude app plugin.
4. **`~/.softspark/ai-toolkit/`**, which holds hook scripts, state, the registry, session history, compaction snapshots, stats, the governance log, plugins and `memory.db`:
   - It is first archived to `~/ai-toolkit-backup-<time>.tar.gz` (mode 0600).
   - The archive is re-read and compared with the directory before anything is deleted.
   - This step runs last, so a failure here rolls every other change back.

`uninstall --local` also removes:
- `.softspark-toolkit.lock.json` and `.softspark-toolkit-extends.json`
- the fallback block in `.git/hooks/pre-commit`. The file goes only when nothing else is in it, and a `pre-commit.backup` is then put back in its place. A fallback of an older version that you changed stays.
- the private-names blocks in `.git/hooks/pre-commit` and `pre-push`, the setting `ai-toolkit.privateNames` (in a linked worktree that turns the check off for every worktree) and the copy of the check in the git directory. `uninstall --global` also removes the blocks from the directory of a global `core.hooksPath`.
- `CLAUDE.md` and `.claude/settings.local.json` while they are unchanged from the template. Otherwise only the `@.claude/constitution.md` import is removed, and only when no project-owned constitution text remains.

It then unregisters the project.

Kept on purpose:
- `.softspark-toolkit.json`, your project config
- MCP mirrors of your own `.mcp.json` in editor configs

Editor cleanup is best effort. A surface that cannot be cleaned safely, for example behind a symlinked root, is listed as `WARN` and left in place.
