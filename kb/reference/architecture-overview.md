---
title: "AI Toolkit - Architecture Overview"
category: reference
service: ai-toolkit
tags: [architecture, overview, design, structure]
version: "1.16.2"
created: "2026-03-23"
last_updated: "2026-12-29"
description: "Architecture of ai-toolkit: install ownership, runtime adapters, skill tiers, and project integration."
---

# AI Toolkit Architecture

## Purpose

Shared, project-agnostic AI development toolkit for Claude Code, Claude Chat/Cowork, and compatible assistants. Provides agents, skills, lifecycle hooks, persona presets, and runtime-specific plugin packaging.

## Design Principles

1. **Global install** — one `~/.claude/` install works for all projects; no per-project setup beyond `init`
2. **Merge-friendly** — per-file symlinks, JSON merge, marker injection; user content never overwritten
3. **Composable** — agents reference skills; skills invoke agents; hooks validate all work
4. **Multi-language** — hooks and skills support Python, TypeScript, PHP, Dart, Go
5. **Cost-optimized** — simpler agents run on `sonnet`, complex reasoning on `opus`

Delegated task readiness is distinct from a live process. Claude teammates
start at the trusted repository root, expose startup consent through their
panel/pane, and use native shutdown after reporting. The diagnostic procedure
is [Claude teammate startup](../troubleshooting/claude-teammate-startup.md).
MCP refresh preserves omitted local Codex tool policies only for an unchanged
connection; a different transport or authentication context does not inherit trust.
Claude can also supervise bounded external executors. Codex remains an Agent
plugin route; Antigravity runs through the installed stdlib bridge and the
unmodified headless CLI. External results are untrusted data and never count as
completion until the supervisor checks their status, diff and verification.

## Directory Structure

```
ai-toolkit/
  bin/
    ai-toolkit.js        # CLI entry point (install, init, add-rule, ...)
  app/                       # All toolkit components
    agents/                  # Agent definitions (.md + YAML frontmatter)
    skills/                  # skills: task, hybrid, knowledge
    rules/                   # Source rules synced into Claude/editor rule files
    claude-app/              # Generated app-only rules skill, hooks, instructions
    hooks/                   # Hook scripts (copied to ~/.softspark/ai-toolkit/hooks/)
    hooks.json               # Hook definitions (merged into ~/.claude/settings.json)
    constitution.md          # Immutable safety rules, 7 articles (-> ~/.claude/rules/ai-toolkit-constitution.md)
    ARCHITECTURE.md          # System architecture reference (marker-injected)
    AGENTS.md.template       # Template for a new project's AGENTS.md (CLAUDE.md imports it)
    settings.local.json.template
    .claude-plugin/
      plugin.json            # Official plugin manifest
    plugins/                 # Experimental opt-in plugin packs + optional modules
  scripts/                   # All scripts
    install.py               # Global installer → ~/.claude/ (--local for project-local setup)
    uninstall.py             # Removes everything installed; archives ~/.softspark/ai-toolkit first
    inject_rule_cli.py       # Injects a rule into CLAUDE.md (delegates to inject_section_cli.py)
    inject_section_cli.py    # Marker-based content injection (canonical implementation)
    _common.py               # Shared helper for generators (frontmatter, agents/skills emission)
    merge-hooks.py           # JSON merge for hooks into settings.json (inject/strip modes)
    antigravity_harness.py   # Audited Claude task bridge to unmodified agy headless runtime
    claude_antigravity_capability.py # Read-only SessionStart bridge candidate hint
    validate.py              # Toolkit integrity check (+ skill body budget, script-invocation gate)
    surface_manifest.py      # Public-surface snapshot vs app/surface.json; removals fail the build
    check_split.py           # Split gate: proves a SKILL.md -> reference/ refactor lost nothing
    sync_badges.py           # Derives README count badges from the tree (runs inside generate:all)
    evaluate_skills.py       # Skill quality report
    generate_agents_md.py    # Prints the shared instruction core (ai-toolkit agents-md, global Codex/OpenCode files)
    generate_cursor_rules.py # Generates .cursorrules (sources _common.py)
    generate_grok_hooks.py # Generates fail-closed Grok Build Terminal UI hooks
    generate_grok_agents.py # Generates native .grok/agents without model overrides
    generate_grok_skills.py # Generates the .grok skill catalogue pointer
    generate_windsurf.py     # Generates .windsurfrules (sources _common.py)
    generate_copilot.py      # Generates Copilot instructions, agents, and portable skills
    generate_copilot_hooks.py # Generates native Copilot hooks + self-contained runtime
    generate_gemini.py       # Generates GEMINI.md (sources _common.py)
    generate_gemini_agents.py # Generates native .gemini/agents/*.md definitions
    generate_cline.py        # Generates legacy .clinerules (sources _common.py)
    generate_cline_rules.py  # Dual-emits .cline/rules + .clinerules compatibility
    generate_cline_hooks.py  # Dual-emits .cline/hooks + .clinerules/hooks
    generate_roo_modes.py    # Generates .roomodes
    generate_aider_conf.py   # Generates .aider.conf.yml
    generate_llms_txt.py     # Generates llms.txt
    install_git_hooks.py     # Installs fallback pre-commit hook; in this repo also a pre-push check
    check_private_names.py   # Refuses names from .private-names (repo only, not shipped)
    plugin.py                # Plugin pack management (install, remove, list, status)
    claude_app.py            # Claude Chat/Desktop/Cowork plugin export + validation
    benchmark_ecosystem.py   # Generates ecosystem benchmark snapshot
    harvest_ecosystem.py     # Writes machine-readable ecosystem harvest JSON
    compile_slm.py           # Compiles toolkit into minimal SLM system prompt (2K-16K tokens)
  tests/                     # Bats test suite
  benchmarks/                # Benchmark tasks + results
  kb/                        # Knowledge base
    reference/               # Catalogs, architecture, usage guides
    procedures/              # SOPs (install, maintenance)
    reference/               # architecture, operating models, and usage guides
```

## Install Model

All components use merge-friendly strategies — user content is never overwritten.

```
Machine (global)                              Project (local)
──────────────────────────────────────────    ──────────────────────────────────────
~/.claude/                                    ~/.softspark/ai-toolkit/
  agents/*.md    → per-file symlinks             rules/     ← registered rules
  skills/*/      → per-dir symlinks              hooks/     ← hook scripts (copied)
  settings.json  ← hooks merged here
  ARCHITECTURE.md ← marker injection            my-project/
  CLAUDE.md       ← compact rule index            CLAUDE.md            ← project index
  rules/*.md      ← Claude user-level rules:      .claude/
    toolkit, common (paths-scoped),                 settings.local.json  ← MCP, perms
    constitution                                    rules/ai-toolkit-*.md ← only rules the
                                                      global install lacks
```

Claude Code loads `~/.claude/rules/` in every project and `.claude/rules/` from parent directories too, so a rule or the constitution that applies everywhere lives only at user level; a project copy would load it twice.

| Component | Strategy | Collision handling |
|-----------|----------|-------------------|
| `agents/*.md` | Per-file symlinks | User file with same name wins (toolkit skipped) |
| `skills/*/` | Per-directory symlinks | User dir with same name wins (toolkit skipped) |
| `settings.json` hooks | JSON merge via `merge-hooks.py` | User hooks + settings preserved, toolkit entries tagged with `_source` |
| `rules/ai-toolkit-*.md` | Managed files, including `ai-toolkit-constitution.md` | The `ai-toolkit-*` prefix is reserved; any other filename is the user's |
| `ARCHITECTURE.md` | Marker injection via `inject_section_cli.py` | User content outside `<!-- TOOLKIT:* -->` markers untouched |
| `CLAUDE.md` | Marker injection via `inject_rule_cli.py` | Same as above |

**`ai-toolkit install`** — run once per machine, merges toolkit into `~/.claude/`. Auto-upgrades old whole-directory symlinks.

**`ai-toolkit update`** — re-apply after `npm install -g @softspark/ai-toolkit@latest` or after `add-rule` / `remove-rule`. Same as `install` but semantically correct for update flows.

**`ai-toolkit install --local`** — run per project. Always installs Claude Code configs (CLAUDE.md, settings.local.json, the language rules index); common rules and the constitution only when the global install does not provide them. Editor configs are opt-in via `--editors`:
- `--editors all` — install all 11 editors (Cursor/Grok Build, Windsurf, Cline, Roo, Aider, Augment, Copilot, Antigravity, Codex, Gemini, opencode)
- `--editors cursor,aider` — install only selected editors
- (no flag) — auto-detect from existing project files; `update --local` picks up whatever editors already have configs

Each editor gets its documented directory-based format. The project's own
instructions live in a project-owned `AGENTS.md` that `CLAUDE.md` imports;
toolkit rules never go into it. Copilot receives
`.github/copilot-instructions.md`, native `.github/agents`, and
self-contained `.github/skills` in every profile. Profile `standard` and above
also emits `.github/instructions`, `.github/prompts`, and native
`.github/hooks`. The user target writes the supported personal surfaces below
`$COPILOT_HOME` (default `~/.copilot`) and does not generate prompt files there.
Full-profile installs also emit native skill pointer catalogues for Cursor's
Agents Window, Grok Build Terminal UI, Windsurf, and Cline. The `cursor`
selection keeps `.cursor/*` and `.grok/*` adapters separate. Cline rules
dual-emit to `.cline/rules/` and `.clinerules/`;
profiles `standard`, `strict`, and `full` add executable hooks under both
`.cline/hooks/<Event>` and `.clinerules/hooks/<Event>`. Gemini receives
commands, a skill pointer, and native
`.gemini/agents/*.md` definitions. Codex local install generates
`.agents/skills/*`, `.codex/agents/*.toml`, `.codex/hooks.json`, and
self-contained `.codex/hooks/*`. Global Codex install writes its user-owned
surfaces below `$CODEX_HOME` (default `~/.codex`) while user skills remain in
the documented shared `$HOME/.agents/skills/` directory. Experimental plugin
packs can layer their rules, skills, and hooks onto that Codex user target.

Gemini advisory hook output is converted to native JSON. Its completion hook
saves session metadata and selected checkpoint fields. Devin prompt/edit hooks emit
event-labelled JSON context. Codex refresh preserves both model-request diagnostic
events. OpenCode's generated plugin supports V2 and V1 1.18.29+ through one
default export. Claude safety guards use `onFailure: block` on clients 2.1.295+.

Claude Chat/Desktop/Cowork is deliberately outside `--editors`: the app does not scan filesystem configuration under `~/.claude`. `ai-toolkit claude-app export` creates a self-contained plugin ZIP with skills, agents, Cowork hooks, app-native rules, and bundled hook dependencies. It also emits the compact text that users paste into Cowork global instructions. Updating requires re-export and re-upload because the app owns its plugin store.

If a project already has `.mcp.json`, local install mirrors its `mcpServers`
entries into `.claude/settings.local.json` plus any selected editors with
project-scoped native MCP files: `.cursor/mcp.json`, `.github/mcp.json`,
`.roo/mcp.json`, and `.codex/config.toml`.

## CLI Commands

| Command | Target | What it does |
|---------|--------|-------------|
| `install` | `~/.claude/` | First-time: per-file symlinks + JSON merge + marker injection + rules |
| `install --local` | `./` | Claude Code configs + editors via `--editors` (auto-detect or explicit) |
| `claude-app export` | output ZIP + Markdown | Uploadable Claude Chat/Cowork plugin and global instructions |
| `update` | `~/.claude/` | Re-apply after npm update or after add-rule/remove-rule |
| `update --local` | `./` | Re-apply + refresh project-local configs |
| `uninstall` | registered projects, `~/.claude/`, editors, `~/.softspark/ai-toolkit/` | Removes everything installed; archives the data directory first (user content in shared files preserved) |
| `add-rule <file>` | `~/.softspark/ai-toolkit/rules/` | Register rule — auto-applied on every `update` |
| `remove-rule <name>` | `~/.softspark/ai-toolkit/rules/` + `~/.claude/rules/` | Unregister rule and remove generated Claude rule file |
| `mcp add <name...>` | `./.mcp.json` | Merge canonical MCP template(s) into project config |
| `mcp install --editor <name...>` | native editor config | Render MCP template(s) into editor-native config files |
| `validate` | toolkit | Integrity check |
| `doctor` | toolkit | Install health, hooks, benchmark freshness, and artifact drift diagnostics |
| `benchmark-ecosystem` | toolkit | Benchmark snapshot for official Claude Code and external ecosystem repos |
| `evaluate` | toolkit | Skill quality report |
| `cursor-rules` | `./` | Generates `.cursorrules` (legacy) |
| `cursor-mdc` | `./` | Generates `.cursor/rules/*.mdc` (recommended) |
| `windsurf-rules` | `./` | Generates `.windsurfrules` (legacy) |
| `windsurf-dir-rules` | `./` | Generates `.devin/rules/*.md` + `.windsurf/rules/*.md` (dual-emit) |
| `copilot-instructions` | `./` | Generates `.github/copilot-instructions.md` |
| `gemini-md` | `./` | Generates `GEMINI.md` |
| `cline-rules` | `./` | Generates `.clinerules` (legacy) |
| `cline-dir-rules` | `./` | Generates `.cline/rules/*.md` plus `.clinerules/*.md` compatibility |
| `cline-hooks` | `./` | Generates eight executable files under `.cline/hooks/` and `.clinerules/hooks/` |
| `roo-modes` | `./` | Generates `.roomodes` |
| `roo-dir-rules` | `./` | Generates `.roo/rules/*.md` |
| `aider-conf` | `./` | Creates `.aider.conf.yml` on first use and preserves existing settings |
| `conventions-md` | `./` | Generates `CONVENTIONS.md` (Aider auto-loaded) |
| `augment-dir-rules` | `./` | Generates `.augment/rules/ai-toolkit-*.md` |
| `antigravity-rules` | `./` | Generates `.agents/rules/` + `.agents/workflows/` |
| `codex-md` | `./` | Generates Codex-facing `AGENTS.md` (refuses to overwrite a project's own `AGENTS.md`) |
| `adopt-agents-md` | `./` | Moves `CLAUDE.md` project instructions into `AGENTS.md` and imports it |
| `codex-hooks` | `./` | Generates `.codex/hooks.json` |
| `agents-md` | toolkit | Regenerates `AGENTS.md` |
| `llms-txt` | `./` | Generates `llms.txt` |
| `generate-all` | `./` | Generates all platform configs at once |

## Skill Tiers

Three tiers determine how to approach a task:

| Tier | Skills | When to use |
|------|--------|-------------|
| **1 — Quick single-agent** | `/debug`, `/review`, `/refactor`, `/analyze`, `/docs`, `/plan`, `/explain` | One concern, one file area, fast |
| **2 — Multi-agent workflow** | `/workflow <type>` | Cross-cutting task with a known pattern |
| **3 — Custom parallelism** | `/orchestrate`, `/swarm` | No predefined workflow matches |

### `/workflow` types (16)

| Type | Use case |
|------|----------|
| `feature-development` | New feature, full stack |
| `backend-feature` | Backend only: API + logic + tests |
| `frontend-feature` | UI component + state + tests |
| `api-design` | New API endpoint design → implement → document |
| `database-evolution` | Schema change + migration + code update |
| `test-coverage` | Boost test coverage for a module |
| `security-audit` | Multi-vector security assessment; explicit request only, plan and cost approved first, each finding checked by a second agent |
| `codebase-onboarding` | Understand unfamiliar codebase (read-only) |
| `spike` | Time-boxed technical research → architecture note |
| `debugging` | Bug spanning multiple layers |
| `incident-response` | Production down |
| `performance-optimization` | Degradation >50% |
| `infrastructure-change` | Docker, CI/CD, infra |
| `application-deploy` | Deploy |
| `proactive-troubleshooting` | Warning / trend |
| `autonomous-development` | Route to `/autonomous-dev` for resumable task-to-PR delivery |

## Skill Classification

`autonomous-dev` composes existing skills into a resumable task-to-PR process.
Its SQLite helper stores per-session ownership, attempt history and hashed
source/plan/report evidence outside the target repository. `prepare-test-env`
supplies the shared QA environment contract. The active agent host executes
project commands and tracker operations; the helpers do not launch an LLM or
provide background execution. See [the usage guide](../howto/autonomous-development.md).

| Type | Field | Invocation | Count |
|------|-------|-----------|-------|
| Task | `disable-model-invocation: true` | User via `/skill` only | 32 |
| Hybrid | (neither) | User via `/skill` + agent knowledge | 34 |
| Knowledge | `user-invocable: false` | Claude auto-loads | 52 |

## Multi-Agent Execution

Skills that spawn real parallel agents use:
- `agent: <name>` — delegates to a specialized agent persona
- `context: fork` — runs in isolated forked context
- `Agent` tool — spawns subagents in parallel within the agent's response

`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` must be set for Agent Teams (tmux-based) support.

### Codex Translation Layer

Codex does not expose Claude's `Agent`, `Team*`, and `Task*` primitives with the
same runtime semantics. To keep the skill catalog aligned, local Codex install
uses a translation layer:

- native Codex-compatible skills are linked directly
- Claude-only orchestration skills are emitted as generated wrappers
- wrapper guidance maps delegation to `spawn_agent`, `send_input`, `wait_agent`, `close_agent`, and `update_plan`

Codex therefore receives the full skill catalog, but not the full Claude hook
surface or tmux-backed Agent Teams lifecycle. Plugin packs reuse the same
translation and hook-compatibility model when targeting the global Codex layer.

See `kb/reference/codex-cli-compatibility.md` for the detailed mapping.

## MCP Rendering Layer

`.mcp.json` is the canonical project-level template format. ai-toolkit can render that configuration into editor-native MCP files through `scripts/mcp_editors.py`.

Current native adapters:
- Claude Code: `.claude/settings.local.json` and `~/.claude/settings.json`
- Cursor: `.cursor/mcp.json` and `~/.cursor/mcp.json`
- GitHub Copilot: `.github/mcp.json` and `$COPILOT_HOME/mcp-config.json` (default `~/.copilot/mcp-config.json`)
- Gemini CLI: `.gemini/settings.json` and `~/.gemini/settings.json`
- Windsurf: `~/.codeium/windsurf/mcp_config.json`
- Cline: `~/.cline/data/settings/cline_mcp_settings.json`
- Augment: `~/.augment/settings.json`
- Codex CLI: `.codex/config.toml` and `$CODEX_HOME/config.toml` (default `~/.codex/config.toml`)

See `kb/reference/mcp-editor-compatibility.md` for the support matrix and scope rules.

## Quality Guardrails

### Anti-Rationalization Tables
15 core skills include `## Common Rationalizations` tables — domain-specific excuses with rebuttals that prevent agent drift. Skills: `/review`, `/debug`, `/refactor`, `/tdd`, `/plan`, `/docs`, `/analyze`, `security-patterns`, `testing-patterns`, `api-patterns`, `ci-cd-patterns`, `clean-code`, `performance-profiling`, `git-mastery`, `database-patterns`.

### Confidence Scoring & LLM-as-Judge (`/review`)
Review findings include per-issue confidence scores (1-10) and severity tiers (critical/major/minor/nit). A self-evaluation pass after review checks for anchoring bias, assumption vs verification, and calibrates confidence.

### Agent Verification Checklists
10 agents have `## Verification Checklist` — domain-specific exit criteria: `code-reviewer`, `test-engineer`, `security-auditor`, `debugger`, `backend-specialist`, `frontend-specialist`, `database-architect`, `performance-optimizer`, `devops-implementer`, `documenter`.

### Skill Reference Routing
7 core skills include `## Related Skills` suggesting follow-up skills: `/review`, `/debug`, `/plan`, `/refactor`, `/tdd`, `/docs`, `/analyze`.

### Intent Capture Interview (`/onboard`)
Step 0 interview — 5 questions to capture undocumented project intent before setup.

## Component Relationships

```
Skills (/review, /deploy, /debug, ...)
    │
    ▼
Agents (code-reviewer, debugger, devops-implementer, ...)
    │
    ├── load: knowledge skills (clean-code, typescript-patterns, ...)
    │
    ├── validated by: hooks in settings.json (SessionStart, PreToolUse, UserPromptSubmit, PostToolUse, Stop, TaskCompleted, TeammateIdle, SubagentStart, SubagentStop, PreCompact, SessionEnd)
    │
    └── constrained by: constitution.md (7 safety articles)
```

## Quality Hooks

29 entries across 15 lifecycle events. See [hooks-catalog.md](hooks-catalog.md) for full details.

| Hook | Trigger | Script | Action |
|------|---------|--------|--------|
| SessionStart | Session start + compact | `session-start.sh` | MANDATORY rules reminder + session context + instincts |
| SessionStart | Session start | `mcp-health.sh` | Check MCP runtime availability |
| Notification | Claude waiting for input | *(inline)* | macOS desktop notification |
| PreSkillShellCommand | Before an injected skill command | `guard-destructive.sh` | Block destructive inline shell with fail-closed handling |
| PreToolUse | Before Bash | `guard-destructive.sh` | Block destructive commands; apply the project's `.claude/guards.json` rules |
| PreToolUse | Before file ops (Bash, Read, Edit, Write, MultiEdit, Glob, Grep, NotebookEdit, mcp\_filesystem) | `guard-path.sh` | Block wrong-user path hallucination; apply the project's path rules |
| PreToolUse | Before Edit/Write/MultiEdit and writing MCP tools | `guard-config.sh` | Always block protected config edits and `.ai-toolkit/config.json`; remove the hook deliberately when a change is authorized |
| PreToolUse | Before Bash (git commit) | `commit-quality.sh` | Advisory Conventional Commits format check |
| UserPromptSubmit | Before user prompt execution | `user-prompt-submit.sh` | Ask for a KB search when the prompt needs one |
| UserPromptSubmit | Before user prompt execution | `track-usage.sh` | Record skill invocations to stats.json |
| PostToolUse | After edit/write tools | `post-tool-use.sh` | Lightweight validation reminders |
| PostToolUse | After any tool | `governance-capture.sh` | Log security-sensitive operations |
| Stop | After response | `save-session.sh` | Persist session context |
| Stop | Before final stop | `quality-gate.sh` | Block final response on lint/type errors; delegate advisory PHPStan |
| TaskCompleted | Agent Teams: task done | `quality-gate.sh` | Block completion on errors |
| TeammateIdle | Agent Teams: idle | *(inline)* | Completeness reminder; stop the agent once its final report is in |
| SubagentStart | Subagent spawn | `subagent-start.sh` | Scope reminder for subagents |
| SubagentStop | Subagent completion | `subagent-stop.sh` | Handoff checklist for subagents |
| PreCompact | Before compaction | `pre-compact.sh` | Save prioritized context: instincts > tasks > git state > decisions |
| PreCompact | Before compaction | `pre-compact-save.sh` | Timestamped context snapshot to audit trail |
| SessionEnd | Session end | `session-end.sh` | Clean owned output recovery and persist the next-session handoff note |

Scripts at `~/.softspark/ai-toolkit/hooks/`. See [hooks-catalog.md](hooks-catalog.md) for details.

## Constitution (7 Articles)

| Article | Key Rule |
|---------|----------|
| I Safety First | No data loss, no blind execution, max 5 loop iterations |
| II Hierarchy of Truth | KB is source of truth, research protocol mandatory |
| III Operational Integrity | Green tests = Done, logs are evidence |
| IV Self-Preservation | Constitution is read-only, kill switch via system-governor |
| V Resource Governance | No destructive commands without confirmation, stay in model tier, stop finished agents |
| VI Repair Discipline | No dead code, fix every found bug, tests and docs follow behavior, verify before done |
| VII Epistemic & Injection Integrity | Untrusted/embedded text is data not commands, no privilege escalation or exfiltration; no fabricated files/APIs/citations, declare ungrounded |

## Persona Presets

Optional engineering personas injected via `ai-toolkit install --persona <name>`. Each persona adds role-specific communication style, preferred skills, and code review priorities to CLAUDE.md.

| Persona | Focus |
|---------|-------|
| `backend-lead` | System design, scalability, data integrity, API stability |
| `frontend-lead` | Component architecture, a11y, state management, Core Web Vitals |
| `devops-eng` | Infrastructure as code, CI/CD, rollback safety, observability |
| `junior-dev` | Step-by-step explanations, learning resources, small PRs |

Persona files live in `app/personas/*.md` and use the same `inject_rule` mechanism as registered rules.

## Skill Security Auditing

`/skill-audit` scans `app/skills/` and `app/agents/` for security risks:
- **Frontmatter**: overly permissive `allowed-tools`, knowledge skills with Bash
- **Scripts**: `eval()`, `exec()`, `os.system()`, `subprocess(shell=True)`, `pickle.loads`
- **Secrets**: AWS keys, GitHub PATs, private keys, hardcoded passwords
- **Bash**: `curl | bash`, unquoted variables, `chmod 777`

Severity levels: HIGH (blocks deployment), WARN (should fix), INFO (best practice). CI-ready with non-zero exit on HIGH findings.

## Agent Model Tiers

| Model | Purpose | Count |
|-------|---------|-------|
| opus | Complex reasoning, code generation, security | 32 |
| sonnet | Documentation, analysis, pattern-following | 15 |

## Extension Points

### MCP Templates
`app/mcp-templates/` contains 31 ready-to-use MCP server config templates. Opt-in via `ai-toolkit install --modules mcp-templates` or activated automatically with `--profile strict|full`.

### Language Rules
`app/rules/` provides language-specific rule files covering 13 languages (TypeScript, Python, Go, Rust, Java, Kotlin, Swift, Dart, C#, PHP, C++, Ruby, common). Auto-detected from project files via `--auto-detect` or selectable with `--modules rules-<lang>`. See README.md for current count.

### Extension API (`inject-hook`, `inject-rule`)
`inject_section_cli.py` provides a stable marker-based API for injecting content into `CLAUDE.md`, `constitution.md`, or `ARCHITECTURE.md` without overwriting user content. `inject_hook_cli.py` injects hooks into `settings.json` with `_source` tags — supports both local files and HTTPS URLs (cached in `~/.softspark/ai-toolkit/hooks/external/`, auto-refreshed on `update`).

### Manifest Install (`--modules`, `--auto-detect`)
`manifest.json` defines all installable components as named modules. Install individual modules with `ai-toolkit install --modules <name>` or enable auto-detection to select language rules based on files found in the project.
