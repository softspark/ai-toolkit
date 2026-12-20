---
title: "SOP: Project Guard Rules"
category: procedures
service: ai-toolkit
tags: [hooks, guards, permissions, policy, deploy, secrets, git]
version: "1.1.0"
created: "2026-12-20"
last_updated: "2026-12-20"
description: "How to give one project its own deny and ask rules in .claude/guards.json: schema, matching, behaviour without a person at the prompt, validation, and what the rules cannot see."
---

# SOP: Project Guard Rules

A sentence in `AGENTS.md` is advice; an agent can break it. A rule that must
always hold belongs in a hook. `.claude/guards.json` lets a project add such
rules to the two guards it already has:

| Guard | Reads | Checks |
|---|---|---|
| `guard-destructive.sh` | `command` and `path` rules | Shell commands, and the files they write |
| `guard-path.sh` | `path` rules | File tools that write (Edit, Write, NotebookEdit, `mcp__filesystem__*`) |

Without the file both guards behave as before. Rules only add limits: a command
the built-in checks block stays blocked.

## 1. Write the file

Create `.claude/guards.json` in the project root:

```json
{
  "version": 1,
  "rules": [
    {
      "id": "push-main",
      "command": "git push",
      "branch": "main",
      "decision": "ask",
      "message": "Push to main only when the user asked for it in this turn."
    },
    {
      "id": "deploy-worktree",
      "command": "make deploy",
      "checkout": "worktree",
      "decision": "deny",
      "message": "Deploy from the main checkout, never from a git worktree."
    },
    {
      "id": "production-secrets",
      "path": "deploy/*.secrets",
      "decision": "deny",
      "message": "Only the owner edits production secrets."
    }
  ]
}
```

A complete example is `tests/fixtures/guards/play-reserve.json` in the
[ai-toolkit repository](https://github.com/softspark/ai-toolkit/tree/main/tests/fixtures/guards).

### Schema

| Key | Required | Meaning |
|---|---|---|
| `id` | yes | Unique name, shown with the decision |
| `decision` | yes | `deny` blocks; `ask` shows a permission prompt |
| `message` | yes | Sentence shown to the user and to the agent |
| `command` | one of the two | Command pattern, see below |
| `path` | one of the two | Path pattern relative to the project root |
| `branch` | no, `command` only | For `git push`, the branch written on the remote. For any other command, the branch checked out where it runs |
| `checkout` | no, `command` only | `main` or `worktree`: the kind of git checkout the command runs in |
| `host` | no, `command` only | The command must run on this host through `ssh`. Compared with `user@host` and `host` |
| `contains` | no, `command` only | Regular expression, case-insensitive, searched in the arguments and in what the command reads on stdin |

All conditions of a rule must hold. When several rules match, `deny` wins.
Unknown or repeated keys, a missing message or a bad value make the whole file
invalid.

**Which branch counts.** A branch switch earlier in the same command line counts
only when the later command cannot run without it: `git switch feat/x && git
commit`, or a script under `set -e`. After `;`, a newline or `||` the switch may
have failed, so the old and the new branch both count. Join the two with `&&`.
A push without a refspec is followed through `remote.<name>.push`,
`remote.<name>.mirror`, `push.default` and the branch's remote and upstream
settings.

**Unknown counts as matched.** When git fails in the repository (timeout, unsafe
owner) or the branch cannot be told, `branch` and `checkout` hold, so the rule
applies. A `cd` into a directory that does not exist leaves the command where it
was, as in the shell.

### Command patterns

`"make release*"` is a program followed by arguments, each with `*`, `?` and
`[...]` wildcards.

- The first word is the program name. With a `/` in it (`deploy/run.py`) it is a
  script path, matched whether the script is started directly or through an
  interpreter, from any directory.
- The other words must appear among the arguments in that order; other arguments
  may stand between them. `make qa-all` matches `make -j4 build qa-all`.
- The word after `git` must be the subcommand.

The guard reads the command line the way a shell does, so a pattern also matches
behind `&&`, `;`, a pipe, a subshell, `cd dir &&`, `make -C dir`, `git -C dir`,
`VAR=1`, `env`, `sudo`, `timeout`, `xargs`, `bash -c`, `eval`, a git alias,
`$(...)`, `ssh host '...'` and `docker exec`. The same words as data (a commit
message, a `grep` pattern, an `echo`, a quoted here-document) do not match.

### Path patterns

`*` stays inside one directory, `**` crosses directories. Letter case is
ignored and symlinks are followed. Reading a protected file stays allowed. In
shell commands the guard sees redirections, `tee`, `cp`, `mv`, `rm`, `sed -i`,
`dd`, `curl -o`, `wget -O`, `git checkout` and similar writers.

## 2. Validate it

```bash
python3 ~/.softspark/ai-toolkit/hooks/_project-guards.py --check .claude/guards.json
```

Exit 0 means valid; exit 1 lists every problem. An invalid file does not
silently switch the rules off: shell commands and file edits in the project are
blocked with the same list until it is fixed. Editing the rule file itself with
the file tools stays allowed for that purpose.

## 3. Make sure every checkout has it

Rules are read from the checkout the command runs in, so the file must be
committed. Many projects ignore `.claude/`; a file inside an ignored directory
cannot be re-included, so ignore its content instead:

```gitignore
/.claude/*
!/.claude/guards.json
```

A worktree on a branch from before the file was added has no rules until that
branch gets the commit.

The lookup starts in the session's directory, the directory each command runs
in, the directory of a script started by path and the directory of each written
file, and goes up to the git root. All files found on the way apply, so a
session outside the project is checked when it reaches into it. `~/.claude/guards.json` is never read.

## 4. Protect the rules themselves

An agent that may edit the file can remove a rule. To prevent that, add:

```json
{
  "id": "guard-rules",
  "path": ".claude/guards.json",
  "decision": "ask",
  "message": "Guard rules change only with the owner's go."
}
```

## When nobody can answer

`ask` needs a person. It shows a prompt only in an interactive Claude Code
session and is a `deny` everywhere else, so nothing waits for an answer:

- `claude -p`, the Agent SDK and Dispatch sessions, CI, and `dontAsk` mode;
- injected skill commands (`PreSkillShellCommand`);
- other editors that run these guards (Codex, Gemini, Augment, Devin, opencode).

A session that does not state that a person attends it
(`CLAUDE_CODE_SESSION_ATTENDED=1`) also counts as non-interactive. A `deny` cannot be
lifted from the conversation: the owner runs the command, or changes the rule.

A command on a remote host is checked without knowing the branch or checkout
there. `branch` and `checkout` then count as matched, unless the command itself
names the branch.

## What the rules cannot see

The guard stops ordinary mistakes; it is not a sandbox, and a command written to
get past it will. It reads the command line and does not run anything. It
misses:

- what a script or Makefile target does inside (`./ship.sh` that calls
  `make deploy`), so give wrappers their own rule;
- code passed to an interpreter (`python3 -c "..."`) or downloaded and run;
- names it cannot know before the command runs: output of most `$(...)`,
  variables set elsewhere, words from `read`, and brace lists (`make {a,b}`).
  In `git push origin "$(...)"` the output is taken to be the current branch;
- values built with `${x/a/b}`, `${x:1:2}`, `${x^^}`, `${!x}` or arithmetic, and
  `printf` number and width formats. `${x#a}`, `${x%a}` and `${x:-a}` are read;
- a branch moved without `git switch` or `git checkout` (`git branch -M main`,
  `git symbolic-ref`), and push settings given inline (`git -c remote.x.push=…`);
- a `cd` whose directory an unseen program creates in the same command line; the
  guard then assumes the old directory, so run the `cd` in a later call;
- from a session outside the project, a path it cannot read in the command text,
  such as a brace list or the output of another command;
- SQL inside a file that is already on the remote host (`psql -f fix.sql`);
- other ways to the same result, such as `git merge` next to a `git commit` rule.

Keep server-side protection (branch protection, deploy credentials) for what
must hold against more than a mistake.

## Related

- [Hooks Catalog](../reference/hooks-catalog.md)
- [Pre-Commit Gate](sop-pre-commit.md)
