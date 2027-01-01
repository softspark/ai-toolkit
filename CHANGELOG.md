# Changelog

All notable changes to `ai-toolkit` are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versioning follows [Semantic Versioning](https://semver.org/).

---

## v6.12.1 - Isolated Tests and a Sharper Names Check (2027-01-01)

### Fixed

- The search reminder comes once per turn when the toolkit is installed both globally and
  in the project. On macOS two processes that remove one file at the same moment are both
  told it worked, so both hooks could ask. The hook now takes its flag by renaming it.
- Bats and pytest now start with temporary homes and clear inherited editor
  paths and `GIT_CONFIG_GLOBAL`. This also covers `bats -r .`, so install and
  uninstall tests leave active editor profiles and shared Git hooks untouched.
- `private-names check` resolves SSH aliases locally with `ssh -G` and asks
  `gh` only for aliases pointing to `github.com` or `ssh.github.com` (port 443).
  If resolution fails, the host differs or `gh` cannot read the repository,
  the check treats it as public unless you declared that address private.
- A full install for OpenCode works in a plain macOS shell. It keeps about 550 files
  open at once, and the default limit there is 256, so it stopped with
  `Too many open files`. The installer now raises the limit for its own process.
- In valid version 3 JSON source maps (`*.map`), the check skips the last
  top-level `mappings` value only if it is a string. It keeps original line
  numbers for all other fields and scans malformed or unversioned files in full.

## v6.12.0 - Higher Size Limits and Guard Fixes (2026-12-31)

### Changed

- **Functions may have up to 100 lines (was 50) and source files up to 1000 (was 500).** The rules,
  the reviewing agents and `/refactor` say so, and 1000 is the new default of `files.maxLines`. A
  project that wants the old file limit sets `files.maxLines` to 500 in `.ai-toolkit/config.json`.
  The file size gate stays off by default.

### Fixed

- **A project rule for a path now sees a copy whose options stand behind the paths.** With a rule
  for `deploy/.env.secrets`, these commands passed and overwrote the file: `rsync -a new.env
  deploy/.env.secrets -e ssh`, the same with `--exclude y` or `--timeout 5`, `rsync -t new.env
  deploy/.env.secrets`, `cp new.env deploy/.env.secrets -S .bak`, `install new.env
  deploy/.env.secrets -m 600`, `cp -at deploy in/.env.secrets` and `mv --target deploy
  in/.env.secrets`. The guard took the last word for the target, which was the value of an option,
  and read `-t` of `rsync` as a target directory. It now counts every word that may be the last
  operand. No command that was denied before is allowed now. A rule without `"access": "any"`
  also denies five kinds of command that only read the file: an option between the file and the
  target (`cp deploy/.env.secrets -v /tmp/x`), a last word that starts with a variable or a
  command substitution or holds a list in braces (`cp deploy/.env.secrets $BACKUP`), an option
  value that forms the protected path with the name of a source (`rsync -a in/.env.secrets /tmp/x
  --exclude deploy`), a target directory attached to `-t` behind another option
  (`cp -a -tkb deploy/.env.secrets`), and more than 32 words that may be the target. Past that
  number each of them still counts as written, and the rule files above each of them still
  apply, so a rule in `deploy/.claude/guards.json` keeps its `deny`. With the
  options in front of the paths, `-t` and its directory as two words and a written target, these
  pass as before. Checked with `rsync`
  3.5.0 and GNU coreutils 9.7 on Linux; `openrsync` and the tools of macOS were not run. The
  [guard rules](kb/procedures/sop-project-guard-rules.md#where-a-copy-writes) list the cases.
- **The search reminder no longer gets lost when its flag cannot be checked.**
  `stop-search-check.sh` took a file system error or lost access to the state directory for
  "no flag" and let the turn end. It now stays silent only when the flag is certainly gone,
  and otherwise asks for the search once per turn. If the directory cannot be read at all,
  the reminder names it, also after a prompt that needed no search. A client that does not send
  `stop_hook_active` gets no reminder in that one case.
- **The contention test of the Codex pairing helper fails where it used to hang or pass.**
  Each hook has 60 seconds, after which it is killed with its children and named in the
  error. A helper that returns without an exit code fails the test too.
- **A file name filter in a plain search no longer triggers a project rule for a file outside it.**
  With a rule for `deploy/.env.secrets` and `"access": "any"`, `grep -rn foo kb --include='*'`
  was denied, because the guard read the `*` as a path. It now looks through `kb` and allows the
  command when nothing below it is protected. This covers `--include`, `--exclude` and
  `--exclude-dir` of `grep`, `egrep` and `fgrep`, in a search that starts the line and uses only
  simple options. Other options and other programs, such as `rg`, `tar` and `rsync`, are decided
  as before; there, use a filter like `--include='*.md'` or `git grep x -- kb`. The
  [guard rules](kb/procedures/sop-project-guard-rules.md#name-filters-in-a-search) list the
  limits.
- **A project rule with `"access": "any"` now sees reads that an option used to hide.** With a
  rule for `deploy/.env.secrets`, these commands passed and are now denied: a recursive search
  without a path when an option takes a value (`grep -r -e foo`, `grep -rn -A 3 foo`,
  `rg -t py foo`, `grep -d recurse foo`, `ugrep foo`), a short form of a long option
  (`grep --reg=foo deploy/.env.secrets`), `rsync -a -i deploy /tmp/x`, `rsync -r -t deploy /tmp/x`
  and `rsync -a deploy deploy`, `tar` with another option in front of `-c`
  (`tar -v -cf x.tar deploy`), `bsdtar` and `gtar`, and a link to a directory that holds the file
  (`ln -s ../deploy kb/x`). Where the guard cannot tell whether an option takes the next word, it
  counts the read, so `ag -i foo kb` is denied while `ag foo kb` is allowed. No command that was
  denied is allowed now. Rules without `"access": "any"` and projects without
  `.claude/guards.json` are decided as before. The
  [guard rules](kb/procedures/sop-project-guard-rules.md#what-counts-as-a-read) list what counts.
- **A guard rule for `python* -m module` no longer stops scripts with a variable argument.**
  `python3 tool.py $FILE`, `python3 - $DIR <<'E'` and `python3 $DIR/tool.py` were denied, because the
  value might have been the options of python. Behind a script, `-c` or `-` it cannot be. Values
  in front of the script or in the place of the module still count. New: `-Im module` and
  `-mmodule`, which such a rule missed until now, are denied too.
  See [guard rules](kb/procedures/sop-project-guard-rules.md).

## v6.11.0 - Project Settings, Private Names Check and Stricter Guard Rules (2026-12-29)

### After the update

1. On every machine: `npm install -g @softspark/ai-toolkit@latest`, then `ai-toolkit update`.
   The old hooks stay active until then.
2. Write the names of your private projects and clients, one per line, into
   `~/.softspark/ai-toolkit/private-names`. Never commit that list.
3. In every public repository: `ai-toolkit private-names install`, then
   `ai-toolkit private-names check`. Exit code 0 means checked and clean, 1 a name was found,
   2 the check could not run, and 3 **not checked**, for example because there is no list. Code 3 is not a pass.
4. Do not use `unless` in `.claude/guards.json` until every machine that opens the project runs
   6.11.0. Older versions reject the file and block all commands in the project.

### Added

- **A project guard rule can depend on make variables.** `"unless": {"DRY_RUN": "1"}` in
  `.claude/guards.json` lifts a `make` rule when that value is certainly given as an argument
  of make in the project root, so a project can allow `make release DRY_RUN=1` and still
  refuse the real release. Any doubt keeps the rule: a value only in the environment,
  another makefile or directory, conflicting values, `$(...)`, `$VAR`, `:=` and its
  relatives, `MAKEFLAGS`, `xargs`, `eval`, `sh -c`. The guard does not read the makefile,
  so it must not `override` the variable. Rules without the key decide as before. Up to 6.10.0 the key makes
  the file invalid, which blocks all commands in the project: update every machine first.
  See `kb/procedures/sop-project-guard-rules.md`.
- **A project can override single toolkit values in `.ai-toolkit/config.json`.** File and
  line length, the mode of each quality gate (`off`, `warn`, `block`), PHPStan memory and the
  loop guard are settings now, so a project no longer needs its own copy of a gate to change
  a number. A value looser than the default needs a written reason of at least 20 characters
  and 3 words. `guard-config.sh` refuses agent edits to the file, through links and MCP tools
  too, and MCP calls that delete or move a folder holding it; a shell command that writes it
  needs the owner's yes. It follows a link the same way on macOS and Linux, also when a name ends
  in a line break. Guards, the constitution and security checks cannot be overridden. `ai-toolkit config show` prints each value with its
  source. An invalid file turns all its values off, stricter ones too, blocks the end of a
  turn once and says what is wrong in it.
  Without the file every value is the default. See `kb/reference/project-settings.md`.
- **A project can pin an exact toolkit version.** With `"toolkit": "X.Y.Z"` in that file
  `install --local`, `config check` and `gate run` fail under any other version, `update`
  skips the project, and the session start and the end of a turn warn. One machine has one
  global toolkit, so its projects have to pin the same version. Releases up to 6.10.0 ignore the file.
- **New command `ai-toolkit gate run` for file size and line length.** It works the same
  locally, in a Makefile and in CI, and says how many files it checked and skipped. At the
  end of a turn Claude Code runs it on the files edited in the session. Both gates are off until a project turns them on.
- **The constitution forbids giving away data in messages** (Article I, point 4). An error, a
  refusal or an API error carries no personal data, also masked, and does not tell whether
  an account exists or what role it has. The security rule says how to answer and test it.
- **`ai-toolkit private-names` keeps names of private projects out of public repositories.**
  You list the names once in `~/.softspark/ai-toolkit/private-names`; a git-ignored
  `.private-names` adds names for one repository. `private-names install` puts the check into
  the pre-commit and pre-push hooks, in front of existing ones and in the directory of
  `core.hooksPath` when one is set. The push check reads every outgoing commit. Without a list
  the result is `NOT CHECKED` with exit code 3: hooks let the commit through, and the release of
  this repository stops. A private repository is not checked, and one of unknown visibility is
  treated as public; `ai-toolkit.privateRemote` declares one address private. The hooks run an
  installed copy of the check, never one from the working tree; when there is a list but no check
  to run, they block. The command does nothing until you install it in a repository.
  See `kb/reference/private-names.md`. Skill count: 118 → 119.
- **New always-on rule `private-names`.** In a public repository the agent uses invented names,
  runs the check before a commit and a push, and reports a check without a list as not checked.

### Changed

- **The fallback pre-commit hook no longer sets your own hook aside.** `install --local` used to
  rename a foreign `pre-commit` to `pre-commit.backup`, and git stopped running it. The fallback
  is now a block in front of that hook, and both run. Commands outside the block survive an
  update and an uninstall. A hook that is not a shell script, an older fallback you changed, and
  a `.git/hooks` that is a link stay as they are, without the new fallback. A `pre-commit.backup` from an earlier version is not touched:
  the installer tells you how to get it back.
- **`guard-config.sh` also covers MCP tools that write files.** Linter and formatter configs
  were protected from Edit, Write and MultiEdit only. MCP tools that read stay free.
- **An invalid `AI_TOOLKIT_LOOP_WINDOW` or `AI_TOOLKIT_LOOP_THRESHOLD` counts as not set.** A
  value outside 2 to 100, `1` included, now gives the project's value or the default. Text
  as the threshold used to switch the loop guard off with a shell error.
- **19 skill descriptions are shorter, so the skill listing fits its budget again.** With
  `paid-ads`, a fresh install of 6.10.0 listed 86 skills at about 4,021 tokens against a
  budget of 4,000, and `ai-toolkit doctor` warned that entries get cut off. The listing is
  now about 3,862 tokens, the new `private-names` skill included. A trigger word was removed only when the same description or
  another skill already has it. In 840 sessions with Sonnet 5.6 the prompts that should
  start a skill did so 251 times out of 276, before 238, and none of the 144 that should
  not did. Method and limits: `tests/evals/skill-routing/`.
- **Ecosystem sync** with agy 1.6.5, Auggie 1.3.1, opencode 2.7.0, Zoo Code 3.104.1 and Grok
  Build Terminal UI 2.0.30. No generated file changes. Auggie 1.3.0 starts an MCP `command`
  without a shell: the toolkit's templates fit, but a server you added by hand as one string
  (`"command": "node server.js"`) has to be split into `command` and `args`. The record is
  `kb/history/completed/ecosystem-sync-20261229.md`.

### Fixed

- **`extends` with a version gets that version.** `@scope/config@1.0.0` or `@^2.0.0` used
  whatever version was cached first. An exact version now comes from its own cache entry or
  from npm and is never replaced by another one; a range or tag asks npm on each install.
  Offline it uses only the version npm last chose for the same range, and the warning names
  that version. Without a record it is an error, so a range needs one install online after
  this upgrade. Without a version the newest cached one is
  chosen by number, so 10.0.0 comes after 9.0.0. The offline fallback also works for git
  sources that contain folders.
- **A failed `--refresh-base` keeps the cached git base.** The old clone was deleted before
  the new one was fetched, so without a network the project had no base at all. The new clone
  now replaces it only when its config can be read.
- **`config validate` names fields that do nothing.** `agents` and `overrides` in
  `.softspark-toolkit.json` were checked and merged, but `install` never acted on them. The
  guide said otherwise and is corrected.
- **An assignment after a shell keyword no longer hides a command from project guard rules.**
  `if X=1 make release; then` and `! X=1 git push origin main` passed every rule in
  `.claude/guards.json`, for any program and for `path` rules too: after `if`, `elif`, `while`,
  `until`, `then`, `else`, `do`, `!`, `{`, `coproc` and `f() {` the assignment was read as the
  program name. The same happened anywhere with `a[0]=1 make release`, `env a.b=1 make release`
  and `time X+=1 make release`. All of them now decide like the command without the prefix.
- **Guard rules see commands in more kinds of blocks.** `function f { make release; }`,
  `coproc NAME { …; }`, `time { …; }`, `time ! …`, `time if …` and `$(case x in x) …;; esac)`
  hid their first command, with and without an assignment.
- **Guard rules follow variables and `cd` through branches and subprocesses.** In
  `T=build; if …; then T=release; make $T; fi` the old value was checked. An assignment that
  certainly ran now counts, and where that is open every possible value is checked. A `cd` or
  an assignment in a coprocess, in the background, in a pipeline or in `env cd dir` no longer
  counts for the commands after it, so it cannot lift a rule through `unless` either. This can
  ask or deny where a line was allowed before, for example
  `if …; then B=feat; fi; git push origin $B`, and after `x && cd dir; git commit` both
  directories count. An array changed at one index and a variable a loop keeps changing count
  as unknown, and a rule applies when its command uses one. A line that could run in more than
  256 ways, takes longer than 3 seconds to check or has a separator in an array index is denied,
  not checked in part. What the rules still miss is listed in
  `kb/procedures/sop-project-guard-rules.md`.
- **An argument the guard cannot resolve now counts as a match.** `f() { make $1; }; f release`,
  `make "$TARGET"`, `make $(cat target)` and `make {build,release}` passed a rule for
  `make release`, because the guard compared the text as written. A value set earlier in the
  line is still filled in. In quotes a value is one word, so `make build VERSION="$V"` stays
  allowed, while `make build VERSION=$V` is stopped: without quotes the value may be several words.
  Quotes do not count in text that is read again (`bash -c "make VERSION='$V'"`). What `xargs` adds is
  unknown too unless the line writes it out: `cat targets | xargs make` counts, and
  `echo "'release'" | xargs make` is read like `xargs` does, without the quotes. This can ask or
  deny where a line was allowed before.
- **`GIT_DIR` in front of a command no longer hides it from guard rules.** The guard took it for the
  directory of every program, so `GIT_DIR=/tmp make release` in a project that is not the
  session's own passed, and `GIT_DIR=api tee a.secrets` was checked as another file. It now
  counts for git only, and the files a git command changes are looked up where it runs. A relative
  `GIT_DIR` starts at the directory of `git -C`, as in git: `GIT_DIR=.git git -C ../app push origin main`
  was checked against the repository of the session.
- **Guard rules check thousands of commands behind an open branch in time.** After
  `if …; then X=1; fi`, 16,000 different commands took 7 seconds, so the 3-second limit denied them. They take
  0.3 seconds now.
- **The guards decide on a very long command in seconds.** Before, bash needed 8 seconds for
  20,000 lines and minutes for 100,000, long enough for an editor to stop the hook. A shell
  command of more than 1,000,000 bytes is denied, in projects without rules too. The limit
  counts the command only, so other tools can still send larger files.
- **Commands with thousands of file names are checked quickly.** `guard-path.sh` started
  several processes for each path below `/home` or `/Users`: 9 to 24 seconds for 2,000 paths.
  It now takes 0.1 seconds, and 0.3 to 0.5 for 20,000. `guard-destructive.sh` looked up the
  same directories for every file and read files whose content nothing used.
- **A release no longer passes with a `doctor` warning.** The `smoke-install` gate now also
  runs `ai-toolkit install` and `ai-toolkit doctor` from the packed release candidate and
  fails unless doctor ends with `Errors: 0 | Warnings: 0`. Before, it only checked
  `--version` and `help`.
- **The release SOPs run a hook the way the installer registers it.** Some hooks print
  nothing without `AI_TOOLKIT_HOOK_FORMAT=json`, so a test with the bare script looked like
  a defect. Both SOPs now take the command from `settings.json`.
- **Two search reminders at the end of one turn.** With a global and a project install the
  search check could block the same turn twice, once with an empty prompt, when both hooks ran
  at the same moment on a busy machine. Only one of them does it now.
- **The account switch signal test no longer fails at random.** It read what the test client
  wrote after a fixed 0.15 s, too early on a busy CPU. It now waits for the client.

---

## v6.10.0 - Ads Skill and Shorter Rules (2026-12-26)

### Added

- **New skill `paid-ads` for Google Ads and Meta Ads on small accounts.** It audits an
  account from a CSV export or a screenshot, plans campaigns and budgets, writes ad texts
  within the character limits, and prepares account changes. "Not enough data to judge" is
  a normal answer, and each platform fact carries its source and the date of the check. A
  change needs a plan with before and after values and a yes to that plan; new campaigns
  are created paused and nothing is deleted. This rule is an instruction to the model: only
  a read-only connection blocks changes technically. `ads_math.py` reads Polish and UTF-16
  exports and does the arithmetic. The comparison with no skill and with a public skill
  set, including where that set is better, is in `tests/evals/paid-ads/`.
  Skill count: 117 → 118.

### Changed

- **The rules limit repeated checks.** Test what you changed once per change, and run lint,
  types and the full suite once at the end. The full suite is still never skipped before a
  release or a merge to `main`, and a new test is still seen failing first. In three small
  tasks with Opus 5.6 (18 runs) full test runs fell from 2.0 to 1.0 and from 3.3 to 1.7 per
  run, and no task scored lower. Method and limits: `tests/evals/instructions/`.
- **The rules every session loads are 26% shorter** (15,079 to 11,158 bytes).
- **A bug found outside the change is not mixed into it.** It gets its own task or commit,
  or is reported with file, line and effect. A bug in the code being changed is still fixed
  in the same change. Constitution VI.1 and VI.2 say this now, and `validate.py` fails when
  a copy of the rule drifts.
- **Another agent's objection is a claim to check, not an order.** Review findings are
  verified before they are fixed, with at most two rounds of fixes. `orchestrator` has no
  minimum number of agents.
- **Answers use full sentences, and options are compared only for real trade-offs.** The
  demand for at least three alternatives and Socratic questions is gone.
- **The prompt hook speaks only when a knowledge-base search is needed.** The session start
  hook says nothing about Codex when Codex is not available.
- **`common` rules:** `coding-style` 2.0.0 (the JSON naming conventions moved to the
  `api-patterns` skill), `git-workflow` 2.1.0 and `testing` 1.3.0.
- **`json-mode-patterns` covers Structured Outputs v2** on Opus 5.6 and Sonnet 5.6. These
  models can end with `schema_enforcement_failed` instead of a matching response, so the
  skill says to validate every result locally.
- **Ecosystem sync** with Claude Code 2.1.358, Codex 0.180.0, agy 1.6.4 and seven other
  tools. The record is `kb/history/completed/ecosystem-sync-20261226.md`.
- **Tests and claims need evidence.** A new or changed test is run once without the change
  it guards, and that failure goes in the report. Claim only what the code or a test shows,
  and name the exception in the same place.

### Fixed

- **`ai-toolkit doctor` no longer warns about six Python hook helpers.** They run
  through `python3` or are imported, so they ship without the executable bit; doctor
  asked for it anyway and a fresh install showed `Warnings: 6`. A shell hook that lost
  its executable bit is still reported.
- **Rules in the exported Antigravity plugin carry the `trigger` Antigravity requires.**
  Before, it dropped all seven. The agent index stays below the 24,000-byte limit. Export
  and install the plugin again.
- **The Antigravity generator tests no longer fail when the suite runs in parallel.** Three
  tests regenerated files in a directory they shared; each now has its own.
- **Usage statistics no longer count file paths as skills**, and a plugin's prefix is
  dropped from the name. Wrong entries already recorded stay until `ai-toolkit stats --reset`.
- **Rules no longer contradict each other** on test coverage (100% against 70%) and on
  function length (50 lines everywhere).

### Removed

- `scripts/benchmark_prompt_routing.py`: the hook it measured no longer sorts prompts into
  categories.

---

## v6.9.1 - No False TypeScript Errors Without Dependencies (2026-12-23)

### Fixed

- **A TypeScript project without installed dependencies no longer fails the quality
  gate.** Without `node_modules/.bin/tsc`, `npx tsc` downloads npm's placeholder
  package `tsc` and exits 1, which `quality-gate.sh` reported as "TypeScript
  compilation errors" and `quality-check.sh --blocking` as a failed commit check.
  Both now report the check as skipped. A `tsc` in the project or in a parent
  directory (workspaces) still runs, and its errors still block. Contributed by Jack
  Przybyl (#51).

### Changed

- **A globally installed `tsc` no longer stands in for a missing project one** in
  these two hooks. Without the project's dependencies it reports missing modules as
  errors. Install the dependencies to get the types checked.
- **Pinned actions:** `actions/setup-node` 7.1.0 to 7.2.0 (#48) in `publish.yml` and
  `action.yml`, `softprops/action-gh-release` 3.0.4 to 3.1.0 (#52) in `publish.yml`.

---

## v6.9.0 - Claude Opus 5.6 and Audits That Ask First (2026-12-21)

### Added

- **Claude Opus 5.6 (`claude-opus-5-6`)** in `model-routing-patterns`,
  `prompt-caching-patterns` and the default model map (`scripts/_common.py`). Opus
  5.5 stays supported. `kb/reference/model-compatibility.md` 1.8.0 compares the two
  row by row with Anthropic's page for each row, and names what an application
  must check before it switches: 30-day data retention, edited earlier turns,
  `schema_enforcement_failed`, and thinking blocks tied to one account. Sonnet 5.6
  is in the reference tables; new Aider configurations keep `claude-sonnet-5-5`.

### Changed

- **Security skills give guidance by default.** `security-patterns`, `/cve-scan`
  and the `security-auditor` agent answer the question asked and write no files.
  The full audit starts only on an explicit request for an audit, a pen-test style
  review, a full or end-to-end security review, or report files.
- **A multi-agent security audit shows its plan and cost first.** `/workflow
  security-audit`, and `/orchestrate` or `/swarm` with an audit as the task, return
  scope, phases, agents and an estimate of time and model spend, then stop until the
  user says yes. Silence and the original request do not count. The estimate comes
  from `app/skills/workflow/scripts/audit_estimate.py`: file sizes in scope and the
  usage of recorded agents, or of an earlier audit with `--earlier-run`. The security
  audit workflow for other editors has the same gate, and creates issues only when
  asked.
- **A second agent checks each audit finding before it is reported.** A new, read-only
  `security-auditor` tries to disprove every finding and returns kept, downgraded or
  dropped, with the reason. `/workflow security-audit` now has 8 agents.
- **Security results can be "needs validation".** A claim that depends on a fact
  outside the repository is reported with the missing fact and without a severity.
- **`/cve-scan` asks before package names leave the machine**, unless the user asked
  for that scan in the same request. The new `cve_scan.py --dry-run` lists each audit
  command and what it sends, and runs nothing. Direct script calls work as before.

### Fixed

- **The Antigravity command guard blocks input it cannot read.** Since agy 1.5.25 a
  `PreToolUse` hook that exits non-zero lets the command run. The generated adapter
  did that for malformed, oversized (over 1 MiB) or slow input; it now answers
  `deny` with a reason. Run `ai-toolkit update` to replace the installed adapter.

### Ecosystem

- Phase 0 sync of 13 tools: 9 drifted. Reviewed Claude Code 2.1.354, Codex 0.179.0
  and agy 1.6.1 (`kb/history/completed/ecosystem-sync-20261221.md`).
- **`claude-switch` profiles without shared config.** Claude Code 2.1.347 and later no
  longer load `~/.claude/CLAUDE.md` and `~/.claude/rules` in a named profile.
  Profiles made with `--share-config` keep them through their links;
  `kb/howto/claude-account-profiles.md` shows how to add the links to the others.
- `hook-creator` and the hooks catalog describe the `Interrupt` event, which Claude
  Code now documents.

## v6.8.0 - Project Guard Rules (2026-12-20)

### Added

- **Project guard rules in `.claude/guards.json`.** A project can add its own
  `deny` and `ask` rules to `guard-destructive.sh` and `guard-path.sh`. A rule
  matches a command or a path and can narrow it by `branch`, `checkout`
  (`main` or `worktree`), `host` (one name or a list, for `ssh`), `container`
  (`docker exec`/`run` and the compose forms), `sql: "write"` for `psql` that
  changes data, `contains`, and `access: "any"` for files nobody may read.
  Rules only add limits, `deny` wins over `ask`, and an invalid file blocks the
  project's commands and edits until it is fixed. Check a file with
  `_project-guards.py --check`. SOP:
  `kb/procedures/sop-project-guard-rules.md`; a complete example is
  `tests/fixtures/guards/acme-app.json`.
- **`ask` reaches a person or becomes `deny`.** An attended Claude Code session
  (`CLAUDE_CODE_SESSION_ATTENDED=1`) gets a permission prompt; a session under
  SoftSpark Dispatch (`DISPATCH_SESSION_ID`) gets a question card that only the
  owner answers. Everything else, including `claude -p`, CI and other editors,
  gets `deny`.
- **The guards protect themselves.** A built-in `guard-files` rule asks before
  an agent changes, moves or deletes an existing `.claude/guards.json` or an
  installed guard script. A built-in `guard-settings` rule asks before an agent
  changes `hooks` or `disableAllHooks` in `~/.claude/settings.json`, or turns on
  `disableAllHooks` in a project's settings files.

### Fixed

- **`guard-path` checks the notebook path of `NotebookEdit`.**
- **Unknown git state counts as a match** in project rules, so a command whose
  branch or checkout cannot be read is not let through.

### Changed

- **Projects without a rule file start no extra processes** in the guards; a
  shell prefilter decides before Python runs.

## v6.7.0 - Large-File Splits and Tool Access That Matches the Instructions (2026-12-20)

### Added

- **Splitting very large files in `/refactor`.** A new reference,
  `app/skills/refactor/reference/large-file-split.md`, gives a method for
  bringing files over the size limit down: a verdict per file (SPLIT, KEEP or
  GENERATED) before any change, a few files at a time ranked by change
  frequency times size, characterization tests first in their own commit, one
  named move per commit with the tests unchanged, a revert limited to the files
  of a broken step, bugs fixed in separate commits, and `--follow` /
  `.git-blame-ignore-revs` for history. Written in our own words from four
  public refactoring skills; nothing copied.
- **`refactor-scan.py --oversized [--max-lines N]`** lists source files over the
  limit (default 500), longest first. It skips data, lockfiles, vendored code
  and migrations, and lists large generated files apart so a wrong guess shows.
- **Tool access check in `validate.py`** (`scripts/tool_access.py`). A skill or
  agent fails validation when its own instructions need a tool it is not
  granted: a bundled script or command it is told to run, an MCP tool it is
  told to call (exact server and tool), or a tool a skill with `context: fork`
  needs from its agent. Only executable command forms count, in `SKILL.md` and
  the skill files it links to; examples for the reader do not. A grant nothing
  can use is a warning.

### Changed

- **`/refactor` runs on `code-archaeologist`**, which can write files and run
  tests; `code-reviewer` could only plan.
- **`code-reviewer` is read-only** (Read, Grep, Glob and the knowledge base). It
  reports findings worth keeping to `documenter` or the caller instead of
  editing `kb/`, and asks the caller to run checks it cannot run.
- **One set of review verdicts.** The `code-reviewer` agent and the `review`
  skill both use `REQUEST_CHANGES`, `APPROVE` and `NEEDS_DISCUSSION`. A reader
  of the agent's `approval` field gets `REQUEST_CHANGES` instead of `rejected`,
  and `APPROVE` instead of `approved_with_changes` and `approved`.
- **`/review` treats the diff as data.** Command output sits between untrusted
  data markers, staged and unstaged changes are shown apart, and another base
  or PR stops with the command that writes the right diff.
- **`introspect` runs in the current conversation** instead of a fork into
  `debugger`.
- **`evolve`** says it works only in the ai-toolkit repository; it runs the
  installed `ai-toolkit validate <path>` without asking.
- **`chaos-monkey` and `night-watchman`** steps now do what their tests check:
  an injected delay is removed after the test, failed or not, and dependency
  updates stay within the declared ranges (larger jumps are only reported).

### Fixed

- **`refactor-scan.py` found no repository root in a git worktree.**
- **The `review` secret scan skipped added lines whose content starts with
  `++`**, and with `++ ` it took the line for a file header and skipped the
  rest of the hunk. A "No newline at end of file" marker no longer shifts the
  reported line number.

### Security

Permission changes, for review against `audit_skills.py --permissions`:

- **Grown, skills:** `analyze`, `explore`, `docs`, `brand-voice` and `briefing`
  may run their own bundled script (one `Bash(...)` pattern each, two for
  `brand-voice`); `evolve` may run `ai-toolkit validate`; `debug` and `docs`
  gain Edit; `plan`, `prd-to-plan`, `brainstorm`, `pr` and `refactor` gain
  Write to save what they produce.
- **Grown, agents:** 35 agents list the `rag-mcp` knowledge base tools their
  instructions call (`smart_query` and `get_document`, plus `hybrid_search_kb`,
  `crag_search`, `multi_hop_search` or `verify_answer` where named);
  `fact-checker` gains Grep and Glob; `orchestrator` gains TaskStop, which the
  constitution requires to stop finished agents.
- **Shrunk:** `code-reviewer` loses Edit; `review` replaces full Bash with its
  one script; `triage-issue` loses Agent; `orchestrate`, `swarm` and `workflow`
  lose TaskGet and TaskOutput; the `reviewer` template loses Bash.

### Ecosystem

- Ecosystem doctor snapshot refreshed. Claude Chat / Cowork, Cursor and Gemini
  CLI showed content changes without new headings (class A, no generator
  change).

---

## v6.6.0 - Longer Function and File Limits (2026-12-20)

### Changed

- **Function and file length limits in the common coding rules.** A function
  may now have up to 50 lines (was 20 to 30) and a file up to 500 lines (was
  300). The 20 to 30 line cap split ordinary UI builders and request handlers
  into helpers that only forwarded their arguments, and the 300 line cap
  flagged files with one cohesive concept. `app/rules/common/coding-style.md`
  1.2.0 → 1.3.0, and the generated `ai-toolkit-rules` skill of the Claude app
  plugin follows it.
- **Java method limit.** `app/rules/java/coding-style.md` 1.0.0 → 1.1.0: a
  method may have up to 50 lines (was 20 to 30); `java-rules` is regenerated.

### Ecosystem

- Ecosystem doctor snapshot refreshed. Nine registered tools showed content
  changes without new headings or marker changes (class A, no generator
  change).

---

## v6.5.0 - Writing Rules, Explainers and Kubernetes (2026-12-18)

### Added

- **`kubernetes-patterns` knowledge skill.** It reviews manifests, Helm charts and
  Kustomize overlays by failure mode before generating YAML. The six modes are:
  - insecure pod defaults;
  - privilege sprawl;
  - resource starvation;
  - fragile rollouts;
  - network exposure;
  - removed APIs.

  Each mode has a reference that loads only when the mode is in play.
  `reference/api-drift.md` holds the removed-API table from the Kubernetes migration
  guide and Helm 4's renamed flags. Every answer ends with an output contract:
  assumptions and version floor, modes addressed, trade-offs, validation, and
  rollback (including what cannot be rolled back).

  Other changes that come with it:
  - `devops-implementer` preloads the skill;
  - `docker-devops` no longer claims Kubernetes triggers, so k8s work routes here.

  Skill count: 116 → 117.

- **`/explain` writes a one-page explainer.** For a question with several
  parts, or one whose answer will be shared, the skill answers first, gives
  one panel per sub-question with diagrams inside the panel they illustrate,
  lists what it did not verify, and pins every `path:line` source to the
  commit it was read at (`app/skills/explain/reference/explainer.md`). The new
  `scripts/pin_sources.py` checks each range against `HEAD` (file in the
  commit, lines present, working copy unchanged) and returns GitHub and GitLab
  permalinks (an SSH config alias in the remote is resolved with `ssh -G`,
  which does not connect); it exits 1 when a source is not backed by the commit. The skill
  now allows `Bash` to run it.

- **One writing rule set for English and Polish** in
  `app/skills/brand-voice/reference/writing-rules.md`: 18 rules with the tells
  of each language, plus Polish calques and officialese. It loads on prose
  tasks only; `output-mode` and `documentation-standards` point to it.
- **`/brand-voice rewrite <text or file>`** rewrites a text so it reads like a
  person wrote it, with the same meaning and in the same language.
- **`tells.py`**, a checker that lists the tells in a text and compares
  before/after pairs for lost or added facts. See
  `kb/reference/writing-rules.md`.

### Changed

- **Rust rules cover the mistakes agents make in Rust.** `app/rules/rust/`
  (and the generated `rust-rules` skill) now:
  - configure lints once in `[workspace.lints]`;
  - deny `unwrap_used`, `expect_used` and `allow_attributes_without_reason`,
    while tests keep `unwrap` and `expect` through `clippy.toml`;
  - require a `reason` on every `#[allow]` or `#[expect]`;
  - allow one compiler wrapper only;
  - say to keep `target/` from filling the disk;
  - forbid a `std::sync::Mutex` guard across `.await`;
  - enforce `// SAFETY:` with `undocumented_unsafe_blocks`;
  - report a gate whose tool is missing as skipped, not passed.

  `verification-before-completion` states the same rule for every check: a
  gate that could not run did not pass.

- `brand-voice` now covers Polish text and no longer holds its own phrase list.
  Its description has new triggers, so it loads for comments, UI copy and
  rewrite requests too.
- **Contributor rule: no client material in this public repository.** Test
  fixtures, examples and docs use invented text or our own public texts
  (`AGENTS.md`).

### Ecosystem

- Phase 0 sync of 13 tools: 11 drifted, all class A or C, no generator change
  (`kb/history/completed/ecosystem-sync-20261218.md`). Cline's hosted service
  winds down after its move to Replit; the open-source extension and its
  configuration contract are unchanged.

### Known Issues

- **The second `ai-toolkit install` adds a trailing newline to
  `~/.claude/settings.json` (1 byte).** On a fresh install the last write to
  the file is `_install_skill_listing_budget()` in
  `scripts/install_steps/hooks.py`, which calls `json.dump(..., indent=4)`
  without a final `\n`; `_install_output_styles()` and `_install_env_vars()`
  in the same file write the same way. A second install leaves those keys
  alone, and the writers that still run (`merge-hooks.py` `save_json()`
  among them) end the file with a newline. From then on the file stays
  identical. 6.3.6 behaves the same way.

## v6.4.2 - GPT-6.3 Astra Routing (2026-12-12)

### Changed

- **GPT-6.3 Astra replaces GPT-6.2 Astra as the demanding OpenAI model.**
  `model-routing-patterns` names `--model gpt-6.3-astra --effort xhigh` for an
  approved read-only Codex review and keeps `gpt-6.2-astra` where the account's
  Codex picker does not list 6.3 yet (seen on 2026-12-12: Codex 0.174.0 with a
  ChatGPT sign-in refused it, 0.177.3 on another account ran it).
  `model-compatibility.md` 1.7.0 records its effort range (`low` to `max`, no
  `none`) and prices; `ai-engineer` and `llm-ops-engineer` compare it with
  `gpt-6.2-sol`.

## v6.4.1 - quality-gate blocks a Stop once (2026-12-12)

### Fixed

- **`quality-gate` no longer loops an agent that cannot fix the failure.** It
  blocked every Stop while a checker failed, including the continuation its own
  block caused (`stop_hook_active: true`). An agent without a shell, such as a
  read-only reviewer run with `claude --agent code-reviewer`, could neither run
  nor fix the checker and was sent back again and again. On that continuation
  the gate now prints `QUALITY GATE STILL FAILED: <check>. Not blocking again;
  report it.` on stderr and in the user-visible `systemMessage`, and exits 0.
  The first Stop still blocks with exit 2.
- **Two `quality-gate` tests no longer write through a link to the installed
  `ruff`.** `path_without bats` links every tool on `PATH`, so on a machine
  with ruff installed the stub was written through the link into the real
  binary (it failed with `Permission denied` on a Homebrew install). The tests
  remove the link before writing the stub.

## v6.4.0 - Browser and MySQL MCP templates, Dart LSP pack (2026-12-07)

### Added

- **MCP templates `chrome-devtools`, `playwright` and `mysql`** (31 templates).
  All three pin their package version (`chrome-devtools-mcp@1.15.0`,
  `@playwright/mcp@0.0.86`, `@benborla29/mcp-server-mysql@2.0.9`). The browser
  templates run headless with a throwaway profile; `chrome-devtools` also turns
  off usage statistics, CrUX lookups and update checks. `mysql` is read-only by
  default and reads the password only from `MYSQL_PASS` in `env`, never from
  `args`. The server choice is compared in `kb/reference/mcp-templates.md`.
- **`dart-lsp-pack` plugin pack** (3 packs). It ships the Claude Code plugin
  `dart-lsp`, whose `lspServers` entry runs `dart language-server
  --protocol=lsp` for `.dart` files, so Claude gets diagnostics after each edit
  plus definitions and references. `plugin install --editor claude
  dart-lsp-pack` links it to `~/.claude/skills/dart-lsp`, which Claude Code
  loads as `dart-lsp@skills-dir` at the next session start (verified with
  Claude Code 2.1.337). The Dart SDK must be on `PATH`; other editors are
  skipped.
- **`includes.claude_plugins` in pack manifests.** A pack can now bundle Claude
  Code native plugins under `claude-plugins/<name>/`. `validate.py --strict`
  checks each plugin manifest, rejects a name that collides with a core skill,
  and validates every language server entry: `command` (one executable) and
  `extensionToLanguage` (`.ext` keys) are required, and only the documented
  optional keys are accepted. For packs this is narrower than Claude Code
  itself: `lspServers` must be an inline object in `plugin.json` and/or a
  `.lsp.json` file at the plugin root. Claude Code also accepts `lspServers` as
  a path or an array; the validator rejects both forms for packs.
- **Claude Code `Interrupt` hook event (Claude Code 2.1.335).** `validate.py`
  and the plugin manifest schema accept `Interrupt` in hook configuration, and
  `hook-creator` lists it. The Claude Code changelog announces the event in
  2.1.335, but the hooks reference
  (code.claude.com/docs/en/hooks, checked 2026-12-07) does not document it yet,
  so its payload is unknown and no toolkit script is wired to it.

### Changed

- **`quality-gate` and `test-cohesion` no longer block when the test runner is
  missing.** A cohesion command whose runner is not installed (`bats` absent,
  exit 127) used to count as failing tests: `quality-gate.sh` blocked every
  Stop in a loop and `test-cohesion.sh` blocked every edit of a mapped file.
  Both now skip that check, keep the warning on stderr for logs, and on exit 0
  print one `{"systemMessage": ...}` object so Claude Code shows the user
  `QUALITY GATE SKIPPED` / `test-cohesion: SKIPPED` with the command. Tests
  that run and fail still block with exit 2. The JSON is emitted only in
  Claude Code and the Claude app (`AI_TOOLKIT_HOOK_FORMAT` unset); Augment,
  Gemini CLI and Devin keep the stderr warning.
- **Codex hooks follow Codex 0.173.0 and 0.174.0.**
  - Generated `PreToolUse` guards (`guard-destructive.sh`, `guard-path.sh`) set
    `onFailure: "block"`, so a crashed guard fails closed as in Claude Code.
    Codex releases before 0.173.0 ignore the key.
  - User hooks in `hooks.json` may carry `onFailure` (`continue` or `block`)
    on command and `mcp_tool` handlers; install used to reject the key. Like
    Codex, the merge rejects `block` on `SessionEnd`, `PreModelRequest`,
    `PostModelRequest` and on `async` command handlers.
  - `mcp_tool` handlers accept a non-negative integer `additionalContextLimit`
    (Codex 0.174.0).
  - The regenerated `.codex/hooks.json` changes content, so after updating
    open `/hooks` in Codex and review and trust the definitions again; the
    installer never bypasses hook trust.
- **Plan lifecycle is enforced.** `validate.py --strict` rejects a plan in
  `kb/planning/` without an open status (`proposed`, `approved`,
  `in_progress`) and a plan in `kb/history/completed/` without a closed one
  (`completed`, `superseded`, `obsoleted`); `category` stays `planning`.
  `sop-ecosystem-sync` adds Phase 7 Archive, `sop-release` Phase 0 runs
  ecosystem-sync Phases 2-7, and `sop-maintenance`, `documentation-standards`,
  `brainstorm` and `workflow` use the statuses. Nine finished plans moved to
  `kb/history/completed/`, including the Antigravity harness routing plan.
- **Skills adopt selected methods from obra/superpowers and mattpocock/skills**
  (both MIT), written in the toolkit's own words:
  - `review` adds a spec-conformance axis (missing, unrequested, wrong) and
    lists untracked files.
  - `debug` ranks 3–5 falsifiable hypotheses, tags temporary logs, and reports
    a missing test seam as a finding.
  - `subagent-development` records the task base, caps fix loops at 5 rounds
    (Constitution Art. I §4), keeps a checkpoint ledger, and ends with one
    whole-branch review.
  - `tdd` asks for the production change that breaks each test, rejects
    expectations derived from the code under test, and requires the full suite
    to be reported.
  - `plan` adds Consumes/Produces lines per task plus a consistency check.
  - `architecture-audit` scopes by `git log` hot spots and applies the
    deletion test.
  - `ubiquitous-language` checks stated behavior against the code.
- **Third-party attribution.** `NOTICE` now carries both upstream MIT notices.
  This also covers the `tdd` and `verification-before-completion` passages that
  were adapted from superpowers earlier without one. Each affected skill ends
  with a `Sources` note.

### Fixed

- **`plugin init` timeout no longer waits on zombies.** After killing a timed
  out init script, the process group probe counted a killed grandchild that
  PID 1 had not reaped yet as alive. `plugin.py` now reads `/proc` and ignores
  zombie members; without `/proc` (macOS) the signal probe remains.

### Deprecated

- **`puppeteer` MCP template.** `@modelcontextprotocol/server-puppeteer` is
  archived upstream, deprecated on npm and carries no security guarantees.
  The template still installs, but `mcp list` marks it `[deprecated]` and
  `mcp show`, `add` and `install` print a warning. Switch to `chrome-devtools`
  (Puppeteer-based, maintained by the Chrome DevTools team) or `playwright`.
  Nothing else is lost: both cover navigation, screenshots and scraping. The
  template is removed in the next minor release.

### Ecosystem

- **Registry sync of all 13 tools (2026-12-06).** Reviewed releases: Claude
  Code 2.1.337, Grok Build 3.33.23, Devin 3.16.16, GitHub Copilot 1.0.121,
  Gemini CLI 0.72.0, Cline 4.1.28, Roo/Zoo Code 3.100.0, aider 0.86.2,
  Augment 1.2.3, Google Antigravity App 2.38.0, Codex CLI 0.174.0 and
  opencode 2.4.5; Claude Chat/Cowork has no public semver and its release
  notes moved to claude.com/changelog. Only Codex and Claude Code needed
  changes (above). Record: `kb/history/completed/ecosystem-sync-20261206.md`.
- **Gemini CLI 0.72.1 reviewed (2026-12-07, class A).** The patch only adds a
  60-second overall limit to the `google_web_search` tool; hooks, agents,
  settings and extensions are unchanged.

### Release notes

- Skill body budget unchanged: the largest body (`design-engineering`, 17197
  bytes) is less than 2000 bytes under `SKILL_BODY_BUDGET_WARN` (18000), so the
  threshold stays. Counts unchanged: 116 skills, 44 agents.

## v6.3.6 - State publish on Docker Desktop bind mounts (2026-12-05)

### Fixed

- **State writes no longer fail as a "concurrent ai-toolkit state change" on a
  Docker Desktop bind mount.** After publishing, the writer checks that the
  state it swapped out is the one it read, and that check still compared
  inodes, which macOS file sharing can renumber on rename (2 of 300 writes on
  6.3.5). It now compares presence and content digest; a concurrent writer
  still changes the digest. With 6.3.6, 3000 writes and 15 full updates in a
  container with a bind-mounted `$HOME` ran without a failure.

## v6.3.5 - State writes on Docker Desktop bind mounts (2026-12-05)

### Fixed

- **Install and update no longer fail at random on a Docker Desktop bind
  mount.** macOS file sharing can report a new inode for a file after a
  rename, and the state writer then refused its own `.state.lock` with
  "ai-toolkit state lock identity changed" (152 of 300 writes in a container
  whose `$HOME` was a bind mount). The lock now carries a per-writer token,
  and the lock and private temporaries are recognised by the SHA-256 of what
  this writer wrote when the inode no longer matches. A lock that another
  writer replaced is still refused and kept at its recovery name.

## v6.3.4 - Containers and empty MCP configs (2026-12-05)

### Fixed

- **`guard-path` no longer blocks an existing user directory.** A path under
  `/Users/<name>` or `/home/<name>` passes when that directory exists on disk,
  so a container that mounts host projects at the host path while running as
  another user can work in them. A guessed username still does not exist and
  is still blocked.
- **An empty editor MCP config counts as no settings.** Antigravity creates
  `~/.gemini/config/mcp_config.json` empty, and `inject-mcp` and
  `mcp install` stopped with "contains invalid JSON" instead of writing the
  server into it.

## v6.3.3 - Antigravity read-only mode restored (2026-12-02)

### Security

- **Read-only Antigravity tasks are enforced again.** v6.3.2 passed
  `--disable-slash-commands`, and agy 1.5.22 then prints "--mode plan has no
  effect while slash command expansion is disabled": a read-only task ran shell
  commands without review. The wrapper no longer passes the flag, so plan mode
  denies them again. The task prompt always starts with fixed text, so no
  slash command can expand from it.

### Fixed

- **Read-only tasks that ended without a result.** A shell command denied in
  plan mode ended the agy turn before the structured result, so the bridge
  reported `TASK_FAILED`. A read-only prompt now says shell commands are
  denied, asks for the file read, list and search tools, and has the model
  report an unrunnable verification target as `not_run`.

## v6.3.2 - Antigravity agent roles and OpenCode symlinks (2026-12-02)

### Fixed

- **OpenCode skills beside user symlinks.** A global `--profile full` install
  aborted with "Refusing symlinked OpenCode skill destination" when
  `~/.config/opencode/skills/` held a user-linked skill, such as one installed
  for another tool. The generator now preserves a symlinked skill directory or
  `SKILL.md` under its entry name without following the link, and still never
  writes through it.
- **Antigravity tasks with an agent role.** Every bridge request that named an
  agent failed with `TASK_FAILED`: under `agy --agent` the model answered in
  prose and never returned the structured result. The wrapper now reads the
  role from the trusted toolkit-managed Antigravity definition and sends it as
  guidance in the task prompt, and rejects a run whose runtime loads an agent.
  The unused `agy agent` inventory call is gone.

### Security

- **No slash-command expansion in delegated tasks.** The Antigravity bridge
  passes `--disable-slash-commands`, so task text cannot trigger agy commands
  or skills.

## v6.3.1 - Installed PRD visual companion (2026-12-02)

### Fixed

- **Installed `/write-a-prd` helper.** Changed the optional visual companion
  command from a cwd-relative path to
  `${CLAUDE_SKILL_DIR}/scripts/visual-server.cjs`, added `--help` support and
  the required Apache-2.0 SPDX header. The skill-helper gate now fails when any
  shipped skill with a `scripts/` directory lacks a documented installed-safe
  invocation.

## v6.3.0 - Current editor contracts and audited Antigravity routing (2026-12-02)

### Added

- **Audited Claude-to-Antigravity task bridge.** Added
  `scripts/antigravity_harness.py` and a read-only SessionStart capability hint.
  Claude can dispatch one bounded task to the unmodified POSIX/WSL `agy` runtime
  with an exact available Neon model and canonical agent role. Credentials stay
  inside Antigravity; the wrapper rejects dirty or non-isolated worktrees,
  hidden Git index flags, ignored changes, permission denials, runtime mutation,
  unowned paths and malformed or incomplete event streams.
- **Grok Build Terminal UI adapter.** Added `.grok` hooks, agents and skill
  catalogue output under the existing Cursor selection, with ownership-safe
  install, update and cleanup alongside the separate `.cursor` surfaces.

### Ecosystem

- **Claude Code 2.1.332+ (B).** Added fail-closed destructive-command checks for
  `PreSkillShellCommand`, including minimum-version merge and Claude app export.
- **Augment 1.x (B).** Added lossless JSONC updates, project MCP configuration,
  `PromptSubmit` usage tracking and the current agent schema.
- **Aider advisory mitigation (D).** Fresh configuration disables Architect
  Mode while CVE-2026-10175 has no patched stable release. Existing YAML is not
  rewritten.
- **All 13 integrations reviewed.** Refreshed supported versions, native paths,
  hook contracts and current model references without changing user model,
  effort, permission or budget selections.

### Changed

- **Devin lifecycle coverage.** Added `SessionStart` and `SessionEnd` handlers;
  unsupported events remain documented rather than receiving invented hooks.
- **Release inventory.** Skills remain 116 and agents remain 44. Bats coverage
  increased from 2,047 to 2,049 cases. The largest skill body remains
  `design-engineering` at 17,197 bytes, so the 18,000-byte warning threshold is
  unchanged.

## v6.2.0 - Issue workflows, PR evidence and private session handoffs (2026-11-18)

### Added

- **Existing-issue triage.** Pass a GitHub issue number or URL to `/triage-issue`
  to review the report, later replies and current code. New reports are checked
  for duplicates in both open and closed issues.
- **Dependency-aware publication.** `/prd-to-issues` records and verifies
  native GitHub blocker relationships for approved slices. Text links remain
  available when the API or permissions do not support native links. Local
  receipts allow interrupted publication to resume without blindly retrying.

### Changed

- **Debugging and pull requests.** `/debug` reruns the original symptom check
  after the fix and records failures per trial for intermittent issues. `/pr`
  reports before/after evidence, affected callers and any recovery beyond a revert.
- **Session handoffs.** Generated summaries omit raw assistant replies and
  select fields from the five most recent checkpoints. Common credential
  patterns are filtered. Source checkpoint files are preserved, so sensitive
  values still need to be redacted before writing them. The shared hooks omit
  previous-format summaries until a new Stop event writes a structured one.

The catalog contains 116 skills and 44 agents. The largest skill body,
`design-engineering`, remains 17,197 bytes, within the 18,000-byte warning threshold.

## v6.1.0 - Editor compatibility and model routing (2026-11-18)

### Ecosystem

- **Auggie 1.x and 0.x (B/E).** Select tool names for the installed CLI and
  match both generations of hook events. Upgrades preserve user hooks and
  roll back partial agent rewrites.
- **Devin file hooks (B).** Check writes, notebook edits and every file in a
  patch, including move destinations. Failed edits no longer produce change
  notifications.
- **Aider configuration (B).** Preserve user-edited local and global YAML,
  including model choices, through install, reset and uninstall.
- **OpenCode 2.3.1 (B).** Emit agent colors as quoted six-digit hex values so
  the client displays them. The release review covers all 13 integrations.

### Model routing

- **Claude and Codex.** Removed 11 hard-coded model choices in delegation
  examples. The optional read-only Codex route for defensive source review
  uses GPT-6.2 Astra at `xhigh`. Model references now cover GPT-6.2 Sol and
  Claude Fable 5.2.

The catalog contains 116 skills and 44 agents. Bats coverage increased from
2,037 to 2,038 cases. The largest skill body is `design-engineering` at 17,197
bytes, within the release SOP's 18,000-byte warning threshold.

## v6.0.0 - Defensive security audits and CLI compatibility (2026-11-18)

### Breaking change

- **Security auditor.** Restricted `security-auditor` to defensive source and
  configuration review, dependency assessment and local verification of fixes.
  The agent no longer provides active penetration testing or exploit development.
  Update custom workflows that used it for these tasks before upgrading. Existing
  defensive workflows can continue using the same agent name.
  The canonical tool list is `Read`, `Grep`, `Glob` and `Bash`. The profile
  instructs the agent to use Bash for local inspection, reviewed scanners and
  isolated tests. Runtime enforcement depends on the client.

### Fixed

- Fixed redirected output from `claude-switch status`, `codex-switch status`
  and `llm-status` on Windows code pages that cannot encode the progress bar.
- Antigravity keeps all 13 legacy workflows alongside their replacement skills.
  Install and doctor messages now point to the migration steps for each client.
  Doctor also detects unmigrated files in Google's global `global_workflows`
  directory. [Compatibility decision](DECISIONS.md#keep-antigravitys-13-legacy-workflow-files-2026-11-17)

### Maintenance

- Updated the pinned GitHub Release action to v3.0.4 and refreshed the
  ecosystem snapshot after reviewing all 13 integrations.
- The largest skill body, `design-engineering`, is 17,197 bytes. The warning
  threshold stays at 18,000 bytes under the release SOP's budget rule.

## v5.5.0 - Current editor contracts and OpenCode V2 (2026-11-06)

### Ecosystem

- **OpenCode V2 and V1 compatibility:** `scripts/generate_opencode_plugin.py`
  emits the documented `id/setup/server` contract for V2 and V1 **1.18.29+**.
  Upgrade older V1 clients before using this plugin, then run `ai-toolkit update`
  to regenerate managed copies. `doctor` warns about obsolete V1-only exports.
  Scoped global/project IDs avoid native collisions; advisory work has one owner
  per location, while safety guards execute in every registered layer. The
  current V2 package is `@opencode/cli`; `opencode-ai` still publishes V1.
- **Claude guard failure policy:** destructive-command, home-path and
  configuration guards use `onFailure: block` on Claude Code **2.1.295+**.
  Legacy entries migrate without duplication; hooks owned by other plugins
  survive. Older clients do not have this infrastructure-failure guarantee.
- **Codex, Gemini and Devin:** Codex refresh accepts the two diagnostic
  model-request events. Gemini advisory hooks return native JSON and save native
  completion responses; Devin prompt/edit hooks emit event-labelled context.
- **All 13 integrations reviewed:** refresh release metadata and the ecosystem
  snapshot, distinguish stable/preview channels, and pin Auggie's stable v0
  references. User model, effort and approval selections remain unchanged.

### Fixed

- **One Claude Stop checker:** remove the duplicate advisory handler from the
  global and app manifests. `quality-gate.sh` keeps PHPStan advisory through
  `quality-check.sh --php-only`, preserving checker precedence and Makefile
  settings. PHPStan now runs synchronously on Stop and TaskCompleted (#43).
- **OpenCode guard execution:** replace the unsupported Bun stdin path with real
  subprocess execution in both APIs. Denial, missing guards, crashes and timeouts
  block tools. Transactional generation refuses user-owned collisions and
  symlinked destinations; lifecycle cleanup releases advisory ownership.
- **Isolated release smoke:** `scripts/release.sh` installs the packed artifact
  in a disposable, network-disabled container with no mounts and the OS user's
  default home. Host settings are not used as a smoke sandbox.

### Changed

- Hook entries: 29 to 28 across the same 14 Claude events. Skills remain 116 and
  agents remain 44. Bats coverage grows from 2012 to 2037 tests.
- Refresh compatibility documentation and remove stale inventory counts from
  the backward-compatibility policy. All protected public surfaces remain.
- Skill body budget is unchanged: the largest body remains `design-engineering`
  at 17,197 bytes, less than 2,000 bytes below the 18,000-byte warning threshold,
  so the release ratchet does not apply.

---

## v5.4.2 - Teammate readiness and editor compatibility (2026-10-27)

### Fixed

- CLI documentation export now allows up to 16 MiB of captured generator output.
  The full catalogue crossed Node's default 1 MiB limit and broke `llms-txt` and
  `generate-all`; buffer failures now report their cause instead of an empty
  message, and an overflow leaves the previous full export intact.
- Account-switch wrappers forward parent-directed SIGHUP/SIGTERM to their own
  Claude/Codex client and reap it, preserving exit status. Terminal process-group
  SIGINT is not delivered twice. Isolated fake-client tests reproduce the former
  orphan-process leak; already-running clients still need separate inspection.
- Claude orchestration checks teammate startup before waiting for work. A
  documented external-import consent gate explains apparently hung split-pane
  teammates launched in module directories. The advisory idle reminder uses
  native teammate shutdown and does not demand edits from read-only reviewers.
- Codex search-first guards no longer re-arm on their own hook continuation or
  recognized conversational handoffs, and honor `stop_hook_active`. SubagentStop
  emits native JSON. Identical advisory/state hook invocations are paired across
  global and project layers when native session/turn identity is available;
  permission guards, different runtimes and unrelated user hooks still execute.
- Codex MCP refresh preserves omitted user approval and tool-filter fields for
  an unchanged connection. Explicit empty allowlists remain empty. Different
  endpoints or authentication contexts do not inherit previous trust.
- Native Windows state reads use binary mode and exclude NTFS creation-time
  differences from stable-read identity (#39). Python tests isolate USERPROFILE
  together with HOME so test data stays out of real Windows profiles (#41).
- Antigravity workflow warnings use the current October 19 retirement date.
  Same-named native skills remain the replacement; legacy files are retained
  for older clients under the existing compatibility policy.

### Changed

- Reviewed all 13 integrations against current official references. Copilot
  metadata recognizes `userPromptTransformed`; Antigravity documents six native
  lifecycle events while the toolkit still wires its three useful handlers.
- Updated model reference guidance for GPT-6.1 Terra and the completed GPT-5.5
  retirement in ChatGPT-authenticated Codex. Runtime model choices are unchanged.
- Corrected stale architecture summaries to the existing 29 hook entries across
  14 events; this release does not add a Claude lifecycle event.

---

## v5.4.1 - Retry delay for rate-limited usage reads (2026-10-15)

### Changed

- **Publish workflow:** `actions/setup-node` 7.0.0 to 7.1.0 (#37) in
  `publish.yml` and the composite `action.yml`, pinned by commit SHA
  (verified against the upstream `v7.1.0` tag).
- **One error line per account:** `llm-status` and `codex-switch status` no
  longer print a separate `<account>: refresh failed (<code>)` line under the
  table; the code stays in the account's `Unavailable:` row. JSON output is
  unchanged apart from the field below.

### Fixed

- **No retry time on a rate-limited usage read:** `scripts/claude_usage.py`
  dropped the provider's `Retry-After` header on HTTP 429, so `llm-status`
  showed `rate_limited` without saying when the endpoint accepts requests
  again. A valid header (delay seconds or HTTP date, at most seven days) now
  shows as `Unavailable: rate_limited, retry in 40m` and adds
  `retry_after_seconds` to the account's JSON `usage`. Other header values are
  dropped. `rate_limited` refers to the usage endpoint, not an exhausted
  subscription limit (`kb/howto/claude-account-profiles.md`).

---

## v5.4.0 - Remaining DSH code removed (2026-10-10)

Development of the SoftSpark DSH plugins has ended and their repositories are
archived. This release removes what 5.0.0 left behind for DeepSeek Harness
(DSH): the deprecation stubs it announced for "the next minor", and the
migration of old DSH project files.

### Ecosystem

- Drift review: ten tools report documentation edits that change nothing the
  generators emit (class A). The two Claude Code marker flips (`Stop`,
  `output style`) come from page chrome on the docs landing page, a CSS
  comment and a navigation label, not from a capability change. Snapshot
  refreshed.

### Removed

- **BREAKING for callers of the retired names: `ai-toolkit dsh` and
  `--editors dsh`.** Both only warned from 5.0.0 to 5.3.5. `ai-toolkit dsh ...`
  is now an unknown command (help, exit 1) and `--editors dsh` fails with
  `Unknown editor: 'dsh'`. `dsh` leaves the protected CLI surface in
  `app/surface.json`; see `DECISIONS.md`, "DSH leftovers removed".
- **Migration of old DSH project files.** The toolkit no longer recognises the
  `dsh` owner in `.agents/.ai-toolkit-skill-owners`, the
  `.ai-toolkit-dsh-adapted` and `.ai-toolkit-shared-adapted` wrapper markers,
  `dsh` in a registered project's editors, or the `dsh` key in `state.json`.
  A project that ran `update` on any release from 5.0.0 to 5.3.5 is already
  converged and is not affected. One that did not: `ai-toolkit update` fails
  for it with `Unknown editor: 'dsh'`, `install --local --editors codex` stops
  with `Refusing invalid skill-surface owner marker`, and `uninstall` leaves
  the marker and the old wrappers in place. Run `ai-toolkit update` once on
  5.3.5 before upgrading, or follow the manual steps in
  `kb/history/completed/dsh-integration-removed-20261010.md`.
- **`kb/reference/dsh-compatibility.md`.** Rewritten as the removal record
  above and moved to `kb/history/`; README, `AGENTS.md` and the reference
  docs no longer mention DSH.
- Test count: 2009 → 2003 (six tests of the removed behaviour).

### Fixed

- **`inject-mcp` and `remove-mcp` reach every `claude-switch` profile.** With
  the default target they passed `$HOME` to the editor writers as an explicit
  home, which pins Claude to `~/.claude.json` only, so an injected server never
  reached `<profile>/.claude.json`. A profile then saw it only through
  `~/.mcp.json`, which Claude Code treats as project scope and asks about per
  project: rejected once, the server was off in that project for good. The
  default target now resolves like `mcp install --scope global` (every
  registered profile, `CODEX_HOME`, `COPILOT_HOME`, `CLAUDE_USER_DATA_DIR`),
  and `uninstall` cleans injected servers from the same set. An explicit
  target directory still pins every editor to it. Servers injected before
  this release reach the profiles on the next `inject-mcp` of the same
  template.
- Three pytest cases cover inject, remove and uninstall cleanup across
  profiles and an explicit target that leaves them alone; the inject bats
  suites unset the editor and `claude-switch` environment overrides.

---

## v5.3.5 - No orphaned constitution heading in CLAUDE.md (2026-10-08)

### Ecosystem

- Drift review: documentation edits for Claude app, Gemini CLI and Codex CLI
  change nothing the generators emit (class A); snapshot refreshed.

### Fixed

- **Orphaned `## Project Constitution` heading:** when the constitution import
  sat a blank line below its heading, removing the import (the constitution
  is global since v5.0) left the heading in `CLAUDE.md`, and
  `adopt-agents-md` then kept it there as the only line besides the import.
  The heading now goes with its import, `adopt-agents-md` drops a heading
  without an import, and `install --local` (so `update`) removes one an
  older release left at the end of `CLAUDE.md`.

---

## v5.3.4 - update names CLAUDE.md-only projects, current models (2026-10-08)

### Ecosystem

- Drift review: documentation edits for Claude app, Gemini CLI and Codex CLI
  change nothing the generators emit (class A); snapshot refreshed.

### Changed

- **`update` names projects that still keep instructions in CLAUDE.md:** after
  propagating to registered projects it lists every project whose instructions
  live only in `CLAUDE.md` (no `AGENTS.md`), which agents other than Claude
  Code do not read, with the `ai-toolkit adopt-agents-md` fix. The per-project
  hint used to be hidden in the parallel run's output. `--json` reports them as
  `claude_md_instructions`.
- **Current models in skills and defaults (reviewed 2026-10-08):** Claude
  Haiku 5.5 (`claude-haiku-5-5`, effort `low` to `max`, default `medium`)
  replaces Haiku 4.5 in `model-routing-patterns`, `prompt-caching-patterns`
  (Sonnet 5.5 and Haiku 5.5 now cache from 512 tokens) and
  `model-compatibility.md`. The Codex reference adds `gpt-6.1-sol`, the
  recommended model for complex coding, replacing `gpt-6-sol`. The concrete
  defaults generators emit (Aider's model) move from `claude-sonnet-5` to
  `claude-sonnet-5-5`, and `haiku` to `claude-haiku-5-5`.
- **Publish workflow:** `softprops/action-gh-release` 3.0.2 to 3.0.3 (#35;
  safer handling of malformed GitHub API errors), pinned by commit SHA.

### Fixed

- **Older CLAUDE.md template not recognized:** a `CLAUDE.md` that is still the
  untouched `[Project Name]` template, but with an extra blank line an older
  install left when it removed a section, counted as project instructions.
  `install --local` (and `update`) kept it instead of moving it to
  `AGENTS.md`, and `uninstall` kept it too. Template matching now ignores
  blank-line runs.

---

## v5.3.3 - This repository runs on its own AGENTS.md (2026-10-08)

### Ecosystem

- Drift review: documentation edits for Claude Code, Claude app, GitHub
  Copilot and Gemini CLI change nothing the generators emit (class A);
  snapshot refreshed.

### Changed

- **The repository follows its own AGENTS.md model:** this repo's
  instructions moved from `CLAUDE.md` into a committed `AGENTS.md`
  (`ai-toolkit adopt-agents-md`), and `CLAUDE.md` imports it. `generate:all`
  no longer writes the generated instruction core over it (`generate:agents`
  is gone), the npm package no longer ships an `AGENTS.md`, and `doctor`,
  `release.sh` and the publish workflow stop expecting one. A test fails if a
  build script redirects into `AGENTS.md` again.

### Fixed

- **Stale docs:** `app/ARCHITECTURE.md` still said Codex and OpenCode get
  toolkit rules in the project `AGENTS.md`; they get them in
  `$CODEX_HOME/AGENTS.md` and `~/.config/opencode/AGENTS.md` since v5.3.0.
- **Python floor note:** `AGENTS.md` pointed at a `ci.yml` workflow that no
  longer exists; the floor is the `python-floor` gate (`PY_FLOOR_IMAGE` in
  `scripts/release.sh`).

---

## v5.3.2 - install --local installs the global layer first (2026-10-08)

### Ecosystem

- Drift review: documentation edits for Claude Code, Claude app and Gemini
  CLI change nothing the generators emit (class A); snapshot refreshed.

### Changed

- **Global first, then the project:** `install --local` (and `update
  --local`) now runs the global layer before the project, the same pass
  `ai-toolkit update` runs: the recorded global profile or modules, and the
  recorded global editors plus every selected editor that has a global surface.
  Everything a client can load from `$HOME` is installed once there, and the
  project only gets what no global surface can hold (`AGENTS.md`/`CLAUDE.md`,
  settings, language rules, per-project editor files). A project-only install
  no longer leaves Codex or OpenCode without toolkit rules. `--no-global` skips
  the global layer; `ai-toolkit update` passes it to each registered project
  after its own single global pass.

### Fixed

- **`update` reset the profile:** with recorded modules, `ai-toolkit update`
  passed only `--modules`, so a `full` or `minimal` global install was
  re-recorded as `standard` and installed `standard` editor surfaces. The
  recorded profile now travels with the modules.

---

## v5.3.1 - Generated AGENTS.md stays out of CLAUDE.md (2026-10-08)

### Ecosystem

- Drift review: documentation edits for Claude Code, Claude app, GitHub
  Copilot and Gemini CLI change nothing the generators emit (class A); the
  ecosystem snapshot is refreshed.

### Fixed

- **Generated AGENTS.md imported into CLAUDE.md:** `install --local` (and so
  `update`) added `@AGENTS.md` to `CLAUDE.md` even when `AGENTS.md` was the
  toolkit's generated instruction core (`# AI Toolkit Instructions`, as in this
  repository or after `ai-toolkit agents-md`), so Claude loaded rules it already
  has from `~/.claude/rules/` twice. Such a file is no longer imported, an
  existing import is removed, and `adopt-agents-md` refuses to merge into it.

---

## v5.3.0 - Project-owned AGENTS.md, working Antigravity, MCP-aware rules (2026-10-08)

### Ecosystem

- Drift review for this release: Claude Code 2.1.290-2.1.294, Codex CLI
  0.161.0 and documentation edits for nine other tools change nothing the
  generators emit (classes A and C); the ecosystem snapshot is refreshed.

### Fixed

- **Antigravity hooks blocked file tools:** Antigravity runs every hook
  handler through `sh -c` from the directory that holds `hooks.json`, so the
  project command `python3 .agents/hooks/…` resolved to
  `.agents/.agents/hooks/…` and every matched tool call failed, including
  `view_file` and `write_to_file`. Commands are now `python3 hooks/…` for both
  `.agents/hooks.json` and `~/.gemini/config/hooks.json`. `PreToolUse` matches
  only `run_command`, the one tool the adapter inspects, and the always-empty
  `PostToolUse` and `PostInvocation` handlers are no longer registered.
- **Antigravity discarded every workspace rule:** `.agents/rules/*.md` now
  carry `trigger:` frontmatter. Code style, testing, security, workflow,
  quality standards, output mode and registered rules are `always_on`; the
  agent index and cross-language rules load on `model_decision`; language
  rules use quoted `glob` patterns. The agent index no longer repeats the skill
  catalogue, so every generated rule stays under the 24,000-byte cap.
- **Truncated global `GEMINI.md`:** The Gemini generator no longer inlines the
  agent and skill catalogues (both clients discover them natively), and a
  reinstall removes an unmarked pre-marker copy of the toolkit section after
  backing the file up to `~/.softspark/ai-toolkit/backups/`.
- **Legacy `.agent/skills` duplicate:** The skill pointer is written only to
  `.agents/skills/`; reinstall removes the copy an older release left in
  `.agent/skills/`.
- **MCP servers lost under claude-switch profiles:** each profile reads
  user-scope MCP servers from `<profile>/.claude.json`, but
  `mcp install --editor claude --scope global` wrote only `~/.claude.json` and
  new profiles started with none. Global Claude MCP install, removal and plugin
  MCP now write every registered profile (and an active `CLAUDE_CONFIG_DIR`
  under `HOME`); plugin collisions are checked in each one.
  `claude-switch add --share-config` copies the default account's `mcpServers`,
  and `doctor` reads usage evidence from the default profile.

### Changed

- **AGENTS.md holds the project's instructions for every agent:** Claude
  Code reads `AGENTS.md` since v2.1.277, but only without a `CLAUDE.md`, and
  Codex has no include syntax. `install --local` therefore treats the project
  `AGENTS.md` as project-owned: it creates it from the template only in a
  project without instructions, keeps an `@AGENTS.md` import section at the
  top of `CLAUDE.md`, and no longer injects toolkit sections into it (Codex,
  OpenCode and Copilot get toolkit rules from `$CODEX_HOME/AGENTS.md`,
  `~/.config/opencode/AGENTS.md` and `.github/copilot-instructions.md`).
  Sections an older release left there are removed after a backup, and
  `AGENTS.md` alone no longer marks a project as a Codex project. The new
  `ai-toolkit adopt-agents-md` moves an existing `CLAUDE.md` into `AGENTS.md`;
  `agents-md`, `codex-md` and `opencode-md` refuse to overwrite a project's
  own `AGENTS.md`. The project template is now `app/AGENTS.md.template`.
- **AGENTS.md is never truncated:** `install --editors codex` raises
  `project_doc_max_bytes` to 65,536 in `$CODEX_HOME/config.toml` (Codex reads
  global plus project AGENTS.md only up to 32 KiB by default; a larger user
  value is kept; uninstall removes the line), the global Codex `AGENTS.md`
  carries only registered rules whose MCP servers Codex has, and `install
  --local`, `adopt-agents-md` and `doctor` warn above Antigravity's 24,000-byte
  per-file cap. `doctor` also warns when Codex's two files exceed its limit.
- **MCP-dependent registered rules follow the client's MCP config:**
  `.agents/rules/`, project `AGENTS.md`/`GEMINI.md` and `~/.gemini/GEMINI.md`
  receive a registered rule only when one of the clients reading that file has
  its MCP server configured. `add-rule --requires-mcp` records the servers;
  otherwise they are inferred from `<server>-rules` names. Such rules end with
  an explicit "server unavailable, read `kb/` directly" fallback.
- **`rag-mcp-legal-rules` is opt-in:** enable it with
  `install --opt-in-rules rag-mcp-legal-rules` (stored per project with
  `--local`); `add-rule --opt-in` marks other rules the same way.
- **`doctor` checks Antigravity:** it fails on hook handlers that cannot find
  their runtime from the `hooks.json` directory and warns about stale hook
  namespaces, rules without a valid trigger and rule files above 24,000 bytes.
  A reinstall that writes an oversized file read by Antigravity also warns.

---

## v5.2.1 - Prompt intent boundaries and helper delivery (2026-10-05)

### Fixed

- **Prompt intent reminders:** Recognize bounded Polish and English words;
  avoid substring matches such as `ladybug` and `designer`, and ignore marked
  quoted/pasted content when selecting architecture or debugging context.
  Existing categories, priority, search-required flags and quiet/minimal modes
  remain compatible. No model or network call is added.
- **Hook helper delivery:** Include the adjacent Python classifier in global,
  plugin-core, Codex and Claude-app hook assets. Record its hash in diagnostics
  and compile it in the Python release gates.

### Changed

- **Bounded release checks:** Allow serial host/Linux Bats execution with
  `AI_TOOLKIT_RELEASE_TEST_JOBS=1` and cap each test container at 1 CPU,
  3 GiB memory, no swap and 512 processes without skipping any gate.
- **Compatibility evidence:** Reuse the same-day 5.2.0 integration review for
  the private helper asset, with a fresh online drift check. Skill/agent counts,
  model selections, permissions and skill-body budgets are unchanged.

## v5.2.0 - Project accounts and live usage (2026-10-05)

### Added

- **Project account routing:** Added `ai-toolkit claude-switch` and
  `ai-toolkit codex-switch` with isolated profile directories, native login,
  explicit account selection, directory bindings and worktree inheritance.
  The original default login remains in place. Named Codex profiles avoid the
  shared daemon and isolate SQLite state.
- **Live usage dashboard:** Added `ai-toolkit llm-status`, JSON output, colored
  quota bars and reset times for every registered account. Each invocation
  fetches current limits; failed accounts show explicit errors without old
  readings or zero placeholders. Claude uses its internal OAuth usage endpoint;
  Codex uses the native app-server. Neither path submits a model turn or saves
  quota snapshots. Claude token rotation remains owned by the native client.
- **Routing diagnostic baseline:** Added `scripts/benchmark_prompt_routing.py`,
  20 synthetic cases and the dataset contract. Results remain Inconclusive for
  routing decisions until independently labeled natural data is supplied.

### Changed

- **Explicit CLI surface:** Exposed all account and usage commands only through
  `ai-toolkit`; no extra executables or automatic shell overrides are installed.
  Profile guides document migration from development-preview aliases.
- **Release dependencies:** Updated checkout to 7.0.1 and setup-node to 7.0.0.
  Corrected the release-action pin to the verified commit behind its existing
  v3.0.2 tag. Action references use immutable commit SHAs.

### Fixed

- **Account isolation:** Rejected inherited Claude secure-storage overrides for
  named launches and logins, including empty overrides. Rejected named Codex
  remote/shared-state bypasses even after native global options.
- **Composite action input:** Passed `toolkit-version` through an environment
  variable as one quoted npm argument, preventing shell interpolation.
- **Hook runtime dependency:** Shipped `paths.py` alongside the installed helpers
  that import it. Status-line rendering does not collect or persist account quotas.
- **Release test isolation:** Isolated doctor fixtures from installed AI clients
  and their background updaters. Added Node.js, Git and jq to the Python-floor
  gate for the new CLI, worktree and prompt-hook integration tests.

### Ecosystem

- **Thirteen-target review:** Reviewed current documentation and Claude Code
  2.1.289 / Codex 0.160.0. Adopted compatible metadata drift; optional surfaces
  and already-handled deprecations require no new generator migration. Preserved
  selected models, effort levels and tool permissions. See
  `kb/history/completed/ecosystem-sync-20261005.md`.
- **Catalog and budget:** Skill count remains 116 and agent count 44. No new
  broad-access skill is introduced. The unchanged largest skill body does not
  permit lowering the body-budget threshold in this release.

## v5.1.0 - Conditional Codex delegation and editor compatibility (2026-10-02)

### Added

- **Conditional Claude-to-Codex routing:** Added local installed/enabled plugin
  detection in `scripts/claude_codex_capability.py`, plus runtime-agent checks
  in `/orchestrate`, `/workflow`, `/swarm` and agent-authoring guidance. Missing
  or disabled plugins retain native agents and configured models; detection
  never installs or enables a plugin.
- **Explicit executor lifecycle:** Added scoped task ownership, final-result
  collection, failure handling and verification guidance for `codex:codex-rescue`.
  Security prefers available Astra `xhigh`; hard debugging uses available Codex
  or native Opus `xhigh`. Security-package access remains separate.

### Changed

- **Claude role defaults:** Changed eleven implementation agents to Sonnet
  `high`, orchestration to Opus `high`, and the debugger to Opus `xhigh`.
  Explicit user choices and other clients' model settings remain authoritative.
- **Portable content:** Added scoped instruction filtering in
  `scripts/prompt_surfaces.py`; native agent, command and skill exports preserve
  model inheritance, frontmatter, resources and fenced examples.
- **Editor priorities:** Documented Claude Code, Codex and Antigravity as the
  recommended primary set. Other adapters, saved selections and `--editors all`
  remain supported.

### Fixed

- **Forwarding hooks:** Fixed the generic research reminder conflicting with
  Codex's forwarding-only wrapper, including quiet mode. Ship the detector with
  deployed hooks so an older npm-global package does not hide it.
- **Safe regeneration:** Fixed partial agent/command refreshes when a later
  scoped block is malformed. Preserve user collisions and literal marker examples.
- **Test isolation:** Fixed an uninstall fixture writing its registry lock to
  the real user home.

### Ecosystem

- **Augment (class B):** Replaced Claude tool aliases with documented native
  allowlists and removed the conflicting empty `disabled_tools` field. Reject
  unknown/empty tool grants, report unsupported orchestration, and preserve user
  files while adopting recognized legacy definitions.
- **Antigravity (class D):** Added same-named native skills for all 13 generated
  workflow commands in response to Google's deprecation notice. Retain legacy files,
  mark deprecation, preserve ownership during cleanup, and diagnose unmigrated
  commands. Native Windows keeps legacy output with explicit WSL/manual migration
  guidance instead of unsafe protected writes.
- **Dated compatibility review:** Reviewed all 13 integrations, refreshed the
  ecosystem snapshot, and corrected Codex's parsed-but-skipped prompt/agent hook
  markers. Skill count remains 116; agent count remains 44. The skill-body budget
  remains unchanged because the largest body still sits above the ratchet margin.

## v5.0.1 - Pre-commit gate fix, local release gates (2026-09-24)

Patch release. The fallback pre-commit hook no longer reports a failed linter as
passed. Releases now run every gate locally through `npm run release`, and
GitHub Actions only publishes the tag.

### Fixed

- **The fallback pre-commit hook no longer reports a failed or crashed linter
  as "Pre-commit checks passed".** It called `quality-check.sh`, the advisory
  Stop-hook script, which pipes the linter into `head -15` (the pipeline's
  status is `head`'s) and always ends in `exit 0`. A PHPStan run that died with
  `Child process error ... reached configured PHP memory limit: 128M` on the
  host still let the commit through. The hook now calls
  `quality-check.sh --blocking`: exit 1 when the checker fails or crashes (the
  output names the tool and its exit code), exit 3 when nothing ran, printed as
  `skipped (reason)` and never as "passed". A missing `quality-check.sh` is a
  skip too, and the hook blocks on any status it does not recognise. Advisory
  Stop behaviour is unchanged. Existing projects pick the new hook up on
  `ai-toolkit update`.
- **PHPStan runs with an explicit `--memory-limit`** (`1G`, override with
  `AI_TOOLKIT_PHPSTAN_MEMORY`) instead of the host `php.ini` 128M, in both
  modes. When the `Makefile` defines a `php-stan`, `phpstan` or `stan` target,
  `quality-check.sh` runs that instead, so the repo's own memory limit and PHP
  runtime apply.
- **`--blocking` gates Python projects on ruff only when they configured it**
  (`ruff.toml`, `.ruff.toml` or `[tool.ruff]`), the same rule `quality-gate.sh`
  follows, so a bare `pyproject.toml` does not start blocking commits.
- **`tests/test_install_git_hooks.bats` now really redirects `HOME`.** The
  fixture set it inside a command substitution, so the assignment was lost and
  the tests ran against the operator's installed `quality-check.sh`.

### Changed

- **Releases run every gate locally; GitHub Actions only publishes the tag.**
  `ci.yml` is gone, so nothing runs on a branch push or a pull request.
  `npm run release -- X.Y.Z` (`scripts/release.sh`, not shipped) checks the
  preconditions and version files, runs validate, evaluate, the audits,
  ShellCheck and the bats suite on the host, then bats in an `ubuntu:24.04`
  container as a non-root user and the Python floor (3.11: syntax, imports,
  pytest, ruff, mypy) and 3.13 in containers, packs and smoke-installs the
  tarball, tags, pushes `main` and the single tag ref, watches `publish.yml`,
  checks npm provenance and uploads the audit SARIF to code scanning.
  `--dry-run` stops before the tag, `--gates-only` checks a branch.
  `publish.yml` now only asserts that the tag equals `package.json`, generates
  the shipped files and publishes; its actions are pinned by SHA.
  `kb/procedures/sop-release.md` describes the new procedure; the release
  branch, PR and branch-CI wait are gone.

### Added

- 23 Bats cases: 16 for `quality-check.sh` in `tests/test_hooks.bats` (failing
  checker, PHPStan crash with exit 1 and with exit 0, skipped versus passed,
  minimal profile, disabled hook, memory-limit flag and override, Makefile
  target) and 7 in `tests/test_install_git_hooks.bats`, two of them end to end
  with the real hook and script.

## v5.0.0 - User-level rules, complete uninstall, DSH retired (2026-09-24)

Major release. Retiring DSH removes a capability behind protected CLI names,
which now only warn for one release. Common rules and the constitution move to
user level, and `uninstall` removes everything the toolkit installed. The release
passed 1910 Bats tests and 596 Python tests on macOS and Ubuntu.

### Changed

- **Rules that apply everywhere are installed once, at user level.** The global
  install writes the common rules (with their `paths` scoping, filtered by the
  install profile) and the constitution to `~/.claude/rules/ai-toolkit-*.md`.
  `install --local` no longer copies them into projects: Claude Code loads
  `.claude/rules/` from parent directories, so a project under a registered
  parent (a workspace folder installed with `--local`) loaded every rule twice.
  A project still gets a copy of a rule the global install lacks (every one
  without a global install, `git-team` for a `strict` project under a
  `standard` global install), and `.claude/constitution.md` only for `extends`
  amendments or without a global install. The next `update` removes the
  managed copies from every registered project, and the `@.claude/constitution.md`
  import from `CLAUDE.md` when nothing is left to import.
- **`uninstall` removes everything the toolkit installed.** Global uninstall
  first runs the local uninstall in every registered project, then removes the
  user-level install: `~/.claude/rules/ai-toolkit-*.md`, the toolkit sections
  of `~/.claude/CLAUDE.md`, the shipped output styles, every editor surface the
  installer writes (each generator now has a `discover`/`cleanup` pair built on
  one ownership-checked helper, `secure_fs.apply_owned_edits`), installed
  plugin packs, hooks and MCP servers added with `inject-hook`/`inject-mcp`,
  and the settings it put in `~/.claude/settings.json`
  (`outputStyle`, `env.CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`,
  `skillListingBudgetFraction` and its own `skillOverrides`, each only while it
  still holds the toolkit's value). Last, it archives `~/.softspark/ai-toolkit`
  (hook scripts, state, registry, session history, logs, plugins) to
  `~/ai-toolkit-backup-<time>.tar.gz`, verifies the archive and deletes the
  directory. `uninstall --local` also removes `.softspark-toolkit.lock.json`,
  `.softspark-toolkit-extends.json`, the fallback `pre-commit` hook (restoring
  `pre-commit.backup`), `CLAUDE.md` and `.claude/settings.local.json` while
  they are unchanged from the template, and unregisters the project. User
  content in shared files is preserved.
- **`doctor` counts only always-on rules as resident context.** Path-scoped
  user rules are reported separately as loading on demand.

### Removed

- **BREAKING: DeepSeek Harness (DSH) support is gone.** The toolkit no longer
  installs DSH project skills or manages DSH profiles. Following the
  deprecation path, the names survive this release only as warnings:
  `--editors dsh` is ignored with a warning, and `ai-toolkit dsh ...` prints
  the manual cleanup steps and exits 0. Both stubs go in the next minor.
- **Migration is automatic for projects.** A `.agents/skills` surface written
  for DSH is still recognised as toolkit-managed: `update` or
  `install --local` re-renders a surface shared with Codex (owners `codex` +
  `dsh`) as Codex-only and removes a DSH-only surface (owner `dsh`), and
  `ai-toolkit uninstall` removes both. A registered project that lists `dsh`
  among its editors is not an error; the entry is dropped.
- **DSH profiles are left alone.** Packages and presets that
  `ai-toolkit dsh install` put under `$DSH_HOME` (default `~/.dsh`) are no
  longer managed by the toolkit. Remove them with DSH itself, per profile:
  `dsh plugin --profile web remove @softspark/dsh-codex`,
  `dsh plugin --profile web remove @softspark/dsh-orchestrator`, then delete
  `$DSH_HOME/.agent-presets/softspark-orchestrator`. Details, including the
  leftover Claude Agent SDK pnpm override, are in
  `kb/reference/dsh-compatibility.md`, now a retirement note.
- Docs, SOPs and the supported-tools registry drop the DSH target (13
  registry tools instead of 14); release verification loses its DSH phase.

### Fixed

- **The global constitution now loads.** Every global install marker-injected
  `~/.claude/constitution.md`, which nothing imported. It is migrated to
  `~/.claude/rules/ai-toolkit-constitution.md`; user text in the old file is
  kept.
- **Toolkit hooks kept running after `uninstall`.** Uninstall stripped only the
  legacy `~/.claude/hooks.json`, while installs merge hooks and the status line
  into `~/.claude/settings.json`, and it left the hook scripts in place. Claude
  Code drops the `_source` tag when it rewrites `settings.json`, so uninstall
  now also matches toolkit hook signatures, and uninstall and
  `merge-hooks.py strip` both drop any handler or status line that runs a
  script from the toolkit hooks directory.
- **`ecosystem_doctor.py --update` kept baselines for removed tools.** The
  snapshot now drops tools no longer in `scripts/ecosystem_tools.json`.

### Ecosystem

- **Drift review (class A only)**: 11 of 13 tools showed documentation edits
  without heading changes; Claude Code 2.1.281 and Codex CLI 0.156.1 are patch
  updates. No generator change needed; snapshot refreshed.
- **DSH removed from the registry (class D)**: 14 tools become 13.
- **Permission and body-budget review**: no new skill permission grants; 14
  broad-access skills remain. Body thresholds stay unchanged: the largest
  skill is still 17197 bytes against the 18000-byte warning.

---

## v4.39.0 - Current-model skills and prompt compatibility (2026-09-23)

Minor release. Updates model-aware skills, agent examples and prompt adapters
while preserving user-selected runtime models and existing permission tiers.
The model refresh passed 2068 Bats tests and 456 Python tests. Validation covers
documented contracts and deterministic logic, not live model-quality benchmarks.

### Changed

- **Model guidance**: Refreshed active Claude model IDs and documented current
  Codex/OpenAI, Copilot and Claude selection/effort boundaries with dated sources.
  Kept existing agent tiers and user-selected runtime models; new agent templates
  inherit the parent selection unless an explicit tier is approved.
- **API skills and agents**: Updated Responses and native structured-output
  examples, cache behavior, semantic output validation, approved fallback,
  tenant-scoped response caching and usage-based cost calculations. Removed
  hardcoded rates and unsupported universal performance claims.
- **Prompt portability**: Adapted imperative Claude tier choices in Codex and
  Copilot prompts while preserving metadata-only mentions, code literals and
  provider API examples. Fixed multiline/backtick/fence preservation cases.
- **Model review SOP**: Added model/prompt review to ecosystem sync and separated
  offline contract validation from live model-quality evaluations.

### Ecosystem

- **Current model contracts (class B)**: Added dated GPT-6/Claude/Copilot model
  and effort guidance, including Claude Opus 5.5 and Fable 5.1, native structured
  outputs and provider-specific cache behavior. Updated the shared Claude API map.
- **Prompt preservation (class B)**: Extended Codex/Copilot adaptation without
  corrupting provider API examples, inline literals or metadata-only references.
- **Permission and body-budget review**: No new skill permission grants or tier
  overrides; 14 broad-access skills remain. Body thresholds stay unchanged because
  the largest canonical skill remains 17197 bytes against the 18000-byte warning.

## v4.38.0 - Editor compatibility refresh (2026-09-23)

Minor release. Updates Codex, GitHub Copilot and Claude contracts after a
source-backed review of all 14 integrations. Existing compatibility paths remain
available. Skills: 116; agents: 44; Bats tests: 2035 → 2059.

### Ecosystem

- **Codex plugins (class B)**: Added portable root `plugin.json` alongside the
  existing `.codex-plugin/plugin.json` compatibility manifest. Export verification
  checks that the two manifests agree.
- **Codex hooks (classes B/F)**: Added preservation of `mcp_tool` and `Interrupt`
  handlers and ignored matchers. Fixed Stop continuation decisions and connected
  MCP searches to the native search tracker in `scripts/generate_codex_hooks.py`.
- **GitHub Copilot (classes B/F)**: Preserved skill invocation controls, corrected
  the custom-agent character limit, and adapted permission/context/Stop responses
  for both CLI and VS Code in the Copilot generators.
- **Claude (classes B/F)**: Added model-switch hook schema support, corrected MCP
  hook and skill metadata, and diagnosed account-synced plugin collisions without
  automatically disabling organization-required plugins.
- **Cursor (class B)**: Fixed successful permission hooks to return explicit
  allow JSON while retaining destructive-command and wrong-home denials.
- **Devin/Windsurf (class D)**: Added a workflow-deprecation notice while retaining
  compatibility output. Refreshed secondary-tool sources, review dispositions and
  all ecosystem snapshots. Cline's upstream reference still labels TaskComplete
  and PreCompact as coming soon; emitted files do not guarantee event availability.

### Verification

- **Regression coverage**: Added native payload, merge-preservation, package
  manifest, synced-plugin and removal tests; 2059 Bats and 436 Python tests pass.
- **Permission review**: No new skill permission grants; the broad-access skill
  inventory remains 14. Skill body thresholds stay unchanged: the largest body
  is 17197 bytes against the 18000-byte warning threshold.

### Changed

- **Plugin removal**: Fixed empty shared-script directories left after the final
  Cursor/Gemini consumer removes a pack, including `--editor all`. Cleanup runs
  after transaction commit and preserves user files, caches and replaced paths.

- **Constitution Article V.3, Stop Finished Agents** — a background or
  teammate agent is stopped (Claude Code: `TaskStop`) as soon as the
  coordinator has the last message it needs from it, final report and any
  truncated tail included; it stays alive only while more work will be sent.
  Finished agents were being left idle.
- **`TeammateIdle` hook** — the inline reminder now also tells the coordinator
  to stop the agent once its final report is in. Hook entry count unchanged.

## v4.37.0 - Secrets at rest and commercial-message consent (2026-09-21)

Minor release. Turns a production ruling (no token, password or key stored in
plaintext; no marketing without consent and an opt-out) into a rule, skill
recipes, review items and a lifecycle hook. Hook entries: 28 → 29.

### Added

- **`secret-column-check.sh`** — advisory `PostToolUse` hook
  (`Edit|MultiEdit|Write`). When an edit to a schema, model or migration file
  declares a column whose name looks like a token, secret, password or key and
  nothing in that declaration marks it encrypted or hashed, it injects a
  secrets-at-rest reminder. Detection is `scripts/secret_column_check.py`
  (stdlib, mypy --strict, 33 unit tests) over SQL DDL, Doctrine, Laravel,
  SQLAlchemy, Django, Prisma, Rails, TypeORM/Drizzle/Sequelize and JPA. Only the
  text the edit wrote is scanned, each file + column is reported once per
  session, and a shell prefilter keeps Python off edits that mention no secret
  word. Run over the 427 entity and migration files of a production Symfony
  project, it reported no current entity and flagged, in old migrations, exactly
  the columns that had been created in plaintext. Silence with
  `CLAUDE_SKIP_SECRET_COLUMNS=1` or `AI_TOOLKIT_DISABLED_HOOKS`. Claude Code
  global hooks and the Claude app plugin (which now ships the scanner); editor
  generators do not emit it.
- **Secrets at rest rule** (`app/rules/common/security.md` 1.1.0): no token,
  password or key in a database in plaintext. A compared value is stored as a
  keyed HMAC, a value read back is encrypted, a value read back and looked up
  gets both, keys carry an id and rotate with a previous key, and a test over
  the ORM mapping enforces it. Comes from a production owner ruling of
  2026-09-18.
- **Commercial messages rule** (same file, one line so the always-on rule
  stays short): marketing only under the current consent for that channel and
  always with an opt-out, enforced at the single send choke point.
- **`security-patterns` references:** `reference/secrets-at-rest.md` (hash vs
  encrypt vs blind index, key ids and rotation, migrating plaintext, a
  SQLAlchemy recipe and a coverage test over the ORM mapping, all executed
  before shipping; the Doctrine and Messenger shape) and
  `reference/commercial-messages.md` (classification with no default, consent
  ledger re-checked at send time, one-click opt-out, the tests that prove it).
  The skill links both, gains a NEVER rule on plaintext at rest and the
  triggers `encryption at rest`, `marketing consent`, `unsubscribe`.
- **`review` checklist:** two Security items, secrets at rest and commercial
  messages.
- **`verification-before-completion`:** a new gate counts only after it has
  been seen failing on a planted violation (Common Failures row and a Key
  Patterns block).

### Fixed

- **`loop-guard.sh` advisory reaches Claude again:** since the script stopped
  forcing JSON output (for Codex), its Claude registration ran it in plain
  mode, where informational context is silent without
  `AI_TOOLKIT_HOOK_VERBOSE=1`. The repeated-action advisory was computed and
  never shown. `app/hooks.json` (and the Claude app plugin hooks) now run it
  with `AI_TOOLKIT_HOOK_FORMAT=json`, and a test pins JSON mode for both
  advisory `PostToolUse` hooks. Codex output is unchanged.
- **`claude-app` export test no longer fails after a local export:**
  `tests/test_claude_app.bats` asserted that `ai-toolkit-claude-app.zip` does
  not exist in the package directory, so the documented
  `ai-toolkit claude-app export --verify` run from the repo root turned
  `npm test` red. It now asserts that the test's own run did not create or
  change that file.

### Changed

- `app/claude-app/skills/ai-toolkit-rules/SKILL.md`, `app/claude-app/hooks/hooks.json`
  and `llms-full.txt` regenerated (`npm run generate:claude-app`,
  `npm run generate:llms`); `app/surface.json` gains `secret-column-check.sh`
  (additions only).
- **Hook counts corrected:** `kb/reference/hooks-catalog.md` claimed 29 entries
  while 28 were installed; README, `manifest.json`, the catalog and
  `kb/reference/unique-features.md` now all say 29, which is the real count
  with the new hook. The catalog's settings tree also lists `loop-guard.sh`,
  which it had left out.

### Ecosystem

- Doctor run: 10 tools drifted, none needed a generator change. Claude Code
  2.1.276 → 2.1.278, seven docs sites with content-only changes and an Augment
  marker flip (Notification is still documented on the hooks page) are
  class A. Codex CLI 0.155.0 dropped an "Events" heading (class A; every hook
  event marker is still present) and added the `SessionStart` source `fork`
  (openai/codex#44349), which the generated `startup|resume` matcher
  deliberately leaves out because a forked thread inherits its parent's context
  (class C, noted in `kb/reference/codex-cli-compatibility.md`). Snapshot
  refreshed.

## v4.36.1 - GNU parallel listed as a test dependency (2026-09-18)

### Fixed

- **`npm test` dependency is discoverable:** `npm test` runs `bats --jobs 4`,
  which needs GNU parallel. Without it bats executes 0 tests and exits 1, and
  nothing in the repo said so. `scripts/check_deps.py` now lists `parallel`
  under Optional with install hints (brew, apt, dnf, pacman, apk, zypper), so
  `python3 scripts/check_deps.py` prints the fix command. It stays optional:
  installing and running the toolkit never needs it, and `doctor` results do
  not change.
- **Docs:** `.github/CONTRIBUTING.md` and `CLAUDE.md` name GNU parallel next to
  `npm test`; the Release Verification SOP lists it under prerequisites and has
  a troubleshooting entry for `parallel: command not found`.

### Verification

- `tests/python/test_check_deps.py`: two pytest cases (optional, not required;
  apt install hint without failing the required check). Both fail on v4.36.0.

## v4.36.0 - Code Language golden rule (2026-09-18)

### Changed

- **Code Language golden rule:** the `golden-rules` output style requires code in
  English (identifiers, comments, docstrings, log and error messages, CLI help
  and output), matching the existing English-only rule for KB documentation.
  It holds when the user writes in another language and when neighbouring files
  are not in English. `Language Match` now states it covers chat replies only.
  End-user copy in l10n files keeps the product locale.

### Ecosystem

- Ecosystem doctor run for this minor release: 10 tools drifted since the
  v4.35.0 snapshot, all class A or C, so no generator changed. Claude Code
  2.1.273 -> 2.1.276 adds `syncClaudeAiSkills` / `syncClaudeAiPlugins` account
  settings (not adopted) and no hook event or config path; Gemini CLI's removed
  "Uh oh!" heading was a GitHub error page, not documentation; the other eight
  are content edits with no heading delta.

### Verification

- One new bats case asserts the section and the chat-only scope of
  `Language Match`, and fails on the v4.35.0 style. Test count: 2027 -> 2028.

## v4.35.0 - Token accounting repair and re-measurement harness (2026-09-16)

### Fixed

- **Session token counts:** `scripts/session_token_stats.py` reads usage once per
  API request. Claude Code writes one transcript line per content block and
  repeats the request's usage on each, so summing lines over-counted a real
  15-session corpus 1.9x (cache reads) to 2.6x (output) — the figures
  `/briefing --tokens` and its trend baseline showed. Repeated `uuid` records and
  `<synthetic>` error placeholders are skipped, and a subagent transcript is no
  longer picked as the latest session.
- **pack-codebase token budget:** tokens are estimated at the measured 0.44 per
  character for Claude's 4.7+ tokenizer instead of 4 characters per token, which
  had let a 100k pack reach roughly 180k real tokens.
- **Statusline comment:** the context bar's colour thresholds are documented as
  the code applies them (70% and 90%).

### Added

- **`benchmarks/token_usage/`:** a committed harness for measuring context-window
  and usage-limit consumption from local transcripts — request-level accounting,
  holdout-validated attribution, forward simulation of compaction, and an offline
  rtk replay. Writers refuse paths inside the repository. Record:
  `kb/history/completed/token-usage-remeasurement-20260916.md`, which also
  annotates the July tool-output closure whose figures it re-measured.

### Ecosystem

- Ecosystem doctor run for this minor release: 11 tools drifted since the
  v4.34.1 snapshot, all class A (content edits with no heading delta) or class
  C, so no generator changed. Claude Code 2.1.267 -> 2.1.273 adds the
  `omitClaudeMd` agent frontmatter key, which the validator already tolerates
  and no toolkit agent needs; Codex CLI's docs navigation gained OpenAI platform
  headings (Realtime API, audio, voice) that add no Codex surface; Copilot
  dropped a billing heading.

### Verification

- Five pytest modules for the harness, including mutation checks on the
  transcript parser; four new bats cases that fail on the previous code.
- Keep the skill body budget unchanged: the largest body remains 17197 bytes,
  above the threshold for the next ratchet reduction.

## v4.34.1 - MCP endpoint configuration repair (2026-09-10)

### Fixed

- **MCP endpoint URLs:** resolve `${NAME}` and `${NAME:-default}` during native
  config generation in `scripts/mcp_editors.py` and the OpenCode generator,
  while preserving source templates and placeholders in headers and arguments.
- **Local template updates:** refresh registered local MCP templates during
  `ai-toolkit update` so stale generated endpoints are repaired; missing sources
  and ownership collisions preserve installed configuration.

### Verification

- Add nine regression tests for endpoint resolution, canonical source
  preservation, native adapters, atomic failure, and install/update behavior.
- Keep the skill body budget unchanged: the largest body remains 17197 bytes,
  above the threshold for the next ratchet reduction.

## v4.34.0 - Autonomous software delivery with RAG and Jira (2026-09-08)

### Added

- **Project roles:** explicit task-tracker, code-host and knowledge roles for autonomous delivery,
  including a readonly configuration/Jira-identity preflight and the concrete
  rag-mcp/jira-mcp refresh, provenance, transition and comment-receipt contracts.
  Resume refreshes requirements and KB context independently of Git SHA;
  ready PR, Jira completion and KB indexing remain distinct outcomes.
- **`/autonomous-dev`** connects a brief, specification, issue or existing PR to
  planning, implementation, review, project validation, application QA and
  required CI. `/workflow autonomous-development` routes to the same process.
- **Run journal:** `app/skills/autonomous-dev/scripts/run-state.py` provides per-session claims, durable recovery,
  bounded attempts, real plan/report integrity and source-bound completion.
  Run artifacts remain outside the target repository.
- **`/prepare-test-env`** defines a shared QA environment contract and a bounded
  HTTP checker with explicit source/runtime identity limitations. Both new
  skills install through the existing native skill generators.
- **Verification fixtures:** real Git/SQLite/HTTP tests and detached native installation checks
  cover interrupted runs, competing claims, stale evidence and QA readiness.

### Changed

- **Skill catalog:** expanded from 114 to 116 skills. The new
  `/autonomous-dev` and `/prepare-test-env` skills use Bash, Write and Edit to
  perform authorized implementation, validation, run-artifact creation and test
  environment preparation. They retain host approval controls and configured
  model permissions. No bundled helper executes project commands. The journal
  and configuration preflight make no network calls; the QA checker performs
  bounded readiness requests to loopback or explicitly authorized HTTPS origins.
- **Ecosystem baseline:** refreshed documentation snapshots and the observed
  Claude Code version after class-A review; synchronized existing DSH registry
  facts without changing its runtime, package pins or compatibility contract.
- **Skill body budget:** retained the 18000-byte warning threshold because the
  largest body remains 17197 bytes, below the threshold but not far enough to
  lower it by 2000 bytes.

### Fixed

- `/pr` uses the project's actual validation commands and PR base, reuses an
  existing branch PR, and preserves autonomous run identity. PR bodies use a
  prepared body file and omit generated-by signatures.
- The PR summary helper checks Git failures, safely resolves refs, discovers a
  cached remote default branch, handles empty ranges and parses file names
  without relying on human-readable diff statistics.
- RAG examples describe knowledge retrieval without implying tenant isolation
  or query-key authentication on the default unauthenticated local endpoint.
- Release verification now excludes both skill meta-generators from editor
  registry checks, describes the current publish gates and derives installed
  script inventory from the artifact instead of a stale fixed count. Its clean
  smoke environment now explicitly includes the reviewed Claude CLI required
  for official local plugin validation.

## v4.33.1 - Conflict gate stops flagging binaries (2026-09-07)

### Fixed

- **Fallback pre-commit hook no longer blocks commits over binary files.**
  `scripts/install_git_hooks.py` gated on `git diff --cached -S'<<<<<<<'`, a
  pickaxe that reports any blob whose *count* of the string changed, reads
  binary blobs, and never anchors to a line start. A committed WebM whose
  compressed bytes happened to contain `<<<<<<<` blocked every commit in the
  repository. The gate now greps staged text blobs only (`git grep --cached
  -I`) for a line-anchored `<<<<<<< `, `>>>>>>> `, or a bare `=======`.
- **The conflict error names the offending files.** The previous message stated
  only that conflicts existed, leaving no way to tell a real conflict from a
  false positive.
- **Release SOP registry gate excludes `generate_toolkit_rules_skills.py`.** It
  compiles `app/rules/*.md` into knowledge skills and is not an editor config
  generator, so it never belonged in `supported-tools-registry.md`. Same
  treatment its sibling `generate_language_rules_skills.py` already had; the
  gate has reported drift since the generator landed.

### Added

- `tests/test_install_git_hooks.bats` - 7 cases covering hook installation, a
  clean index, a real conflict, the file name in the message, and three
  regressions: marker bytes inside a binary blob, a commit that *removes*
  markers, and marker text that is not line-anchored. Four fail against the
  previous gate.

## v4.33.0 - DSH refresh and maintenance contracts (2026-09-06)

### Changed

- Explicit DSH profile lifecycle targets runtime `0.1.2-rc.1` and exact packages
  `@softspark/dsh-codex@1.5.0` and `@softspark/dsh-orchestrator@2.0.0`.
  Upgrade the DSH runtime before updating the managed profile packages.
- Refresh the ecosystem source references and retain the pnpm 11 support range
  declared by the reviewed upstream release.

### Fixed

- Automatically select Claude Agent SDK `0.3.263` for the DSH Claude provider,
  replacing the bundled CLI rejected by current models. Preserve unrelated
  profile settings and restore prior configuration after failed installation
  or update; concurrent file replacements remain preserved for recovery.
- Align the security support table with the current 4.x release line and describe
  the actual scope of hooks, network-aware commands, and managed installation files.
- Require documentation, generated surfaces, and counts to change in the same
  pull request as the corresponding behavior.
- Cover migration from the previously shipped DSH package pair and retain
  rollback tests that restore the exact recorded package versions.
- Canonicalize temporary test roots on macOS so recovery assertions compare
  the same paths reported by the lifecycle without weakening the assertions.

## v4.32.4 - Validation parity and API error contracts (2026-09-06)

### Changed

- **Validation contracts:** Add practical guidance to `/api-patterns`,
  `/security-patterns`, `/review` and `/testing-patterns` for a shared backend
  and frontend rule source, operation-specific DTO groups/defaults, finite
  collection bounds, Unicode units, explicit server-only checks and parity
  fixtures. Local validation failures remain distinct from HTTP responses.
  Cross-skill references resolve through the installed catalog so namespaced
  adapters, including GitHub Copilot, can find the same guidance.
- **API error contracts:** Preserve the host's error representation and
  distinguish domain refusals from technical failures. Cover actionable
  messages, JSON types, background-job failures, unknown outcomes and safe
  retries. Common security/testing rules retain shared-database test isolation.

### Fixed

- **Schema guidance:** Correct JSON Schema conditional requirements and Ajv
  strict-mode semantics, retain domain checks alongside boundary validation,
  and import `Field` in the Pydantic example. The FastAPI example catches a
  specific request refusal while preserving its exception cause.
- **Release verification:** Compare inventories with the current artifact,
  run installation smoke in a disposable environment, and fail when an
  expected generated JSON file is missing. Preserve the operator's install
  and authentication state during candidate and published-package checks.
- **Package metadata:** Refresh skill and hook inventory descriptions.

### Release checks

- **Ecosystem:** Refresh documentation hashes and local CLI version probes;
  the review found no heading or capability-marker changes and changes no
  generators, runtime integration paths or permission declarations.
- **Skill body budget:** Keep the existing 18,000-byte warning threshold;
  the largest body remains 17,197 bytes, so the ratchet cannot tighten yet.

## v4.32.3 — Search-first stops firing on things nobody asked (2026-09-04)

### Fixed

- **A background task finishing no longer demands a KB search.**
  `user-prompt-submit.sh` set the search-required flag on any stdin longer
  than 30 characters. The harness delivers background-task notifications, CI
  events and replayed slash-command output on the same channel as a prompt, so
  a task completing blocked `Stop` and asked for a search over text nobody
  wrote. Harness event envelopes no longer set the flag.
- **A pasted credential no longer becomes a search query.** A 43-character API
  key on its own line cleared the length gate, and the block message names the
  prompt as the thing to search for — so the enforcement path asked for a live
  secret to be sent to a retrieval service. Single-token prompts no longer set
  the flag; a genuine one-word prompt is under the length gate anyway, so
  nothing that was enforced before stops being enforced. Prose that merely
  mentions a task notification still sets it, and that case is now a test.

---

## v4.32.2 - Plugin exports land where you run the command (2026-09-04)

### Fixed

- **`claude-app export`, `codex-plugin export`, `antigravity-plugin export`
  write to the shell's directory.** `bin/ai-toolkit.js` runs these three with
  `cwd` inside the installed package so their asset paths resolve, which also
  made every relative `--output`, and therefore every default
  (`ai-toolkit-claude-app.zip`, `*-global-instructions.md`), appear next to
  `node_modules/@softspark/ai-toolkit`. The wrapper now passes the user's
  directory as `AI_TOOLKIT_USER_CWD` and `paths.user_path()` resolves relative
  outputs against it; absolute paths and direct `python3 scripts/...` runs
  are unchanged. Found the first time the v4.32.1 README instruction was
  followed from `~/Downloads`.
- `.gitignore` ignores root-level `*.zip` and `*-global-instructions.md` so an
  export run from the repository cannot be committed by accident.
- **Test count.** Bats increased from 1972 to 1974 (relative `--output` from
  a foreign cwd for `claude-app` and `codex-plugin`).

## v4.32.1 - Plugin removal leaves nothing behind (2026-09-04)

Both fixes come from running the post-release SOPs on v4.32.0 in an isolated
sandbox; both defects predate that release (identical on v4.31.0).

### Fixed

- **`plugin remove` deletes the hooks and scripts a pack installed.** The
  Claude and Codex install paths copied `hooks/plugin-<pack>-*` and
  `plugin-scripts/<pack>/*` into `~/.softspark/ai-toolkit` but never recorded
  them in `shared_asset_ownership`, so removal found no owner and preserved
  every file as "untracked": each pack left 4-5 files behind. Install now
  records sha256/mode/inode for what it copied; removal deletes only entries
  this editor consumes that no other editor still uses and that are unchanged
  on disk, preserves an edited file with a `WARN preserved changed plugin
  asset` line, and drops the empty `plugin-scripts/<pack>/` directory.
  `tests/test_plugin_asset_removal.bats` covers install, zero-residue removal,
  user-edited preservation, two-editor sharing, and reinstall.
- **Five skill scripts answer `--help`.** `doc-inventory.py`,
  `dependency-graph.py`, `migration-status.py`, `refactor-scan.py`, and
  `complexity.py` treated `--help` as a path and returned a JSON error.
  `tests/test_skill_scripts_help.bats` now probes every documented
  `${CLAUDE_SKILL_DIR}` invocation with `--help` (exit 0, no traceback), the
  same check as post-release SOP Phase 4b. The probe uses `perl alarm` as its
  hang guard, not GNU `timeout`, which the macOS CI runner does not have.
- **`pre_deploy_check.py` no longer crashes on Linux.** It probed for docker
  by running the shell builtin `command -v` through `subprocess`, which only
  works on macOS (a `/usr/bin/command` binary exists there); on Linux it raised
  `FileNotFoundError` before any check ran. Now `shutil.which`. Caught by the
  new `--help` probe on the Ubuntu CI runner, which is the point of that test.
- **Test count.** Bats increased from 1966 to 1972.

## v4.32.0 - Context budget: scoped rules, scoped language skills, doctor budget checks (2026-09-04)

### Added

- **`install --language-skills detected|all`.** Language knowledge skills
  (`<lang>-rules`, `<lang>-patterns`) for languages no registered project uses
  are turned off through `skillOverrides` in `~/.claude/settings.json`. The
  entries the toolkit wrote are tracked in `state.json` and restored when a
  newly registered project brings the language back; a user's own override is
  never touched; with no registered project on disk nothing is disabled. `all`
  restores everything and persists the choice.
- **`doctor` check 12, Context Budget.** Estimated resident tokens of the
  model-visible skill listing (against `skillListingBudgetFraction`), the agent
  listing, and always-loaded user memory, plus skills with zero recorded use in
  both Claude Code's counters and the toolkit's `stats.json`. Read-only; prints
  the `skillOverrides` key to paste.
- **`doctor` check 13, Permission Rules.** Warns on `permissions.allow`
  wildcards that pre-approve execution or writes: interpreters, task runners,
  package installs, `gh api`, `curl`/`wget`, `git fetch`/`pull`, destructive
  commands, `find -exec`. Never edits.
- **`validate.py` skill description budget.** Error over 1024 characters (the
  Agent Skills cap), warning over 400, and an error for an unquoted description
  containing `: ` or ` #` (strict YAML drops every field, `allowed-tools`
  included). Applied to plugin-pack skills too.
- **`git-team` common rule.** Branching, pull-request, and review conventions
  moved out of `git-workflow` into a rule that ships with `--profile strict`
  only, via a new `profiles:` frontmatter gate. See `DECISIONS.md`.
- **One frontmatter parser.** `scripts/frontmatter.py` now parses the whole
  toolkit subset (scalars, quoted scalars, `>-`/`|` blocks, block and flow
  lists, nested maps) strictly and is the only parser; twelve private
  strip/parse copies in `validate.py`, `doctor.py`, `install_steps/ai_tools.py`,
  `claude_app.py`, `compile_slm.py`, `surface_manifest.py`, `instruction_core.py`,
  `check_split.py`, `codex_skill_adapter.py`, `generate_opencode_skills.py`, and
  `generate_language_rules_skills.py` are gone. Every shipped `app/` and `kb/`
  Markdown file parses under the strict grammar (pytest corpus test).
- **Repo dev tooling, stdlib runtime.** `requirements-dev.txt` + `pytest.ini`
  + `mypy.ini` (pytest, ruff, mypy) and a `python-quality` CI job:
  `npm run test:py` (348 pytest tests under `tests/python/`), `npm run lint:py`
  (ruff `E,F`, rule set in `package.json`), `npm run typecheck:py` (mypy
  `--strict` over an allowlist). No `pyproject.toml`: the toolkit's own
  `quality-gate.sh` reads one as "Python project, run `ruff check .`", which
  is not what an npm-first repo wants. Nothing is added to the published
  package or to user machines. See `DECISIONS.md` for why no runtime
  dependency.

### Changed

- **Common rules are path-scoped from their source.** `app/rules/common/*.md`
  may declare `paths:`; the generated `.claude/rules/ai-toolkit-*.md` copies it.
  `testing` and `performance` load only for matching files; `coding-style`,
  `git-workflow`, and `security` stay always-on. The `.claude/CLAUDE.md` index
  now lists which rules are always-on and which are path-scoped instead of
  claiming lazy loading for all of them.
- **Stop hooks `quality-check.sh` and `save-session.sh` run with
  `"async": true`.** Both are advisory and always exit 0; the linter was the
  bulk of a 3.3 s median Stop chain. `quality-gate.sh` (exit 2) and
  `stop-search-check.sh` stay synchronous.
- **`git-workflow` is the solo-safe core** (commit format, no secrets, `main`
  deployable, tags, recovery). Version 2.0.0.

### Fixed

- **`quality-gate.sh` runs ruff only for projects that configured it.** A bare
  `pyproject.toml` (build metadata, pytest/mypy tables) used to trigger
  `ruff check .` on every Stop under whatever ruff configuration the machine
  resolves; found when this repository's own gate went red on 348 unrelated
  findings. Ruff now needs `ruff.toml`, `.ruff.toml`, or a `[tool.ruff]` table.
- **Codex/DSH skill sync no longer flattens nested frontmatter.** Native
  (non-adapted) skills had their frontmatter re-rendered line by line, which
  turned a `hooks:` block into stray top-level `PreToolUse:` / `- matcher:`
  lines. The frontmatter now passes through verbatim.
- **Hook merge de-duplicates legacy untagged toolkit hooks by command identity.**
  Scheduling fields (`async`, `timeout`, `statusMessage`, ...) no longer defeat
  the match, so adding one in `app/hooks.json` does not leave existing installs
  running the old and the new copy side by side. Fixed in both
  `scripts/merge-hooks.py` and `scripts/inject_hook_cli.py`.
- **Test count.** Bats increased from 1931 to 1966; 348 pytest tests added under
  `tests/python/` (run by the new `python-quality` CI job).

### Ecosystem

- Ecosystem doctor run for this minor release: 12 tools drifted since the
  v4.30.3 snapshot, all class A (content edits with no heading delta) or class
  C (Cline gained a "Resources" heading, Codex CLI a "ChatGPT Work" heading;
  neither adds a surface the toolkit integrates). Tracked versions moved:
  Claude Code 2.1.252 -> 2.1.260 (its hooks documentation now lists the
  `async` command-hook field this release relies on), Codex CLI 0.151.0 ->
  0.153.2. No generator changed; snapshot refreshed.

## v4.31.0 - Toolkit rules reach every editor (2026-09-03)

### Added

- The five top-level rule files in `app/rules/` ship as knowledge skills,
  generated by `scripts/generate_toolkit_rules_skills.py` and wired as
  `npm run generate:toolkit-rules`. Ten bats tests cover generation,
  idempotence, and the content of the new rule.
- `app/rules/edit-discipline.md`: change files with the `edit` and `write`
  tools rather than rewriting them through `bash`, and show `git diff` before
  reporting a file-changing task as done.

### Fixed

- **Every toolkit rule was inert outside Claude Code.** They existed only as
  Claude Code user-level files under `~/.claude/rules/`, and the global
  `CLAUDE.md` carried a pointer to them rather than their content — a Claude
  Code idiom that assumes `/memory`. DeepSeek Harness reads `AGENTS.md`,
  `AGENTS.local.md`, `CLAUDE.md` and `CLAUDE.local.md` and has no
  rules-directory support at all, so under DSH the rules were named in an
  injected file and never loaded. That is why an agent there kept rewriting
  tracked files with `sed` while a rule forbidding exactly that sat unread.

  Skills are discovered by every editor that reads the shared catalogue, and
  the catalogue injects each skill's *description* into the session. The
  descriptions are therefore written as the rule itself in one imperative
  line: in context whether or not the body is loaded.

  Verified against a live DSH session — the agent loaded `edit-discipline`
  unprompted, used `write` and `edit` instead of `bash`, and rendered the
  change as a diff.

---

## v4.30.3 - Copilot health-check compatibility (2026-09-02)

### Fixed

- **`doctor` accepts sentence punctuation after runtime SemVer.** The official
  Copilot CLI output `GitHub Copilot CLI 1.0.80.` now reports version `1.0.80`
  instead of an invalid-SemVer warning.
- **Complete-token validation remains strict.** Extra version segments, invalid
  prerelease identifiers, and leading-zero numeric fields are still rejected.
- **DSH cold-add timing gate is runner-safe.** The regression still proves a
  cold package add can outlive the legacy scaled timeout while leaving enough
  headroom for macOS CI process startup.

### Changed

- **Test count.** Increased from 1920 to 1921 with the exact Copilot output
  regression.
- **Release tags require green cross-platform branch CI.** The preparation SOP
  now binds the gate to the exact release commit and requires both Ubuntu and
  macOS Bats matrix jobs before creating or pushing a tag.

---

## v4.30.2 - Portable Linux release gates (2026-09-02)

### Fixed

- **File-mode checks are cross-platform.** DSH package and plugin asset tests now
  read POSIX modes through Python `stat.S_IMODE` instead of the macOS-only
  `stat -f` syntax.
- **Malformed ownership diagnostics are consistent.** Invalid `packages` and
  `package_trees` records now fail with ownership-specific errors at the shared
  state-validation boundary on both macOS and Linux.

### Changed

- **First published release of the 4.30 feature set.** Public tags `v4.30.0` and
  `v4.30.1` failed their Linux GitHub Actions gates before npm publication.
  Version `4.30.2` includes both portability corrections; neither earlier npm
  artifact exists.

---

## v4.30.1 - Linux-portable DSH recovery diagnostics (2026-09-01)

### Fixed

- **Interrupted preset relocation keeps an actionable error.** A
  `KeyboardInterrupt` has an empty string representation on Linux; recovery
  output now normalizes it to an explicit interrupted message before naming the
  preserved path.
- **Recovery verification failures are never silent.** Package-preset hash
  failures are included in deterministic recovery diagnostics while ownership
  state restoration still runs.
- **Recovery tests use platform-independent seams.** Backup restore and package
  source verification injections now exercise the same secure helpers on macOS
  and Linux.

### Changed

- **First published release of the 4.30 feature set.** The public `v4.30.0` tag
  failed its GitHub Actions gate before npm publication. Version `4.30.1`
  contains the same DSH and MCP features plus this cross-platform correction;
  no `4.30.0` npm artifact exists.

---

## v4.30.0 - Managed DSH and plugin-owned MCP (2026-09-01)

### Added

- **Explicit DSH project target.** Added `install --local --editors dsh` for the
  managed `.agents/skills` surface without implicit selection or `$DSH_HOME`
  mutation.
- **Managed DSH profile lifecycle.** Added `ai-toolkit dsh
  install|update|doctor|uninstall --profile web` with exact DSH `0.1.1-rc.2`,
  dsh-codex `1.0.0`, dsh-orchestrator `1.0.1`, preset ownership, dry-run, and
  read-only diagnostics.
- **Plugin-owned MCP and native rules.** Plugin packs can deliver MCP templates
  and owned rule surfaces to Claude, Codex, Cursor, and Gemini.
- **RAG MCP templates.** Added `rag-mcp` and `rag-mcp-legal` with concrete
  localhost defaults and unauthenticated-endpoint warnings. The built-in MCP
  catalogue now contains 28 templates.

### Changed

- **DSH remains explicit-only.** It stays outside editor defaults,
  auto-detection, and `--editors all`; vendor CLIs retain authentication
  ownership and no provider API key is accepted.
- **Plugin lifecycle is transactional.** Install, update, and removal coordinate
  MCP settings, rules, hook/script assets, and ownership state with pinned-path
  CAS and last-consumer cleanup.
- **Test count.** Increased from 1675 to 1920.

### Fixed

- **Cold DSH installs fail safely.** Added pnpm preflight, bounded probe and
  mutation timeouts, full process-tree termination, exact executable identity,
  directory-level lifecycle locking, and durable recovery gates.
- **Concurrent plugin edits are preserved.** Atomic quarantine and rollback no
  longer overwrite concurrent bytes, modes, inodes, marker sections, or
  user-added assets.

---

## v4.29.2 — The Codex dry-run stops hiding a surface (2026-08-21)

### Fixed

- **`install --dry-run` never mentioned the Codex hook surfaces.** Selecting
  `codex` runs `gen_codex_hooks()` unconditionally, at every profile, writing
  `.codex/hooks.json` and the hook scripts under `.codex/hooks/` (23 files). The
  dry-run branch in `scripts/install_steps/ai_tools.py` printed only
  `.codex/agents/` and `.agents/skills/`. A preview that omits a whole surface is
  worse than no preview, and this is the surface a user is asked to review and
  trust with `/hooks` before Codex will run any of it.
- **The global preview named the manifest but not its scripts.** It listed
  `$CODEX_HOME/hooks.json` and stopped there, leaving out
  `$CODEX_HOME/ai-toolkit-hooks/`. Same defect, other branch.

### Added

- Four tests in `tests/test_install_profiles.bats`: the preview names both hook
  paths, it names them at `minimal`/`standard`/`full` alike, the preview matches
  what a live install then writes to disk, and `--dry-run` still writes nothing.
  All four fail against v4.29.1.

### Changed

- Test count: 1671 → 1675.

**Found by:** running the Release Verification SOP against the published
v4.29.1. Phase 9.1 checks dry-run output for each native surface, and the Codex
hook lines were missing — so that SOP check would have produced a false negative
on a build where the surface really was gone.

---

## v4.29.1 — The guard stops blocking the safe branch delete (2026-08-21)

### Fixed

- **`guard-destructive.sh` no longer folds `-d` onto `-D`.** Every pattern was
  matched by a single `grep -qEi`, so the `git\s+branch\s+-D\b` pattern also
  caught `git branch -d`. Those are different operations: `-D` discards an
  unmerged branch, `-d` refuses to. The safe one is what
  `.claude/rules/ai-toolkit-git-workflow.md` tells users to run after every
  merge, and the guard blocked it — a false positive on the toolkit's own
  advice, in the toolkit's own safety hook.
- **Patterns are matched in two passes, split by whether case carries meaning.**
  Command names and flags go through a case-sensitive `grep -qE`; POSIX flags
  that differ only in case are different flags, and folding them together can
  only lose information. SQL keywords and the Windows `format` command go
  through a case-insensitive `grep -qEi`, because their casing genuinely varies
  in the wild — `drop table`, `Truncate`, and `delete from` all still block.
  The `-i` was presumably there for the SQL patterns all along; it was the
  flag patterns that paid for it.

- **A cross-file race in the test suite.** `doctor --fix regenerates missing
  llms-full.txt` deleted the artifact from the shared checkout and asserted on
  doctor's `FIXED` line. `npm test` runs `bats --jobs 4
  --no-parallelize-within-files`, so files run concurrently, and
  `test_doctor_plugin_double_load.bats` also runs `doctor --fix` — which
  regenerates that artifact. When it won, the assertion saw a present file, no
  `FIXED` line, and a red suite; the test also left a `llms-full.txt.test-bak`
  in the repo, because the restoring `mv` never ran. v4.29.0 added a second
  `doctor --fix` call to the plugin test file, which is what made a latent race
  start firing. The test now runs doctor against a private copy of the toolkit,
  so it mutates no shared state at all.

### Changed

- `kb/reference/hooks-catalog.md` documents the two-pass matching and lists the
  safe branch delete among the guard's exemptions.
- Test count: 1666 → 1671. The new cases pin both directions: the safe delete
  and an uppercase non-flag pass, lowercase and mixed-case SQL block.

### Known gap (not addressed here)

- The guard matches `git branch -D` but not its long form, `git branch --delete
  --force`. That gap predates this fix and closing it is a coverage change
  rather than a case-sensitivity one, so it is left for a separate decision.

---

## v4.29.0 — Stale plugin uploads stop hiding (2026-08-21)

### Added

- **`doctor` reports Claude app plugin version drift.** Check 11 now compares the
  `version` recorded for every `ai-toolkit@…` entry in
  `~/.claude/plugins/installed_plugins.json` against the installed toolkit's
  `package.json` and warns when they differ. The upload is a point-in-time ZIP:
  once the toolkit moves on, Chat and Cowork keep running the skills, agents,
  hooks, and rules from whenever the export was made, with no signal anywhere
  that they are behind. `--fix` deliberately cannot clear this warning — the
  export can be regenerated but the upload itself happens by hand in the app's
  Customize > Plugins panel, so the check names the two steps instead of
  pretending to do them.

### Changed

- **Version drift is checked before the enabled/disabled branch.** A plugin
  disabled for Claude Code still feeds Chat and Cowork, which have no other
  channel for toolkit content. The old flow returned `OK: registered but
  disabled` and never looked at versions, so the state a user reaches by running
  `doctor --fix` was also the state where a stale upload passed silently. That
  was the wrong place to stop looking.
- **`ai-toolkit install` re-asserts the plugin as disabled for Claude Code.**
  Uploading the ZIP re-enables the plugin every time, which put the double-load
  fix back on whoever remembered to run `doctor --fix` afterwards. Global
  installs and updates now flip enabled toolkit plugins to `false` in
  `~/.claude/settings.json` and print each key they touched. `--local` and
  `--dry-run` are untouched, and non-toolkit plugins are never modified. The
  disable logic moved into `disable_toolkit_plugins_for_claude_code()` in
  `scripts/doctor.py`, shared by both call sites.
- Test count: 1659 → 1666.
- Skill body budget threshold unchanged. The largest body (`medplum-rules`, 16760
  bytes) sits 1240 bytes under the 18000-byte warn line, short of the 2000-byte
  margin the ratchet requires, so the threshold stays where it is this release.

---

## v4.28.0 — MCP servers reach Chat and Cowork (2026-08-21)

### Added

- **`claude-app` MCP adapter.** `ai-toolkit mcp install --editor claude-app
  --scope global <template>` writes `claude_desktop_config.json` — macOS
  `~/Library/Application Support/Claude/`, Windows `%APPDATA%/Claude/`, Linux
  `~/.config/Claude/`, with `CLAUDE_USER_DATA_DIR` overriding the root the same
  way the app itself honors it. Until now the Claude app was reachable only
  through an uploaded plugin ZIP, so a user with seven MCP servers configured for
  Claude Code still had an empty `mcpServers` block in Chat and Cowork. The app
  parses this file on startup and reports invalid entries in its own warning
  dialog, so it was always a supported surface — ai-toolkit just never wrote to
  it. Note that `--editor claude` targets Claude Code (`.mcp.json`,
  `~/.claude.json`); the two are different runtimes and different files.
- **HTTP and SSE templates are bridged through `mcp-remote`.** The app validates
  each entry as `{command, args, env}`; remote endpoints live in a separate
  `remoteMcpServers` surface managed from its Connectors UI and are not
  file-configurable. Writing a portable `{"type":"http","url":…}` entry verbatim
  would produce a config the app silently skips, so the adapter wraps remote
  servers as `npx -y mcp-remote <url>`, forwarding `headers` as `--header`
  arguments. `mcp-remote` negotiates the transport itself, so one bridge shape
  covers both the `http` and `sse` spellings. This also applies to
  `ai-toolkit inject-mcp`, which propagates to every editor exposing a global
  path and therefore now reaches the Claude app too.

### Changed

- `_resolve_global_config_root` gained a `_validate_configured_config_root`
  helper, shared with the new adapter. `COPILOT_HOME` and `CODEX_HOME` keep
  their existing semantics; the Claude app root is validated only when set
  explicitly, because its platform default need not exist yet.

### Fixed

- **Two docs described the `claude` adapter's config path wrongly.**
  `kb/reference/mcp-editor-compatibility.md` and `kb/reference/mcp-templates.md`
  both claimed it writes `.claude/settings.local.json` and
  `~/.claude/settings.json`. It writes `.mcp.json` and `~/.claude.json`, and has
  for as long as the adapter has existed. Both scopes were wrong in both files.

### Ecosystem

- `claude-app` gains three `config_paths`, the `scripts/mcp_editors.py`
  generator, and an `MCP` capability marker. Re-baseline with
  `python3 scripts/ecosystem_doctor.py --update --tool claude-app`.

### Tests

- 1645 → 1659. Thirteen cover the adapter (path resolution, parent-tree
  creation, preservation of `preferences`/`coworkUserFilesPath`/user-owned
  servers, byte-identical re-install, the bridge shape, rejection of entries
  with neither or both transports, four `CLAUDE_USER_DATA_DIR` validation cases,
  removal, and transactional rollback). One covers `inject-mcp` propagation,
  where per-editor failures are downgraded to warnings and a regression would
  otherwise be silent.

---

## v4.27.0 — Doctor sees the Claude app plugin (2026-08-21)

### Added

- **Doctor check 11: plugin double-load.** `ai-toolkit doctor` now reads the
  Claude Code plugin registry (`~/.claude/plugins/installed_plugins.json`) and
  `enabledPlugins` in `~/.claude/settings.json`. When an uploaded Claude app
  plugin is active next to the global install, both feed the same session:
  Claude Code merges plugin hooks with user hooks without deduplication, so every
  toolkit hook fires twice per event and skills and agents load twice. The check
  warns with the hook count, and `--fix` disables the plugin for Claude Code
  while leaving the global install authoritative. Previously this passed as a
  healthy install with no signal at all.
- `kb/troubleshooting/plugin-double-load.md` documents the symptom, the debug-log
  evidence, and the fix.

---

## v4.26.0 — Python floor is declared and enforced (2026-08-21)

### Added

- **Python preflight in the CLI.** `bin/ai-toolkit.js` now verifies `python3`
  exists and reports at least 3.11 before spawning any script, and prints a
  platform-specific fix (`brew install python@3.13` on macOS) instead of a
  traceback from deep inside `scripts/`. The check is lazy and memoized, so
  `help` and `--version` still run without a Python interpreter.
- **Matching floor check in `scripts/_common.py`.** Every entry point imports
  `_common` first, so `python3 scripts/install.py` run directly fails with the
  same message rather than a `TypeError` from whichever module happens to use
  3.11+ syntax.
- **CI import sweep.** The `python-syntax` job now runs on a `['3.11', '3.13']`
  matrix and imports every module under `scripts/` on each. `py_compile` only
  catches syntax, which is exactly why a 3.10-only construct shipped: version-
  gated runtime features surface on import, not on compile.

### Fixed

- **`ai-toolkit update --local` crashed on macOS system Python.** `/usr/bin/python3`
  is 3.9 on every Mac, and `scripts/mcp_editors.py` uses
  `@dataclass(frozen=True, slots=True)` (3.10+), so the install path died with
  `TypeError: dataclass() got an unexpected keyword argument 'slots'` while
  importing `install_steps/ai_tools.py`. The interpreter is now rejected up
  front with instructions.

### Changed

- **`scripts/check_deps.py` declares Python >= 3.11**, up from a `min_version`
  of `3.8` that never matched what the scripts actually needed, and its reason
  string calls out the macOS 3.9 trap.
- **Requirements are documented.** README gained a Requirements note above the
  install snippet; `CLAUDE.md` records the three places the floor is declared
  (`bin/ai-toolkit.js`, `scripts/_common.py`, `scripts/check_deps.py`) and the
  CI matrix that guards it.

### Ecosystem

- Snapshot refreshed: 11 tools drifted, all class A (content reworded, no
  heading delta). Claude Code 2.1.235 → 2.1.238 and Codex CLI 0.147.0 → 0.148.0
  are upstream patch bumps with no new surface, so no generator changed.

### Tests

- Three CLI regression tests: a stale `python3` shim exits 1 with the version
  message, a missing `python3` exits 1 instead of crashing, and `help` still
  works with no interpreter on PATH. Test count: 1637 → 1640.

---

## v4.25.1 — npm advisories count again (2026-08-19)

### Fixed

- **`cve-scan` reported zero findings for a vulnerable npm project.** npm audit
  can return the legacy `advisories` object as well as the current
  `vulnerabilities` object. The scanner parsed only the latter, so five real
  lodash advisories remained trapped in `raw_output` while `total_findings` was
  zero and the process exited successfully. Both formats are now normalized,
  and HIGH advisories restore the documented non-zero exit code.

### Changed

- **The published-package scanner smoke uses real per-scanner fixtures and
  flags.** It now includes healthcare patterns and a deliberately vulnerable
  locked npm dependency, invokes `cve-scan` with `--json`, and treats raw npm
  advisories with no normalized findings as a parser failure.

### Tests

- Added a public-CLI regression test with a stubbed legacy npm audit response;
  it asserts normalized severity, installed version, CVE, fixed range, finding
  count, and exit status.

## v4.25.0 — editor-native integrations catch up (2026-08-19)

### Added

- **Codex now has an exact native hook and plugin contract.** The hook generator
  covers all 11 supported events, including bounded `SessionEnd`, while the new
  deterministic plugin exporter bundles required runtime resources and verifies
  the complete archive offline before installation.
- **Google Antigravity gains native hooks, agents, plugin packaging, MCP mapping,
  and install profiles.** Generated hooks use the documented five-event schema;
  project and user installs use the current IDE and CLI paths without conflating
  legacy compatibility surfaces.
- **Gemini, OpenCode, and Cline gain native assets.** Gemini receives local agent
  files, OpenCode receives complete native skill directories, and Cline receives
  native rules plus all eight current extension and CLI hook events.

### Changed

- **Claude Code validation follows the current hook and plugin schemas.** Prompt
  and agent handlers share the documented 13-event allowlist, HTTP handlers are
  restricted to their supported lifecycle, and current plugin surfaces include
  workflows, output styles, and themes.
- **Editor installation and removal are transactional.** Profile downgrades and
  uninstall remove only toolkit-managed assets, preserve user files, and cover
  the new native Gemini, OpenCode, Antigravity, and Cline paths.

### Security

- **Filesystem writers reject symlink ancestry and ancestor-swap attacks.** New
  generators and cleanup paths use pinned transactions with rollback, while
  plugin verification rejects missing, extra, modified, or wrongly-modeled
  archive members.

### Ecosystem

- Refreshed the 13-tool compatibility registry and upstream snapshot after
  revalidating Claude Code, Codex CLI, Antigravity, Gemini, OpenCode, and Cline
  against their current native contracts.

## v4.24.1 — a dead link reported itself as installed (2026-08-19)

### Fixed

- **`plugin install` treated a dangling symlink as an installed asset.** The guard
  was `if path.exists() or path.is_symlink()`, and a link whose target is gone
  satisfies the second half — so the installer printed `OK agent` / `OK skill`,
  changed nothing, and left the user with a dead link and a green log. This is the
  exact state a toolkit upgrade produces: `npm install -g @softspark/ai-toolkit`
  replaces `app/` wholesale, so every `~/.claude` link into the old package points
  at nothing, and re-running install could not repair it.

  A dangling link is now dropped before the guard runs and relinked to the
  resolved source, printing `Dangling agent link removed: <name>`. **Live links and
  real files are untouched** — those are user content, and the merge-friendly
  install model keeps them.

  Surfaced while migrating a pack from `app/plugins/` to the v4.24.0 user root:
  the upgrade broke both links and `plugin install` insisted everything was fine.

### Added

- **Two tests.** One builds the post-upgrade state (links pointing into a path
  that no longer exists) and asserts install removes and relinks both; the other
  pins the negative — a real file on the agent name and a live skill link survive
  a reinstall untouched.

## v4.24.0 — external packs stop dying on upgrade (2026-08-18)

### Added

- **`~/.softspark/ai-toolkit/plugins/` is a second pack root.** Until now
  `plugin.py` scanned exactly one directory — `app/plugins/`, inside the npm
  package — so the only way to add a pack from its own repository was to drop it
  in there, where the next `npm install -g @softspark/ai-toolkit` deleted it along
  with the rest of `app/`. External packs now live in the user-owned data dir and
  survive every upgrade. `plugin list`, `install`, `update`, `remove` and `status`
  all see both roots; `AI_TOOLKIT_HOME` moves the user root with the data dir.

  A **core pack wins a name collision**, so an external directory cannot shadow
  shipped behaviour. Each pack dict carries `_root` (`core` or `user`) — `_source`
  was already taken as the hook-ownership marker.

  The entry may be a directory or a **symlink**, which is what gives an external
  pack a versioned update path: point it at an npm-installed package and
  `npm install -g <pack>@latest` rewrites the target in place, with nothing to
  re-link. Documented in `kb/reference/plugin-pack-conventions.md`
  (*Where Packs Live*), including the per-scope registry caveat when one package
  in a scope is public and another private.

- **Three tests.** A pack in the user root is listed, installs with both its agent
  and skill linked back into that root, and loses a name collision to a core pack.

## v4.23.1 — a pack could ship an agent nobody installed (2026-08-18)

### Fixed

- **`plugin install` never linked an agent the pack shipped itself.**
  `_install_claude_agents` resolved `includes.agents` only against the toolkit's
  own `app/agents/<name>.md`, so a self-contained pack got `WARN agent not found`
  and the agent silently stayed uninstalled. The asymmetry was visible inside the
  same file: skills already resolved through `_resolve_skill_source`, which falls
  back to the pack directory, and `_remove_claude_pack_links` already unlinked
  agent symlinks pointing into a pack — a removal path for links the installer
  could never create.

  Agents now go through `_resolve_agent_source`, mirroring skills: a core agent in
  `app/agents` still wins, otherwise `<pack>/agents/<name>.md` is linked. Packs
  that merely reference a core agent behave exactly as before.

- **`validate.py` reported self-contained packs as broken.** `validate_references`
  checked `app/agents` and `app/skills` only, so a pack shipping its own assets
  drew `References missing agent: X` and `References missing skill: Y` even though
  the installer handled the skill correctly. It now also accepts
  `<pack>/agents/<name>.md` and `<pack>/skills/<name>/SKILL.md`; a genuinely
  missing reference still errors. `pack_dir` is an optional argument, so existing
  callers are unaffected.

  Found by the post-release smoke test of a downstream pack (`legal-pl-pack`),
  not by a user report.

### Added

- **Three tests covering the class.** `tests/test_plugin.bats` builds a throwaway
  toolkit whose only pack ships its own agent and skill, then asserts the agent is
  linked into the pack (not `app/agents`), that removal drops the link, and that
  reference validation accepts pack-shipped assets while still failing on a
  genuinely missing one.

## v4.23.0 — a compliance scanner that says nothing must say why (2026-08-06)

### Fixed

- **`hipaa-validate` scanned a manifest-less project silently clean.** Category
  1, 3, 4 and 7 patterns are language-tagged and fire only for a detected
  language, and detection read manifest files only. A directory of Python with
  PHI in its loggers therefore reported `HIGH: 0` while every Python rule sat
  unused — the worst possible output for a compliance tool, because zero reads
  as compliant. Found by the post-release SOP on v4.22.1.

  Detection now falls back to the extensions of the files being scanned when no
  manifest is present. **Manifests still win**, so a project that already
  declared itself keeps exactly the behaviour it had.

### Changed

- **The scan summary reports how the language was decided.** A new
  `language_detection` field says `manifest`, `file extensions (no manifest
  found)`, or `none`. When it is `none` the text report writes to stderr that
  language-tagged patterns did not run and that a zero-finding result means
  unscanned rather than compliant.

  **Upgrade note:** a project scanned without a manifest may now report HIGH
  findings where v4.22.x reported none. Those findings were always there. A CI
  job gating on the exit code can start failing on real PHI exposure.

---

## v4.22.1 — nine skills, not four, could not find their own scripts (2026-08-06)

v4.22.0 claimed to fix four skills whose documented script path never resolved.
The first real run of the post-release SOP found five more, plus a wrong
interpreter and a script that crashed on `--help`. The v4.22.0 fix had grepped
for one spelling of the bug and missed the others.

### Fixed

- **Five more skills ran their own script through a path that cannot resolve
  after install**: `brand-voice` (repo-relative `app/skills/.../measure.py`),
  `ci`, `deploy`, `migrate` and `rollback` (cwd-relative `scripts/*.py`). Four
  further example lines in `debug`, `fix`, `pr` and `review` had the same defect
  in a secondary snippet while the primary invocation was already correct.
- **`rollback` ran a Python file through `bash`.** `bash scripts/rollback_info.py`
  was wrong twice over.
- **`explore` used `python` rather than `python3`**, which is missing or Python 2
  on many systems.
- **`explore`'s `visualize.py` crashed with a traceback on `--help`**, treating
  the flag as a directory to scan. It now prints usage, and reports a JSON error
  with exit 1 for a path that does not exist.

### Added

- **`validate.py` fails the build on the whole class.**
  `_validate_skill_script_invocations` checks every documented command that runs
  a skill-owned script: the path must go through `${CLAUDE_SKILL_DIR}`, and the
  interpreter must match the file. `python` instead of `python3` is a warning.
  Repo-level scripts such as `scripts/validate.py` are correctly ignored, and the
  frontmatter `scripts:` list stays relative because it declares rather than runs.
- **Post-release SOP phases 4b and 4c** (`post-release-testing-sop.md` v1.1.0):
  run every skill's documented invocation from the installed copy, and prove
  scanner-wrapping skills actually scan a fixture with known defects. Phase 4b
  found every defect in this release on its first run.

---

## v4.22.0 — the public surface is a test, not a promise (2026-08-06)

### Added

- **`scripts/surface_manifest.py` + `app/surface.json`** — 275 entries of public
  surface (skills, agents, frontmatter fields, CLI commands, hook scripts and
  events, KB categories, plugin packs) snapshotted and checked in `npm test`.
  Removing any of them fails the build; adding is free, because a surface nobody
  has installed has no users to break. The manifest is deliberately not
  auto-regenerated — if it were, deleting a skill would delete its entry in the
  same breath and the check would prove nothing.
- **`BACKWARD_COMPATIBILITY.md`** — which surfaces are load-bearing, what may
  change freely, and the deprecation path when a break is unavoidable.
- **`DECISIONS.md`** — why things are the way they are, including what was
  rejected and what may yet turn out to be ceremony.
- **`scripts/check_split.py`** — five gates proving a `SKILL.md` → `reference/`
  refactor lost nothing: fenced code lines survive, removed prose is traceable,
  always-loaded sections stay in the body, `description` is byte-identical, and
  every relative link still resolves. It caught a heading corrupted inside a
  fenced example on its first real use.
- **`scripts/sync_badges.py`** — README count badges derived from the tree and
  rewritten inside `generate:all`, before `validate.py --strict` reads them.
  Hand-maintained badges broke the build three times in one session.
- **`/brainstorm`** — the first planning skill allowed to end in "do not build
  this". Prices the zero option as a real candidate and sends the conclusion to a
  separate challenger agent before routing anywhere.
- **Skill body budget in `validate.py`** — error above 20,000 bytes, warn above
  18,000, with the current headroom printed on every run and a ratchet step in
  the release SOP.
- **Hook events `MessageDisplay` and `DirectoryAdded`** added to
  `VALID_HOOK_EVENTS`. Both are documented Claude Code events; without them
  `validate.py` rejected a user's hook on either as an invalid name.

### Changed

- **`a11y-validate` and `seo-validate` now run the scanners they ship.**
  `a11y-scanner.py` (643 lines) and `seo-scanner.py` (553 lines) were on disk and
  invoked by nothing — the model was told to grep the pattern tables by hand.
  Both skills now run their script for a deterministic baseline, then take an
  explicit manual pass, with a measured coverage table in the body saying which
  part is which. `a11y-scanner.py` covers 13 of ~50 documented WCAG success
  criteria; `seo-scanner.py` covers 8 of 10 categories and none of category 7
  (Rendering & Crawlability) or 10 (Topical Authority).
- **Review severity is one four-tier scale.** `/review` asked for
  `Critical/Major/Minor/Nit` while the `code-reviewer` agent it delegates to
  reported `CRITICAL/HIGH/MEDIUM/LOW/INFO`. The agent won at runtime, so the
  skill never received the format it specified. Both now use
  `blocker/major/minor/nit` with a mechanical verdict rule, and severity (impact)
  is explicitly separated from confidence (certainty).
- **`/review`, `/ci` and `/debug` collect every failing signal before judging**
  instead of stopping at the first red one.
- **Three validator skills split into `reference/`**: `hipaa-validate`
  23,905 → 10,433 B, `a11y-validate` 25,306 → 13,269 B, `seo-validate`
  35,066 → 13,430 B. 47 KB off the hot path.
- **`a11y-validate` and `seo-validate` gained `## Gotchas` and
  `## When NOT to Use`**, written from the traps the scanner wiring introduced.

### Fixed

- **Four skills invoked their scripts through a path that never resolved.**
  `debug`, `fix`, `pr` and `hipaa-validate` used `$(dirname "$0")`, which expands
  to the shell's directory, not the skill's. All four now use
  `${CLAUDE_SKILL_DIR}`, matching the other 14.

---

## v4.21.0 — one KB taxonomy, in one place (2026-07-28)

### Fixed

- **The `documentation-standards` skill contradicted itself.** Its frontmatter
  said "5-category taxonomy", its table listed those five, and three paragraphs
  below a "Valid categories" line named six — adding `planning`. An author
  reading the table and a validator reading the code disagreed about what was
  legal, and only the validator got a vote.
- **`decisions` and `runbooks` were not valid categories**, while the
  `kb-migration` SOP had been instructing people to create exactly those
  directories for months. A correctly-filed ADR failed `scripts/validate.py`.
  Both are now in the taxonomy, which is eight: `reference`, `howto`,
  `procedures`, `troubleshooting`, `best-practices`, `decisions`, `runbooks`,
  `planning`.
- **`procedures` and `runbooks` no longer describe each other.** The table gave
  "SOPs, runbooks, operational processes" for `procedures`, which left no way to
  choose between them. `procedures` is a process a person follows; `runbooks`
  are run against a live system, usually under pressure.

### Added

- **`section:` is documented as what it is: a legacy alias for `category:`.**
  Older documents and the `kb-migration` SOP write `section:`; both names are
  read in the wild. A document may carry both, and `validate.py` now rejects it
  when they disagree — a document filed as `category: reference` and
  `section: howto` is indexed twice and found once.
- **`validate.py` checks that a document's category names its directory.** The
  rule is scoped to directories that *are* category names, deliberately:
  `kb/history/completed/` is a lifecycle location rather than a type, and a
  finished plan filed there is still a `planning` document. Fifteen of this
  project's own documents are in exactly that position.

### Changed

- `VALID_KB_CATEGORIES` in `scripts/validate.py` and the taxonomy table in
  `app/skills/documentation-standards/SKILL.md` are one list in two places, and
  each now says so. They were previously two lists that had drifted.

---

## v4.20.0 — Apache-2.0, nine plugin packs removed (2026-07-27)

### Changed — licence: MIT to Apache-2.0

The project is now licensed under the Apache License 2.0. It stays permissive:
fork it, modify it, ship it commercially. What changes is what a redistributor
owes back.

- **`NOTICE` is the point.** MIT already required keeping the copyright notice,
  so attribution is not new. What Apache-2.0 adds is §4(d): a redistributor must
  carry the contents of the `NOTICE` file — project name, copyright, source URL —
  into their distribution. That is the strongest attribution mechanism available
  in a permissive licence, and it is why this change was made. `NOTICE` is now in
  `package.json` `files`, so it ships with the npm package.
- **Modified files must say so** (§4b). MIT had no equivalent.
- **Express patent grant with retaliation** (§3) and **no trademark rights**
  (§6). Neither existed under MIT.
- **Nothing is revoked.** Releases up to and including v4.20.0 were published
  under MIT and remain available under MIT. This applies going forward.
- **Prior contributions are handled correctly.** Contributions received while the
  project was MIT-licensed remain their authors' copyright. MIT permits
  sublicensing, so they are redistributed under Apache-2.0 with the original MIT
  notice preserved verbatim in `NOTICE`, which is what MIT requires.

`LICENSE` now holds the verbatim Apache-2.0 text, cross-verified against two
independent published copies before being written.

- **SPDX headers on 253 source files.** Short three-line form, placed after the
  shebang. Markdown is deliberately excluded: skill and agent files carry parsed
  frontmatter, and their descriptions cost 5,051 and 2,750 tokens of every
  session's context, so a header there would be billed on every conversation for
  a notice Apache only recommends.
- **`tests/test_licensing.bats`, 7 assertions, enforced in CI**: headers present
  and naming Apache-2.0, no header in markdown, `LICENSE` complete, `NOTICE`
  carrying attribution and section 4(d), both files in `package.json` `files`,
  and every manifest agreeing. The release SOP gains Phase 5c running the same
  gate before the tag. Convention and reasoning: `kb/reference/licensing.md`.

### Removed

- **Nine plugin packs that installed nothing**: `csharp-pack`, `java-pack`,
  `kotlin-pack`, `ruby-pack`, `rust-pack`, `swift-pack`, `frontend-pack`,
  `research-pack`, `security-pack`. Every one declared only skills and agents
  that already ship in the core install, so `plugin install` reported
  `(0 file items)` and put no file on disk. Measured on both runtimes and all
  three profiles. Eight of the nine owned nothing but a `README.md`.

  **Nothing is lost.** `rust-patterns`, `java-patterns`, `security-patterns`,
  `research-mastery` and every other asset those packs named are core skills and
  agents; they are still installed and still trigger exactly as before. A pack
  never held them.

  `frontend-pack` was the sole partial exception: on codex it copied core's
  `post-tool-use.sh` in under a pack-prefixed name. That is a generic hook with a
  domain label, not frontend functionality. If `post-tool-use` should run on
  codex it belongs in the core codex hook set, as its own change.

  Full measurement: `kb/history/completed/no-op-plugin-packs-removed-20260727.md`.
- `kb/reference/language-packs.md`, the reference for six of the removed packs,
  moved to `kb/history/completed/language-packs-removed-20260727.md`.

### Changed

- **`plugin-creator` now requires a pack to do something.** The authoring rule
  said "reference existing toolkit assets before duplicating", which against a
  core install that ships everything produces a no-op every time — nine packs
  followed it exactly. It now requires that a pack install files the core does
  not, and the validation checklist carries a non-zero-file-count check on every
  runtime the pack claims.
- `kb/reference/plugin-pack-conventions.md` documents the two surviving packs by
  what they **own**, not by what they list.

### Kept

`memory-pack` (2 hooks, 2 scripts, its own `mem-search` skill) and
`enterprise-pack` (`status-line.sh`, `output-style.sh`) — the two packs that
ship files of their own.

---

## v4.19.1 — re-release from corrected history (2026-07-27)

No functional change. The package contents are identical to v4.19.0.

v4.19.0 was committed with two commit messages attached to the wrong changes:
the commit titled `chore: release v4.19.0` held only the post-release testing
SOP, and the release itself shipped under a recycled message about a CodeQL
action bump. `main` has been rewritten so the history states what each commit
actually did, and this version is published from that corrected history.

The `v4.19.0` tag is deliberately left pointing at the pre-rewrite commit
`8c90024`. That commit is what the published SLSA attestation for v4.19.0 pins,
so the tag keeps it fetchable even though it is no longer an ancestor of `main`.
Do not delete that tag.

---

## v4.19.0 — rtk-pack retired (2026-07-27)

### Removed

- **`rtk-pack`**, one day after it shipped. The first real install proved every
  rewritten command failed with exit 127: rtk names itself bare in the rewrite
  and the pack keeps its binary off `PATH` on purpose, so the shell could not
  find it. `git`, `ls`, `cat`, `find`, `grep`, `diff` and the rest all died
  before running. A second defect fetched the Intel build onto Apple Silicon,
  because `platform.machine()` reports `x86_64` from a Rosetta-translated
  Python. The pack's own `plugin status` reported both as green.

  All three were fixed and tested before the decision. The measured saving was
  0.0615% of input tokens against a kill number of 0.05%, a margin the
  integration plan itself called "a pass, not a vindication", which does not
  justify a supply-chain surface, a five-target cross-build workflow, an
  upstream-sync SOP, and a hook that rewrites every command before it runs.

  Full postmortem: `kb/history/completed/rtk-pack-retirement-20260727.md`.
- `.github/workflows/rtk-build.yml`, `scripts/verify_rtk_binary.py`,
  `tests/test_rtk_pack.bats`, `tests/test_verify_rtk_binary.bats`,
  `kb/procedures/rtk-upstream-sync-sop.md`, and the GitHub Release
  `softspark-rtk-v0.44.0-1` holding the five cross-built binaries.

If you installed the pack under v4.18.0, run
`ai-toolkit plugin remove rtk-pack`.

### Kept

Everything the pack work built underneath it, none of which is rtk-specific:
pack hook wiring for Cursor and Gemini, `supported_editors` in the manifest,
generic `plugin status` dispatch to a pack's own `scripts/status.py`,
version-aware `plugin update`, and `audit_skills.py --ci` plus the ShellCheck
gate covering `app/plugins/`.

---

## v4.18.0 — rtk-pack, an opt-in command rewriter (2026-07-26)

### Added

- **`rtk-pack`**, an opt-in plugin pack that rewrites Bash commands at
  `PreToolUse` via [rtk](https://github.com/rtk-ai/rtk) (Apache-2.0). Nothing
  installs it for you. `ai-toolkit plugin install rtk-pack` fetches a
  platform-specific binary from an ai-toolkit GitHub Release and verifies its
  SHA-256 before installing anything; a mismatch aborts and leaves nothing
  behind. Read `app/plugins/rtk-pack/README.md` before enabling it: the rewrite
  means what runs is not literally what the model asked for, and rtk applies
  your permission verdict for the original command to the rewritten one.
- **`.github/workflows/rtk-build.yml`**, a manual-dispatch pipeline that
  cross-builds rtk from upstream source for five targets with the compile-time
  telemetry endpoint left undefined, proves each artifact starts, writes no
  telemetry state and (on Linux) behaves identically with no network route,
  then publishes checksummed artifacts with LICENSE and NOTICE.
- **`scripts/verify_rtk_binary.py`**, the silence verifier that pipeline uses.
  A target it cannot start reports `inconclusive`, never `pass`.
- **`kb/procedures/rtk-upstream-sync-sop.md`**, the procedure for moving to a
  newer upstream tag, including a re-measure gate and a published kill number.
- Plugin packs can now ship `scripts/status.py` and have `plugin status` pick it
  up. This replaces a hardcoded `if name == "memory-pack"` branch, so any pack
  can report its own health.

### Changed

- **`ai-toolkit update` now updates installed plugin packs.** It reads
  `plugins.json` and runs the equivalent of `plugin update --all` for every
  installed pack. `--local` leaves packs alone, since they are global.
- **`plugin update` is version-aware.** `plugins.json` records the pack version
  installed per editor, and an update whose manifest version matches is a silent
  no-op. Previously every update removed and reinstalled unconditionally, which
  for a pack that downloads a binary meant refetching it every time. `--force`
  overrides; `--dry-run` reports without acting. State written before versions
  were tracked updates each pack exactly once.
- Plugin packs are now covered by `audit_skills.py --ci` and by the ShellCheck
  gate in CI. Both previously scanned only `app/skills`, `app/agents` and
  `app/hooks`, exempting the highest-risk code in the repo.
- A pack's install-time script may be named `init.py`; `init_db.py` still works.
  Previously only the latter ran, so a pack using any other name installed
  successfully while doing nothing.

### Fixed

- `plugin install` no longer aborts with `IsADirectoryError` when a pack ships a
  subdirectory under `scripts/`.
- A failing pack init script now always reports, instead of printing nothing
  when it exited non-zero with empty stderr.

---

## v4.17.0 — Native tool-output filter removed (2026-07-26)

### Removed

- **BREAKING for anyone who opted in.** The native tool-output filter shipped
  in v4.16.0 is gone: the `PostToolUse` hook `filter-tool-output.sh`, the
  `scripts/tool_output_filter/` runtime, the `ai-toolkit output-filter` CLI,
  the benchmark corpus, and the `toolOutputFilter` key in
  `.softspark-toolkit.json`. The key is accepted and ignored rather than
  rejected, so an existing config still validates; `ai-toolkit config validate`
  reports it as a retired key you can delete.
- Why: measured whole-session token saving was **0.0000%** on real traffic.
  Across 134 session transcripts spanning 22 projects, 7600 successful Bash
  results contained 145 that parsed as simple command shapes, 18 that matched a
  registered shape, and 0 that any filter accepted. The filter was correct;
  its premise was not. Agent-issued commands are overwhelmingly compound
  (`&&` and `;` chains, pipelines, heredocs), and the design accepted only
  simple registered shapes. See
  `kb/history/completed/output-filter-retirement-20260726.md`.

### Changed

- `ai-toolkit install` and `ai-toolkit update` now remove the artifacts left by
  v4.16.x: the installed hook script, the global
  `hooks/output-filter-policy.json`, the managed project policy and owner
  marker under `.claude/`, and stored recovery trees under
  `sessions/<repo-key>/output-filter/`. Cleanup is idempotent, verifies
  ai-toolkit ownership before deleting, and leaves foreign files untouched.
- The stale `PostToolUse` entry is removed from `~/.claude/settings.json` by
  the existing hook strip-and-remerge cycle, so no manual edit is needed.
- Hook counts drop from 29 entries to 28 across the same 14 events.

## v4.16.1 — Copilot skill remnant recovery (2026-07-24)

### Fixed

- **Legacy Copilot skill remnants no longer abort local updates** — `.github/skills/ai-toolkit-*` directories left behind by pre-manifest cleanups (assets without `SKILL.md`) are rebuilt in place instead of raising `Refusing user-owned Copilot skill collision`, which aborted the entire `install --local` / `update` run on affected projects. User files inside a remnant that do not collide with generated output are preserved; any directory that still contains a `SKILL.md` stays protected and is never reclaimed.
- **Readable installer errors** — `scripts/install.py` reports fail-closed `RuntimeError` conditions as a single `ERROR:` line instead of a raw traceback.

Test count: 1477 → 1479.

## v4.16.0 — Native tool-output filtering (2026-07-24)

Minor release. Adds a dependency-free, opt-in native tool-output filter for Claude Code and hardens the enterprise configuration, session-isolation, and editor-adapter surfaces around it. The filter ships disabled; `observe` and `safe` are per-project opt-ins. No source catalog count change (44 agents, 108 skills).

### BREAKING

- **Unknown config keys rejected** — `.softspark-toolkit.json` and `ai-toolkit.config.json` are now validated against a closed set of top-level keys. Files carrying typos or unsupported keys that previously validated will fail `config validate` and `config check` until the key is removed.
- **Constitution Article VII reserved** — reserved articles expand from I-VI to I-VII, so custom amendments must start at article 8 instead of 7. A base config that defines article 7 was valid before and now aborts validation.
- **Plugin manifests require `requires`** — `plugin.json` must declare a non-empty `requires` map of non-empty string constraints. Existing manifests without the field fail schema validation.
- **Lock files go stale on every toolkit version bump** — `.softspark-toolkit.lock.json` records the toolkit version and is reported stale when it differs from the running version. This is intentional integrity design: re-run `install --local` or `update --local` after upgrading to refresh the lock.

### Added

- **Native tool-output filter** — added a dependency-free, opt-in Claude Code `PostToolUse` filter with `off`, `observe`, and `safe` modes. The initial version handles only allowlisted successful Bash test and validation output through deterministic `repeat-lines` and `tap-success` profiles.
- **Exact ephemeral recovery** — every safe replacement is preceded by a private, bounded, session-scoped copy of the exact native response object. Opaque handles support manual recovery and cleanup without storing commands, paths, session IDs, or raw output in telemetry.
- **Output-filter operations** — added inspect, status, recover, and clean entry points under `ai-toolkit output-filter`, plus a deterministic benchmark script for the built-in profiles.
- **Project policy inheritance** — `toolOutputFilter` participates in schema validation, inheritance, merge, lock, local install, and managed project-policy cleanup.
- **GitHub Copilot compatibility reference** — added `kb/reference/copilot-compatibility.md` documenting the Copilot integration surface, with cross-links from the Codex CLI, opencode, and global-install references.

### Fixed

- **Hook safety** — `guard-path.sh` now blocks when `jq` is unavailable instead of silently skipping path validation. Codex Bash hooks apply the same path guard during `PreToolUse` and `PermissionRequest`.
- **Filter eligibility** — allowlisted task names now use exact token boundaries, and recovery-backed filtering rejects unsafe or unbounded native session identifiers instead of creating mismatched cleanup paths.
- **Session isolation** — edit tracking uses per-session state files, hook adapters preserve native OpenCode and Augment session identifiers, unsafe identifiers receive collision-resistant normalized names, and pre-compact snapshots prefer the payload session identifier.
- **Editor adapter integrity** — OpenCode propagates guard exit code 2 as a blocked tool execution, Gemini preserves malformed settings, rejects symlinked destinations, and writes valid updates atomically, while Claude app exports omit the Claude Code-only output replacement hook.
- **Statusline token trend** — the documented baseline file now drives a visible input/output token trend, including payloads without optional cost or effort fields.
- **Brand-voice fact checks** — missing extracted facts now fail the quality gate, while inline-code extraction is restricted to identifier-shaped values to avoid false positives.
- **Enterprise configuration** — config and lock readers reject non-object JSON and invalid UTF-8 without traceback, invalid output-filter updates preserve the last valid managed policy, and lock staleness checks cover lock format, toolkit version, source, resolved version, and content integrity. Constitution Articles I through VII remain reserved, `requiredPlugins` materializes enforceable enable intent, and plugin manifests validate non-empty dependency constraints.
- **Recovery cleanup** — session end and global uninstall remove only validated ai-toolkit recovery artifacts, remain idempotent for foreign-only trees, and abort before other mutations when the recovery namespace is unsafe.
- **Flaky pack-audit tests** — npm's update-notifier stderr no longer corrupts JSON parsing in the package-content tests (`npm_config_update_notifier=false` in the test environment).
- **Linux-only test failures** — the jq-unavailable guard test hides `jq` via a stub `PATH` (plain `PATH=/bin` keeps `jq` visible on usrmerge systems where `/bin` is `/usr/bin`), and the foreign-recovery uninstall test now asserts the message `uninstall.py` actually prints. Both passed on macOS only because bash 3.2 does not enforce bare `[[ ]]` bats assertions.

Hook entries: 28 → 29. Test count: 1377 → 1477.

## v4.15.1 — Copilot profile cleanup (2026-07-15)

### Fixed
- **Copilot profile downgrade cleanup** — switching a project from `standard`, `strict`, or `full` to `minimal` now removes managed instructions, prompts, and hooks, including byte-exact pre-marker output from v3.0.0 through v4.14.1, while preserving user-owned files.
- **Atomic downgrade preflight** — hook-only cleanup is validated before any Copilot file changes, so unsupported native Windows mutations fail without leaving a partial profile transition.
- **Release gate enforcement** — tag publishing now regenerates package assets and runs ecosystem, validation, audit, ShellCheck, and test gates before the provenance-signed npm publish; SARIF is uploaded to GitHub code scanning.

Test count: 1367 → 1377.

## v4.15.0 — Native Codex and Copilot parity (2026-07-14)

Minor release. Rebuilds the Codex CLI and GitHub Copilot integrations around their current native instruction, agent, skill, hook, and MCP surfaces. It also hardens managed-file migration and multi-file configuration updates so toolkit refreshes preserve user-owned content and fail without leaving partial state. No source catalog count change (44 agents, 108 skills).

### Added
- **Codex native custom agents** — `scripts/generate_codex_agents.py` materializes all 44 source agents as validated `.codex/agents/ai-toolkit-*.toml` files with native `name`, `description`, and `developer_instructions` fields. Logical-name collisions, unmanaged files, stale symlinks, and staging failures preserve user content.
- **Complete Codex skill delivery** — project installs expose all 108 skills under `.agents/skills/`: 51 portable skills link to their canonical source and 57 Claude-specific skills receive self-contained, signature-free Codex adaptations with required assets retained.
- **Self-contained Codex hooks** — project and user installs emit schema-validated `.codex/hooks.json` plus native runtime assets under `.codex/hooks/` or `$CODEX_HOME/ai-toolkit-hooks/`. Managed handlers merge idempotently with user hooks and keep Codex trust review explicit.
- **Copilot native customization bundle** — project installs now generate all 44 native `.agent.md` agents, all 108 materialized portable skills, 62 slash-command `.prompt.md` files, and scoped instruction files under `.github/`. User installs provide instructions, agents, and skills under `$COPILOT_HOME`; prompt files remain repository-scoped.
- **Copilot native lifecycle hooks** — `scripts/generate_copilot_hooks.py` writes GitHub version-1 hook configuration and a self-contained runtime with native camelCase events, event-specific decisions, destructive-command/path guards, quality gates, and a bounded stop-loop circuit breaker.
- **Codex project and user MCP** — MCP templates now render validated STDIO or Streamable HTTP `[mcp_servers.*]` tables into project `.codex/config.toml` and user `$CODEX_HOME/config.toml`, while preserving unrelated TOML text and comments.

### Changed
- **One shared instruction and constitution core** — Codex and Copilot `AGENTS.md` output now comes from `scripts/instruction_core.py` and the canonical `app/constitution.md`. Agent and skill catalogs are discovered from native directories instead of being duplicated into always-on instructions.
- **Portable skill translation** — Codex, Copilot, and opencode adapters replace Claude-only tools, prompt placeholders, and skill-directory variables with runtime-neutral workflow intent instead of guessed client function signatures. opencode commands retain native `$ARGUMENTS` and positional argument behavior.
- **Profile-aware Copilot install model** — project `minimal` installs agents and skills; `standard`, `strict`, and `full` additionally install instructions, prompts, and native hooks. User installs always provide instructions, agents, and skills, with hooks enabled from `standard` upward. `COPILOT_HOME` replaces the default user root consistently.
- **Release workflow runtime** — pinned `softprops/action-gh-release` to the reviewed v3.0.2 commit for the Node 24 action runtime.

### Fixed
- **Rules and constitution enforcement gaps** — current Codex and Copilot instruction files now receive the same always-on policy derived from the canonical constitution, eliminating stale or unread duplicated rule catalogs.
- **Managed marker migration** — instruction injection handles nested, crossed, orphaned, empty legacy, and Unicode section markers without consuming adjacent user-authored content.
- **Transactional MCP updates** — canonical `.mcp.json` and all requested native editor configs are preflighted and applied as one atomic transaction. Invalid JSON/TOML, symlinked destinations, concurrent changes, or a late replace failure leave prior files byte-identical or trigger an explicit rollback failure.
- **Managed output safety** — native generators stage and validate replacements, reject symlinked roots, preserve reserved user collisions and unmanaged files, and remove only files carrying ai-toolkit ownership markers.

### Ecosystem
- **Class B/F — Codex CLI**: adopted native custom-agent TOML, current skill discovery, the documented hook schema and trust model, project/user configuration layers, `$CODEX_HOME`, and project-scoped MCP from the current OpenAI documentation.
- **Class B/F — GitHub Copilot**: adopted repository and user custom agents, prompt files, instruction files, portable skills, version-1 hooks, `$COPILOT_HOME`, and `.github/mcp.json` from the current GitHub documentation.

## v4.14.1 — Keep fact-checker on Sonnet (2026-07-14)

Patch release. Reverts one of the two agent model reassignments from v4.14.0: `fact-checker` goes back to `model: sonnet`. Claim verification is accuracy-sensitive and Haiku's recall on subtle claims did not justify the cost saving. `explorer-agent` (pure read/search) stays on `model: haiku`. No count change (44 agents, 108 skills, 1216 tests).

### Changed
- **`fact-checker` reverted to Sonnet** — `model: haiku → model: sonnet`. Quality over cost for claim verification / RAG-accuracy checks.

## v4.14.0 — Model refresh + effort-aware routing (2026-07-14)

Minor release. Refreshes Claude model IDs to the current generation across the toolkit, teaches the routing skill to route on `effort` (not just model tier), and moves two pure-retrieval agents to Haiku. No skill/agent/hook count change (44 agents, 108 skills, 1216 tests).

### Changed
- **Canonical model IDs bumped** — `scripts/_common.py` `DEFAULT_CLAUDE_MODELS` now resolves `opus → claude-opus-4-8` and `sonnet → claude-sonnet-5` (`haiku → claude-haiku-4-5` unchanged). This is the single source of truth generators emit.
- **`model-routing-patterns` skill refreshed** — tier table updated to Haiku 4.5 / Sonnet 5 / Opus 4.8 with per-1M pricing, added a **Fable 5** row plus a "not the default best model" caveat (target for "strongest model" stays `claude-opus-4-8`), and a new **Effort routing** section (effort is the cheaper lever before swapping models — it does not invalidate the prompt cache). Fallback-chain example IDs updated.
- **Stale example model IDs refreshed** — `json-mode-patterns`, `prompt-caching-patterns`, and `skill-creator` code samples now reference `claude-opus-4-8`.
- **Pure-retrieval agents routed to Haiku** — `explorer-agent` (Read/Grep/Glob only) and `fact-checker` (Read only) changed from `model: sonnet` to `model: haiku`, closing the gap where the routing skill recommended Haiku workers but no agent used the tier.

## v4.13.0 — Claude app delivery + Devin sunset cleanup (2026-07-10)

Minor release. Adds a validated distribution path for Claude Chat/Desktop/Cowork, fixes the core plugin contract, and removes the retired Cascade hook surface. Test count: 1208 → 1216 (seven deprecated Cascade assertions removed; six Claude app contract tests, three editor migration/propagation tests, two state-isolation/cleanup tests, two untagged-hook diagnostics, and two dry-run regressions added).

### Added
- **Claude app plugin export** — `ai-toolkit claude-app export [--output FILE] [--no-custom-rules] [--verify]` creates a deterministic plugin ZIP for `Customize > Plugins` and a sibling Cowork global-instructions file. The archive bundles skills, agents, app-relative hooks, required helper scripts, core rules, and registered user rules (opt-out for shareable bundles).
- **App-native rules delivery** — common and standalone rule sources are rendered into the `ai-toolkit-rules` skill because Claude Chat/Cowork does not read Claude Code's `CLAUDE.md` or `~/.claude/rules/` surfaces.
- **Claude app ecosystem target** — registry/tooling now tracks 13 targets: Claude Code, Claude Chat/Cowork, and 11 editor integrations.

### Fixed
- **Official plugin manifest** — changed `repository` from an invalid object to the required URL string, removed four ignored non-schema fields, and declared the generated app skill/hook component paths. `claude plugin validate` now passes on a clean staged plugin.
- **Cowork hook portability** — generated plugin hooks use `${CLAUDE_PLUGIN_ROOT}` and bundle their Python helpers instead of assuming a separate `~/.softspark/ai-toolkit/hooks` install.
- **Untagged hook diagnostics** — `doctor` and `config-desync-guard.sh` now recognize canonical hook behavior when Claude rewrites settings without preserving ai-toolkit's private `_source` marker, eliminating false "hooks missing" warnings.
- **Update dry-run safety** — `ai-toolkit update --dry-run` and `--list` no longer invoke registered-project updates or create `projects.lock` after the read-only preview.
- **Cline dry-run accuracy** — global preview now reports reuse of Cline-compatible `~/.claude/skills` instead of claiming it will create a redundant `~/.cline/skills` pointer.
- **Global/local state isolation** — project-local installs and registered-project propagation no longer overwrite global `state.json` modules/profile with the last project's detected languages; project metadata remains in `projects.json`.
- **Detected-language state cleanup** — explicit module installs now clear stale `auto_detected_languages` metadata instead of reporting an obsolete last-detected language in `status`.
- **Registered-project editor/profile propagation** — explicit `ai-toolkit update --editors/--profile ...` overrides now reach registered projects; without an override, each project's saved editor set and profile are preserved.
- **Devin skill discovery** — emit a single canonical pointer under `.windsurf/skills` instead of also writing `.devin/skills`. Both are in Devin's documented eight-path discovery list (all scanned in every repo), so one pointer keeps skills discoverable while avoiding duplicate registration.

### Removed
- **Cascade hook generator** — removed `generate_windsurf_hooks.py`, `.windsurf/hooks.json` install wiring, tests, and docs after Cascade's 2026-07-01 sunset. `generate_devin_hooks.py` / `.devin/hooks.v1.json` is the sole Windsurf-family hook surface.
- **Retired path migration** — local Windsurf/Devin updates strip only ai-toolkit-owned entries from legacy `.windsurf/hooks.json` and remove the managed `.devin/skills/ai-toolkit-skill-catalogue` pointer while preserving user content.

### Ecosystem
- **Class B/F — Claude app plugins**: adopted the official plugin surface shared by Chat/Desktop/Cowork; skills work across Chat and Cowork while hooks/sub-agents are Cowork-only.
- **Class D — Devin/Cascade**: completed the scheduled removal and refreshed current skill paths. Devin Desktop v3.4.27 and its v3.4.22 skill-permission change were reviewed; no permission field is needed for ai-toolkit's non-executing pointer skill.
- **Class A — editor docs**: reviewed content-only drift for Cursor, Copilot, Gemini, Cline, Augment, and opencode; no generator contract changes were found.
- **Class A — versions/docs**: refreshed Claude Code 2.1.206 and Codex CLI 0.144.1 after reviewing their official releases/current config surfaces.

## v4.12.0 — Global-first editor installs + Codex path fix (2026-07-02)

Minor release. Expands global (HOME-scoped) installs to every editor with a documented, merge-safe file surface, and fixes a Codex global-install bug where instructions landed in a file Codex never reads. Test count: 1203 → 1208.

### Fixed
- **Codex global instructions path** — `ai-toolkit install --editors codex` and `ai-toolkit plugin install --editor codex` wrote to `~/AGENTS.md`, which Codex never loads as global instructions, so global installs delivered zero instructions. Now write `~/.codex/AGENTS.md` (the documented `$CODEX_HOME/AGENTS.md`), strip the stale `~/AGENTS.md` toolkit section on upgrade, and warn when `~/.codex/AGENTS.override.md` would mask it.
- **Codex plugin-pack rules** — pack rules were copied to `~/.agents/rules/`, a directory Codex never reads; now marker-injected into `~/.codex/AGENTS.md`, with legacy dead files cleaned on install/remove (`scripts/plugin.py`).
- **`inject-hook` Codex event parity** — `CODEX_EVENTS` propagated only 5 of the 9 events `scripts/generate_codex_hooks.py` wires; added `PermissionRequest`, `SubagentStart`, `SubagentStop`, `PreCompact`.

### Added
- **Global native surfaces for 7 editors** — `install_ai_tools` now threads `--profile` and installs each editor's documented HOME surfaces (gated like the local install): **Gemini** (hooks `~/.gemini/settings.json`, `~/.gemini/commands/`, skills pointer), **Augment** (`~/.augment/agents/`, `~/.augment/commands/`, hooks), **Roo/Zoo** (skills via `~/.agents/skills`), **Windsurf** (`~/.config/devin/AGENTS.md` for Devin CLI), **Cursor** (`~/.cursor/hooks.json`), **GitHub Copilot** (`~/.copilot/` instructions), **Google Antigravity** (skill pointer to `~/.gemini/config/skills` and `~/.gemini/antigravity-cli/skills`).

### Changed
- **`GLOBAL_CAPABLE_EDITORS`** — added `cursor`, `copilot`, and `antigravity` (scoped: cursor = hooks, copilot = instructions, antigravity = skills; RULES stay project-local where no mergeable global file surface exists).
- **`generate_copilot.py`** and **`generate_antigravity.py`** gained global layouts (`config_root=~/.copilot`; `generate_global()`).

### Ecosystem
- **Roo → Zoo Code** (class D) — `RooCodeInc/Roo-Code` archived (frozen v3.54.0, dead release feed); retargeted the feed to the successor `Zoo-Code-Org/Zoo-Code` and added skills/commands config paths. (class F) Global skill install via `~/.agents/skills`.
- **Cursor** (class F) global `~/.cursor/hooks.json`; (class D) `.cursorrules` demoted to legacy (dropped from official rules docs).
- **GitHub Copilot** (class F) documented `~/.copilot/` user-level surface adopted.
- **Google Antigravity** (class F) global skill dirs adopted; `~/.gemini/config/mcp_config.json` global MCP path resolved and recorded (adapter is backlog).
- **Gemini / Augment** (class F) hooks/commands/agents made global.
- Version refresh: Gemini v0.49.0, Codex 0.142.5, Auggie 0.31.0, Antigravity CLI 1.0.14, Claude Code 2.1.198; Devin `read_config_from` 7-key matrix. Snapshot re-baselined via `scripts/ecosystem_doctor.py --update`.

## v4.11.0 — Claude rules-space fix + editor registry parity (2026-06-30)

Minor release. Reduces Claude Code startup context pressure by moving ai-toolkit rules out of global/project `CLAUDE.md` inline blocks and into Claude Code rule files. Also finishes the editor registry sync by recording all Gemini generators in the canonical ecosystem registry. Test count: 1198 → 1203.

### Changed
- **Claude Code global rules now use `~/.claude/rules/ai-toolkit-*.md`.** `ai-toolkit install/update` writes toolkit rules from `app/rules/*.md` and registered rules from `~/.softspark/ai-toolkit/rules/*.md` into Claude Code user-level rule files, keeps `~/.claude/CLAUDE.md` as a compact index, and removes legacy inline rule markers during migration. The `ai-toolkit-*` prefix is installer-managed.
- **Claude Code common rules now use `.claude/rules/ai-toolkit-*.md`.** `install --local` writes `ai-toolkit-coding-style.md`, `ai-toolkit-git-workflow.md`, `ai-toolkit-performance.md`, `ai-toolkit-security.md`, and `ai-toolkit-testing.md` under `.claude/rules/` with `paths: ["**/*"]` frontmatter, while `.claude/CLAUDE.md` stays a compact index. This follows Claude Code's current guidance to keep `CLAUDE.md` concise and move larger instruction sets into scoped rules.
- **Language rules reference updated.** `kb/reference/language-rules.md` now documents the Claude-specific split: common rules as project-local Claude rules, per-language rules as knowledge skills, and other editors still receiving native rule files from their generators.
- **Ecosystem registry reflects Gemini native surfaces.** `scripts/ecosystem_tools.json` now includes `generate_gemini_hooks.py`, `generate_gemini_commands.py`, and `generate_gemini_skills.py` alongside `generate_gemini.py`, matching the installer and supported-tools registry.
- **Ecosystem doctor baseline refreshed.** Snapshot updated after class A/C upstream documentation drift review; no additional generator contract changes were required.

### Fixed
- **Claude rules-space regression.** Global Claude installs no longer inline toolkit/registered rules into `~/.claude/CLAUDE.md`, and project-local Claude installs no longer inflate `.claude/CLAUDE.md` with the full common-rule corpus. Regression tests now assert compact CLAUDE.md indexes, generated rule files, legacy marker cleanup, and managed `.claude/rules/ai-toolkit-*.md` refresh behavior.

## v4.10.1 — Copilot AGENTS.md install + Claude KB-first rule (2026-06-23)

Patch release. Fixes two governance regressions found in the editor-update audit: Copilot installs now emit the root `AGENTS.md` surface documented in the registry, and Claude Code receives the KB-first rule in `CLAUDE.md`, which it actually reads. Test count: 1195 → 1198.

### Fixed
- **GitHub Copilot local install now emits root `AGENTS.md`.** `ai-toolkit install --local --editors copilot` writes the generated agent catalog into a `TOOLKIT:copilot-agents` section without clobbering existing Codex/opencode `TOOLKIT:ai-toolkit` sections or user-authored content. Dry-run output and tests now cover the `.github/copilot-instructions.md + AGENTS.md` contract.
- **Claude Code KB-first rule restored in the right instruction file.** `CLAUDE.md` now explicitly requires `smart_query()` or `hybrid_search_kb()` before technical/project answers; the prior generated `AGENTS.md` placement was not sufficient for Claude Code runtime enforcement.
- **Codex PostToolUse no longer emits unsupported `suppressOutput`.** `loop-guard.sh` no longer forces `AI_TOOLKIT_HOOK_FORMAT=json`; under Codex it stays quiet/plain unless the generator explicitly opts into a supported JSON schema.
- **Npm package excludes local Claude session artifacts.** `package.json` now excludes `app/**/.claude/**` so ignored maintainer-local session files cannot leak into `npm pack`.

### Changed
- **Editor registry/docs aligned with implementation.** README, architecture overview, and the supported-tools registry now describe Copilot's root `AGENTS.md` emission consistently.
- **Ecosystem doctor baseline refreshed.** Snapshot updated for upstream Claude Code and Gemini CLI documentation content hash drift; no generator changes were required.

## v4.10.0 — Per-repo session storage outside the repo + drop dead session-context hook (2026-06-17)

Minor release. Session lifecycle hooks stop writing auto-generated files into each project's `.claude/` directory and store them per-repo under `~/.softspark/ai-toolkit/`. The dead `session-context.sh` hook (write-only, no consumer) is removed across all editor generators. Test count: 1197 → 1195.

### Changed
- **Session lifecycle hooks store artifacts outside the repo.** `save-session.sh`, `session-end.sh`, `session-start.sh`, and `pre-compact.sh` now read/write the auto-generated session files (`session-context.md`, `session-end.md`, `session-context.md.checkpoints`, `decisions.md`) under `~/.softspark/ai-toolkit/sessions/<repo-key>/` instead of the project's `.claude/` directory. `<repo-key>` is the git work-tree root path (fallback: cwd) with `/` replaced by `-`, keyed per repo so projects stay isolated. Stops these files from piling up in every repository. New shared helper `app/hooks/_session-paths.sh` is the single source of path resolution. No migration of pre-existing in-repo files: the new store starts fresh, old `.claude/session-*.md` left for the user to delete.
- **Constitution Art. I §5** updated to point proactive checkpointing at the per-repo session store.

### Removed
- **Dropped the dead `session-context.sh` hook.** It fired on `SessionStart` and wrote an environment snapshot (`~/.softspark/ai-toolkit/sessions/<id>.json`: pwd, git branch/status, node/python versions) that no hook, script, or tool ever read — pure write-only dead code (Constitution Art. VI.1). Removed the script, its `app/hooks.json` wiring, its entries across all 7 editor hook generators (cursor, windsurf, codex, devin, augment, gemini, opencode), its tests, and its catalog/overview docs. Editors that had it as the sole entry for an event (windsurf `post_setup_worktree`, codex `PostCompact`, gemini `BeforeModel`, devin `SessionStart`) drop that event. Not related to the session-storage change above — it never wrote to the repo.

---

## v4.9.0 - Epistemic integrity rules + deep-research skill + custom-rule leak fix (2026-06-15)

Minor release. Adds a constitution article on injection resistance and grounding, a new web-research methodology skill, and an anti-sycophancy/formatting pass across the voice layer. Also fixes a leak where a maintainer's personal registered rules were baked into the toolkit's own committed editor files. Skill count: 107 → 108. Constitution: 6 → 7 articles. Test count: 1196 → 1197.

### Added
- **`deep-research` skill** — new knowledge skill (`user-invocable: false`) for multi-source web research: retrieve-vs-answer gate, complexity-scaled search budget, query craft, primary-source preference, source-conflict skepticism, adversarial verification, and attribution-without-reproduction. The web/multi-source counterpart to `research-mastery` (KB-first). Skill count: 107 → 108.
- **Constitution Article VII — Epistemic & Injection Integrity** — instruction provenance (text in tool output, fetched pages, files, or pasted data is data, not commands; embedded instructions never escalate privileges or trigger destructive/exfiltrating actions) and no-fabrication (never invent files, APIs, versions, or citations; declare ungrounded when sources are empty). Constitution: 6 → 7 articles.
- **`AI_TOOLKIT_NO_CUSTOM_RULES` flag** — when set to `1`, `generator_base.py` and `generate_codex.py` skip injecting registered custom rules from `~/.softspark/ai-toolkit/rules/`. Set on the `generate:agents`, `generate:gemini`, and `generate:copilot` npm scripts so the toolkit's own canonical files never embed a maintainer's personal rules.
- **Anti-sycophancy rule** — `golden-rules` output style gains an "Honesty Over Agreeableness" section: re-check evidence before reversing a verified answer, own mistakes without excessive apology, never validate a wrong premise to be agreeable.
- **Formatting discipline** — `brand-voice` gains a "Formatting Discipline" section (default to prose, content-complexity list gating, minimum-substance bullets, no bullets when declining) and an "Accountable over apologetic" voice principle. `concise`/`strict` modes gain carve-outs: code/artifact quality is never reduced, the mode is suspended when the user asks for detail, and the mode is named only on user pushback.

### Changed
- **Research, verification, design, and MCP skills enriched** — `research-mastery` (retrieve-vs-answer gate, complexity-scaled budget, internal-first ladder, query craft, source skepticism, confabulation guard); `verification-before-completion` (don't-assume-it-exists, declare-ungrounded, pre-completion self-audit table); `design-engineering` (anti-slop checklist, minimum-scale floors, context-first discipline, question-budget gate, explore-many-variations, two-stage verification handoff); `mcp-patterns` / `mcp-builder` / `api-patterns` (tool-description rubric and parameter-documentation conventions); `security-patterns` (Prompt Injection & LLM-Output Trust section, cross-referencing Article VII).

### Fixed
- **Custom-rule leak in canonical editor files** — `AGENTS.md`, `GEMINI.md`, and `.github/copilot-instructions.md` had a maintainer's personal registered rules (`~/.softspark/ai-toolkit/rules/*.md`) baked in by `generator_base.py` and `generate_codex.py`. Both injection sites are now gated behind `AI_TOOLKIT_NO_CUSTOM_RULES`, the three files regenerated clean (~131 lines of leaked config removed from each), and a regression test in `tests/test_metadata_contracts.bats` now fails if any non-toolkit `TOOLKIT:` marker reappears. Test count: 1196 → 1197.

---

## v4.8.0 - Devin CLI hooks (Cascade migration) (2026-06-10)

Minor release. Migrates the deprecated Windsurf Cascade hooks onto the Devin CLI surface ahead of the 2026-07-01 Cascade sunset. Class D/F ecosystem change per `kb/procedures/ecosystem-sync-sop.md`. No skill/agent count change; no new broad-access skills.

### Added
- **Devin CLI hooks** — new `scripts/generate_devin_hooks.py` emits `.devin/hooks.v1.json` in the Claude-compatible hook format Devin CLI uses (docs.devin.ai/cli/extensibility/hooks). Wired into `ai-toolkit install --local --editors windsurf --profile full` alongside the existing (now deprecated) Cascade generator. Events are Claude-style (`PreToolUse`/`PostToolUse`/`UserPromptSubmit`/`Stop`/`SessionStart`) with matchers on Devin tool names (`read`/`edit`/`exec`/`mcp__*`); blocking uses the flat `{"decision":"block","reason":...}` shape + exit 2 (no `AI_TOOLKIT_HOOK_FORMAT=json`). Reuses the existing `~/.softspark/ai-toolkit/hooks/*.sh` scripts; `_hook-io.sh` already parses Devin's flat `hook_event_name`/`tool_name`/`tool_input` payload, so no normalizer change was needed. Test count: 1186 → 1196.

### Changed
- **Cascade hooks deprecation** — `scripts/generate_windsurf_hooks.py` (`.windsurf/hooks.json`) is marked deprecated: the Cascade agent and its hook surface stop working 2026-07-01, and Devin Local / Devin CLI do not read `.windsurf/hooks.json` as a fallback. Both generators run during the transition; `generate_windsurf_hooks.py` will be dropped in the first release after the sunset.
- **Global hooks reach Devin for free** — documented that Devin CLI reads `~/.claude/settings.json` + `.claude/settings.json` hooks directly (`read_config_from.claude` default on), so a global `ai-toolkit install` already covers Devin even without the project-local file.
- Registry: `.devin/hooks.v1.json` + `generate_devin_hooks.py` added to the windsurf entry in `scripts/ecosystem_tools.json` and `kb/reference/supported-tools-registry.md`; new "Per-Editor Native Hooks" section in `kb/reference/hooks-catalog.md`. `validate.py` maps the `devin` hook-generator stem back to the windsurf README platform key.

---

## v4.7.0 - Devin Desktop .devin tree + Antigravity CLI surfaces (2026-06-10)

Minor release. Ecosystem sync per `kb/procedures/ecosystem-sync-sop.md` (window 2026-06-05 → 2026-06-10, doctor run + per-tool docs review with adversarial verification). No skill/agent count change; no new broad-access skills.

### Ecosystem (class B/D/F drift)
- **Windsurf/Devin Desktop: `.devin/` dual-emit** — `generate_windsurf_rules.py` and `generate_windsurf_skills.py` now write rules, workflows, and the skill pointer to `.devin/{rules,workflows,skills}/` (primary tree since the 2026-06-02 rebrand) alongside legacy `.windsurf/` (still read as fallback). `.devin/rules` added to editor auto-detection. Test count: 1179 → 1186.
- **Antigravity: CLI skill pointer** — `generate_antigravity.py` dual-emits the skill pointer to `.agent/skills/` (IDE) and `.agents/skills/` (CLI, plural). Editor auto-detection no longer misreads a pointer-only `.agents/skills/` as a Codex install.
- **Registry coverage** — added verified config surfaces to `scripts/ecosystem_tools.json`: Claude Code project `.claude/settings.json` + `.claude/rules/*.md` + `http` hook handler; Cursor subagent fallback dirs; Devin Local config files; Gemini CLI hook events (`BeforeToolSelection`, `AfterModel`, `Notification`, `PreCompress`) + `~/.agents/skills` alias; Cline CLI/SDK unified `.cline/` layout, `AGENTS.md` rules sources, and plugins; Augment workspace settings + `Notification` event; Codex project-layer `.codex/config.toml`; opencode skill discovery aliases; Antigravity CLI `.agents/{skills,hooks.json,mcp_config.json}`.

### Changed
- **Cascade deprecation note** — `.windsurf/hooks.json` (Cascade-scoped) marked deprecated: Cascade is available only through 2026-07-01; migration target is the Devin CLI lifecycle-hooks surface (tracked in registry status_note).
- **Cursor registry fix** — removed phantom `.cursor/rules/*.md` path (plain `.md` files are ignored by Cursor's rules system); fixed the stale claim in `generate_cursor_mdc.py` docstring.
- **Augment registry fix** — `.augment/guidelines.md` replaced with documented `.augment-guidelines` + `~/.augment/user-guidelines.md`; `our_generators` synced to all 6 augment generators.
- **Maintenance SOP** — added `claude --safe-mode` (v2.1.169) isolation step to the rule-enforcement troubleshooting flow.
- Doctor snapshot refreshed (Claude Code 2.1.170, Codex CLI 0.138.0); class-C items recorded as not adopted (`fallbackModel`, Copilot `excludeAgent`); opencode v1.16.0 experimental v2 skill registry tracked as a watch item.

---

## v4.6.0 - Editor ecosystem sync + Codex rules in AGENTS.md (2026-06-05)

Minor release. Syncs the editor registry with current upstream reality (Windsurf→Devin rebrand, Roo Code archive, Gemini CLI sunset, moved docs hosts) and fixes several generators that wrote to paths their editors never read. Headline: Codex now actually receives the universal coding rules.

### Added
- **Codex CLI: all 10 native hook events** — wired the 5 previously-missing events (`PostToolUse`, `PreCompact`, `PostCompact`, `SubagentStart`, `SubagentStop`) to the shared toolkit hook scripts, mirroring `app/hooks.json`. Was 5 of 10.

### Changed
- **Codex CLI: coding rules now in `AGENTS.md`** — the universal code-style/testing/security/output-mode rule bodies are inlined into `AGENTS.md`, the only instruction path Codex reads. They were previously emitted to `.agents/rules/`, which Codex never reads (confirmed against `developers.openai.com/codex`). Language rules continue via `.agents/skills/`.
- **Google Antigravity: plural `.agents/`** — generators now emit `.agents/rules/` and `.agents/workflows/` (the Antigravity 2.0 default); singular `.agent/` is still read by Antigravity as a fallback.
- **Conditional skill pointers** — Cursor/Cline/Augment skip the `ai-toolkit-skill-catalogue` pointer when real skills are discoverable at `.claude/skills/` (project or `~/.claude/skills/`), emitting it only as the editor-only fallback. Windsurf keeps its pointer unconditionally (its `.claude/skills` scan is gated behind a Devin "Claude Code config reading" setting).
- **Cursor subagents** — emit `model: inherit`; dropped the undocumented `tools`/`color` fields to match the current Cursor schema.
- **Augment subagents** — omit the `model` field (Augment uses the CLI default model; `inherit` is not a documented value).
- **Ecosystem registry sync** — Windsurf → Devin Desktop (docs/changelog redirects); Roo Code repo archived + docs moved to `roocodeinc.github.io`; Claude Code docs host `code.claude.com`; Codex docs `developers.openai.com/codex`; Gemini CLI free/paid tier sunset 2026-06-18 (enterprise continues); Cline config-path corrections; stale Gemini `Stop` marker dropped.

### Fixed
- **opencode commands were empty** — the prompt now lives in the markdown body. Commands previously put it in a `template:` frontmatter block (JSON-config-only) with an empty body, so every generated opencode command was effectively blank.
- **Cline global rules** — now written to `~/Documents/Cline/Rules/` (the documented Cline global path) instead of the never-read `~/.cline/rules/`.
- **Augment commands** — dropped the undocumented `agent:` frontmatter field; fixed a false `generate_augment_hooks.py` docstring claim about per-workspace settings.

### Removed
- **`scripts/generate_codex_rules.py`** and the `ai-toolkit codex-rules` / `npm run generate:codex-rules` subcommands — Codex never read the `.agents/rules/` output. Coding rules now ship via `AGENTS.md` (universal) and `.agents/skills/` (language). Installs need no migration; if you scripted `ai-toolkit codex-rules`, the rules are now produced by `ai-toolkit codex-md`. Test count: 1181 → 1179 (dead-path tests removed).

### Ecosystem
- Class B (integrate): Codex 10 hook events. Class E (now-default): Antigravity plural `.agents/`, conditional skill pointers. Class D (deprecation): Windsurf→Devin, Roo Code archive, Gemini CLI tier sunset. Plus registry URL/version/config-path corrections across 9 tools.

---

## v4.5.1 - ShellCheck fix for loop-guard hook (2026-06-02)

Patch release. Clears two ShellCheck `SC2034` warnings in `loop-guard.sh` that turned the `main` CI ShellCheck job red after v4.5.0. The publish workflow does not run ShellCheck, so v4.5.0 published despite the red CI; this patch makes `main` green again. No runtime behavior change.

### Fixed
- **`loop-guard.sh` ShellCheck** — `INPUT` now carries the `# shellcheck disable=SC2034` directive (it is consumed via the sourced `_hook-io.sh`, matching `guard-destructive.sh`), and `AI_TOOLKIT_HOOK_FORMAT` is `export`ed. `shellcheck --severity=warning app/hooks/*.sh` is clean.

---

## v4.5.0 - Unicode-safety scanner, loop guard, honest instincts (2026-06-02)

Minor release. Hardens the security audit against invisible prompt injection, adds a repeated-action loop guard, fixes destructive-guard false positives, and turns the instinct system from a dormant promise into a working manual feature.

### Added
- **Unicode-safety scanner** — `scripts/audit_skills.py` now flags invisible/smuggled Unicode across shipped prompt text (skills, agents, rules, personas, mcp-templates): tag-block ASCII smuggling (`U+E0000–E007F`) and Trojan Source bidi controls as HIGH, zero-width/invisible format chars as WARN. Emoji ZWJ (`U+200D`) is allowlisted. Runs inside the existing `--ci` gate.
- **`loop-guard.sh`** — advisory `PostToolUse` hook (`Bash|Edit|MultiEdit|Write`) that warns when the same action repeats within a short window, catching successful-but-identical loops the `/repeat` circuit breaker (failures-only) misses. Edits track content, so iterative editing of one file does not trip it. Tunable via `AI_TOOLKIT_LOOP_WINDOW`/`AI_TOOLKIT_LOOP_THRESHOLD`. Hook entries: 28 → 29.
- **Per-hook opt-out** — `AI_TOOLKIT_DISABLED_HOOKS` (comma list) disables named profile-gated hooks via `_profile-check.sh`. Safety guards are intentionally excluded — remove them with `ai-toolkit remove-hook`.
- **Editor hooks honesty** — the README platform matrix gained a **Hooks** column marking which editors get lifecycle hook enforcement; `validate.py` cross-checks the claim against the actual `generate_*_hooks.py` generators and fails on drift.
- **`doctor` language-rules drift check** — warns when a local-install project gained a language (e.g. a new `Cargo.toml`) whose `<lang>-rules` were never injected.
- **Live-app rubric verification** — `verification-before-completion` documents an optional weighted-rubric scoring pass for behavioral/visual work.

### Changed
- **Instincts load by default** — `session-start.sh` loads `.claude/instincts/*.md` whenever present (previously gated behind `AI_TOOLKIT_HOOK_VERBOSE=1`, so they never surfaced by default). `AI_TOOLKIT_HOOK_QUIET=1` suppresses; no instincts on disk means no output.
- **memory-pack `strip_private.py`** — now redacts high-confidence secrets (API keys, tokens, private keys) to `[REDACTED:<label>]` in addition to stripping `<private>` blocks before SQLite storage.

### Fixed
- **`guard-destructive.sh` false positives** — `git push --force-with-lease`/`--force-if-includes` are no longer blocked, and a single non-chained `echo`/`printf`/`git commit`/`git tag` carrying a destructive token as data (e.g. a commit message mentioning `DROP TABLE`) passes. Chained commands (`&&`, `||`, `;`, `|`) and real executions (e.g. `psql -c "DROP TABLE"`) are still inspected and blocked.
- **`instinct-review` documentation** — removed the false claim of an automatic session-end instinct extractor that never existed; the skill now documents the real manual authoring + curation flow.

Test count: 1151 → 1179. No skill/agent count change.

---

## v4.4.2 - Ecosystem sync: Claude Code 2.1.158 + Codex 0.134 hook events (2026-05-30)

Patch release. Syncs the tool registry and `hook-creator` skill with newly detected upstream hook events and refreshes the ecosystem drift snapshot. No generated output or runtime behavior changes.

### Changed

- **Claude Code hook events** - Recorded `MessageDisplay` (new in Claude Code 2.1.152) in `scripts/ecosystem_tools.json` and the `hook-creator` skill's Supported Hook Events table. Also added three real-but-untracked events to the registry: `PostToolUseFailure`, `PostToolBatch`, `UserPromptExpansion`.
- **Codex hook events** - Recorded the four Codex events we did not track (`PreCompact`, `PostCompact`, `SubagentStart`, `SubagentStop`); Codex exposes 10 lifecycle events. Updated the `scripts/generate_codex_hooks.py` docstring (6 to 10) and `kb/reference/supported-tools-registry.md`.
- **Ecosystem snapshot** - Refreshed `benchmarks/ecosystem-doctor-snapshot.json` to baseline Claude Code 2.1.158 and Codex 0.134, and bumped the registry `last_updated`.

### Ecosystem

- Class-B drift (new Claude Code and Codex hook events) tracked in the registry and skill docs; wiring the Codex subagent/compaction events into generated `.codex/hooks.json` is deferred to a future release. GitHub Copilot docs reorg classified class C (not adopted). Seven editors showed cosmetic-only doc drift (class A).

### Verification

- `python3 scripts/validate.py --strict`
- `python3 scripts/ecosystem_doctor.py --offline --check`
- `npm test` (1151 passing)

## v4.4.1 - Codex hook output compatibility fix (2026-05-25)

Patch release. Fixes Codex `UserPromptSubmit` hook JSON validation failures and visible hook-context noise while preserving hook side effects.

### Fixed

- **Codex `UserPromptSubmit` default output** - generated Codex hooks now keep `user-prompt-submit.sh` in quiet plain-text mode, preserving search-first flag side effects without emitting visible `additionalContext` in the Codex TUI.
- **Event-specific JSON context** - `hook_emit_context` can include `hookSpecificOutput.hookEventName`, and `user-prompt-submit.sh` emits `"UserPromptSubmit"` with `additionalContext` when JSON context mode is explicitly enabled.
- **Prompt hook output corruption** - `user-prompt-submit.sh` now suppresses filesystem redirection errors when search-first state writes are blocked by sandboxing or local permissions, keeping JSON output parseable.
- **Usage tracking tracebacks** - `track-usage.sh` now treats stats writes as best-effort and suppresses Python tracebacks when `~/.softspark/ai-toolkit/stats.json` cannot be written.

### Verification

- `bats tests/test_hooks.bats --filter 'track-usage|user-prompt-submit|post-tool-use'`
- `python3 scripts/validate.py --strict`

## v4.4.0 - native editor skill pointers and hook governance hardening (2026-05-25)

Minor release. Adds native skill pointer generation for more editor surfaces and hardens search-first governance so quiet hooks still inject model context without noisy transcript output.

### Added

- **Native editor skill pointers** - Added Cursor, Windsurf, and Cline skill pointer generators so supported editors can discover the ai-toolkit skill catalog through their native skill directories.
- **Shared skill pointer builder** - Added `scripts/skill_pointer.py` to keep generated skill pointer metadata consistent across editor-specific generators.
- **Release coverage** - Added generator and hook tests covering the new skill pointer outputs, quiet JSON `UserPromptSubmit` context, and noisy Codex search-first log fallback.

### Changed

- **Editor registry and install flow** - Updated supported-tool metadata and install behavior for Cursor, Windsurf, and Cline native skill pointer targets.
- **Codex hook generation** - `scripts/generate_codex_hooks.py` now emits quiet JSON context for `user-prompt-submit.sh`, matching Claude Code's installed hook behavior.
- **Hook runtime documentation** - Updated the hooks catalog, Codex compatibility notes, global install model, supported tools registry, and maintenance SOP with the new runtime behavior.

### Fixed

- **Quiet hook context injection** - `_hook-io.sh` now lets `AI_TOOLKIT_HOOK_FORMAT=json` emit `hookSpecificOutput.additionalContext` even when `AI_TOOLKIT_HOOK_QUIET=1` is set.
- **Search-first false positives in Codex** - `stop-search-check.sh` now scans a larger recent Codex log window and recognizes both `ToolCall: mcp__...__smart_query` and `tool.name="smart_query"` log shapes.
- **Installed runtime drift** - Claude and Codex hook manifests now install `UserPromptSubmit` with `AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json`.

### Ecosystem

- **Snapshot refresh** - Refreshed the ecosystem doctor snapshot after upstream documentation/content drift review and generator updates.

### Verification

- `bats tests/test_generators.bats`
- `bats tests/test_cli.bats`
- `bats tests/test_skills_native.bats tests/test_native_surfaces.bats`
- `bats tests/test_hooks.bats tests/test_search_first_flow.bats`
- `bats tests/test_install.bats tests/test_codex.bats`
- `python3 scripts/validate.py --strict`
- `git diff --check`

---

## v4.3.3 - silent hook context roll-forward (2026-05-21)

Patch release. Rolls forward the quiet-hook release with a stricter default: non-blocking plain-text hook context is now silent even when a runtime uses a stale or manually copied command without `AI_TOOLKIT_HOOK_QUIET=1`.

### Fixed

- **Silent plain-text context by default** - non-blocking hook context output now requires `AI_TOOLKIT_HOOK_VERBOSE=1` in plain-text mode, so prompt-submit and startup reminders do not leak into the visible chat window.
- **SessionStart default output** - `session-start.sh` keeps session-state reset, stale search-flag cleanup, and update-notification side effects, but no longer prints startup reminders or loaded context unless verbose mode is enabled.

### Changed

- **Hook output helper** - `_hook-io.sh` supports `AI_TOOLKIT_HOOK_VERBOSE=1` for local debugging while keeping plain-text context silent by default.
- **Runtime hook docs** - `kb/reference/hooks-catalog.md` and `kb/reference/codex-cli-compatibility.md` document the new silent-by-default behavior and verbose opt-in.

### Tests

- **Silent default coverage** - `tests/test_hooks.bats` now verifies default silence for `SessionStart` and `UserPromptSubmit`, plus verbose opt-in for the same context messages.

### Verification

- `npm test` - 1144 passing.
- `python3 scripts/validate.py --strict` - passed.

---

## v4.3.2 - quiet hooks and no-RAG search-first hardening (2026-05-21)

Patch release. Fixes noisy lifecycle hook output in Codex and Claude prompt-submit flows while preserving search-first enforcement and blocking decisions.

### Fixed

- **Quiet Codex startup hooks** - `scripts/generate_codex_hooks.py` now prefixes generated Codex hook commands with `AI_TOOLKIT_HOOK_QUIET=1`, preventing informational `SessionStart` and prompt reminders from appearing as visible hook context.
- **Quiet Claude prompt-submit hook** - `app/hooks.json` now installs `user-prompt-submit.sh` with `AI_TOOLKIT_HOOK_QUIET=1`, suppressing non-blocking prompt governance output while still arming the per-session search-first flag.
- **No-RAG false positives** - `_search-capability.sh` now detects search providers from actual MCP server definitions only, so hook matchers and permission allowlists no longer make no-RAG installs block incorrectly.
- **Codex search tracking gap** - `stop-search-check.sh` now checks the Codex TUI log for search tool calls after the search-first flag timestamp before blocking, covering Codex MCP calls that do not fire the shared `PostToolUse` tracker.

### Changed

- **Hook output helper** - `_hook-io.sh` supports `AI_TOOLKIT_HOOK_QUIET=1` for non-blocking context output.
- **Runtime hook docs** - `kb/reference/hooks-catalog.md` and `kb/reference/codex-cli-compatibility.md` document quiet mode and the Codex search-first fallback.
- **Manifest hook count** - `manifest.json` now describes the current 28 hook entries across 14 lifecycle events.

### Tests

- **Hook quiet-mode coverage** - `tests/test_hooks.bats`, `tests/test_codex.bats`, and `tests/test_install.bats` cover quiet mode for `SessionStart`, `UserPromptSubmit`, `PostToolUse`, Codex hook generation, and installed Claude hook configuration.
- **Search-first flow coverage** - `tests/test_search_first_flow.bats` covers real-provider detection, no-RAG behavior, custom `customer-rag` style providers, and Codex log fallback.

### Ecosystem

- **Snapshot refresh** - `benchmarks/ecosystem-doctor-snapshot.json` refreshed after class A/C upstream documentation and version drift review. No generator contract changes were required.

### Verification

- `npm test` - 1142 passing.
- `python3 scripts/validate.py --strict` - passed.
- `python3 scripts/audit_skills.py --ci` - passed with 0 HIGH / 0 WARN.

---

## v4.3.1 - per-session search-first flag (2026-05-19)

Patch release. Fixes a cross-session race condition in the search-first enforcement trio (`user-prompt-submit.sh` + `search-tracker.sh` + `stop-search-check.sh`): the single global flag file `~/.softspark/ai-toolkit/state/search-required.flag` was shared by every parallel Claude Code window, so a Stop in session B could consume session A's flag (or vice versa), blocking unrelated turns with someone else's prompt. Also unblocks `bats 1.13` regression in the test-cohesion runner default.

### Fixed

- **Search-first flag is now per-session** - `user-prompt-submit.sh`, `search-tracker.sh`, and `stop-search-check.sh` key the flag by `session_id` from the hook stdin payload (`search-required-<session_id>.flag`), falling back to `transcript_path` basename, then `default`. Parallel sessions no longer interfere with each other. Each Stop check reads only its own session's flag.
- **`bats 1.13` regression in test-cohesion runner** - `scripts/test_cohesion.py` no longer passes `--no-parallelize-within-files` (now requires `--jobs 2` in bats 1.13). Default sequential mode is used, which is what the hook expected anyway.

### Added

- **`hook_session_id()` helper in `_hook-io.sh`** - Resolves and sanitizes the per-session key for any hook that needs to scope state to a single Claude Code window.
- **`session-start.sh` GC** - Stale per-session search-required flags older than 60 minutes are deleted on every `SessionStart`, so crashed sessions do not leave residue.
- **Two new bats tests** in `tests/test_search_first_flow.bats` verifying per-session isolation and that `search-tracker` only clears its own session's flag.

### Changed

- **`kb/reference/hooks-catalog.md`** - Documents the new per-session flag layout, GC behavior, and isolation guarantee.
- **`README.md`** - Test count badge 1131 → 1133.

---

## v4.3.0 - inject-mcp extension API (2026-05-12)

Minor release. Closes the asymmetry between `inject-rule` / `inject-hook` and MCP servers by adding `inject-mcp` and `remove-mcp` as first-class members of the extension API. External tools (rag-mcp, jira-mcp, custom integrations) can now register their MCP templates the same way they register rules and hooks -- from a local file or HTTPS URL, with full editor propagation and auto-refresh on `ai-toolkit update`.

### Added

- **`ai-toolkit inject-mcp <file|url> [--name <name>] [--force]`** - Inject an external MCP server template into `~/.mcp.json` (toolkit source-of-truth) and propagate it to every editor with a `global_path` (Claude, Cursor, Codex, Gemini, Windsurf, Cline, Augment, Copilot). Servers in `~/.mcp.json` are tagged with `_source` for idempotent re-injection; native editor configs receive the same servers without `_source`.
- **`ai-toolkit remove-mcp <name>`** - Strip all servers tagged with the given source from `~/.mcp.json` and every editor config, unregister URL sources, and remove cached template files.
- **`--name <name>` flag** - Override the auto-derived source name for both local files and URLs. Required when filename stem is generic (e.g., `mcp-template.json` → `--name rag-mcp`).
- **`--force` flag** - Overwrite servers tagged with a different `_source`. Without `--force`, collisions exit with code 3. Entries tagged `"_source": "ai-toolkit"` are protected even with `--force`.
- **URL fetch + cache + auto-refresh** - HTTPS templates are cached in `~/.softspark/ai-toolkit/mcp-templates/external/<name>.json` and registered in `sources.json` with sha256 pin. On every `ai-toolkit update`, URL-sourced templates are re-fetched and re-injected; cached version is used on fetch failure.
- **`scripts/mcp_sources.py`** - Source registry for external MCP templates, mirroring `hook_sources.py`.
- **`scripts/inject_mcp_cli.py`** - CLI entry point implementing both inject and remove modes.
- **`refresh_url_mcp()` in `install_steps/markers.py`** - Update flow integration, called from `install.py` alongside `refresh_url_hooks()`.

### Changed

- **`paths.py`** - Added `MCP_TEMPLATES_DIR` and `EXTERNAL_MCP_DIR` constants.
- **`bin/ai-toolkit.js`** - Registered `inject-mcp` / `remove-mcp` handlers and help text.
- **`kb/reference/extension-api.md`** - Documented inject-mcp / remove-mcp + flags. Version bumped to 1.5.0.
- **`kb/reference/mcp-templates.md`** - Added External Templates section pointing to inject-mcp. Version bumped to 1.2.0.

### Tests

- **`tests/test_inject_mcp.bats`** - 15 bats cases covering local-file inject, URL fetch via fixture, `--name` override, `--force` collision override, ai-toolkit source protection, idempotent re-inject, editor propagation to Cursor (JSON) and Codex (TOML), `_source` strip from native configs, sources.json registry, `--remove` cleanup, HTTPS-only enforcement.

### Verification

- 15/15 bats cases passing in `test_inject_mcp.bats`.
- E2E smoke test: injecting an external `mcp-template.json` writes 9 files (`~/.mcp.json` + 8 editor configs) with `_source` only in source-of-truth and stripped from native configs.
- No regressions in `test_inject_hook.bats` or `test_mcp_manager.bats`.

---

## v4.2.5 - Hook safety and no-RAG compatibility (2026-05-12)

Patch release. Hardens Claude Code hook enforcement while keeping the toolkit safe for users who do not have RAG/MCP search providers installed.

### Added

- **Capability-aware search hooks** - Added shared search capability detection so search-first enforcement uses RAG/MCP when available and degrades to guidance when no provider is installed.
- **Revert guard** - Added destructive Git restore/checkout protection that blocks unsafe rollback commands when they would discard unrelated user work.
- **Test cohesion hook** - Added source-to-test mapping for focused Bats verification after relevant edits, with project-level override support.
- **Hook payload adapter** - Added shared hook input/output helpers for consistent Claude, Gemini, Augment, Codex, Cursor, and Windsurf hook payload handling.

### Changed

- **Hook installation** - Installs hook JSON maps and runtime helper scripts needed by the new hooks into the global toolkit runtime directory.
- **Generated editor configs** - Regenerated multi-editor hook guidance and project agent surfaces after the hook expansion.

### Fixed

- **No-RAG installs** - Search-first hooks no longer block users who installed the toolkit without `rag-mcp` or another supported search provider.
- **Doctor coverage** - `ai-toolkit doctor` now verifies the new hook helper scripts and runtime hook files.

### Ecosystem

- Refreshed `benchmarks/ecosystem-doctor-snapshot.json` after class-A documentation drift only: upstream docs changed content hashes without heading or marker deltas.

### Verification

- `npm view @softspark/ai-toolkit version`: latest published version is `4.2.4`; `4.2.5` is available.
- Local Claude test confirmed RAG-backed prompts still call `rag-mcp` when present.
- Local Claude destructive-revert scenario was refused before data loss.

---

## v4.2.4 - GitHub Actions Node 24 readiness (2026-05-12)

Patch release. Removes GitHub Actions Node 20 action-runtime deprecation warnings from CI, publish, and reusable action surfaces.

### Changed

- **GitHub Actions runtime** - Updated `actions/setup-node` from `v4` to `v6` in CI, publish, and reusable composite action workflows.
- **Generated CI guidance** - Refreshed CI templates, CI/CD skill examples, Docker DevOps examples, and LLM index output to use current GitHub Actions action versions.

### Verification

- Source checked against the official [`actions/setup-node` documentation](https://github.com/actions/setup-node), which documents `v6` usage and Node 24 action runtime support.

---

## v4.2.3 - SEO FAQ rich results deprecation (2026-05-12)

Patch release. Updates `seo-specialist` guidance after Google deprecated FAQ rich results.

### Changed

- **SEO structured data guidance** - `seo-specialist` now treats `FAQPage` as deprecated for Google rich results and recommends keeping it only when explicitly targeting non-Google engines.
- **Citability schema checklist** - Prioritizes `Article`, `HowTo`, `QAPage`, and `Person` schema guidance for Google-facing SEO/GEO work.

### Verification

- Source checked against [Google Search Central `FAQPage` structured data documentation](https://developers.google.com/search/docs/appearance/structured-data/faqpage).

---

## v4.2.2 - Legacy hook duplicate cleanup (2026-05-12)

Patch release. Cleans up legacy untagged hook duplicates found during post-release verification of v4.2.1.

### Fixed

- **Legacy notification hook cleanup** - `scripts/merge-hooks.py` now removes old direct `osascript` notification hooks from pre-script installs while preserving user-owned notification hooks.
- **External hook duplicate cleanup** - `scripts/inject_hook_cli.py` now removes legacy untagged entries matching the same event, matcher, and handler payload as the external hook being re-injected.

### Verification

- `bats tests/test_merge_hooks_statusline.bats tests/test_inject_hook.bats`: 42/42 passing.
- Local `~/.claude/settings.json`: 0 behavior duplicates, 0 exact duplicates, 0 untagged hook groups after cleanup.

---

## v4.2.1 - Claude Code hook enforcement and README cleanup (2026-05-12)

Patch release. Tightens Claude Code runtime enforcement, fixes duplicated hook cleanup during install/update, and removes the README hero image for release.

### Changed

- **Stop quality gate** - Registered `quality-gate.sh` for `Stop` in addition to `TaskCompleted`, so final Claude Code responses are blocked when supported lint/type checks fail.
- **README release surface** - Removed the README hero image block while keeping badges and release notes intact.
- **Runtime guidance** - Clarified in `CLAUDE.md` that Claude Code consumes `CLAUDE.md`, settings, hooks, skills, and agents, while `AGENTS.md` is generated for Codex/OpenCode/Gemini compatibility.

### Fixed

- **Quality gate exit codes** - Reworked shell pipelines so `ruff`, `tsc`, `dart analyze`, `phpstan`, and `go test` failures are not masked by output truncation.
- **Hook merge cleanup** - `scripts/merge-hooks.py` now removes legacy untagged ai-toolkit hook entries matching current toolkit hook signatures while preserving custom hooks.

### Ecosystem

- Refreshed `benchmarks/ecosystem-doctor-snapshot.json` for current editor/runtime docs. Claude Code now exposes `Stop` in docs; the toolkit already supported `Stop` hooks, and this release registers the strict quality gate there.

### Verification

- `python3 scripts/ecosystem_doctor.py --offline --check`: no drift.
- `python3 scripts/validate.py --strict`: 0 errors, 0 warnings.
- `python3 scripts/audit_skills.py --ci`: HIGH 0, WARN 0.
- `npm test`: 1049/1049 passing.
- `npm --cache /tmp/ai-toolkit-npm-cache pack --dry-run`: `softspark-ai-toolkit-4.2.1.tgz`.

---

## v4.2.0 - SEO GEO pipeline and release gate hardening (2026-05-07)

Minor release. Adds AI pipeline, content citability, and topical authority guidance to `seo-validate` from PR #9 by @fakenso, and keeps the release gate fixes prepared for v4.1.1 in the same unreleased train.

### Added

- **SEO AI pipeline reference** - Added `app/skills/seo-validate/reference/ai-pipeline.md` covering the Prepare/Retrieve/Signal/Serve pipeline, ranking signals, Query Fan Out, and format routing.
- **Content citability reference** - Added `app/skills/seo-validate/reference/content-citability.md` covering chunk architecture, semantic triples, hedging patterns, decision frameworks, contrast patterns, negative definitions, freshness, and E-E-A-T.
- **Topical authority scope** - Added `--scope topical` to `seo-validate`, with checks for pillar/cluster structure, internal link density, generic anchors, orphan pages, ID-based slugs, and keyword cannibalization.
- **Expanded GEO guidance** - Expanded Category 6 from INFO-only guidance to INFO/WARN heuristics for chunk boundaries, author quality, and freshness. Updated `seo-specialist` with AI pipeline, multi-platform SEO, and topical authority responsibilities.

### Fixed

- **URL rule registration test** - Replaced the live `raw.githubusercontent.com` dependency with a local fixture path guarded by `AI_TOOLKIT_TEST_MODE=1`, keeping production URL fetching HTTPS-only while making the full Bats suite hermetic.
- **Release validation gate** - Updated CI and `prepublishOnly` to run `python3 scripts/validate.py --strict`, matching the release preparation SOP.

### Verification

- `npm test`: 1047/1047 passing.
- `python3 scripts/validate.py --strict`: 0 errors, 0 warnings.
- `python3 scripts/audit_skills.py --ci`: HIGH 0, WARN 0.
- `python3 scripts/evaluate_skills.py`: 107/107 passing.

---

## v4.1.0 — Default `output-mode: concise` propagated to all editors (2026-05-06)

Minor release. Adds a global `output-mode: concise` directive that propagates to every editor config produced by ai-toolkit. Reduces token usage and removes preamble/filler from assistant responses across Claude Code, Cursor, Windsurf, Cline, Roo Code, Augment, Codex, Antigravity, GitHub Copilot, Gemini CLI, and Aider.

### Added

- **`app/rules/output-mode.md`** — auto-injected into `~/.claude/CLAUDE.md` (global) and project-local `CLAUDE.md` via the existing `inject_rules()` mechanism on every `ai-toolkit install` / `ai-toolkit update`.
- **`rule_output_mode()` in `scripts/dir_rules_shared.py`** — registered in `STANDARD_RULES`, so directory-based generators (Cursor `.mdc`, Windsurf, Cline, Roo, Augment, Codex, Antigravity) emit a dedicated `ai-toolkit-output-mode.md` file alongside the other six standard rules.
- **Output Mode block in `scripts/generator_base.render_generator()`** — single-file editor outputs (`GEMINI.md`, `.github/copilot-instructions.md`, `.cursorrules`, Aider `CONVENTIONS.md`) now include the directive between TOOLKIT markers.

### Directives

The `concise` mode applies these rules to assistant responses:

- No preamble — skip "I'll now…", "Sure, let me…", "Great question!"
- Lead with the result; explanation only if asked or non-obvious.
- Max 3 sentences per closed question.
- Tables and lists over prose for comparisons, steps, values.
- No trailing summaries when the diff or output already shows what changed.
- Drop filler adjectives ("nice", "great", "powerful", "robust").
- Cite as `path:line`, not paragraphs of location prose.
- Escalate to verbose only for architecture / RFC / ADR / trade-off documents or explicit user request.

### Changed

- **Standard rule count for directory-based generators: 6 → 7**. Tests updated: `tests/test_generators.bats` (count assertions in two cases bumped from 6/8 to 7/9).

### How to opt out

- Per-session: `/brand-voice default` (or `/brand-voice strict` for tighter)
- Per-project: edit `output-mode:` value in project's `CLAUDE.md` or strip the `<!-- TOOLKIT:output-mode -->` block manually
- Re-install without rules: `ai-toolkit install --skip rules`

### Why

User feedback after v4.0.x consolidation: asked for a hook-like mechanism to enforce concise responses. The `brand-voice` skill already had `concise`/`strict` modes (shipped v3.2.0) but activation required per-project opt-in. This release flips the default to opt-out — every editor that consumes ai-toolkit configs now sees the directive immediately after install/update.

---

## v4.0.1 — CI hotfix: README "What You Get" table counts (2026-05-06)

Patch release. Fixes CI failure on v4.0.0 main branch — three `tests/test_metadata_contracts.bats` cases failed because the `What You Get` table in `README.md` and the skill type table in `kb/reference/architecture-overview.md` still referenced pre-consolidation counts (32 task / 32 hybrid / 48 knowledge).

### Fixed

- **README.md `What You Get` table**: hybrid 32 → 30, knowledge 48 → 45 (task unchanged at 32; total 107).
- **`kb/reference/architecture-overview.md`**: same correction in the skill type table.
- **`manifest.json`**: skill subtype description updated from `(30 task + 31 hybrid + 46 knowledge)` to the correct `(32 task + 30 hybrid + 45 knowledge)`.

### Why

v4.0.0 release path missed these three count locations. They are gated by the metadata contract test suite, which I misread locally (the trailing `ok 1047` line is the *last test number*, not a pass count). Confirmed by re-running `bats tests/test_metadata_contracts.bats` directly, which shows three `not ok` failures.

### Process note

Lesson for future releases: always inspect `bats … 2>&1 | grep "^not ok"` rather than trusting tail of npm test. Updating the release-verification SOP separately.

---

## v4.0.0 — Skill consolidation: 112 → 107, removes 5 overlapping skills (2026-05-06)

**Breaking release.** Five redundant skills removed; their substantive knowledge migrated into the surviving targets. Resolves the `/skills` listing truncation that v3.5.x partially addressed and removes user-facing overlap that made dispatch ambiguous.

### Removed (BREAKING)

- **`/search`** (task skill) — `/research-mastery` is the superset, now includes local Grep/Glob fallback for the no-MCP case.
- **`/teams`** (task skill) — `/workflow` covers all preset scenarios (debug, feature, security, migration, etc.) without requiring `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`.
- **`plan-writing`** (knowledge skill) — estimation patterns and pre-mortem rules merged into `/plan`.
- **`debugging-tactics`** (knowledge skill) — Iron Law, 4-phase methodology, and "5 Whys" merged into `/debug`.
- **`hive-mind`** (knowledge skill) — consensus voting and aggregation rules merged into `/swarm`.

### Changed

- **`/plan`** — added Estimation & Templates section (T-shirt sizing, cone of uncertainty, SMART vs phase-aligned outcomes, mandatory pre-mortem ≥5 failure modes).
- **`/debug`** — added Methodology section (Iron Law, 4 phases, "5 Whys" depth gate, architecture escalation after 3 failed fixes).
- **`/swarm`** — Aggregation section now covers consensus weighted voting and file-ownership escalation rules previously in `hive-mind`.
- **`/research-mastery`** — added Local Fallback section for Grep/Glob when `rag-mcp` is unavailable.
- **Agent `skills:` field** — `orchestrator`, `product-manager`, `chief-of-staff` switched from `plan-writing` to `plan`. `meta-architect`, `night-watchman`, `predictive-analyst` switched from `debugging-tactics` to `debug`.
- **`research-pack` plugin** — dropped `search`, `plan-writing` from skill list; added `plan`.
- **Cross-references** — `/refactor-plan`, `/persona`, `/explore`, `/mem-search`, `/explain`, `/index` updated to reference surviving skills.
- **`scripts/codex_skill_adapter.py`** — removed dead `teams`-specific branch; `_adapt_body` no longer takes `skill_name`.
- **Documentation counts** — `README.md`, `package.json`, `manifest.json`, `app/ARCHITECTURE.md`, `kb/reference/skills-catalog.md` updated from 112 → 107.

### Migration

| Before | After |
|--------|-------|
| `/search <query>` | `/research-mastery <query>` |
| `/teams <preset>` | `/workflow <type>` |
| Agent `skills: plan-writing` | Agent `skills: plan` |
| Agent `skills: debugging-tactics` | Agent `skills: debug` |
| Agent `skills: hive-mind` | Agent `skills: swarm` |

### Why

`/skills` listing reported 2.1%/2% truncation in Claude Code 2.1.131 — 5 descriptions silently dropped. v3.5.x trimmed individual descriptions; v4.0.0 removes the underlying overlap (5 skills with knowledge already covered elsewhere). Net effect: smaller listing, no lost knowledge, clearer dispatch.

---

## v3.5.1 — Description trim follow-up + GEMINI/Copilot drift fix (2026-05-06)

Patch release. Continues v3.5.0 condensation on 20 skills and re-syncs platform artifacts that v3.5.0 forgot to regenerate.

### Changed

- **20 skills with further trimmed descriptions** — `a11y-validate`, `api-patterns`, `app-builder`, `architecture-audit`, `biz-scan`, `ci-cd-patterns`, `design-an-interface`, `docker-devops`, `evolve`, `flutter-patterns`, `git-mastery`, `hive-mind`, `mcp-patterns`, `migrate`, `migration-patterns`, `observability-patterns`, `performance-profiling`, `plan-writing`, `research-mastery`, `typescript-patterns`. Drops redundant trigger keywords already implied by the summary.
- **`AGENTS.md`, `llms-full.txt`** regenerated to match the new descriptions.

### Fixed

- **`GEMINI.md` and `.github/copilot-instructions.md`** were not regenerated by the v3.5.0 release commit — they still carried pre-v3.5.0 verbose descriptions. Both now refreshed via `npm run generate:all`.
- **`/audit.sarif`** added to `.gitignore` so output from `audit_skills.py --ci` does not pollute `git status`.

### Why

Drift in two generated platform files was visible only after running `npm run generate:all` on a clean v3.5.0 checkout. The fix is mechanical and contains no behavior change beyond the description tweaks.

---

## v3.5.0 — Skill description condensation: 33% smaller, consistent pattern (2026-05-06)

Minor release. All 112 skill descriptions rewritten into a single consistent pattern: short summary, then `Triggers: <comma-separated keywords>.` Drops the verbose "Load when..." tail entirely. Consequence: Claude Code's skill listing fits in ~2% context budget without truncation, and the trigger lists stay intact for accurate auto-loading.

### Changed

- **All 112 `app/skills/*/SKILL.md` `description:` fields** rewritten to a single pattern: `<short summary>. Triggers: <comma-separated keywords>.` Verbose explanations and "Load when..." tails removed.
- **Total description length: 26 465 → 17 837 chars (~6 616 → ~4 459 tokens, 33% reduction)** measured at description-frontmatter level.
- **Top offenders cut hardest** — `a11y-validate` (393 → 192), `testing-patterns` (391 → 174), `typescript-patterns` (386 → 186), `security-patterns` (376 → 179), `research-mastery` (376 → 198), `rag-patterns` (374 → 174), `documentation-standards` (371 → 179), `mcp-patterns` (370 → 185), `docker-devops` (369 → 188), `performance-profiling` (368 → 197).
- **`scripts/generate_language_rules_skills.py`** generator template updated to emit the same condensed pattern, so `<lang>-rules` skills stay consistent on regeneration. All 9 language-rules skills regenerated.

### Why

`/doctor` reported "Skill listing will be truncated: 60 descriptions dropped (1% budget)" then "30 dropped (2% budget)". Trigger keywords were getting silently stripped from less-used skills, breaking auto-loading. The fix is description-side, not budget-side: tighter descriptions mean Claude Code can keep all 112 in a normal 2% budget with headroom.

### Migration

- No breaking changes. All trigger keywords preserved.
- Skills auto-load on the same triggers as before.
- If you customized `app/skills/<name>/SKILL.md` description, your edit is preserved (only ai-toolkit-shipped skills were touched).

---

## v3.4.1 — URL-tracked sources protected from path-write demotion (2026-05-06)

Patch release. Fixes a regression introduced in v3.4.0 where `ai-toolkit update` could rewrite a URL-tracked hook entry into a local-path entry.

### Fixed

- **`register_path_source` no longer overwrites URL entries** in `scripts/hook_sources.py` and `scripts/rule_sources.py`. The function now returns early when an existing entry has a `url` field. Previously, `scripts/install_steps/markers.py:refresh_url_hooks` re-injected URL hooks from their cached file, and `inject_hook_cli.py` would call `register_path_source` with that cached path — silently demoting the URL record to a local one on every update.
- **Regression test** in `tests/test_inject_hook.bats` that pre-seeds a URL entry, runs the local-path inject path, and asserts the URL entry survives untouched.

### Recovery

- If your `~/.softspark/ai-toolkit/hooks/external/sources.json` has a `path` instead of a `url` for a hook that was originally URL-installed, run `ai-toolkit remove-hook <name>` followed by `ai-toolkit inject-hook <original-url>` to re-register from the URL.

---

## v3.4.0 — Local-path source tracking & orphan detection (2026-05-06)

Minor release. Closes the visibility gap for rules and hooks installed from local files: `add-rule` and `inject-hook` now record the origin path in `sources.json`, and `status` flags any rule files on disk that have no source recorded.

### Added

- **`register_path_source()` in `scripts/rule_sources.py` and `scripts/hook_sources.py`** — records `{"path": <abs_path>, "fetched_at": ..., "sha256": ...}` for local-file injections. Schema-compatible with existing URL entries (mutually exclusive `url` vs `path` field, `schema_version` unchanged at 1).
- **`add-rule` registers local paths** — `scripts/add_rule.py` now calls `register_path_source` after copying a local file, and prints the origin path with a hint to re-run `add-rule` to refresh.
- **`inject-hook` registers local paths** — `scripts/inject_hook_cli.py` writes a `path`-tracked entry into `~/.softspark/ai-toolkit/hooks/external/sources.json` for file-sourced hooks. URL behavior unchanged. Registration failures are non-fatal — injection always proceeds.
- **`ai-toolkit status` distinguishes URL vs local sources** — local-path entries display the absolute path with a `[local]` tag; URL entries display the URL. Format: `rule  <name>  <- <origin>[ [local]] (<fetched_at>)`.
- **Orphan rule detection in `status`** — files in `~/.softspark/ai-toolkit/rules/` that have no entry in `sources.json` are listed as `(orphan, no source recorded — re-run add-rule)`. Surfaces rules registered before the registry existed (pre-v3.3.0).

### Migration

- Existing URL-tracked sources continue to work unchanged.
- To upgrade an orphan local rule into the registry, re-run `ai-toolkit add-rule <path>` from the rule's source directory. The new run records the path.

---

## v3.3.0 — External-source visibility & skill-listing budget default (2026-05-06)

Minor release. Two coordinated install-time additions: `ai-toolkit status` now surfaces every registered external rule and hook, and fresh installs / updates set a sane `skillListingBudgetFraction` so all 112 skill descriptions stay loadable in Claude Code.

### Added

- **`ai-toolkit status` shows external sources** — `scripts/install_steps/install_state.py` reads `~/.softspark/ai-toolkit/rules/sources.json` and `~/.softspark/ai-toolkit/hooks/external/sources.json` and prints an `External sources:` section listing each registered rule/hook with its source URL and last-fetched timestamp. The section is omitted entirely when no external sources are registered. Closes the long-standing gap where `add-rule`/`inject-hook` had no read-side counterpart.
- **`skillListingBudgetFraction` default in `~/.claude/settings.json`** — new `_install_skill_listing_budget()` step in `scripts/install_steps/hooks.py` writes `"skillListingBudgetFraction": 0.02` on install/update, but only when the key is absent. Existing user values are never overwritten. Prevents Claude Code's default 1% budget from truncating ~60 of the toolkit's 112 skill descriptions.

### Changed

- **`ai-toolkit status` help text** — updated in `bin/ai-toolkit.js` to mention external rules/hooks alongside modules, version, and profile.



Patch release. Lint-only fix in the default status line hook — no behavior change.

### Fixed

- **`app/hooks/ai-toolkit-statusline.sh` shellcheck warnings** — removed the unused `C_GRAY` color variable (SC2034) and replaced the deprecated `[ p -o q ]` form with `{ [ p ] || [ q ]; }` (SC2166). CI shellcheck gate at `--severity=warning` now passes clean across `app/hooks/*.sh`.

---

## v3.2.1 — Statusline shellcheck cleanup (2026-05-04)

Patch release. Lint-only fix in the default status line hook — no behavior change.

### Fixed

- **`app/hooks/ai-toolkit-statusline.sh` shellcheck warnings** — removed the unused `C_GRAY` color variable (SC2034) and replaced the deprecated `[ p -o q ]` form with `{ [ p ] || [ q ]; }` (SC2166). CI shellcheck gate at `--severity=warning` now passes clean across `app/hooks/*.sh`.

---

## v3.2.0 — Output discipline & token-aware status line (2026-05-04)

Minor release. Two coordinated additions: per-response output discipline and a real-token status line installed by default.

### Added

- **`brand-voice` output modes** — `concise` (≤60% tokens) and `strict` (≤40% tokens) extend the existing brand-voice skill with response-length governance. Activate via `output-mode: concise` in project `CLAUDE.md` or `/brand-voice concise`. Mode rules in `app/skills/brand-voice/modes/`.
- **`measure.py` token evaluator** — fixture-driven before/after comparison at `app/skills/brand-voice/scripts/measure.py`. Asserts budget compliance and load-bearing fact preservation via optional `must_contain.txt` per fixture. JSON and human report formats.
- **`session_token_stats.py`** — stdlib-only Claude Code session JSONL parser at `scripts/session_token_stats.py`. Reports real input/output/cache token counts per session, supports `--since`, `--baseline`, `--statusline`, and `--json` modes.
- **Comprehensive default status line** — new `app/hooks/ai-toolkit-statusline.sh` renders a single line with cwd, git branch + dirty marker, context-window as a 10-cell progress bar (green <70% / orange 70–89% / red ≥90%), upload arrow `↑` (input tokens, green) + download arrow `↓` (output tokens, red), effort level, and model name. All token + cost data is read directly from Claude Code's statusLine stdin (`context_window.total_input_tokens`, `total_output_tokens`, `cost.total_cost_usd`, `effort.level`) — no JSONL parsing in the hot path, ~50ms cold start. Installed automatically into `~/.claude/settings.json` by `ai-toolkit install` (and `update`). User-customized statusLine entries (without the ai-toolkit `_source` tag) are preserved untouched. Cost-estimate segment is opt-in via `AI_TOOLKIT_STATUSLINE_SHOW_COST=1`.
- **`merge-hooks.py` statusLine support** — `inject` writes the toolkit statusLine only when the target has none or has a stale toolkit-installed one. `strip` removes only toolkit-installed entries.
- **`briefing` skill `--tokens` mode** — `/briefing --tokens [--since 7d]` for explicit reporting and baseline capture. Includes wire-up docs for the status-line hook and `AI_TOOLKIT_STATUSLINE_*` opt-out env vars.
- **Hook runtime scripts deployed alongside hooks** — `scripts/install_steps/hooks.py` now copies a curated allowlist of Python helpers (`session_token_stats.py`, `version_check.py`) to `~/.softspark/ai-toolkit/scripts/`, so hooks work on a fresh install before the npm-global package catches up. Hook resolution order: `AI_TOOLKIT_DIR` → `~/.softspark/ai-toolkit/` → npm global → walk up from script (dev fallback).

### Opt-out

- `AI_TOOLKIT_STATUSLINE_DISABLE=1` silences output entirely
- `AI_TOOLKIT_STATUSLINE_NO_TOKENS=1` hides token arrows segment
- `AI_TOOLKIT_STATUSLINE_NO_GIT=1` hides git segment
- `AI_TOOLKIT_STATUSLINE_NO_EFFORT=1` hides effort level segment
- `AI_TOOLKIT_STATUSLINE_NO_COLOR=1` disables ANSI colors
- `AI_TOOLKIT_STATUSLINE_SHOW_COST=1` appends Claude Code's reported `cost.total_cost_usd` (off by default — long Opus sessions show alarming numbers)
- `AI_TOOLKIT_STATUSLINE_DUMP=1` writes received stdin to `/tmp/cc-statusline-input.json` (debug only)

### Tests

- 38 new bats tests across `tests/test_brand_voice.bats`, `tests/test_session_token_stats.bats`, `tests/test_statusline_hook.bats`, `tests/test_merge_hooks_statusline.bats`, plus install-step assertion in `tests/test_install.bats`.

---

## v3.1.1 — Windows install fix (2026-04-29)

Patch release. `ai-toolkit install --local` crashed on Windows before doing any work because `scripts/install_steps/project_registry.py` imported `fcntl` (POSIX-only) at module load, raising `ModuleNotFoundError: No module named 'fcntl'`.

### Fixed

- **Windows install crash** — `project_registry` now imports `fcntl` and `msvcrt` defensively (try/except → `None`) and `_registry_lock()` selects between `fcntl.flock` (POSIX) and `msvcrt.locking` (Windows) at runtime. POSIX semantics unchanged; Windows acquires the lock with `LK_NBLCK` + 30 s deadline + 10 ms retry backoff.

### Added

- **Windows compat regression test** — `tests/test_windows_support.bats` now blocks `import fcntl` via a custom `meta_path` finder, stubs `msvcrt`, and forces the Windows branch of `_registry_lock` so future regressions are caught on the POSIX CI runners without needing a Windows machine.

## v3.1.0 — Global Editor Install Alignment (2026-04-28)

Minor release aligning global and project-local editor configuration with the current documented surfaces for all supported editors.

### Added

- **Global Cline rules** — `ai-toolkit install --editors cline` now writes documented global rules under `~/Documents/Cline/Rules/ai-toolkit-*.md`.
- **Global Roo Code rules** — `ai-toolkit install --editors roo` now writes documented global rules under `~/.roo/rules/ai-toolkit-*.md`.
- **Safe global Aider bootstrap** — `ai-toolkit install --editors aider` now creates `~/.aider.conf.yml` only when absent and refreshes `~/.aider-ai-toolkit-CONVENTIONS.md`; existing user YAML is preserved.
- **Project Roo MCP sync** — `ai-toolkit mcp install --editor roo --scope project ...` and `install --local --editors roo` now mirror canonical `.mcp.json` servers into `.roo/mcp.json`.

### Changed

- **Global editor target policy** — global install now uses only documented, file-based targets: `aider`, `augment`, `cline`, `codex`, `gemini`, `opencode`, `roo`, and `windsurf`.
- **Cursor rules scope** — Cursor rule generation is now explicitly project-local. Cursor still supports project/global MCP via `.cursor/mcp.json` and `~/.cursor/mcp.json`, but global rule writes are not emitted because Cursor's global user rules are settings-managed rather than a stable merge-safe file.
- **Release and registry docs** — updated the supported-tools registry, MCP compatibility tables, global install model, release SOP, README platform matrix, and ecosystem doctor snapshot for the April 28, 2026 upstream baseline.
- **Release SOP meta-generator gate** — registry/generator drift checks now exclude `generate_language_rules_skills.py` alongside docs/index meta-generators, keeping the editor registry focused on editor config generators.

### Fixed

- **SOP compliance gap** — Cline, Roo Code, and Aider global surfaces are now used where documented, while Cursor/Copilot/Antigravity rules remain local-only where no safe global rule file exists.
- **Release metadata drift** — test count is now synced to 973 across README and validation metadata.

## v3.0.2 — Validation, Windows, Telemetry, and generate:all parity (2026-04-24)

Patch release that closes known validation gaps, expands the hook-surface contracts, adds Windows dependency hints, exposes local product telemetry, and restores `npm run generate:all` parity with the CLI so registered custom rules reach every editor.

### Added

- **Hook surface validation** — `scripts/validate.py` now accepts the current Claude Code hook event surface, including `PostToolUseFailure`, `PostToolBatch`, and `UserPromptExpansion`.
- **Hook handler contracts** — validation now checks supported handler types (`command`, `http`, `prompt`, `agent`, `mcp_tool`), required handler fields, and prompt/agent event compatibility.
- **Language rule validation** — `scripts/validate.py` now checks `app/rules/<language>/*.md` frontmatter, category names, filename/category alignment, directory/language alignment, and required category coverage.
- **Windows dependency hints** — `_common.detect_os()` recognizes Windows package managers (`winget`, Chocolatey, Scoop), and `check_deps.py` emits package install commands for Python, Git, Node, SQLite, and supported optional tooling.
- **Product telemetry summary** — `ai-toolkit stats --summary` reports local usage telemetry; `--summary --json` emits machine-readable totals, coverage, unused catalog count, recent activity, and top skills.
- **Dedicated gap tests** — added contracts for structured rules, Windows dependency support, council/brand-voice/introspect skill coverage, and `npm run generate:all` directory-rule generator coverage. Total test count: 945 -> 960.
- **Windows Support KB** — new `kb/reference/windows-support.md` documents WSL, Git Bash, package managers, and hook runtime constraints.

### Changed

- **`package.json` `generate:all`** — now invokes all directory-based rule generators (`generate_cursor_mdc.py`, `generate_windsurf_rules.py`, `generate_roo_rules.py`, `generate_augment_rules.py`) so registered custom rules in `~/.softspark/ai-toolkit/rules/` propagate to every editor that supports per-rule module files. Restores parity with `ai-toolkit generate-all` (CLI).
- **`app/skills/hook-creator/SKILL.md`** — documents the expanded hook event and handler type surface.
- **`README.md` and `kb/reference/cli-reference.md`** — document `stats --summary` and Windows support.
- **`kb/reference/hooks-catalog.md`** — documents the validated hook surface and non-command handler support.

---

## v3.0.1 — Release SOP Deep-Coverage Checks (2026-04-24)

Doc-only patch. No code, generators, or runtime behavior changed.

### Changed

- **`kb/procedures/release-verification-sop.md` 1.3.0 -> 1.4.0** — added Phase 9 (six new checks for v3.0.0 native surfaces: `--profile full` emission, `--codex-skills` orthogonality, breaking-change surfaces at `standard`, install idempotence, live JSON parse, registry/generator drift). Refreshed stale thresholds (`Tests >= 350` -> `Tests >= 900`, `e.g., 669` -> `e.g., 945`). Editor list updated from 8 to 11 (+codex, +gemini, +opencode). Added HOME-scoped write safety warning.
- **`kb/procedures/release-preparation-sop.md` 1.9.0 -> 1.10.0** — added the registry-vs-generators drift check to Phase 5 so a bad registry can never escape into a release.
- **`kb/reference/supported-tools-registry.md` 1.1.0 -> 1.2.0** — enumerated the 11 new v3.0.0 generators (cursor_hooks/agents, windsurf_hooks, gemini_hooks/commands/skills, augment_hooks/agents/commands/skills, codex_skills) with profile and opt-in annotations.

---

## v3.0.0 — Deep Coverage: Full Native Surface Utilization (2026-04-23)

Skips `2.13.0`. Upgrade path is `2.12.x` -> `3.0.0`.

### BREAKING

- **`--profile standard` now installs Gemini hooks** by default. Users who relied on `standard` leaving Gemini hooks alone must switch to `--profile minimal` or pass `--skip gemini-hooks`.
- **Copilot moved to directory mode** (`.github/copilot/`) for new installs. Existing single-file `.github/copilot-instructions.md` installs are preserved; re-running `install` will emit the directory form alongside.

### Added

- **`--profile full`** flag that activates every native surface across every supported editor in a single invocation.
- **`--codex-skills`** opt-in flag that materializes the full skill catalog under Codex's `.agents/skills/` directory (other editors continue using pointer-skill or compat-read).
- **11 new generators** covering hooks, sub-agents, commands, and skill pointers per editor:
  - `scripts/generate_cursor_agents.py`, `scripts/generate_cursor_hooks.py`
  - `scripts/generate_windsurf_hooks.py`
  - `scripts/generate_gemini_commands.py`, `scripts/generate_gemini_hooks.py`, `scripts/generate_gemini_skills.py`
  - `scripts/generate_augment_agents.py`, `scripts/generate_augment_commands.py`, `scripts/generate_augment_hooks.py`, `scripts/generate_augment_skills.py`
  - `scripts/generate_codex_skills.py`
- **105 new bats tests**: `tests/test_native_surfaces.bats` (33), `tests/test_skills_native.bats` (25), `tests/test_hooks_per_editor.bats` (30), `tests/test_install_profiles.bats` (17), plus per-editor suites for aider, antigravity, augment, claude-code, cline, codex, copilot, cursor, gemini, opencode, roo, windsurf. Total test count: 840 -> 945.
- **Folded-in skill quality pass** (originally targeted at 2.13): 62 skills upgraded to 4-5 / 5 on the meta-architect audit with `## Rules`, `## Gotchas`, and `## When NOT to Use` sections. `add_gotcha` added as a fifth mutation strategy.

### Changed

- `scripts/install_steps/ai_tools.py` now routes profile and `--codex-skills` through a `_try_generator` wrapper that degrades gracefully when a generator is missing. All new generators are wired behind explicit profile checks; no generator runs at `minimal`.
- `scripts/install.py` accepts `--profile full` and `--codex-skills`.
- `config_validator.VALID_PROFILES` extended with `full`.
- Per-tool generator matrix documented in `kb/reference/supported-tools-registry.md` (profile column).
- Profile semantics documented in `kb/reference/global-install-model.md` and `kb/procedures/maintenance-sop.md`.

### Migration notes

- If you pin `--profile standard` in CI and need to keep Gemini hooks out, switch to `--profile minimal` or pass `--skip gemini-hooks`.
- Copilot users on single-file mode: no action required. To adopt the directory layout, delete `.github/copilot-instructions.md` before re-running `install`.
- Users running `install` against a project that already has hand-edited Cursor / Windsurf / Gemini hooks are safe. All new generators preserve prefix/suffix markers and only rewrite the managed block.

---

## v2.12.0 — Skill Quality Pass (Rules + Gotchas + When NOT to Use) (2026-04-23)

### Added
- **Meta-architect audit criteria across 62 skills** — every previously low-scoring skill (2-3/5 on the 5-criterion meta-architect audit) gained three new sections:
  - `## Rules` — prescriptive MUST / NEVER / CRITICAL / MANDATORY markers for non-negotiable process constraints
  - `## Gotchas` — Anthropic-recommended section for environment-specific traps and domain surprises (only where genuine traps exist; not padded)
  - `## When NOT to Use` — explicit boundary with 2-5 adjacent skills to prevent over-triggering
- **`meta-architect.md` mutation strategy taxonomy extended** — added `add_gotcha` as a fifth strategy alongside `add_example`, `add_constraint`, `add_edge_case`, `restructure`. Clarifies that Rules (prescriptive) and Gotchas (environment-specific) are distinct semantic buckets.
- **`skill-creator/SKILL.md` and `command-creator/SKILL.md` templates updated** — new skills now default to the three-section pattern (Rules + optional Gotchas + When NOT to Use). Quality checklist extended to match.
- **`scripts/evaluate_skills.py` — `_meta_architect_audit()` function** — non-failing advisory scoring per skill against the 5 binary criteria (description ≥50 chars, example, constraint, edge_case, length). Surfaces bottom-10 watchlist in every evaluation run.
- **rag-mcp KB integration**: new document `kb/troubleshooting/rag-failure-patterns.md` (12-pattern taxonomy P01-P12) adapted from `awesome-llm-apps/rag_tutorials/rag_failure_diagnostics_clinic/`. New planning doc `kb/planning/toon-output-format-spike.md` proposes a timeboxed benchmark of TOON vs JSON output format for search tool responses.

### Changed
- **14 task skills (wave-1)** upgraded from 2/5 to 5/5 audit score: `analyze`, `chaos`, `ci`, `debug`, `evaluate`, `health`, `index`, `mem-search`, `night-watch`, `onboard`, `panic`, `performance-profiling`, `pr`, `test`. Short frontmatter descriptions extended with trigger hints; hard-rule markers added; explicit sibling-skill boundaries documented.
- **48 task and knowledge skills (wave-2)** upgraded from 3/5 to 5/5: `agent-creator`, `api-patterns`, `app-builder`, `architecture-audit`, `architecture-decision`, `biz-scan`, `brand-voice`, `briefing`, `build`, `ci-cd-patterns`, `content-moderation-patterns`, `database-patterns`, `design-engineering`, `docker-devops`, `ecommerce-patterns`, `evolve`, `explain`, `explore`, `fix`, `git-mastery`, `grill-me`, `hipaa-validate`, `hook-creator`, `instinct-review`, `introspect`, `lint`, `mcp-builder`, `migrate`, `migration-patterns`, `observability-patterns`, `persona`, `plan`, `plan-writing`, `plugin-creator`, `prd-to-issues`, `prd-to-plan`, `predict`, `qa-session`, `rag-patterns`, `refactor`, `refactor-plan`, `rollback`, `security-patterns`, `skill-audit`, `swift-patterns`, `testing-patterns`, `triage-issue`, `ubiquitous-language`.
- **`swift-patterns/SKILL.md` restructured** — 108-line `Common Frameworks` section moved to `reference/frameworks.md` (progressive disclosure per Anthropic spec), room reclaimed for Rules/Gotchas/When NOT to Load. SKILL.md now 420 lines (under 500 limit).

### Notes
- Score distribution: `{2: 14, 3: 48, 4: 32, 5: 5}` → `{4: 33, 5: 66}`. Zero skills remain below 4/5.
- Approach validated against official Anthropic guidance (`agentskills.io/skill-creation/best-practices.md`): Gotchas section is Anthropic-recommended; prescriptive negative instructions (MUST/NEVER) and default-plus-escape-hatch (When NOT to Use) map to documented patterns.
- Changes are **additive** — no existing skill content removed; sections appended or, in the case of `swift-patterns`, relocated to a reference subdirectory. Test count unchanged (669). No new skills or agents added, so counts unchanged (44 agents, 99 skills).

---

## v2.11.0 — JSON Wire Format Rules (2026-04-21)

### Added
- **`app/rules/common/coding-style.md` v1.2.0 — JSON Wire Format Conventions section** — `camelCase` for field names (JSON:API, Google JSON Style, Symfony Serializer + `json_serializable` defaults), `UPPER_SNAKE_CASE` for enum/status/permission values (Protocol Buffers style guide, Google AIP-126 / api-linter, Zalando Rule #240, Java/Kotlin/C++/Python consensus). Explicit call-out that `camelCase` for enum VALUES is an anti-pattern with no major public API precedent.
- **`app/rules/php/frameworks.md` v1.1.0 — Symfony Serializer section** — documents the `property-names-used-as-is` default, the global-override side effect of `api_platform.name_converter` ([api-platform/core #6101](https://github.com/api-platform/core/issues/6101)), pragmatic `#[SerializedName]` usage (only when justified), and the Symfony 7.3.5+ `ObjectNormalizer` `isXxx` behavior change ([symfony/symfony #62353](https://github.com/symfony/symfony/issues/62353)) that makes pre-7.3.5 `SerializedName` aliases redundant. API Platform section extended with `operation_name` metadata note.
- **`app/rules/dart/frameworks.md` v1.1.0 — JSON Serialization section** — `json_serializable` `FieldRename.none` default + Effective Dart `lowerCamelCase` = `camelCase` JSON keys without configuration; community recommendation to prefer class-level `fieldRename` over per-field `@JsonKey(name:)`; enum value strategy (`UPPER_SNAKE_CASE` on wire, Dart case names stay `lowerCamelCase`).
- **`tests/test_rules_content.bats` (3 bats cases)** — smoke tests guarding the three new rule sections (`JSON Wire Format Conventions`, `Symfony Serializer`, `JSON Serialization`). Heading-only checks, intentionally non-brittle. Test count: 666 → 669.

### Notes
- Changes are additive — no existing rule text removed or reworded. Projects that ran `ai-toolkit install --local` before v2.11.0 will pick up the new sections on next re-run (install is idempotent — existing TOOLKIT markers get replaced, not duplicated).
- Rules codify documented facts + widely-cited community consensus, not project-specific enforcement. Project-level SOPs (grep gates, migration workflows, whitelists) remain in each project's `kb/procedures/`.

---

## v2.10.1 — Art. VI Enforcement Drift Repair (2026-04-21)

### Fixed
- **`IMMUTABLE_ARTICLES` extended to include Article 6** (`scripts/config_merger.py`, `scripts/config_validator.py`) — v2.10.0 declared Art. VI immutable in `app/constitution.md` but left the enforcement constant at `{1..5}`, so a downstream `extends:` config with `amendments: [{article: 6, ...}]` would silently override Repair Discipline. Constant now `{1..6}`; error message points at article 7+ as the first allowed project-added article.
- **`scripts/emission.py::generate_quality_standards()` emits Article VI** — generator hard-coded I–V only, so `AGENTS.md`, `GEMINI.md`, editor rule files, and `llms-full.txt` did not carry Art. VI text after the v2.10.0 release. Added four-clause VI block (no dead code, fix every found bug, tests and docs follow behavior, verify before done). All downstream catalogs regenerated.
- **"5 articles" / "Articles I-V" literals updated to 6 / I-VI** across `README.md`, `app/ARCHITECTURE.md`, `kb/reference/architecture-overview.md`, `kb/reference/enterprise-config-guide.md`, `scripts/config_cli.py` diff label, and `scripts/schemas/ai-toolkit-config.schema.json` description. Added Article VI row to the Constitution table in `architecture-overview.md`.
- **Article I.3 "Max 3" aligned to Section 4 "Max 5"** in `app/constitution.md` to resolve a pre-existing internal contradiction. Same iteration cap now quoted in `scripts/emission.py` general/quality guidelines.
- **SKILL.md improvements from PR #8 by @rohan-tessl** — `biz-scan`, `evolve`, `plan`, `predict`, and `teams` gained richer descriptions with explicit "Use when..." clauses and executable protocol steps; team preset details moved to `teams/reference/presets.md` (progressive disclosure). Repo style applied (no em dashes); `plan/SKILL.md` KB Integration section preserved.

### Added
- **`scripts/validate.py` article-count drift lint** (`validate_constitution_drift`) — parses `app/constitution.md` for `## Article <roman>:` headings, derives the expected count and max roman numeral, and fails strict validation when `README.md`, `app/ARCHITECTURE.md`, or `kb/reference/*` references a stale `N articles` or `Articles I-<roman>` literal. This is how v2.10.0 drift slipped past CI; it will not next time.

### Notes
- No skill/agent/hook counts changed. Totals remain: 44 agents, 99 skills, 666 tests.
- Art. VI text itself (in `app/constitution.md`) unchanged from v2.10.0 — only surfaces and enforcement are reconciled with it.

---

## v2.10.0 — Constitution Article VI: Repair Discipline (2026-04-21)

### Added
- **Constitution Article VI — Repair Discipline** (`app/constitution.md`) — four new immutable rules: no dead code (VI.1), fix every found bug (VI.2), tests and docs follow behavior (VI.3), verify before claiming done (VI.4). Closes the gap where agents deferred "świadome pominięcie", "out of scope", or "separate PR" fixes for work that was a direct consequence of the current change. Articles I–V remain unchanged.
- **`system-governor` Art. VI audit protocol** (`app/agents/system-governor.md`) — agent gained `Grep` + `Glob` tools and a four-part audit that runs before any completion claim: VI.1 dead-symbol grep, VI.2 deferred-work scan (scoped to commit message + PR body + non-`.md` code lines + agent summary, so skill docs that legitimately document "Out of Scope" headings are not false-positives), VI.3 behavior/test/doc coverage detection, VI.4 diff re-read. Outputs a structured verdict with per-Article PASS/VETO citations.
- **`clean-code` skill Art. VI checklist items** — two new checklist entries ("No dead code — grep-verified zero references", "Every found bug fixed") plus three new "Challenged Assumptions" rows that call out the common deferral rationalizations.
- **`refactor-plan` skill Art. VI anchor** — mandatory dead-code cleanup per step, not deferred. Only transitional expand-contract phases may leave both paths live, and the cleanup step must be explicitly listed.
- **`verification-before-completion` skill Art. VI rows** — three new rows in the evidence-vs-non-evidence table covering VI.1/VI.2/VI.4, plus a "Constitutional Anchors" section that pins the skill to Art. VI.4.
- **`coding-style` rule Art. VI sections** (`app/rules/common/coding-style.md`, v1.0.0 → v1.1.0) — expanded "No Dead Code" section and new "Fix Every Found Bug" section, both citing the Constitutional article they implement.

### Changed
- **`system-governor` description** widened to reflect Art. VI audit scope, tools broadened from `Read, Write, Bash` to `Read, Write, Bash, Grep, Glob` (needed for symbol-reference grep during VI.1).

### Notes
- No skill/agent/hook counts changed. Totals remain: 44 agents, 99 skills, 666 tests.
- Art. VI is enforcement-level discipline, not workflow change — existing pipelines keep passing. Governor veto gates a completion claim, not a commit.

---

## v2.9.0 — Skill Routability & Description Lint (2026-04-19)

### Changed
- **30 knowledge-skill descriptions rewritten** — every skill with `user-invocable: false` used the `"Loaded when user asks about X"` shape, which carries no action verb and no concrete trigger keywords. Per [Anthropic skill docs](https://code.claude.com/docs/en/skills.md), Claude Code auto-routes skills using only the `description:` field (+ optional `when_to_use:`), so weak descriptions silently lowered hit rate. Rewritten with the pattern `[capability]. Triggers: [keywords]. Load when [...]`. Affected skills: `api-patterns`, `app-builder`, `architecture-decision`, `ci-cd-patterns`, `clean-code`, `csharp-patterns`, `database-patterns`, `debugging-tactics`, `design-engineering`, `docker-devops`, `documentation-standards`, `ecommerce-patterns`, `flutter-patterns`, `git-mastery`, `hive-mind`, `java-patterns`, `kotlin-patterns`, `mcp-patterns`, `migration-patterns`, `observability-patterns`, `performance-profiling`, `plan-writing`, `rag-patterns`, `research-mastery`, `ruby-patterns`, `rust-patterns`, `security-patterns`, `swift-patterns`, `testing-patterns`, `typescript-patterns`.

### Added
- **`scripts/audit_skills.py` description-quality lint (`check_description`)** — new WARN rules that prevent the `"Loaded when user asks about/to ..."` anti-pattern from returning. Enforces three limits on auto-loadable skills: `description + when_to_use ≤ 1536 chars` (Anthropic truncation limit), knowledge-skill description ≥ 80 chars, and a regex block on the historical weak-opening patterns. Task skills (`disable-model-invocation: true`) are skipped — their description is a menu label, not a routing signal.
- **Regenerated `AGENTS.md`, `llms.txt`, `llms-full.txt`, `GEMINI.md`, `.github/copilot-instructions.md`** — machine-readable catalogs now carry the new descriptions. External clients (Cursor, Windsurf, Copilot, Gemini CLI, Codex) get the same routing signal as Claude Code.



### Added
- **`scripts/audit_skills.py --sarif`** — emits SARIF 2.1.0 JSON compatible with GitHub Advanced Security Code Scanning. Severity maps HIGH→error / WARN→warning / INFO→note. Enables the GitHub Security tab to ingest audit findings directly.
- **`scripts/audit_skills.py --permissions`** — per-skill tool-permission report (human + `--json` forms). Aggregates skills by tool usage (e.g. "50 skills use Bash"), flags broad Bash+Write+Edit access, prints full skill/invocable/tools table. Security review can now answer "show me every skill that can Bash" in one command.
- **Checksum pinning for URL-sourced rules and hooks** — `rule_sources.py` and `hook_sources.py` now persist `sha256` of the fetched payload in `sources.json`. Subsequent refreshes log `CHECKSUM CHANGED` when the upstream payload changes. Setting `AI_TOOLKIT_STRICT_PIN=1` turns the mismatch into a hard failure (exit 2) so CI can reject silent upstream tampering.
- **`SECRET_PLACEHOLDER_PREFIXES`** allowlist in `audit_skills.py` — WARN-level hardcoded-secret patterns now skip values starting with `REPLACE_`, `CHANGEME_`, `CHANGE_ME`, `YOUR_`, `EXAMPLE_`, `PLACEHOLDER_`, `${`, `{{`, `$ENV_`, `$(`, `<`, `xxx`, `XXX`. Fewer false positives on docs and `.env.example` fixtures.

### Changed
- **npm publish workflow (`.github/workflows/publish.yml`)** now runs with `--provenance` and `id-token: write`. Published tarballs carry a cryptographic provenance attestation visible on npmjs.com and verifiable via `npm audit signatures`.
- **`scripts/config_resolver.py:_extract_tarball`** passes `filter="data"` to `tarfile.extract` on Python 3.12+. Defense in depth on top of existing path-traversal, symlink, and absolute-path rejection. Future-proofs against the 3.14 default-filter change.
- **`app/hooks/session-start.sh`** sanitises `VERSION_MSG` with `LC_ALL=C tr -d '"'"'"'\\`$'` before interpolating into `osascript` / `powershell.exe` notification commands. Closes a latent command-injection footgun.
- **`scripts/install_steps/ai_tools.py`** and **`hooks.py`** — generator and merge-hooks `subprocess.run` calls now have `timeout=120`. A stuck generator produces a clear error instead of hanging `ai-toolkit install` indefinitely.
- **`app/hooks/commit-quality.sh`** — extracted commit message via a small Python regex instead of fragile shell `grep -oE` chain. Handles commit messages containing mixed `"` and `'` correctly.
- **`app/hooks/quality-check.sh`** — normalised `|| true` handling across all languages (Python ruff was previously the only one propagating exit status). All language checks are now consistently advisory on the Stop hook.
- **`bin/ai-toolkit.js:handleAddRule`** — simplified HTTPS/HTTP detection (single `startsWith('https://')` after the `http://` reject).
- **`package.json` description** shortened from 400+ to 241 characters — stops mid-sentence truncation in npm search. Surfaces the new SARIF + provenance differentiators.
- **`package.json` `engines`** — removed non-standard `bats` entry (npm ignores unknown engines and warned on install). Bats requirement is documented in `CLAUDE.md` Commands section.

---

## v2.7.3 — Regenerate llms after Medplum Merge (2026-04-17)

### Fixed
- **`llms.txt` + `llms-full.txt` stale after PR #7 (Medplum/FHIR rules)** — contributor did not re-run `npm run generate:all` before merge, so the machine-readable catalogs did not list `kb/reference/medplum-docs-map.md`, and `kb/reference/language-rules.md` still advertised `13 languages / 68 rule files` instead of `14 languages / 73 rule files`. Validator passes regardless (it does not diff generated text), so the drift slipped past CI. Regenerated from source; added Medplum row to the languages table.

---

## v2.7.2 — Doc & Model-ID Consistency (2026-04-17)

### Changed
- **Centralized Claude model IDs** — introduced `DEFAULT_CLAUDE_MODELS` dict in `scripts/_common.py` (single source of truth: `claude-opus-4-7`, `claude-sonnet-4-6`, `claude-haiku-4-5`). `scripts/generate_aider_conf.py` now imports the constant instead of hardcoding `claude-sonnet-4-6`. Next Anthropic model bump touches one file. Agent frontmatter aliases (`opus`/`sonnet`/`haiku`) stay version-free and are resolved at runtime.
- **`app/agents/ai-engineer.md`** now points to the `model-routing-patterns` skill as the single source of truth for current Claude IDs, cost tiers, and fallback chains instead of duplicating a tier table that would drift with every Anthropic release.

### Fixed
- **`GEMINI.md` missed 5 skills from v2.7.0** — `generate:all` was not re-run before the v2.7.0 release tag, so `GEMINI.md` did not list `prompt-caching-patterns`, `json-mode-patterns`, `content-moderation-patterns`, `model-routing-patterns`, or `/mcp-builder`. Regenerated.
- **`manifest.json` stale skill counts** — `components.skills.description` and `modules.skills.description` still reported `94 skills (31 task + 31 hybrid + 32 knowledge)` instead of the current `99 skills (32 task + 31 hybrid + 36 knowledge)`. Fixed in 2 places.

---

## v2.7.1 — Eject Output-Styles Fix (2026-04-17)

### Fixed
- **`ai-toolkit eject` now exports `app/output-styles/*.md`** — pre-existing gap dating back to when output-styles were introduced. `scripts/eject.py` copied agents, skills, rules, constitution, and ARCHITECTURE, but silently skipped the `output-styles/` directory. Standalone `.claude/` produced by eject had no system-prompt styles (no `golden-rules`, and after v2.7.0 no `learning`/`explanatory`). Now eject writes `.claude/output-styles/` with all source `.md` files and includes the count in the summary line: `Ejected: N agents, N skills, N rules, N output style(s)`.

### Added
- **2 `tests/test_eject.bats` cases** — `eject copies output-styles directory with all source styles` (also asserts `golden-rules.md` baseline) and `eject reports output-style count in summary line`. Test count: 664 → 666.

---

## v2.7.0 — Anthropic Ecosystem Alignment (2026-04-17)

### Added
- **`/mcp-builder` task skill** — opinionated 4-phase MCP server build workflow (Phase 1 research & planning, Phase 2 implementation with Zod/Pydantic schemas, Phase 3 review & testing via MCP Inspector, Phase 4 eval set of 10 realistic questions). Complements the existing `mcp-patterns` knowledge skill.
- **4 knowledge skills for Claude API work**, auto-loaded by relevant agents:
  - `prompt-caching-patterns` — TTL, cache breakpoints, 4-layer stacking, hit-rate measurement, anti-patterns.
  - `json-mode-patterns` — tool-use forcing as idiomatic JSON mode, schema design, partial-output recovery.
  - `content-moderation-patterns` — 2-stage pre-filter + Haiku classifier, category design, threshold router, HIL queue.
  - `model-routing-patterns` — Haiku/Sonnet/Opus routing, confidence-based escalation, Opus-planner-with-Haiku-workers sub-agent delegation, task-specific routing table.
- **2 output styles** in `app/output-styles/`:
  - `learning.md` — interactive "⟶ Your turn" prompts on meaningful decisions, ★ Insight educational blocks.
  - `explanatory.md` — one-way ★ Insight blocks exposing implementation trade-offs, no user prompts.
- **`app/ARCHITECTURE.md` → Frontmatter Schema section** — documents ai-toolkit's spec-defined fields (`name`, `description`, `license`, `compatibility`, `metadata`, `allowed-tools`) and top-level extensions (`user-invocable`, `disable-model-invocation`, `effort`, `agent`, `context`, `argument-hint`, `color`). Explains the comma-separated `allowed-tools` convention enforced by `scripts/codex_skill_adapter.py:70` and `scripts/audit_skills.py:157`.
- **`kb/reference/agent-skills-spec.md` (rag-mcp KB)** — canonical mirror of `agentskills.io/specification` with ai-toolkit extension mapping, validation commands, and progressive-disclosure tiers.
- **4 fixture tests in `tests/test_review_diff_analyzer.bats`** — category ordering (docs vs security), false-positive guard for unquoted identifier assignments (e.g. `request_token = generate_token_v2_legacy()` no longer flagged), quoted + unquoted env-style detection with accurate file/line tracking, rename record parsing in `git diff --numstat -z`. Test count: 660 → 664.

### Changed
- **`/review` diff analyzer (`app/skills/review/scripts/diff-analyzer.py`) hardened end-to-end:**
  - Secret scan now tracks the actual file line number per hunk (parses `@@ -a,b +c,d @@`) and reports `{"file": path, "line": file_line, "preview": snippet}`. Previously reported `line` was the offset in the unified diff text.
  - Base ref existence verified via `git rev-parse --verify` before diffing. Silent fallback to `--cached` now emits a stderr notice and a `warnings[]` entry in the JSON output, so callers see the reduced scope explicitly.
  - `git diff --numstat -z` parser replaces naive tab-split; rename entries (three NUL-separated tokens) are handled correctly.
  - Secret pattern list expanded: JWT (three-segment), PEM private key header (`-----BEGIN … PRIVATE KEY-----`), Google API key (`AIza…`), Slack tokens (`xox[baprs]-…`), GitHub fine-grained PAT (`github_pat_…`), unquoted env-style assignments.
  - Unquoted env-style pattern tightened so `request_token = generate_token_v2_legacy()` (snake_case identifier on RHS) is not flagged while `API_KEY=abcdef1234567890` and `API_KEY=SECRET_VALUE_XYZ` are. Uses scoped `(?-i:…)` for the ALL_CAPS constant alternative.
  - Category regex reordered (`docs` and `test` checked before `security`) and anchored with word boundaries and path segments (`(^|/)…` / `\b…\b`). Files like `docs/role-permissions.md`, `roles_and_responsibilities.md`, `accessor.py` are now categorised correctly; `authentication_config_loader.py` resolves to `security`; `notification_settings.py` resolves to `logic` (not `config`).
  - New output fields: `scope` (`"{base}...HEAD"` or `"staged"`), `warnings[]`.
- **Doc-count sync** — README, package.json, manifest.json, `app/.claude-plugin/plugin.json`, `app/ARCHITECTURE.md`, `kb/reference/skills-catalog.md`, `AGENTS.md`, `llms-full.txt` all advance to 99 skills (32 task / 31 hybrid / 36 knowledge) and 664 tests.

---

## v2.6.2 — Eject Count Fix (2026-04-17)

### Fixed
- **`ai-toolkit eject` skill count** — reported `95 skills` while `validate.py` reported `94`. Root cause: eject iterated every directory under `app/skills/`, including the shared `_lib/` helper (no `SKILL.md`). Now matches `validate.py` semantics — skips underscore-prefixed dirs and requires `SKILL.md` for the count. `_lib/` is still copied so dependent skills (`ci`, `test`, `build`, `lint`) keep working after eject.

### Added
- **Two eject tests** in `tests/test_eject.bats` — `eject reports skill count matching validate.py (excludes _lib helpers)` and `eject still copies _lib helper directory for dependent skills`. Test count: 658 → 660.

---

## v2.6.1 — HIPAA Scanner Precision (2026-04-17)

### Changed
- **`hipaa-validate` Cat 3 regexes tightened to cut false positives** — `CERT_NONE` → `ssl\.CERT_NONE` (module-anchored, no longer matches constants like `USE_CERT_NONE_MODE`); `ssl\s*=\s*False` → `[,(]\s*ssl\s*=\s*False\b` (argument-position anchored, no longer matches feature flags like `is_ssl_enabled = False`).
- **`SECURE_SSL_REDIRECT = False` severity HIGH → WARN** — commonly `False` in dev/local Django settings; compliance reviewer must confirm production config.
- **Cat 1 Python logger patterns merged** — three overlapping regexes (`logging.*`, `logger.*`, `pprint.*`) collapsed into one `(logging|logger|pprint)\.\w+\(...` pattern; eliminates duplicate findings on the same line.
- **SQLAlchemy session data-op regexes word-anchored** in Cat 2 and Cat 5 (`\bsession.(query|add|execute|delete|merge)\b`) — prevents false matches on unrelated identifiers.

### Added
- **`LANG_EXTENSIONS` file-extension filter** in `scripts/hipaa_scan.py` — language-tagged patterns now fire only when the file's extension matches the tag. Eliminates cross-language double-flagging (e.g. Python `logger.\w+` regex no longer triggers on `.java` files in mixed projects).
- **`tests/test_hipaa_scan.bats`** — 11 fixture-driven tests covering Python positive/negative cases for the new patterns and the cross-language isolation guarantee. Test count: 647 → 658.

---

## v2.6.0 — opencode Integration (2026-04-15)

### Added
- **opencode editor support** — `ai-toolkit install --editors opencode` generates a full native integration: `AGENTS.md` (shared with Codex via distinct marker sections), `.opencode/agents/ai-toolkit-*.md` (44 subagents), `.opencode/commands/ai-toolkit-*.md` (62 slash commands), `.opencode/plugins/ai-toolkit-hooks.js` (JS plugin bridging Bash hooks to opencode lifecycle events), and `opencode.json` with MCP servers merged from `.mcp.json`.
- **Global opencode configs** — `ai-toolkit install --editors opencode` (without `--local`) installs the **complete surface** to `~/.config/opencode/{AGENTS.md, agents/, commands/, plugins/ai-toolkit-hooks.js, opencode.json}`. Tracked in `state.json`, auto-refreshed on `update`. (Earlier pre-release iteration shipped only AGENTS.md/agents/commands globally; plugin and opencode.json are now also installed globally so hooks and MCP work without `--local`.)
- **Expanded hook coverage** — plugin now bridges `session.compacted` → `pre-compact.sh` + `pre-compact-save.sh`, `permission.asked` → `guard-destructive.sh`, and `command.executed` → `post-tool-use.sh` on top of the original session/tool/message events. Maximises opencode lifecycle coverage without introducing new Bash hooks.
- **Auto-detection** — projects with `opencode.json` or `.opencode/` are detected by `ai-toolkit install --local` (no explicit `--editors` needed).
- **MCP translation** — `generate_opencode_json.py` translates Claude-style `.mcp.json` into opencode's `mcp` shape (local `command` + args flattened, remote `url` + headers preserved, `enabled: true` default). User-authored keys in `opencode.json` are preserved; re-runs are idempotent.
- **New CLI commands** — `ai-toolkit opencode-md`, `opencode-agents`, `opencode-commands`, `opencode-plugin`, `opencode-json`. Included in `generate-all`.
- **Skill reuse** — opencode reuses the Codex skill adapter (`codex_skill_adapter.py`) for Claude-only orchestration primitives since both lack `Agent`/`TeamCreate`/`TaskCreate` — no duplication.

### Changed
- README `What's New`, package.json description, manifest.json, and `app/.claude-plugin/plugin.json` all list opencode as a supported editor.
- **Plugin exports** — `.opencode/plugins/ai-toolkit-hooks.js` now uses a single named export (`AiToolkitHooks`) per opencode spec. The prior redundant `export default` was removed.
- **Agent frontmatter** — `model` field and source-model-hint comment are no longer emitted because opencode requires `provider/model-id` format, which ai-toolkit does not store. opencode falls back to the user's configured default model.
- **Global install layout fix** — global generators now write directly under `~/.config/opencode/{agents,commands,plugins}/` instead of the incorrect `~/.config/opencode/.opencode/…` nesting. Generators accept a `config_root` parameter to distinguish project vs global layout.
- **Test suite** — grew from 641 to 647 tests covering new event bridges, named-export invariant, missing-source-model-hint regression, and global-layout contract.

---

## v2.5.0 — Community Skills, Automated Scanners & Design Craft (2026-04-15)

### Added
- **`/seo-validate` skill** (community PR #2) — 9-category SEO scanner: W3C semantics, meta/OG tags, Schema.org, hreflang, Core Web Vitals, GEO, SPA/SSG crawlability. Framework-aware (React/Next/Nuxt/Astro/Gatsby/SvelteKit/Remix/Angular/Vue).
- **`/a11y-validate` skill** (community PR #3) — 10-category accessibility scanner: WCAG 2.1 AA, WCAG 2.2 AA, EN 301 549, European Accessibility Act (EAA). Mobile-aware (React Native/Flutter).
- **`seo-scanner.py`** — automated stdlib-only SEO scanner script (9 checks, JSON output, CI exit codes).
- **`a11y-scanner.py`** — automated stdlib-only accessibility scanner script (10 checks, WCAG criterion mapping, contrast calculation, CI exit codes).
- **`wcag-2-2-aa.md`** reference — all 9 new WCAG 2.2 success criteria with failure patterns, grep patterns, and framework notes.
- **`geo-aeo-patterns.md`** reference — Answer Engine Optimization: AI answer engines, llms.txt, robots.txt AI bot directives, E-E-A-T signals.
- **Design Craft vocabulary** (community PR #4) — 7-domain impeccable design guidance in `frontend-specialist` agent and `frontend-lead` persona: typography, OKLCH color, spatial scale, motion, interaction, responsive, UX writing. AI-Native UI patterns section.

### Changed
- **`code-reviewer` agent** — added Grep/Glob tools, rewrote Mandatory Protocol to use actual tools. Expanded review checklist: full OWASP Top 10, API/contract, concurrency/async, migration/schema.
- **`clean-code` python reference** — fixed invalid `any` type hint, modernized to PEP 604 syntax.
- **`design-engineering` skill** — fixed CSS hold-to-delete example (duplicate selector → proper `:active` override).
- **`review` skill** — fixed script path to use `CLAUDE_SKILL_DIR`.
- **`.gitattributes`** — added `merge=ours` for generated files to prevent contributor PR conflicts.
- **Misleading CLI outputs** fixed — plugin.py Codex status glob, --only help examples, install/update --local descriptions, doctor stale rules dr.warn(), config_cli phantom check.
- **`gemini` added to ALL_EDITORS** — `--editors gemini` no longer rejected by CLI validation.
- Skill count: 92 → 94 (31 task + 31 hybrid + 32 knowledge).

---

## v2.4.1 — Codex Global Install, Security Hardening & Editor Tracking (2026-04-15)

### Added
- **Codex hook propagation** — `inject-hook` auto-propagates Codex-compatible events (`SessionStart`, `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `Stop`) to `~/.codex/hooks.json`. `remove-hook` cleans both targets.
- **Global editor tracking** — `ai-toolkit install --editors codex` installs editors globally (opt-in). Tracked in `state.json`, auto-refreshed on `update`. Default: Claude only.
- **Per-project editor tracking** — `install --local --editors` records editors in `projects.json`. `update` re-installs saved editors per project.
- **Auto-propagation** — `add-rule`, `remove-rule`, `mcp add` auto-propagate to globally installed editors via `propagate_global.py`.
- **Doctor Check 9** — URL hook sources health check with `--fix` re-fetch support.

### Fixed
- **Tarball path traversal** — `_extract_tarball` rejects symlinks, absolute paths, and paths escaping dest directory.
- **Git clone URL validation** — `_resolve_git` enforces HTTPS-only, rejects `file://`, `ssh://`.
- **`dr.error()` crash** — `DiagResult` has no `error()` method; fixed to `dr.fail()`.
- **`refresh_url_hooks` missing timestamp update** — now calls `register_url_source` after re-fetch.
- **Defense-in-depth name validation** — `register_url_source()` rejects path traversal chars in both `hook_sources` and `rule_sources`.
- **Unused `execSync` import** — removed from CLI entry point.
- **URL truncation detection** — `url_fetch.py` raises `ValueError` when response exceeds 10MB.
- **MCP templates path** — corrected `app/plugins/mcp-templates/` → `app/mcp-templates/` in ARCHITECTURE docs.
- **MCP templates header count** — corrected 25 → 26 in `app/ARCHITECTURE.md`.

---

## v2.4.0 — URL Hook Injection & Karpathy Coding Rules (2026-04-15)

### Added
- **URL hook injection** — `ai-toolkit inject-hook https://...` fetches, caches, and injects hooks from HTTPS URLs. Cached in `~/.softspark/ai-toolkit/hooks/external/`, auto-refreshed on every `update`. `remove-hook` also unregisters URL source and cleans cache.
- **Shared URL fetch module** — extracted `url_fetch.py` from `rule_sources.py` for reuse by both rule and hook URL sources.
- **Hook URL source registry** — `hook_sources.py` tracks URL-sourced hooks in `sources.json` (analogous to `rule_sources.py`).
- **Surgical Changes rule** — orphan cleanup protocol, match existing style, don't touch adjacent code (inspired by Karpathy's LLM coding guidelines).
- **Goal-Driven Execution rule** — `step → verify: check` pattern for multi-step tasks, strong success criteria before looping.

---

## v2.3.1 — Release Quality Gate (2026-04-14)

### Fixed
- **README "What's New" section** — was stuck at v2.1.3, now auto-validated by `validate.py --strict`
- **Release SOP** — added mandatory "Update README What's New" step to Phase 3 checklist

---

## v2.3.0 — Jira MCP Template & Cross-Editor Sync (2026-04-14)

### Added
- **Jira MCP template** — `ai-toolkit mcp add jira` installs `@softspark/jira-mcp` via global binary. Templates now support `postInstall` field for first-time setup hints shown after `mcp add`, `mcp install`, and `mcp show`. MCP template count: 25 → 26.
- **MCP template tracking** — globally installed templates are recorded in `state.json`. `ai-toolkit update` automatically syncs tracked templates to Claude global config. `ai-toolkit status` shows tracked MCP templates. "Install once, sync everywhere."

### Fixed
- **Claude MCP config paths** — corrected to `~/.claude.json` (global) and `.mcp.json` (project) per official Claude Code docs. Previously wrote to `~/.claude/settings.json` and `.claude/settings.local.json`.
- **Jira MCP template uses global binary** — `jira-mcp` instead of `npx -y` for faster startup and offline support

---

## v2.2.0 — URL Rules & Registry Safety (2026-04-14)

### Added
- **URL rule registration** — `ai-toolkit add-rule https://...` registers rules from HTTPS URLs. URL-sourced rules are tracked in `rules/sources.json` and auto-refreshed on every `ai-toolkit update`. Falls back to cached local copy on network failure.
- **Version consistency validation** — `validate.py --strict` now cross-checks `package.json`, `manifest.json`, and `plugin.json` versions match

### Fixed
- **Project registry race condition** — parallel `install --local` during `ai-toolkit update` could silently drop registry entries. Fixed with `fcntl.flock` exclusive lock, atomic writes (tempfile + rename), and deferred sequential registration after parallel phase.
- **Version drift** — `manifest.json` and `plugin.json` were stuck at 1.9.0 since v2.0.0, now synced
- **Language rules count** — ARCHITECTURE.md claimed 70 files, actual is 68
- **Skills catalog tiers** — added missing Tier 1.5 (planning pipeline + design/architecture)

---

## v2.1.3 — Idempotent Update Fix (2026-04-13)

### Fixed
- **`ai-toolkit update` no longer dirties git** — `inject_with_rules()` now strips all existing TOOLKIT sections before re-injecting, and `generate_agents_md.py` includes the Codex block for format consistency. Running `update` on a clean repo leaves zero uncommitted changes.
- **Custom rules always present** — all generators (standalone and via `inject_with_rules`) emit registered custom rules in every output format

---

## v2.1.1 — Custom Rules in Generators & README Restructure (2026-04-13)

### Fixed
- **Custom rules in generators** — `generate:all` now includes registered custom rules (from `ai-toolkit add-rule`) in all single-file generators (Cursor, Windsurf, Copilot, Gemini, AGENTS.md) and directory-based generators (Cline, Roo, Codex, Augment, Antigravity, Cursor MDC). Previously custom rules were lost on regeneration.
- **AGENTS.md double generation** — `generate-all` CLI no longer generates AGENTS.md twice; uses `codex-md` (superset) only
- **CLI help completeness** — added missing `--persona` option and `codex` to `--editors` list in `ai-toolkit help`

### Changed
- **README restructured** — reduced from 951 to 292 lines with Table of Contents, "What's New" section, and links to KB docs. Detailed content moved to dedicated KB documents.
- **npm `generate:agents`** — now uses `generate_codex.py` (consistent with CLI `generate-all`)
- **Test assertions** — generator file count tests use `>= 6` to accommodate registered custom rules

### New Files
- `kb/reference/cli-reference.md` — complete CLI command reference (moved from README)
- `kb/reference/unique-features.md` — detailed differentiators documentation (moved from README)
- `kb/reference/comparison.md` — ecosystem comparison table (moved from README)

---

## v2.1.0 — Codex CLI Support & Native Editor MCP Install (2026-04-13)

### Added
- **Codex CLI as 10th editor** — full support via `--editors codex`: `AGENTS.md`, `.agents/rules/*.md`, `.agents/skills/*`, `.codex/hooks.json`
- **Codex skill translation layer** — Claude-only orchestration skills (orchestrate, workflow, swarm, teams, subagent-development) are automatically translated to Codex-native `spawn_agent`/`update_plan` wrappers; native skills are symlinked directly
- **Native editor MCP install** — `ai-toolkit mcp install --editor <name> --scope project|global` renders canonical `.mcp.json` templates into 8 editor-native config formats (Claude, Cursor, Copilot, Gemini, Windsurf, Cline, Augment, Codex)
- **MCP auto-sync on local install** — `install --local` mirrors `.mcp.json` into `.claude/settings.local.json` plus selected project editors (Cursor, Copilot)
- **`mcp editors` subcommand** — lists all supported native MCP adapters with scope/path info
- **Cross-editor verification SOP** — mandatory check against official docs before adding any component
- **Runtime-aware plugin installs** — `ai-toolkit plugin install|update|remove|status --editor claude|codex|all` now targets Claude and a global Codex plugin layer consistently
- **Global Codex plugin layer** — plugin packs can bootstrap `~/AGENTS.md`, `~/.agents/`, and `~/.codex/hooks.json` without changing the default project-local Codex core install model
- **Plugin lifecycle tests** — coverage for install/update/remove behavior across Claude and Codex runtimes, including shared asset retention
- **Safe Codex and Cline rule regeneration** — `generate_codex_rules.py` and `generate_cline_rules.py` now support `--skip-cleanup` to refresh standard generated rules without deleting custom overlays

### New Files
- `scripts/mcp_editors.py` — 8 native MCP config adapters
- `scripts/codex_skill_adapter.py` — skill translation layer for Codex
- `scripts/generate_codex.py` — AGENTS.md generator with Codex orchestration guidance
- `scripts/generate_codex_hooks.py` — `.codex/hooks.json` generator
- `scripts/generate_codex_rules.py` — `.agents/rules/*.md` generator
- `kb/reference/codex-cli-compatibility.md` — Codex mapping reference
- `kb/reference/mcp-editor-compatibility.md` — native MCP support matrix
- `tests/test_plugin.bats` — runtime-aware plugin install/remove coverage

### Changed
- **Release workflow** — `generate:all` now refreshes tracked Codex rules and uses the directory-based Cline generator that matches the current repository layout
- **Documentation** — README, KB references, maintenance SOPs, and generated artifacts now consistently describe the Claude + global Codex plugin model

---

## v2.0.2 — Clean Legacy Directory Removal (2026-04-12)

### Fixed
- **Migration cleanup** — `~/.ai-toolkit/` is now fully removed after migration instead of leaving an empty directory with a `.migrated` marker

---

## v2.0.1 — Migration Hook Path Fix (2026-04-12)

### Fixed
- **settings.json hook paths** — migration now rewrites ALL hook commands (including plugin hooks with non-toolkit `_source` tags like `memory-pack`, `enterprise-pack`) from `~/.ai-toolkit/hooks/` to `~/.softspark/ai-toolkit/hooks/`

---

## v2.0.0 — SoftSpark Namespace Migration (2026-04-12)

### BREAKING CHANGES
- **Home directory moved** — `~/.ai-toolkit/` → `~/.softspark/ai-toolkit/`. Prepares the namespace for sibling tools (`jira-mcp`, etc.) under `~/.softspark/`
- **Per-project config renamed** — `.ai-toolkit.json` → `.softspark-toolkit.json`
- **Per-project lock file renamed** — `.ai-toolkit.lock.json` → `.softspark-toolkit.lock.json`

### Added
- **Auto-migration** — on first `install`/`update` after upgrade, data is automatically migrated from legacy path. A `.migrated` marker is left in `~/.ai-toolkit/` pointing to the new location
- **`scripts/paths.py`** — centralized path constants module; all scripts import from here instead of hardcoding paths
- **`scripts/migrate.py`** — standalone migration script (`python3 scripts/migrate.py [--dry-run]`)
- **Legacy fallback** — `config_resolver` and `config_lock` transparently read old filenames (`.ai-toolkit.json`, `.ai-toolkit.lock.json`) if new ones don't exist
- **JS CLI fallback** — `ai-toolkit update` checks legacy `state.json` location for seamless first upgrade

### Changed
- All Python scripts, Bash hooks, JS CLI, hooks.json, manifest.json, tests, and documentation updated to use `~/.softspark/ai-toolkit/` paths
- `AI_TOOLKIT_HOME` env var still supported as override

---

## v1.9.0 — Project Registry & Doc Sync (2026-04-12)

### Added
- **Project registry** — `install --local` automatically registers project path in `~/.softspark/ai-toolkit/projects.json`. `ai-toolkit update` propagates updates to all registered projects in parallel via `ThreadPoolExecutor`
- **`ai-toolkit projects`** — list registered projects, `--prune` to remove stale (deleted directories), `remove <path>` to unregister specific project
- **Parallel update propagation** — `ai-toolkit update` (global) now auto-updates all registered local projects concurrently (max 8 workers)

### Fixed
- **README.md** — skill count 91→92 in comparison table, added Augment/Antigravity to cross-tool tables, fixed Notification hook description (inline→`notify-waiting.sh`)
- **README.md** — added Config Inheritance section, Project Registry section, 6 new CLI commands to reference table
- **ARCHITECTURE.md** — added Config Inheritance and Project Registry to Extension Points
- **CLAUDE.md** — added `config` and `projects` commands

---

## v1.8.0 — Enterprise Config Inheritance (2026-04-12)

### Added
- **Configuration inheritance system** — `extends` pattern (like ESLint/TypeScript) for multi-repo AI governance. Organizations define a shared base config published as npm package, git URL, or local path; projects inherit via `.softspark-toolkit.json`
- **`ai-toolkit config validate`** — schema validation + extends resolution + enforcement check
- **`ai-toolkit config diff`** — visual diff of project vs base config (profile, agents, rules, constitution, overrides)
- **`ai-toolkit config init`** — interactive or flag-driven `.softspark-toolkit.json` creation with extends validation
- **`ai-toolkit config create-base`** — scaffolds ready-to-publish npm base config package (package.json, ai-toolkit.config.json, rules/, agents/, README)
- **`ai-toolkit config check`** — CI enforcement gate with JSON output and exit codes (0=pass, 1=fail, 2=no config)
- **Merge engine** — layered deep merge (base → project) with special handling for agents (requiredAgents enforcement), rules (union), constitution (immutability), enforce blocks (cannot weaken)
- **Constitution immutability guard** — Articles I-V absolutely immutable; base config articles immutable; projects can only ADD new articles (6+)
- **Override validation** — `override: true` + justification (min 20 chars) required; `forbidOverride` enforcement
- **Enforce constraints** — 4 types: `minHookProfile`, `requiredPlugins`, `forbidOverride`, `requiredAgents`
- **Lock file** (`.softspark-toolkit.lock.json`) — pins resolved base config versions for reproducible installs across team; generated on `install --local`, updated on `update --local`
- **Audit trail** — extends metadata recorded in `state.json` and `.softspark-toolkit-extends.json`
- **Offline fallback** — uses cached configs from `~/.softspark/ai-toolkit/config-cache/` when registry unavailable
- **Cycle detection** — max 5-level extends chain with circular reference detection
- **Install integration** — `install --local` and `update --local` auto-detect `.softspark-toolkit.json`, resolve extends, merge, validate, inject rules + constitution amendments into generated files
- **New CLI flags** — `--config <path>` (explicit config file), `--refresh-base` (force re-fetch)
- **JSON Schema** — `scripts/schemas/ai-toolkit-config.schema.json` for editor autocompletion
- **Enterprise config guide** — `kb/reference/enterprise-config-guide.md` comprehensive documentation
- **52 new tests** — resolver (7), merger (13), CLI (23), install integration (9)

### Changed
- **`manifest.json`** — added `config_inheritance` section with schema references and v1 field list

---

## v1.7.0 — Offline-First SLM Compilation (2026-04-11)

### Added
- **`compile-slm` command** — compiles full toolkit (20K+ tokens) into a minimal system prompt for Small Language Models (2K-16K tokens). Supports 4 compression levels (ultra-light, light, standard, extended), 4 output formats (raw, ollama, json-string, aider), persona-aware scoring, and language-aware rule filtering. `scripts/compile_slm.py`
- **`offline-slm` profile** — `manifest.json` profile for offline/air-gapped installs
- **Post-compilation validator** — checks constitution presence, budget compliance, guard hooks, output sanity
- **Integration guides** — step-by-step setup for Ollama, LM Studio, Aider, Continue.dev printed after compilation
- **61 tests** for compile-slm (token counter, parser, compression, packer, emitter, formats, CLI, determinism, budget compliance, validator, guides)

### Fixed
- **Skill counts** — synced stale count 91 → 92 across README.md (3 locations) and manifest.json
- **KB frontmatter validation** — `kb/history/` excluded from category-dir match (archived plans keep original category)

---

## v1.6.1 — IDE Rule Format Compliance Audit (2026-04-10)

### Fixed
- **Cline rules path** — changed `.cline/rules/` to `.clinerules/` directory per official Cline 3.7+ docs. Old path was silently ignored by Cline
- **Augment frontmatter type** — changed `auto_attached` to `agent_requested` per official Augment docs
- **Aider config** — added `CONVENTIONS.md` to `read:` list in `.aider.conf.yml` so Aider auto-loads the conventions we generate

### Changed
- **`add-rule` help text** — now lists all supported editors (was missing Augment, Roo, Aider, Antigravity)
- Legacy `.clinerules` single-file is auto-migrated to `.clinerules/` directory on next install

---

## v1.6.0 — IDE Language Rules Propagation, Planning Docs, Cloud Security Pack (2026-04-10)

### Added
- **Language rules propagation to all IDE editors** — shared `dir_rules_shared.py` module now injects language-specific and registered rules into Cursor, Windsurf, Cline, Roo Code, Augment, Antigravity, and Copilot generators. All platforms receive identical rule content from a single source of truth.
- **Enterprise Config Inheritance Plan** — planning doc (`kb/planning/enterprise-config-inheritance-plan.md`) for hierarchical config system
- **Offline SLM Profile Plan** — planning doc (`kb/planning/offline-slm-profile-plan.md`) for offline small language model profiles
- **Cloud Security Pack Plan** — planning doc (`kb/planning/cloud-security-pack-plan.md`) for multi-cloud audit (GCP/AWS/Azure)
- **193 new generator tests** — language rules propagation, content verification, cross-platform parity

### Changed
- **Documentation standards** — added `planning` as a valid KB category in `validate.py`, `documenter` agent, `/docs` and `/documentation-standards` skills
- **Maintenance SOP** — updated to reflect language rules propagation workflow

---

## v1.5.1 — Security Hardening: Script Injection, XSS, Private Data Leak (2026-04-10)

### Fixed
- **`action.yml` script injection** — replaced `${{ inputs.command }}` direct interpolation with `env:` variable to prevent GitHub Actions script injection (OWASP A03)
- **`visual-server.cjs` stored XSS** — extracted inline script to `poll.js`, added `Content-Security-Policy: script-src 'self'` header to block injected scripts in PRD visual preview
- **`strip_private.py` regex** — changed `[^<]*` to `.*?` with `re.DOTALL` flag to correctly handle multi-line `<private>` blocks and inner angle brackets (was leaking private data in edge cases)

---

## v1.5.0 — HIPAA Scanner: Deterministic Script, CI Integration, Self-Exclusion (2026-04-10)

### Added
- **`scripts/hipaa_scan.py`** — deterministic Python scanner (stdlib-only) for `/hipaa-validate`. Replaces LLM-driven regex execution with a reproducible script. 8 check categories, context gate, `.hipaaignore` support, `.hipaa-config` BAA vendor list, deduplication, structured output.
- **`--output json` flag** for `/hipaa-validate` — structured JSON output for CI/CD pipeline integration. Exit code 1 on HIGH findings, 0 otherwise.
- **Self-exclusion** — scanner automatically excludes its own skill directory to prevent flagging its own regex definitions.
- **`.hipaaignore`** — project-level exclusion file (gitignore syntax) for suppressing known false positives.
- **IDE/AI config file exclusions** — `.roomodes`, `.cursorrules`, `.windsurfrules`, `llms.txt`, `llms-full.txt`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, `COPILOT.md` automatically skipped (contain pattern examples, not source code).

### Changed
- **`/hipaa-validate` frontmatter** — added `user-invocable: true`, `context: fork`, `agent: security-auditor`, `Bash` in `allowed-tools`.
- **`/hipaa-validate` workflow** — pivoted from "manually execute regex patterns" to "run script, interpret results, suggest specific fixes."
- **Documentation alignment** — updated hipaa-validate descriptions in README.md, ARCHITECTURE.md, skills-catalog.md, llms-full.txt to include all 8 check categories (was missing "temp file exposure" and "missing BAA references").
- Skill count: 91 → 92 in package.json description.

---

## v1.4.2 — --local Scoping Fix, Leading Blank Lines Fix (2026-04-09)

### Fixed
- `--local` now runs only project-local install (no global re-install). Global install runs separately without `--local`.
- Fixed leading blank lines in generated files (copilot-instructions.md, etc.) caused by `inject_section` and `inject_with_rules`.
- Context-aware "Next steps" message (local vs global).

### Changed
- Updated KB docs: global-install-model.md, maintenance-sop.md to reflect `--local` scoping change.

---

## v1.4.1 — Documentation Fix: --local Behavior (2026-04-09)

### Fixed
- README Per-Project Setup, Quick Start, and CLI table now correctly state that `--local` installs Claude Code only by default, with `--editors` flag for other tools.

---

## v1.4.0 — Full Platform Parity: 11 Editors, Directory-Based Rules, --editors Flag (2026-04-09)

### Added
- **Google Antigravity support** — new editor integration with `.agent/rules/` (6 rule files) and `.agent/workflows/` (13 workflow templates with YAML frontmatter). Full agent/skill catalog parity with other platforms.
- **Directory-based rules for all editors** — every platform now gets modern directory-based configs in addition to legacy single-file formats:
  - Cursor: `.cursor/rules/*.mdc` with YAML frontmatter (`alwaysApply`, `globs`, `description`)
  - Windsurf: `.windsurf/rules/*.md`
  - Cline: `.cline/rules/*.md`
  - Roo Code: `.roo/rules/*.md` (shared rules for all modes)
  - Augment: `.augment/rules/ai-toolkit-*.md` with `auto_attached` globs per file type
  - Aider: `CONVENTIONS.md` (auto-loaded as read-only context)
- **`--editors` flag** for `install --local` — selective editor installation:
  - `--editors all` — install all 8 editors
  - `--editors cursor,aider` — install only selected
  - (no flag) — auto-detect from existing project files
  - `update --local` auto-detects editors from existing configs
- **`--lang` flag** — explicit language selection for rules (`--lang typescript`, `--lang go,python`) with aliases (`go`→`golang`, `c++`→`cpp`, `cs`→`csharp`)
- **Two-phase language detection** — marker files (package.json, go.mod, etc.) + source file extension scanning (.py, .ts, .go, etc.)
- **Shared rule content module** (`dir_rules_shared.py`) — all platforms get identical agent/skill catalog, guidelines, and rules from a single source of truth
- **7 new CLI commands**: `cursor-mdc`, `windsurf-dir-rules`, `cline-dir-rules`, `roo-dir-rules`, `augment-dir-rules`, `conventions-md`, `antigravity-rules`
- **71 generator tests** — file existence, content verification, user file preservation, idempotency, stale cleanup, cross-platform parity check

### Changed
- `install --local` now installs only Claude Code configs by default (no editor bloat); editors require `--editors` flag or auto-detect from existing files
- All directory-based generators use `ai-toolkit-` prefix to prevent overwriting user files
- Total test count: 377 → 408

---

## v1.3.15 — Quality Guardrails: Anti-Rationalization, Confidence Scoring, Verification Checklists (2026-04-08)

### Added
- **Anti-rationalization tables** — 15 core skills now include `## Common Rationalizations` sections with domain-specific excuse/rebuttal tables that prevent agent drift and shortcut-taking. Inspired by [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills).
- **Confidence scoring** (`/review`) — review findings now include per-issue confidence scores (1-10) and severity classification (critical/major/minor/nit) with a calibration guide.
- **LLM-as-Judge self-evaluation** (`/review`) — structured self-check after review: blind spot detection, anchoring bias check, and confidence calibration.
- **Agent verification checklists** — 10 key agents (`code-reviewer`, `test-engineer`, `security-auditor`, `debugger`, `backend-specialist`, `frontend-specialist`, `database-architect`, `performance-optimizer`, `devops-implementer`, `documenter`) now include `## Verification Checklist` exit criteria.
- **Skill reference routing** — 7 core skills (`/review`, `/debug`, `/plan`, `/refactor`, `/tdd`, `/docs`, `/analyze`) include `## Related Skills` sections for follow-up discoverability.
- **Intent Capture Interview** (`/onboard`) — Step 0 interview phase with 5 targeted questions to capture undocumented project intent before setup.

---

## v1.3.14 — CVE Scanner + Open Contributions (2026-04-08)

### Added
- **`/cve-scan` skill** — auto-detect project ecosystems (npm, pip, composer, cargo, go, ruby, dart) and scan dependencies for known CVEs using native audit tools. Includes `cve_scan.py` scanner script with parsers for npm and pip-audit, unified severity report, `--fix` and `--json` modes.
- **CVE scan in security-auditor agent** — `/cve-scan` is now a mandatory first step in the OWASP A06 (Vulnerable Components) checklist.
- **CVE scan in `/workflow security-audit`** — security-auditor agent runs CVE scan as part of the parallel audit phase.
- **`security-audit` CI job** — `audit_skills.py --ci` now runs in GitHub Actions pipeline.
- **`CODE_OF_CONDUCT.md` in CI** — added to required files check.
- **`.github/CODEOWNERS`** — auto-assigns maintainer for review.
- **`.github/FUNDING.yml`** — GitHub Sponsors configuration.
- **GitHub Security Advisories** — added CVE/advisory procedure to `SECURITY.md`.
- **Open contribution workflow** — full `CONTRIBUTING.md` rewrite (fork, branch naming, commit conventions, CI requirements), PR checklist template, blank issues enabled.

### Removed
- **`close-prs.yml`** — removed auto-close workflow to accept external PRs.

### Fixed
- **Copyright** — `LICENSE` updated from `2024-present` to `2024-2026`.
- **`SECURITY.md`** — removed duplicate Scope section.

---

## v1.3.13 — CLI --version flag (2026-04-08)

### Added
- **`--version` / `-v` / `version` CLI flag** — prints clean semver string and exits 0 (previously fell through to "Unknown command" with exit 1).
- **3 new CLI tests** for `--version`, `-v`, and `version` subcommand.

---

## v1.3.12 — Cross-platform notifications + version check fix (2026-04-08)

### Fixed
- **Version check**: `ai-toolkit status` and session-start hook now read installed version from `state.json` instead of `package.json`, fixing false "up to date" when npm package was upgraded but `ai-toolkit update` not yet run.
- **Version check**: `status` forces a fresh npm check (no 24h cache) so user always sees real state.
- **Session-start hook**: `TOOLKIT_DIR` resolved via `npm root -g` instead of broken `../../` relative path from `~/.softspark/ai-toolkit/hooks/`.

### Changed
- **Notification hook**: replaced inline macOS-only `osascript` with cross-platform `notify-waiting.sh` script (macOS/Linux/Windows WSL).
- **Update notification**: session-start hook now shows desktop notification (macOS/Linux/Windows) when a new version is available.

---

## v1.3.11 — Proactive Context Checkpointing + Augment CLI (2026-04-08)

### Added
- **Constitution Art. I §5: Proactive Context Checkpointing** — agents must checkpoint `.claude/session-context.md` during multi-step tasks (objective, completed/pending steps, files modified, key decisions).
- **`augment-rules` CLI command** — wired `generate_augment.py` into `bin/ai-toolkit.js` GENERATORS + COMMANDS + `generate-all`. Generates `.augment/rules/ai-toolkit.md`.
- **Augment in Platform Support** — added to README table with project scope.

### Changed
- **`save-session.sh`** — enriched with git branch, dirty count, diff stat, and agent-written checkpoint preservation.
- **Language rules count** — corrected 70→68 in README.md (13 dirs × 5 + 3 standalone).
- **Secondary docs** — removed hardcoded rule counts from `language-rules.md`, `architecture-overview.md`, `competitive-features-implementation.md`; reference README for canonical count.
- **README architecture tree** — added missing `track-usage.sh`.

---

## v1.3.10 — Patch (2026-04-07)

### Fixed
- **Version cache**: `install` and `update` now clear `~/.softspark/ai-toolkit/version-check.json` so `status` shows correct "Latest" immediately after upgrade.

---

## v1.3.9 — Single Source of Truth for Counts (2026-04-07)

### Changed
- **Counts policy**: Hardcoded skill/agent/hook/test counts removed from all secondary docs. Only README.md, manifest.json, and package.json contain counts. Rule: `kb/best-practices/no-hardcoded-counts.md`.
- **47 new tests** (327 → 374): MCP manager, language auto-detect, install state, version check, new hooks, orphan cleanup.

### Fixed
- manifest.json version synced (was 1.0.0)
- plugin.json version synced (was 1.2.1)
- agents-catalog.md version aligned
- ARCHITECTURE.md hook event multipliers corrected
- Generator scripts no longer embed counts

---

## v1.3.8 — Language Rules as References (2026-04-07)

### Changed
- **Language rules injection**: Instead of inlining full rule content (~705 lines), `install --local` now injects lightweight reference pointers (~12 lines) with absolute paths to rule files. Claude reads them on demand via Read tool, keeping CLAUDE.md compact.
- **plugin.json**: Version synced from stale 1.2.1 to 1.3.8.

---

## v1.3.7 — Update Notifications (2026-04-07)

### Added
- **Update notifications**: `session-start.sh` hook checks npm for newer versions (cached 24h, non-blocking). `ai-toolkit status` shows installed vs latest version with upgrade command.

---

## v1.3.6 — Patch (2026-04-07)

### Fixed
- **Tests updated**: All hook tests now pass stdin JSON instead of env vars (matching hook changes from v1.3.5). 327/327 tests pass.

---

## v1.3.5 — Patch (2026-04-07)

### Fixed
- **Stats not counting**: `track-usage.sh` and `user-prompt-submit.sh` now read prompt from stdin JSON (`.prompt` field) instead of non-existent `CLAUDE_USER_PROMPT` env var. Skill invocations are now properly tracked in `~/.softspark/ai-toolkit/stats.json`.

---

## v1.3.4 — Patch (2026-04-07)

### Fixed
- **skills-catalog.md**: Added 6 missing language pattern skills (rust, java, csharp, kotlin, swift, ruby) to Development section (10→16). Total now correctly sums to 90.

---

## v1.3.3 — Patch (2026-04-07)

### Fixed
- **manifest.json missing from npm package**: Added `manifest.json` to `package.json` `files` array. Without it, `--auto-detect` and `--modules` could not read module definitions from installed package.

---

## v1.3.2 — Patch (2026-04-07)

### Fixed
- **Orphaned symlinks**: `install` and `update` now auto-clean broken agent/skill symlinks when components are removed or merged. Previously required manual `doctor --fix`.
- **`--auto-detect` without `--local`**: Now auto-adds `--local` with warning instead of scanning `$HOME` for language markers.
- **Session hooks concurrency**: `session-context.sh` writes per-session file (`${SESSION_ID}.json`) instead of single `current-context.json`. `pre-compact-save.sh` includes session ID in filename to avoid collisions.
- **Language rules injection**: `install --local` now actually injects detected language rules into project `.claude/CLAUDE.md` via `<!-- TOOLKIT:language-rules -->` markers.
- **`--local` implies `--auto-detect`**: No need to pass both flags — `install --local` automatically detects project language and installs matching rules.

---

## v1.3.0 — Competitive Features Release (2026-04-07)

### Added
- **Language Rules System**: 70 language-specific coding rules across 13 languages (TypeScript, Python, Go, Rust, Java, Kotlin, Swift, Dart, C#, PHP, C++, Ruby) + 5 common rules. 5 categories per language: coding-style, testing, patterns, frameworks, security.
- **MCP Templates**: 25 ready-to-use MCP server configuration templates (GitHub, PostgreSQL, Slack, Sentry, Context7, etc.) with CLI management (`ai-toolkit mcp add/list/show/remove`).
- **Extension API**: `inject-hook` / `remove-hook` commands for external tools to inject hooks into settings.json with unique `_source` tags. Parallels existing `inject-rule` / `remove-rule`.
- **Manifest-Driven Install**: Module-level install granularity (`--modules`), language auto-detection (`--auto-detect`), install state tracking (`~/.softspark/ai-toolkit/state.json`), `status` and `update` commands.
- **6 new hooks**: `guard-config.sh` (config file protection), `mcp-health.sh` (MCP server health check), `governance-capture.sh` (security audit logging), `commit-quality.sh` (conventional commits advisory), `session-context.sh` (environment snapshot), `pre-compact-save.sh` (pre-compaction backup).
- **`/council` skill**: 4-perspective decision evaluation (Advocate, Critic, Pragmatist, User-Proxy) for architectural decisions.
- **`/introspect` skill**: Agent self-debugging with 7 failure pattern classification and recovery actions.
- **`brand-voice` knowledge skill**: Anti-trope list preventing generic LLM rhetoric, auto-loaded when writing documentation.
- **KB reference docs**: extension-api.md, language-rules.md, mcp-templates.md, manifest-install.md.

### Changed
- Agent count: 47 → 44 (merged 3 overlapping pairs: rag-engineer into ai-engineer, research-synthesizer into technical-researcher, mcp-expert + mcp-server-architect into mcp-specialist)
- Hook count: 14 → 20 global hooks across 12 lifecycle events
- Skill count: 87 → 90 (28 task + 30 hybrid + 32 knowledge)
- Updated hooks-catalog.md, skills-catalog.md with new entries

---

## [1.2.1] - 2026-04-03

### Changed
- **README.md** — added full documentation for all v1.2.0 features:
  - `/persona` runtime switching with usage examples
  - `audit_skills.py` CI pipeline integration with `--json` and `--ci` flags
  - Skill Security Auditing section (severity levels, detection patterns)
  - Persona Presets section (table with focus areas and key skills per role)
  - Smart compaction description in hooks table
  - Fixed section numbering (was duplicated at 4, skipped 10)
- **CLAUDE.md** — added CRITICAL note: documentation/count accuracy is non-negotiable, must run validate + audit before every commit
- **skills-catalog.md** — fixed stale frontmatter (was 85 skills/v1.0.0, now 87 skills/v1.2.1)
- Version bump: 1.2.0 → 1.2.1 (package.json, plugin.json)

[1.2.1]: https://github.com/softspark/ai-toolkit/releases/tag/v1.2.1

---

## [1.2.0] - 2026-04-03

### Added
- **`/skill-audit` skill** — security scanner for skills and agents: detects dangerous code patterns (`eval`, `exec`, `os.system`), hardcoded secrets (AWS keys, GitHub PATs, private keys), overly permissive `allowed-tools`, and missing safety constraints. Supports `--fix` for auto-remediation of safe issues. CI-ready (non-zero exit on HIGH findings).
- **Persona presets** (`--persona` flag) — 4 engineering personas: `backend-lead`, `frontend-lead`, `devops-eng`, `junior-dev`. Each injects role-specific communication style, preferred skills, and code review priorities into CLAUDE.md. Usage: `ai-toolkit install --persona backend-lead`.
- **`/persona` runtime switching** — new hybrid skill to switch persona at runtime without re-install. Usage: `/persona backend-lead`, `/persona --list`, `/persona --clear`. Session-scoped.
- **Augment editor support** — `scripts/generate_augment.py` generates `.augment/rules/ai-toolkit.md` with proper frontmatter (`type: always_apply`). Registered in global install.
- **`scripts/audit_skills.py`** — deterministic Python scanner for CI pipelines. Scans skills/agents for dangerous patterns, secrets, permission issues. JSON output (`--json`), non-zero exit on HIGH (`--ci`). Found 4 real HIGH findings in our own toolkit.

### Changed
- **Smart compaction** (`pre-compact.sh`) — enhanced with prioritized context preservation: instincts (with confidence scores) > session context > git state (branch, dirty files, last commit) > key decisions. Replaces flat output with structured sections.
- Editor count: 8 → 9 (added Augment)
- Skill count: 85 → 87 (added `skill-audit`, `persona`)
- Task skill count: 27 → 28 (`skill-audit`)
- Hybrid skill count: 27 → 28 (`persona`)

[1.2.0]: https://github.com/softspark/ai-toolkit/releases/tag/v1.2.0

---

## [1.1.0] - 2026-04-02

### Added
- **Agent Teams auto-enabled** — `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1` is now automatically set in `~/.claude/settings.json` via `env` field during `install` / `update`. No manual `export` needed.
- 2 new install tests: env var injection + user env var preservation

### Fixed
- README test badge count: 308 → 310

[1.1.0]: https://github.com/softspark/ai-toolkit/releases/tag/v1.1.0

---

## [1.0.0] - 2026-04-02

### Added
- **85 skills** across task, hybrid, and knowledge categories
  - 27 task skills including `hook-creator`, `command-creator`, `agent-creator`, `plugin-creator`, and `/repeat` (Ralph Wiggum autonomous loop)
  - 27 hybrid skills (including PRD pipeline, TDD, design-an-interface, architecture-audit, QA session, `/subagent-development` with 2-stage review, `/mem-search`)
  - 31 knowledge skills (including 6 language-specific: Rust, Java, C#, Kotlin, Swift, Ruby; plus `verification-before-completion`)
- **47 specialized agents** across architecture, development, security, infrastructure, research, AI/ML, orchestration, and operations domains
- **15 global hook entries** including `UserPromptSubmit`, `PostToolUse`, `SubagentStart`, `SubagentStop`, `PreCompact`, `SessionEnd`, `track-usage.sh`, and `guard-path.sh`
- **5 skill-scoped hooks** for commit, test, deploy, migrate, and rollback workflows
- **Output style `Golden Rules`** — enforces critical rules at system prompt level (search-first, tool discipline, path safety, git conventions, language match, minimal changes)
- **`depends-on:` frontmatter field** for skill dependency declaration with validation and metrics
- **`ai-toolkit stats`** command with local usage tracking via `UserPromptSubmit` hook
- **`guard-path.sh` PreToolUse hook** — blocks file operations with wrong-user home directory paths (prevents path hallucination)
- **11 plugin packs** — 4 domain + 6 language-specific (Rust, Java, C#, Kotlin, Swift, Ruby) + memory-pack (SQLite-based persistent memory with FTS5 search)
- **`ai-toolkit plugin` CLI** — install, remove, list, and status for plugin packs (`plugin install <name>`, `plugin install --all`, `plugin remove`, `plugin list`, `plugin status`)
- **`ai-toolkit benchmark --my-config`** — compare installed config vs toolkit defaults vs ecosystem
- **`ai-toolkit create skill --template=TYPE`** — 5 templates: linter, reviewer, generator, workflow, knowledge
- **`ai-toolkit sync`** — config portability via GitHub Gist (`--export`, `--push`, `--pull`, `--import`)
- **Reusable GitHub Action** (`action.yml`) for CI validation
- `ai-toolkit doctor` / `doctor --fix` — install health, auto-repair broken symlinks, hooks, artifacts
- `ai-toolkit eject` — standalone copy, no toolkit dependency
- `benchmark-ecosystem` CLI command plus `scripts/benchmark-ecosystem.sh`
- `scripts/harvest-ecosystem.sh` plus machine-readable benchmark artifacts in `benchmarks/`
- Plugin manifest support in `app/.claude-plugin/plugin.json`
- Cross-tool generated artifacts for Claude, Cursor, Windsurf, Copilot, Gemini, Cline, Roo Code, Aider, and llms indexes
- **Roo Code support** — `ai-toolkit roo-modes` and `generate-roo-modes.sh`
- **Aider support** — `ai-toolkit aider-conf` and `generate-aider-conf.sh`
- **Git hooks safety fallback** — pre-commit hook for non-Claude editors
- **MCP defaults** — `app/mcp-defaults.json` template for `settings.local.json`
- **Install profiles** (`--profile minimal|standard|strict`)
- **`npx @softspark/ai-toolkit install`** — zero-friction trial without global install
- `--dry-run` flag as alias for `--list` in install/update
- MIT license — full open source, use/modify/distribute freely
- Global install into `~/.claude/` with merge-friendly propagation; hooks merged into `settings.json`, scripts copied into `~/.softspark/ai-toolkit/hooks/`
- Idempotent generators with `<!-- TOOLKIT:ai-toolkit START/END -->` markers
- CI: auto-regenerate `AGENTS.md` and `llms.txt` on push to main; publish on tags
- **DRY refactoring**: `scripts/_common.py` shared library for all generators and CLI scripts; `app/hooks/_profile-check.sh` for 9 hooks; CLI uses data-driven `GENERATORS` map
- All hooks standardized to `#!/usr/bin/env bash` shebang
- 310 tests across 16 test files
- **Iron Law enforcement** in TDD, debugging, and verification skills — anti-rationalization tables prevent agents from skipping test-first, root-cause analysis, or claiming completion without evidence
- **`/subagent-development`** — 2-stage review workflow: dispatch implementer → spec compliance review → code quality review per task, with 4-status protocol (DONE, DONE_WITH_CONCERNS, NEEDS_CONTEXT, BLOCKED) and prompt templates
- **`/repeat`** — Ralph Wiggum autonomous loop pattern with safety controls: max iterations (default 5), circuit breaker (3 consecutive failures → halt), min interval (1 minute), exit detection, stats logging
- **`verification-before-completion`** — knowledge skill enforcing evidence-before-claims protocol: agents must run verification commands and read output before asserting success
- **Visual companion** for `/write-a-prd` and `/design-an-interface` — ephemeral local HTTP server renders mockups, diagrams, and comparisons in browser during brainstorming
- **Memory plugin pack** (`app/plugins/memory-pack/`) — SQLite-based persistent memory across sessions with FTS5 full-text search, PostToolUse observation capture, Stop session summary, `<private>` tag privacy controls, and progressive disclosure (summary → details → full)
- **`validate.py --strict`** — CI-grade validation treating warnings as errors, plus content quality checks (name=directory, non-empty body)
- **`doctor.py` stale rules detection** (Check 8) — detects rules in CLAUDE.md whose source files no longer exist in `~/.softspark/ai-toolkit/rules/`
- **Reasoning engine template** (`app/skills/skill-creator/templates/reasoning-engine/`) — generic Python stdlib search for domain skills with >50 categorized items, anti-pattern filtering, JSON stdout
- **Dashboard template** (`app/skills/skill-creator/templates/dashboard/index.html`) — single-file HTML dashboard parsing `stats.json` with skill usage charts
- **Anti-pattern registry format** documented at `kb/reference/anti-pattern-registry-format.md` — structured JSON schema with severity, auto-fixability, and conflict rules
- **Hierarchical override pattern** documented at `kb/reference/hierarchical-override-pattern.md` — SKILL.md + reference/*.md convention with explicit override semantics
- **Constitution Article I, Section 4** — Autonomous Loop Limits (max 5 iterations, circuit breaker, min interval, mandatory logging)
- **Python type hints and docstrings** on all skill scripts + merge-hooks.py — `from __future__ import annotations`, Google-style docstrings
- **CLI refactored** to data-driven dispatch — 170-line switch/case replaced by 14-line dispatch block
- **All scripts migrated from Bash to Python** — 51 Python scripts (stdlib-only, zero pip dependencies), hooks remain in Bash for startup speed. Shared library `scripts/_common.py` replaces `_generate-common.sh` + `inject-section.sh` + `inject-rule.sh`
- **`scripts/check_deps.py`** — dependency checker detects OS (macOS/Ubuntu/Fedora/Arch/Alpine/WSL), checks python3/git/node/sqlite3/bats, outputs ready-to-copy install commands. Integrated into `install.py` (blocks on missing deps) and `doctor.py` (enhanced environment check)

[1.0.0]: https://github.com/softspark/ai-toolkit/releases/tag/v1.0.0
