---
title: "Global Install Model"
category: reference
service: ai-toolkit
tags: [install, global, claude, codex, plugins, local-setup]
version: "3.8.3"
created: "2026-03-26"
last_updated: "2026-12-29"
description: "Reference description of Claude Code global install, Claude app plugin export, project-local editor setup, global Codex plugin layering, and command responsibilities in ai-toolkit."
---

# Global Install Model

## Summary

`ai-toolkit` installs globally into `~/.claude/` by default.

That means one machine-level install provides agents, skills, hooks, constitution, and rule files to every project without committing toolkit boilerplate into each repository.

Language knowledge skills are the one part of the global install that is
scoped by evidence (v4.32.0). Every `<lang>-rules` / `<lang>-patterns` skill is
still symlinked, but `install` and `update` read the languages detected across
the projects registered in `projects.json` and set `skillOverrides: off` in
`~/.claude/settings.json` for the others, so their descriptions stop loading
into every session. The entries the toolkit wrote are listed in `state.json`
under `managed_skill_overrides`; only those are ever removed again (when a
newly registered project brings the language back), a user's own override is
left alone. With no registered project on disk nothing is disabled.
`--language-skills all` restores everything and persists the choice
(`language_skill_scope` in `state.json`); `ai-toolkit doctor` reports the
resulting listing size and zero-use skills.

Other editor targets are opt-in and only use documented file surfaces. Grok
Build keeps Agents Window files under `.cursor` and Terminal UI files under
`.grok`; the existing `cursor` selection installs both adapters. Cursor rules
stay project-local because the global user rules are managed through the
settings UI, not a stable merge-safe file. Codex supports both project and
user installs: project files stay in the repository, while user files use the
active `CODEX_HOME` (default `~/.codex`) and shared user skills use
`$HOME/.agents/skills/`. Experimental plugin packs can add a layer to the same
Codex user surface.

Claude Chat/Desktop/Cowork is a separate runtime. It does not read the
filesystem surfaces under `~/.claude`; it receives ai-toolkit skills, agents,
hooks, and rules through an uploaded plugin plus app-managed global/folder
instructions. Its one file-based surface is `claude_desktop_config.json`, which
the app parses for local MCP servers -- `ai-toolkit mcp install --editor
claude-app --scope global` targets it directly, without a plugin.

## Command Responsibilities

| Command | Target | Purpose |
|---------|--------|---------|
| `ai-toolkit install` | `~/.claude/` | first-time machine setup |
| `ai-toolkit update` | `~/.claude/` | re-apply after package or rule changes |
| `ai-toolkit claude-switch` | `~/.softspark/ai-toolkit/claude-switch.json` and account profile directories | bind Claude Code accounts to project directories; launch with the selected profile |
| `ai-toolkit codex-switch` | `~/.softspark/ai-toolkit/codex-switch.json` and Codex account homes | route Codex CLI accounts and fetch live usage limits |
| `ai-toolkit llm-status` | existing Claude/Codex registries and provider credentials | fetch live limits for every configured account on each invocation |
| `ai-toolkit install --local` | `~/` first, then the current project | Global layer first: the same pass `update` runs, with the recorded global profile or modules and the recorded global editors plus every selected editor that has a global surface, so everything a client can load from `$HOME` is installed once there. Then what only the project can hold: `AGENTS.md`/`CLAUDE.md`, settings, language rules, and per-project editor configs (`--editors all`, or `--editors cursor,aider`; auto-detected from existing project files when omitted). `--no-global` skips the global layer. |
| `ai-toolkit install --local --lang <lang>` | current project | explicit language selection for rules (e.g. `--lang typescript`, `--lang go,python`); auto-detected when omitted |
| `ai-toolkit install --modules <list>` | `~/.claude/` | selective module install (e.g. `--modules core,agents,rules-typescript`) |
| `ai-toolkit update --local` | `~/` first, then the current project | refresh the global layer and the project configs; auto-detects editors from existing files |
| `ai-toolkit update` | `~/`, then every registered project | one global pass, then each registered project with `--no-global` so the global layer is not repeated per project; ends with the projects whose instructions are still only in `CLAUDE.md` (move them with `ai-toolkit adopt-agents-md`; `--json` lists them as `claude_md_instructions`) |
| `ai-toolkit claude-app export` | ZIP + Markdown output | build the uploadable Claude Chat/Cowork plugin and Cowork global instructions; registered rules are included unless `--no-custom-rules` is set |
| `ai-toolkit add-rule` | `~/.softspark/ai-toolkit/rules/` | register a global rule |
| `ai-toolkit remove-rule` | `~/.softspark/ai-toolkit/rules/` | unregister a global rule |
| `ai-toolkit mcp add <name...>` | current project | merge MCP templates into `.mcp.json` |
| `ai-toolkit mcp install --editor <name...>` | editor-native config | render MCP templates into editor-specific config files |
| `ai-toolkit plugin install --editor claude|codex|all <name>` | runtime-native config | install plugin pack for selected runtime(s) |
| `ai-toolkit plugin update --editor claude|codex|all <name>` | runtime-native config | re-apply plugin pack after toolkit updates |
| `ai-toolkit plugin remove --editor claude|codex|all <name>` | runtime-native config | remove plugin pack from selected runtime(s) |

## Install Profiles (v3.0.0)

The `--profile` flag controls how much of each editor's native surface is activated.

| Profile | What runs | Use when |
|---------|-----------|----------|
| `minimal` | Smallest editor surface. Copilot still receives its root instructions, native agents, and self-contained skills; Codex still receives instructions, agents, skills, and native safety hooks. | You want the smallest supported footprint. |
| `standard` (default) | Claude Code + editor rule files. Includes Gemini and Antigravity hooks plus native Copilot instructions, agents, portable skills, and hooks. | Day-to-day installs. Most users. |
| `strict` | Everything in `standard` plus git-hook wiring for commit-time safety checks and the `git-team` common rule (feature branches, PR size, required approval, review SLA). | Tight team with zero tolerance for drift. A solo maintainer releasing straight to `main` wants `standard`, which keeps the solo-safe `git-workflow` core only. |
| `full` | Every native surface across every editor: hooks, sub-agents, custom commands, and skill pointers for Cursor/Grok Build, Windsurf, Gemini, Augment and Antigravity. | You want maximum coverage and understand that each editor will carry generated files under its own layout. |

Codex installs materialize the full skill catalog under `.agents/skills/`
regardless of profile. The legacy `--codex-skills` flag only requests an
explicit second refresh of that same mirror and is no longer required.

## Global Editor Targets

Claude Code's default global install writes these managed surfaces:

- `~/.claude/agents/*.md` — per-file symlinks to toolkit agents.
- `~/.claude/skills/*/` — per-directory symlinks to toolkit skills.
- `~/.claude/settings.json` — merged hook configuration and global settings.
- `~/.claude/ARCHITECTURE.md` — marker-injected architecture reference.
- `~/.claude/rules/ai-toolkit-*.md` — toolkit rules from `app/rules/*.md`, the common rules from `app/rules/common/*.md` (with `paths` frontmatter, filtered by the install profile), and `ai-toolkit-constitution.md`, the safety constitution. An older install wrote `~/.claude/constitution.md`, which nothing imported; `install` strips its toolkit section and deletes the file when nothing else is left.
- `~/.claude/rules/ai-toolkit-registered-*.md` — rules registered with `ai-toolkit add-rule`.
- `~/.claude/CLAUDE.md` — compact index pointing at the managed rule files.

The `ai-toolkit-*` prefix in `~/.claude/rules/` is reserved for installer-managed files. User-authored Claude rules should use another filename prefix, or be registered through `ai-toolkit add-rule` so they are emitted as `ai-toolkit-registered-*.md`.

## Claude Code Account Profiles

`ai-toolkit claude-switch run` selects a Claude Code profile
from the current directory. The `default` profile keeps the existing
`~/.claude/` configuration and login. Named profiles have separate directories
under `~/.softspark/ai-toolkit/claude-profiles/`. Each launch sets
`CLAUDE_CONFIG_DIR` only for a named profile; the original default leaves that
variable unset, preserving Claude's existing default authentication location.

The installer still manages `~/.claude/`. Creating an account profile does not
install toolkit files into it. `ai-toolkit claude-switch add NAME --share-config` can
symlink existing `agents`, `skills`, `rules`, `commands`, `output-styles`,
`CLAUDE.md`, `ARCHITECTURE.md`, and `settings.json` from `~/.claude/`.
These are shared files: editing them through
a profile also changes the default configuration. Credentials, session history,
global Claude state, and plugin directories are not linked. Review shared
settings for environment credentials and account-specific hooks first.

Account tools are available only under `ai-toolkit`; the package installs no
standalone account aliases or shell functions. Plain `claude` and `codex` retain
native behavior. The switch only routes Claude Code CLI launches through its `run` command. Claude Chat/Desktop/Cowork
and IDE sessions retain their own account selection. It does not switch
accounts on a usage limit or guarantee how a provider treats multiple accounts.
See [Claude account profiles](../howto/claude-account-profiles.md) for setup.

`ai-toolkit claude-switch status` fetches live 5-hour
and 7-day limits for every profile using its OAuth credentials. Claude's usage
endpoint is internal and may change. `ai-toolkit llm-status` also queries Codex through
its native app-server. No command stores quota readings or falls back to old
ones after a failed request. The status line does not collect quota snapshots;
the installer needs no usage-reader runtime helper for it. User-customized
status lines remain untouched. Historical quota files are left in place.

## Claude App Target

`~/.claude/` is a Claude Code surface, not a Claude Chat/Cowork surface. Run:

```bash
ai-toolkit claude-app export --verify
```

Upload the ZIP from `Customize > Plugins`, then paste the sibling
`*-global-instructions.md` file into `Settings > Cowork > Global instructions`.
The plugin contains the normal skills and agents, app-relative Cowork hooks,
and an `ai-toolkit-rules` skill generated from common/standalone rules.
Registered rules are embedded in a separate skill by default. Skills work in
Chat and Cowork; hooks and sub-agents are Cowork-only. The app owns its plugin
store, so toolkit updates require re-export and re-upload.

`ai-toolkit install --editors <name>` can write global files only for editors
with documented, file-based config surfaces:

- `windsurf`: `~/.codeium/windsurf/memories/global_rules.md` plus `~/.codeium/windsurf/skills/ai-toolkit-skill-catalogue/SKILL.md` plus `~/.config/devin/AGENTS.md` (Devin CLI global rules — the Desktop `global_rules.md` path is not imported by `read_config_from.windsurf`)
- `gemini`: `~/.gemini/GEMINI.md`; hooks at `~/.gemini/settings.json` (profile ≥ standard); `~/.gemini/commands/`, `~/.gemini/skills/` pointer, and native `~/.gemini/agents/*.md` (profile full)
- `augment`: `~/.augment/rules/ai-toolkit.md`; `~/.augment/agents/`, `~/.augment/commands/`, and hooks in `~/.augment/settings.json` (profile full)
- `cline`: `~/.cline/rules/ai-toolkit-*.md` plus `~/Documents/Cline/Rules/ai-toolkit-*.md` compatibility; profiles `standard`, `strict`, and `full` add the exact eight executable hooks under both `~/.cline/hooks/` and `~/Documents/Cline/Hooks/`; a `~/.cline/skills/ai-toolkit-skill-catalogue/SKILL.md` pointer is used only when Cline cannot discover real Claude skills
- `roo`: `~/.roo/rules/ai-toolkit-*.md` plus `~/.agents/skills/*` (Roo/Zoo native skill discovery; skipped when `codex` is also selected, which fills the same dir)
- `aider`: `~/.aider.conf.yml` plus `~/.aider-ai-toolkit-CONVENTIONS.md` when the YAML file does not already exist
- `codex`: `$CODEX_HOME/AGENTS.md`, `$CODEX_HOME/agents/*.toml`, `$CODEX_HOME/hooks.json`, `$CODEX_HOME/ai-toolkit-hooks/*`, plus `$HOME/.agents/skills/*`; `CODEX_HOME` defaults to `~/.codex`, and `~/AGENTS.md` is not Codex's user-instruction file
- `opencode`: `~/.config/opencode/{AGENTS.md,agents/,commands/,plugins/,opencode.json}`; `profile=full` also copies complete native skills to `~/.config/opencode/skills/<name>/`

Cursor, GitHub Copilot, and Google Antigravity now have partial global support,
scoped to whatever documented HOME file surface each exposes:

- `cursor`: Agents Window `~/.cursor/hooks.json` plus Terminal UI `~/.grok/hooks/ai-toolkit.json`; full profile also writes `~/.grok/agents/` and `~/.grok/skills/`. Cursor rules stay project-local because their only global surface is the Settings UI.
- `copilot`: instructions, native agents, portable skills, and native hooks under `$COPILOT_HOME` when set or `~/.copilot` otherwise. The hook config is `hooks/ai-toolkit.json`; its self-contained runtime is `hooks/ai-toolkit/copilot_hook.py`. VS Code and GitHub.com still use repo `.github/` files, which local install emits.
- `antigravity`: current canonical skill pointers at `~/.gemini/antigravity-cli/skills/` for CLI and `~/.gemini/config/skills/` for the IDE/shared product; native hooks at `~/.gemini/config/hooks.json` for standard/strict/full; native agents at `~/.gemini/config/agents/` for full. The global hook-runtime copy also installs the audited Claude bridge and read-only capability detector under `~/.softspark/ai-toolkit/scripts/`. Only workspace `.agent/skills/` is legacy. Antigravity rules stay project-local; its always-on global rule is the shared `~/.gemini/GEMINI.md`. Registered MCP rules reach it only when Gemini CLI or Antigravity has the server configured. Native plugins are opt-in exports installed manually under `~/.gemini/antigravity-cli/plugins/<name>/` for CLI or `~/.gemini/config/plugins/<name>/` for the IDE/shared product.

Their global MCP support, where available, is handled by `ai-toolkit mcp
install`, not by the rule installer.

## Why global install is the default

- less setup friction,
- no repeated per-project install step,
- easier machine-level upgrades,
- correct alignment with Claude Code user-level paths.

## What remains project-local

These files still stay local to a repository as part of the core install model:
- `CLAUDE.md`, as an `@AGENTS.md` import section next to the project's own Claude-only content
- `AGENTS.md`, from the project template only when the project has no instructions yet; afterwards it is project-owned and never written (see [Project Instructions](#project-instructions-agentsmd))
- `.claude/settings.local.json`
- `.mcp.json`
- `.cursor/mcp.json`
- `.roo/mcp.json`
- `.github/mcp.json`
- `.claude/constitution.md`, only for project-owned text (extends amendments, Article VIII+) or when no global install exists
- project `.agents/rules/*.md`
- project `.agents/skills/*`
- project `.codex/hooks.json`
- project `.codex/hooks/*`
- project `.codex/agents/*.toml`
- project `.codex/config.toml` when Codex MCP servers are selected
- `.github/copilot-instructions.md`
- `.github/instructions/ai-toolkit-*.instructions.md`
- `.github/prompts/ai-toolkit-*.prompt.md`
- `.github/agents/ai-toolkit-*.agent.md`
- `.github/skills/ai-toolkit-*/SKILL.md` plus required assets and helper scripts
- `.github/hooks/ai-toolkit.json` plus `.github/hooks/ai-toolkit/copilot_hook.py` (profile ≥ `standard`)
- `.cline/rules/ai-toolkit-*.md` plus `.clinerules/ai-toolkit-*.md` compatibility
- `.cline/hooks/<Event>` plus `.clinerules/hooks/<Event>` compatibility for Cline profiles `standard`, `strict`, and `full`
- `.clinerules/workflows/ai-toolkit-*.md`
- `.roomodes`
- `.aider.conf.yml` is created on first install. Local install, update and reset
  preserve existing YAML, including model choices edited in a generated file.
  Uninstall removes an unchanged template. It retains files edited after
  installation and older configurations whose original contents cannot be verified.
- `.augment/rules/ai-toolkit-*.md`
- `.agents/rules/*.md` and `.agents/workflows/*.md` (Google Antigravity; singular `.agent/` still read as fallback)
- `.git/hooks/pre-commit` (fallback)
- a marked private-names block in `.git/hooks/pre-commit` and `pre-push`, only in ai-toolkit itself. Other projects turn it on with `ai-toolkit private-names install` ([Private Names Check](private-names.md))
- project-specific documentation or safety overlays

Whatever applies to every project is installed once, at user level, and never copied into a project. Claude Code loads `~/.claude/rules/` in every project and also loads `.claude/rules/` from parent directories, so a project copy of a common rule or of the constitution loaded twice, and once more for every registered parent directory, such as a workspace folder installed with `--local` above its projects. `install --local` therefore writes `.claude/rules/ai-toolkit-*.md` only for a common rule the global install does not provide (every one without a global install; `git-team` for a `strict` project under a `standard` global install), and `.claude/constitution.md` only for project-owned amendments or without a global install. It removes the managed copies an older install left, and the `@.claude/constitution.md` import from `CLAUDE.md` once nothing is left to import. The decision is made from the files present in `~/.claude/rules/`, so the next `update` converges every registered project. See [Language Rules](language-rules.md).

## Project Instructions (AGENTS.md)

A project's instructions live in one project-owned, committed `AGENTS.md`.
Codex, Copilot, OpenCode, Gemini CLI and Antigravity read it natively; Claude
Code reads it through the `@AGENTS.md` import section that `install --local`
keeps at the top of `CLAUDE.md` (Claude reads `AGENTS.md` on its own only when
no `CLAUDE.md` exists in the directory or above it, and `InstructionsLoaded`
hooks fire only for imported files). Toolkit rules never go into the project's
`AGENTS.md`; each agent gets them from its own surface: `.claude/` and
`~/.claude/rules/`, `.agents/rules/`, `.github/copilot-instructions.md`,
`$CODEX_HOME/AGENTS.md`, `~/.config/opencode/AGENTS.md`. Toolkit sections an
older release injected into a project `AGENTS.md` are removed on install after a
backup to `~/.softspark/ai-toolkit/backups/`; a file that held nothing else is
deleted. `AGENTS.md` alone is no longer an editor-detection marker.

`ai-toolkit adopt-agents-md [dir] [--dry-run]` migrates an existing project:
it moves the project's own text from `CLAUDE.md` into `AGENTS.md`, keeps the
toolkit sections and constitution import in `CLAUDE.md` below the new import,
and removes an `AGENTS.md` entry from `.gitignore`, backing every file up first.
`install --local` points at it instead of creating an `AGENTS.md` template next
to a `CLAUDE.md` that still holds the instructions.

Nothing may truncate the file: Antigravity cuts any rule file above 24,000
bytes, so `install --local`, `adopt-agents-md` and `doctor` warn above that size.
Codex stops reading `$CODEX_HOME/AGENTS.md` plus the project chain at
`project_doc_max_bytes` (32 KiB by default), so `install --editors codex` sets
it to 65,536 in `$CODEX_HOME/config.toml` unless a larger value is already set,
and `doctor` warns when the two files exceed the configured value.

Claude Code hooks do **not** live in project-local settings. They are merged only into global `~/.claude/settings.json`. Editor-native generators may emit project-local hook files when that editor documents them; Copilot uses `.github/hooks/*.json` and Codex uses `.codex/hooks.json`.

## Copilot Install Behavior

`ai-toolkit install --local --editors copilot` always emits
`.github/copilot-instructions.md`, native `.github/agents`, and portable,
self-contained `.github/skills`. Profiles `standard`, `strict`, and `full`
add scoped `.github/instructions`, `.github/prompts`, and native version-1
`.github/hooks`. Profile `minimal` omits those three additional directories.
When an existing project moves from `standard`, `strict`, or `full` to
`minimal`, the installer removes only marked or byte-exact historical ai-toolkit
instructions, prompts, and hooks. Unmanaged project files remain in place.

Global install emits personal instructions, scoped instructions, agents, and
skills under the active Copilot config root; profile `standard` and above adds
hooks. Personal prompt files are not a documented Copilot CLI user surface and
are not generated. `COPILOT_HOME` replaces `~/.copilot` for every generated
Copilot surface, including `mcp-config.json`. Existing user files and user-added
skill assets are preserved; reserved managed-path collisions and symlinked
config roots are rejected instead of overwritten.

Codex hook bundles are self-contained. Project `.codex/hooks.json` commands
reference executable assets in `.codex/hooks/`; user `$CODEX_HOME/hooks.json`
commands reference `$CODEX_HOME/ai-toolkit-hooks/`. Neither bundle depends on
Claude's shared `~/.softspark/ai-toolkit/hooks/` installation.

## Codex Local Install Behavior

`ai-toolkit install --local --editors codex` creates the following; toolkit
rules reach Codex through `$CODEX_HOME/AGENTS.md` from the global install, and
the install prints a note when that file has none:

- `.agents/skills/*`
- `.codex/hooks.json`
- `.codex/hooks/*`
- `.codex/agents/*.toml`
- `.codex/config.toml` when project MCP servers are selected

Native Codex-compatible skills are linked directly. Claude-oriented skills that
depend on `Agent`, `Team*`, or `Task*` primitives are translated into generated
Codex wrappers so the project still receives the full skill catalog.

## Codex Global Plugin Layer

`ai-toolkit plugin install --editor codex <pack>` additionally targets:

- `$CODEX_HOME/AGENTS.md` (pack rules are marker-injected here)
- `$HOME/.agents/skills/*`
- `$CODEX_HOME/hooks.json`
- `$CODEX_HOME/ai-toolkit-hooks/plugin-<pack>-*`

This is an explicit, opt-in layer on top of the normal Codex user install.
Runtime state is tracked in
`~/.softspark/ai-toolkit/plugins.json` per target (`claude`, `codex`).

## MCP Local Sync Behavior

If `.mcp.json` exists in the current project, `ai-toolkit install --local` mirrors its `mcpServers` block into:
- `.claude/settings.local.json`
- `.cursor/mcp.json` when `--editors cursor` is selected
- `.github/mcp.json` when `--editors copilot` is selected
- `.roo/mcp.json` when `--editors roo` is selected
- `.codex/config.toml` when `--editors codex` is selected

Global-only editor MCP configs are not written during `install --local`. Use `ai-toolkit mcp install --editor <name...>` for those targets.

## Related Documents

- `kb/reference/distribution-model.md`
- `kb/reference/merge-friendly-install-model.md`
- `kb/reference/codex-cli-compatibility.md`
- `kb/reference/copilot-compatibility.md`
- `kb/reference/mcp-editor-compatibility.md`
