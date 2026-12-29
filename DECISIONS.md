<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu) -->

# Decisions

Why things are the way they are. One entry per decision that a future reader would
otherwise have to reverse-engineer from a diff.

`CHANGELOG.md` says what shipped. This says why, and what was rejected.

---

## Project settings: a closed list, an exact pin, a separate file (2026-12-29)

Projects kept their own copies of the same gates because a threshold could not be
changed from outside. `.ai-toolkit/config.json` now overrides single values.

- **A separate file, not a section in `.softspark-toolkit.json`.** Released versions
  reject unknown keys there, so a new section would break `install --local` for
  everyone who has not upgraded. They ignore a new file.
- **An exact version, not a range.** The same gate then gives the same result on
  every machine and in CI. The cost: one machine has one global toolkit, so all its
  projects pin the same version. Rejected: several versions side by side, which needs
  another way to install hooks and skills.
- **A closed registry.** Only listed keys can be overridden. Guards, the constitution
  and security checks are absent, so no wording in the file can reach them.
- **A reason for each looser value, and no agent edits.** An agent that may raise a
  limit can pass any gate. `guard-config.sh` refuses the file as it does linter files,
  and shell commands that write it need the owner's yes.
- **A wrong version warns at the end of a turn and the size gates still run.** An
  outdated machine must not be a way around them. `gate run` in CI fails instead.
- **On an invalid file hooks use the defaults and block the end of a turn once.** The
  size gates are off by default, so a warning alone would let a typo switch them off
  unnoticed. Once is enough: the agent cannot edit the file, only report it. For the
  same reason input that does not prove a first attempt gets a warning. Commands
  fail, so CI does not pass on it.
- **An invalid file is never applied in part.** The cost: the project's stricter modes
  (`gates.mypy.mode`, `gates.phpstan.mode`) are off as well until it is corrected.
  Rejected: keeping the valid values, because then nobody can tell which checks ran.
- **New gates are off by default.** An upgrade changes nothing for a project
  without the file.

---

## Deprecate the puppeteer MCP template; MySQL via benborla (2026-12-07)

`@modelcontextprotocol/server-puppeteer` moved to the archived
`modelcontextprotocol/servers-archived` repository and npm marks it deprecated
with "no security guarantees". Templates are a public name surface, so the
template follows the [deprecation policy](BACKWARD_COMPATIBILITY.md#the-deprecation-path):
it keeps working for one minor release, warns on `show`/`add`/`install` and is
then removed. Upstream names no replacement; `chrome-devtools` (built on
Puppeteer) and `playwright` are the maintained equivalents.

The `mysql` template uses `@benborla29/mcp-server-mysql`, the only candidate
that is read-only by default, takes the password only from the environment and
launches pinned through `npx`. Rejected: designcomputer `mysql-mcp-server` and
MCP Toolbox (no read-only mode), MariaDB `mcp` (no package; needs a clone or
Docker). Its guard is a SQL parser plus a read-only transaction, so the
documented boundary remains a SELECT-only database user.

---

## Make the security auditor a defensive role (2026-11-18)

The `security-auditor` agent reviews source code, configuration, dependency
advisories and local evidence of fixes. Findings should identify the affected
code, expected security property and a way to verify the correction. Existing
audit workflows can continue to delegate to the same agent.

Version 6 removes the agent's active penetration-testing role. Teams that
delegated that work to the agent must revise those steps before upgrading.
The major version makes that capability change explicit for existing installs.

---

## Keep Antigravity's 13 legacy workflow files (2026-11-17)

Continue generating the 13 workspace workflows alongside their same-named skills.
Google still documents legacy workflows in the IDE and gives a skill precedence
when both formats exist. Projects that opt out of toolkit skill writes and native
Windows installations that skip protected writes can still use the workflow files.
The migration command is available in App 2.12.0 and later. IDE and CLI users can
follow the manual steps. [Google's migration guide](https://antigravity.google/docs/migration/workflows-to-skills/)

There is no scheduled toolkit removal release. Revisit the decision when Google
documents removal for a supported client. Before announcing a toolkit minor
release that stops generating workflows, verify all 13 slash commands through
skills on supported clients and document migration for the two fallback cases
above. Existing user workflow files stay in place. Follow the project's
[deprecation policy](BACKWARD_COMPATIBILITY.md#the-deprecation-path).

---

## OpenCode V2 with an explicit V1 compatibility floor (2026-11-06)

OpenCode V2 2.2.5 is stable through `@opencode/cli`, while the legacy
`opencode-ai` package and GitHub latest-release endpoint still identify V1.
Keeping the old named factory export would leave current clients without the
toolkit's hooks. The documented default object supports V2 `setup` and V1
`server` from 1.18.29 onward, so the generator adopts that contract at the same
managed path. Clients older than V1 1.18.29 must upgrade before using the new
plugin. Doctor warns about old toolkit-owned exports; user plugins are retained.

Global/project plugin IDs differ to avoid native collisions. Advisory work is
deduplicated per directory/workspace with unload takeover, while every registered
safety guard still executes. Both runtimes use real subprocess stdin instead of
the old nonexistent Bun ShellPromise stdin API.

Rejected: retaining a V1-only plugin for the latest release, guessing a dual
factory format, or deleting a portable project copy when a global copy exists.
No protected CLI, skill, agent, hook name or installed path is removed. This
client-version migration is included in minor release 5.5.0 and tracked in
[issue #44](https://github.com/softspark/ai-toolkit/issues/44).

Source: [OpenCode compatibility contract](https://opencode.ai/v2/docs/build/plugins/server/#support-v1).

---

## The surface manifest, not the prose, is the contract (2026-08-05)

`BACKWARD_COMPATIBILITY.md` shipped first and enforced nothing. This repository's
own `CLAUDE.md` already says why that is not good enough:

> "Any rule that must be enforced at a fixed lifecycle point belongs in
> `app/hooks.json` + `app/hooks/*.sh` with tests. `CLAUDE.md` guidance is context,
> not enforcement."

By that standard the document was the weak form: rename `/review` and every gate
stayed green. `scripts/surface_manifest.py` plus the committed `app/surface.json`
turn the list into a test over 275 entries — skills, agents, frontmatter fields,
CLI commands, hook scripts and events, KB categories, plugin packs.

The check is one-directional on purpose:

- **removal fails** — someone pinned the version that had it
- **addition passes** — a surface nobody has installed has no users to break

Additions passing silently is what keeps the check from becoming a tax. Adding a
skill does not turn the build red, so nobody learns to reach for `--update` as a
reflex.

**The manifest is deliberately not auto-regenerated.** If `generate:all` rewrote
it, deleting a skill would delete its manifest entry in the same breath and the
check would detect nothing — a green build proving only that the evidence was
destroyed. `--update` is a release-time step in
`kb/procedures/sop-release.md`: run it, read the diff, and every line
removed owes an entry here.

**Rejected:** wiring the check into a git hook. It belongs in `npm test`, where a
failure is visible and reviewable, not at commit time where the first instinct is
`--no-verify`.

---

## README badges are generated (2026-08-05)

Three badges — agents, skills, tests — were hand-maintained and validated by
`validate.py`. Every change that added a test broke `--strict` until someone
edited a number. That fired **three times in a single session**, each costing a
diagnosis cycle, and it also cascaded: a stale badge failed `validate.py`, which
failed the `setup_file` of a bats suite that shells out to it, producing four
failures with one cause.

`scripts/sync_badges.py` derives the counts exactly as `validate.py` does and
rewrites them. It runs last inside `npm run generate:all`, which `prepublishOnly`
executes before `validate.py --strict`, so the numbers are correct by the time
anything checks them. `--check` reports drift without writing, for CI.

The counting rules are duplicated between the two scripts, which is a real cost.
The alternative — validate.py rewriting files during validation — is worse: a
validator with side effects cannot be trusted to report what it found.

---

## `/brainstorm` — a planning skill allowed to say no (2026-08-05)

Every planning skill here produced an artifact. `/write-a-prd` produces a PRD,
`/prd-to-plan` a plan, `/prd-to-issues` issues, `/plan` phases, `/council` a
recommendation, `/grill-me` a critique of something already proposed. A grep over
all 108 skills for any variant of "not worth building" returned nothing. A
planning pipeline with no path to "no" is a yes-machine, and that was the gap.

Two mechanisms carry it:

- **The zero option is one of the three required alternatives**, priced with its
  own costs — what stays broken, who absorbs it today, what the codebase carries
  forever once the thing exists.
- **A separate challenger agent attacks the conclusion** before any routing. Not
  self-review in the same context, which reproduces the same blind spots and
  reports that everything holds. It is instructed to assume the conclusion is
  wrong and find where, and to treat a first pass that breaks nothing as evidence
  the attack was shallow rather than that the idea is sound.

Six exit ramps, of which ramp 1 is "nothing worth building — stop", with the rule
that no deliverable may be invented to justify the conversation.

**This may still be ceremony, and the skill says so.** Its own Gotchas carry the
kill switch: the challenger roughly doubles the cost of a planning session, and
that is only worth paying if ramp 1 or ramp 6 sometimes wins. If every run routes
to `/write-a-prd`, the skill has become theatre and should stop being used. A
skill that cannot describe the conditions under which it is worthless is a skill
nobody will ever retire.

---

## Why a compatibility contract exists (2026-08-05)

`BACKWARD_COMPATIBILITY.md` was written at v4.21.0 — after 106 published versions,
not before the first. That is late, and the reason it got written is worth
recording: the question "does anyone but the author use this?" was treated as
unanswerable and used to defer the work. It was answerable in one HTTP request.
The npm registry reported 3,909 downloads over 30 days with traffic on 29 of them.

The lesson generalises past this document: an assumption that blocks work and can
be checked should be checked, not carried.

---

## Skill body budget and the ratchet (2026-08-05)

`scripts/validate.py` now errors above 20,000 bytes of skill body and warns above
18,000, measured after the frontmatter block.

The thresholds are deliberately loose. A 12,000-byte budget was the target and is
still the floor the ratchet walks toward, but adopting it in one step would have
produced 19 warnings and — because `prepublishOnly` runs `validate.py --strict` —
a package that could not be published. Thresholds that block the release get
raised back, and then they mean nothing. So the budget entered at a level nothing
violated, and `kb/procedures/sop-release.md` owns lowering it.

Two rules were written into the SOP rather than left as a source comment, because
a comment saying "lower this each release" is a comment nobody reads:

- never lower a threshold in the same change that something violates it
- never raise one to green a red build

`validate.py` prints the current headroom on every run for the same reason.

**Rejected:** an allowlist of known-oversized skills. It would have shipped the
budget a day earlier and become permanent, which is the usual fate of a
"temporary" exemption list.

---

## The split gate is a tool, not a CI step (2026-08-05)

`scripts/check_split.py` proves that moving content from a `SKILL.md` body into
`reference/` lost nothing: fenced code lines survive (gate A), removed prose is
traceable (gate B), always-loaded sections stayed in the body (gate C), and the
frontmatter description is byte-identical (gate D).

It is run by hand during a split and is not wired into `npm test`, because it
needs a pre-split reference to compare against and there is nothing to compare on
an ordinary commit.

Gate B warns instead of failing. Prose legitimately gets reworded into pointers
during a split, so a binary gate there would be either noise or a lie; the unmatched
lines are printed and a human judges them. `--strict` promotes them for CI use.
Code is different: it is the risk surface, it must survive literally, and gate A is
hard.

The gate earned itself on first use. Splitting `hipaa-validate` demoted a
`### BAA Verification Checklist` heading that sits *inside* a fenced example of the
skill's own output; gate A caught it as one lost code line. Nothing else in the
pipeline would have.

**Gate E closed that gap the same day.** A split invalidates every
`(reference/x.md)` path that moves down a directory, and `validate.py` only checks
links in `SKILL.md` — so a broken pointer inside `reference/` ships silently. That
cost 19 hand-fixed links across three skills before the gate existed, and one of
them (`phi-identifiers.md`) was found only by walking every target manually.

Gate E resolves every relative link in the body and in each `reference/*.md`
against the directory of the file that holds it. Two exclusions, both structural
rather than heuristic:

- links inside fenced blocks are examples, not pointers
- links inside inline code spans are literal text — a WCAG grep pattern such as
  `` `type=["']password["'](?!.*autocomplete)` `` reads as a link to a naive matcher,
  and that was the single false positive in the first pass over all 108 skills

After the exclusions: 86 links checked tree-wide, zero false positives. Verified
against the historical bug by reintroducing it — the gate fails with
`BROKEN: scanner-categories.md -> reference/phi-identifiers.md`.

A tree-wide regression test (`every shipped skill has resolvable relative links`)
runs the same check on every skill in `npm test`, so a broken link cannot enter
outside a refactor either.

---

## Four-tier review severity, shared by skill and agent (2026-08-05)

`/review` and the `code-reviewer` agent now both report `blocker` / `major` /
`minor` / `nit` with a mechanical verdict rule: any blocker requests changes, any
unwaived major requests changes, only minor and nit approve.

They previously disagreed. The skill's output format asked for
`Critical/Major/Minor/Nit` while the agent it delegates to — `agent: code-reviewer`,
`context: fork` — reported `CRITICAL/HIGH/MEDIUM/LOW/INFO`. The agent wins at
runtime, so the skill never received the format it specified.

Severity and confidence were also explicitly separated: severity is impact,
confidence is certainty, and a low-confidence finding is reported at the tier its
evidence supports rather than promoted to blocker on suspicion.

The same change added the rule that a review collects every failing signal — merge
conflict, red CI, lint — records each as a blocker, and then reviews the change in
full anyway. A run that stops at the first red signal spends its cycle repeating
what the tracker already displayed.

---

## Validator scripts are wired into the skills that ship them (2026-08-05)

`a11y-validate` and `seo-validate` shipped working scanner scripts —
`a11y-scanner.py` (643 lines) and `seo-scanner.py` (553 lines) — that no step in
either `SKILL.md` invoked. Both told the model to grep the pattern tables by hand.

Both now run their script for a deterministic baseline, then take an explicit
manual pass over what the script does not reach. The body carries a coverage table
naming, per category, which part is which:

| Skill | Script coverage | Fully manual |
|---|---|---|
| `a11y-validate` | 10 checks, 13 of ~50 documented WCAG success criteria | none — every category partially covered |
| `seo-validate` | 9 checks across 8 of 10 categories | category 7 (Rendering & Crawlability), category 10 (Topical Authority) |

The table is measured, not asserted, so it can be re-derived when either script
changes. Stating coverage honestly matters more than stating it favourably: a skill
that implies full coverage and delivers 13 criteria is worse than one that says
which 13.

This was a behaviour change, taken deliberately in place of a pure refactor,
because splitting these two skills without it would have moved their working
material out of reach of the step that needs it.

---

## v4.20.0 — nine plugin packs removed (2026-07-27)

`csharp-pack`, `java-pack`, `kotlin-pack`, `ruby-pack`, `rust-pack`, `swift-pack`,
`frontend-pack`, `research-pack`, `security-pack`.

Every one declared only skills and agents that already ship in the core install,
so `plugin install` reported `(0 file items)` and wrote nothing to disk. Eight of
the nine owned nothing but a `README.md`. Measured on both runtimes across all
three profiles.

No capability was lost — `rust-patterns`, `java-patterns`, `security-patterns`,
`research-mastery` and the rest are core skills and always were. `frontend-pack`
was the one partial exception: on codex it copied core's `post-tool-use.sh` under a
pack-prefixed name, which is a generic hook with a domain label rather than
frontend functionality.

The break is narrow but real: `plugin install <name>` for those nine strings now
fails. The CHANGELOG entry documents it in full, which is the standard
`BACKWARD_COMPATIBILITY.md` now asks for.

---

## KB taxonomy is one list of eight categories (2026-07-28)

`decisions` and `runbooks` were added to `VALID_KB_CATEGORIES`, bringing it to
eight. They had been missing while the kb-migration SOP told people to create those
directories, so a correctly filed ADR failed validation. That part is a fix, not a
break.

Two new errors landed with it, and those are stricter than before:

- a document carrying both `section` and `category` with different values is
  rejected. `section` is a legacy alias, not a second axis; a document with two
  values gets indexed twice and found once, invisibly to its author.
- a document filed under a directory that *is* a category name must declare that
  category. Scoped on purpose: `kb/history/completed/` is a lifecycle location, not
  a type, and a finished plan is still a `planning` document.

The taxonomy lives in two files — `scripts/validate.py` rejects typos,
`app/skills/documentation-standards/SKILL.md` is what authors read. They are one
list in two places and a change belongs in both, in the same commit.

## Common rules carry their own scope and profile; profiles gate files, not prose (2026-09-04)

Two facts about the generated `.claude/rules/ai-toolkit-*.md` files did not
survive contact with a real install:

1. `.claude/CLAUDE.md` said the rules "load when project files are opened".
   The generator wrote `paths: ["**/*"]` on all five, so 13.7k characters were
   resident in every session of every project. The doctor run that found it
   put the five files at roughly the same cost as the whole model-visible
   skill listing.
2. `git-workflow` told a solo maintainer who releases straight to `main` to use
   feature branches and require one approval. The review agent then flagged the
   maintainer's own workflow on every pass. That is noise, and noise trains
   people to ignore the rule file.

Both are fixed by the same move: **the source rule declares what applies to it,
the generator obeys, and the index tells the truth.**

- `paths:` in `app/rules/common/<category>.md` frontmatter is copied verbatim
  into the generated file; no `paths` means always-on. `testing` and
  `performance` are scoped to the files they talk about; `coding-style`,
  `git-workflow`, and `security` stay `**/*` because they carry prohibitions
  that must hold in every session. `.claude/CLAUDE.md` now lists which is which.
- `profiles:` in the same frontmatter limits a rule to install profiles.
  `git-workflow` keeps the solo-safe core (commit format, no secrets, `main`
  deployable, no force-push). The branching, PR, and review conventions moved
  to a new `git-team` rule that ships only with `--profile strict`, the profile
  the docs already describe as "tight team with zero tolerance for drift".
  Switching profile on a rerun removes or adds the managed file, so the state
  converges.

Rejected:

- **Marker comments inside one `git-workflow.md`** (`<!-- profile: strict -->`
  around the team sections). Zero count churn, but every consumer of the common
  rules (Claude app export, `compile-slm`, the editor `lang-common` bundles)
  would need the same stripping logic or leak markers into rendered output.
  A file is a unit every consumer already understands.
- **Profiles that differentiate the text of a rule.** Profiles keep selecting
  *which* files ship. Nothing reads a profile inside a rule body, and a rule
  file is byte-identical in every profile that receives it.
- **Gating in every editor generator.** Only the Claude Code local install
  honours `profiles` in this change. The Claude app export, `compile-slm`, and
  the editor `lang-common` bundles still receive every common rule, as they did
  before; they have no profile today. Extending them is a follow-up, not a
  reason to ship the team rules to solo Claude Code users for another release.

The `validate.py` gate rejects inline lists, unquoted globs, unknown profiles,
and `profiles:` on a per-language rule (those ship as skills and have no
profile), so a typo falls back to nothing rather than to always-on.

## One frontmatter parser; dev dependencies in the repo, none at runtime (2026-09-04)

`scripts/frontmatter.py` had two functions and nineteen importers, and eleven
other scripts carried their own strip-or-parse routine because the shared one
could not read a list or a block scalar. Each copy had its own idea of what a
scalar is. That is how an unquoted description containing `IT: body leasing`
shipped in a plugin pack: no copy was strict, so no gate objected, and a
stricter parser downstream would drop every field, `allowed-tools` included.

The fix is one parser that reads the whole subset the toolkit emits (scalars,
quoted scalars, `>-`/`|` blocks, block and flow lists, nested maps, comments)
and refuses everything else: `: ` and ` #` in a plain scalar, anchors, tags,
flow maps, duplicate keys, quoted keys, tabs, unterminated blocks. Strict is
the default; read-only reporters (`doctor`, `surface_manifest`) pass
`strict=False` so they can describe a broken file instead of refusing it. A
pytest corpus test parses every shipped `app/` and `kb/` Markdown file under
the strict grammar, so the grammar cannot drift from the content.

The obvious alternative was PyYAML. Rejected, in order of weight:

- **A runtime Python dependency cannot be installed from an npm package
  without a failure mode we would own.** `pip install` into the system
  interpreter fails under PEP 668 on macOS with Homebrew Python and on
  Debian 12 / Ubuntu 23.04 and later ("externally-managed-environment"). The
  toolkit's one installation promise is that `npm install -g` is the whole
  install; a postinstall `pip` step breaks that promise on the two most common
  developer platforms.
- **Vendoring PyYAML** (pure Python, MIT, ~10k lines) would work everywhere,
  but it parses a language the toolkit never emits and `validate.py` would
  have to forbid most of it anyway so that Cline, Copilot, and Codex receive
  the same document. Ten thousand lines to gain features we then ban.
- **A full YAML grammar hand-written in stdlib.** Same objection, without the
  upstream maintenance.

Dev dependencies are a different question and the answer is yes: `pytest`,
`ruff`, and `mypy` live in `requirements-dev.txt` and are installed by the
`python-quality` CI job only. `package.json` `files` does not include
`pytest.ini`, `mypy.ini`, or `requirements-dev.txt`, so nothing reaches the
published package.

There is deliberately no `pyproject.toml`. Two of the toolkit's own hooks
react to that file: `guard-config.sh` protects a `[tool.ruff]` table from
unattended edits, and `quality-gate.sh` reads the file's presence as "Python
project" and runs `ruff check .` over the whole tree on every Stop, under
whatever ruff configuration the machine resolves. The first attempt at this
change added a `pyproject.toml`, and the Stop gate went red on 348 findings
that had nothing to do with the change. A gate should not begin by carving an
exception into its own guards, so the config moved to the files each tool
reads natively (`pytest.ini`, `mypy.ini`) and ruff's rule set is the
`package.json` `lint:py` script. Both linters are ratchets: ruff selects only
`E,F` (the tree passes today), mypy checks an explicit allowlist that grows
when a file passes `--strict` and never shrinks.

Test organisation follows: logic that lives in Python is tested in
`tests/python/` with pytest; bats stays for hooks, CLI surfaces, and anything
that must be observed from a shell. New tests for Python modules go to pytest;
existing bats tests migrate when the code they cover is touched, not in a
sweep.

## What applies everywhere is installed once, at user level (2026-09-24)

A new project under `~/External` loaded `ai-toolkit-coding-style`,
`-git-workflow` and `-security` twice: once from its own `.claude/rules/`, once
from `~/External/.claude/rules/`. `~/External` is a workspace folder, not a
repository, and had been installed with `--local` like a project. Claude Code
loads `.claude/rules/` from parent directories as it does `CLAUDE.md`, so every
project under a registered parent paid for the same rules twice, plus a second
copy of the constitution through the parent's `CLAUDE.md` import.

Three fixes were weighed. Refusing to install into a parent of a registered
project blocks monorepos where both levels are real projects. Skipping a
project copy when a parent already has one depends on install order and still
leaves the parent's `CLAUDE.md` and constitution loading everywhere below it.
Moving what applies to every project to user level removes the duplicate by
construction, and it was chosen:

- The global install writes the common rules (with their `paths` scoping,
  filtered by the install profile) and the constitution as
  `~/.claude/rules/ai-toolkit-*.md`. User-level rules load in every project,
  and `paths` scoping works there: verified with a probe rule scoped to
  `**/*.zzz`, which loaded only after such a file was read. The official
  documentation does not say either way.
- `install --local` writes a project copy only of a rule the global install
  does not provide, judged by the files present in `~/.claude/rules/`: all of
  them without a global install, `git-team` for a `strict` project under a
  `standard` global install. `.claude/constitution.md` stays only for
  project-owned amendments (`extends`, Article VIII+) or without a global
  install, and its `CLAUDE.md` import is added or removed to match.
- Managed copies are removed on the next run, so `update` converges every
  registered project.
- `~/.claude/constitution.md` was marker-injected by every global install and
  imported by nothing, so the constitution never loaded from it. It is now
  migrated to the rule file.
- `uninstall` removes `~/.claude/rules/ai-toolkit-*.md` and strips the toolkit
  sections of `~/.claude/CLAUDE.md`. Both used to be kept on purpose; with the
  constitution and the always-on rules living there, keeping them would load
  them in every session after the toolkit was gone.

Other editors keep their per-project outputs: their global and local semantics
differ, and Codex reads nothing above the repository root.

## `uninstall` removes everything the toolkit installed (2026-09-24)

`uninstall` used to remove only what it could attribute with certainty inside
`~/.claude/` and a few editor roots. It left the hooks merged into
`~/.claude/settings.json` and the scripts they run, so the toolkit kept acting
after it was "uninstalled". It also left most editor outputs,
`~/.softspark/ai-toolkit/`, and every registered project, which the next
`update` re-installed. The owner's decision is that uninstall removes all of
it.

- Shared files (`settings.json`, `CLAUDE.md`, `AGENTS.md`, editor configs)
  still lose only what the toolkit can be shown to own: tags, markers,
  generator headers, the toolkit hooks directory in a command, or a scalar
  setting that still holds the toolkit's value.
- `~/.softspark/ai-toolkit/` holds user data as well as install output:
  session history, compaction snapshots, usage stats, the governance log, the
  plugin memory database, registered rules, hooks and MCP templates.
  Constitution Article III.2 requires approval and a verified backup before
  logs are deleted. The directory is therefore archived to
  `~/ai-toolkit-backup-<time>.tar.gz` (mode 0600), the archive is re-read and
  compared with the directory listing, and only then is the directory deleted,
  as the last step so a failure rolls back everything else.
- Global uninstall runs the local uninstall in every registered project before
  touching the user level. An unsafe project stops the run before any change,
  so the registry is never lost while projects still carry the install.
- `enabledPlugins` entries that turn the Claude app plugin off for Claude Code
  are left as they are: removing them would re-enable the toolkit through the
  plugin.
- Plugin packs, `inject-hook` hooks and `inject-mcp` servers are removed
  before the data directory, because their ownership records live there. Only
  source names recorded in the registries count; an unregistered `_source`
  may belong to another tool.
- MCP servers that `install --local` mirrors from the user's `.mcp.json` into
  editor configs stay: they are the user's servers. Editor config files are
  rewritten, never deleted (`~/.claude.json` is Claude Code's own state).
- Editor cleanup is best effort: a surface behind a symlinked root is reported
  and left, instead of blocking the rest of the uninstall.

## DSH integration retired (2026-09-24)

The owner decided to drop DeepSeek Harness support entirely. It was an
explicit developer-preview target with its own profile lifecycle
(`scripts/install_steps/dsh.py`, exact package pins, preset copying, locks,
rollback and recovery markers). The capability is removed in 5.0.0, a major
version. The names are protected CLI surface (`BACKWARD_COMPATIBILITY.md`), so
they follow the deprecation path for one release instead of failing:
`--editors dsh` warns and is ignored, and `ai-toolkit dsh ...` prints the
manual cleanup steps and exits 0. Both stubs go in the next minor.

Migration choices:

- Project skills are cleaned up, not orphaned. `.agents/skills` surfaces with
  a `dsh` owner marker stay recognised as toolkit-managed: a surface shared
  with Codex is re-rendered Codex-only on `update` / `install --local`, a
  DSH-only surface is removed, and `uninstall` removes both.
- A registered project listing `dsh` in its editors is not an error; the
  entry is dropped, so old registries keep working.
- DSH profiles under `$DSH_HOME` are not touched; the ownership-checked
  lifecycle code that changed them is gone. Users remove `@softspark/dsh-codex`,
  `@softspark/dsh-orchestrator` and the `softspark-orchestrator` preset with
  DSH itself; `kb/reference/dsh-compatibility.md` has the commands.
- History stays: `kb/history/` and `kb/planning/` keep the DSH plans and
  review records unchanged.

## DSH leftovers removed (2026-10-10)

The owner ended development of the SoftSpark DSH plugins and archived their
repositories, and asked for every remaining trace of DSH to leave the toolkit,
without exceptions. 5.4.0 removes:

- the two deprecation stubs, as the entry above announced: `ai-toolkit dsh`
  is an unknown command and `--editors dsh` is an unknown editor. They warned
  through 5.0.0 to 5.3.5, which satisfies "at least one minor release" in
  `BACKWARD_COMPATIBILITY.md`. `dsh` leaves `app/surface.json` on purpose.
- the migration code the entry above chose to keep: the `dsh` skill-surface
  owner, the `.ai-toolkit-dsh-adapted` and `.ai-toolkit-shared-adapted`
  wrapper markers with the wrapper transition, the `dsh` filter on registered
  editors and the `dsh` key dropped from `state.json`.

What is lost, stated plainly: a machine that went from a release before 5.0.0
straight to 5.4.0 without one `update` in between is no longer converged
automatically. A registered project listing `dsh` fails `ai-toolkit update`
with `Unknown editor: 'dsh'`, an owner marker naming `dsh` makes
`install --local --editors codex` refuse the surface, and `uninstall` leaves
that marker and the old wrappers behind. The owner accepted this over keeping
a narrow tolerance. Running `update` once on 5.3.5 before upgrading avoids all
of it; the manual steps are in
`kb/history/completed/dsh-integration-removed-20261010.md`, which replaces
`kb/reference/dsh-compatibility.md`.
