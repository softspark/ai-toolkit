---
title: "Private Names Check"
category: reference
service: ai-toolkit
tags: [private-names, public-repository, git-hooks, core-hookspath, visibility, exit-codes]
version: "1.0.0"
created: "2026-12-29"
last_updated: "2026-12-29"
description: "How ai-toolkit private-names keeps names of private projects, clients, people and hosts out of public repositories: the shared and the project list, exit codes, hooks next to other hooks and core.hooksPath, and how repository visibility is decided."
---

# Private Names Check

`ai-toolkit private-names` looks for names you listed in the files and commits of
a public repository, and refuses the commit or push that contains one. It ships
with the first release after 6.10.0. Until a machine runs that release and a
repository has the hooks, nothing there is protected by it.

## Setup

```bash
mkdir -p ~/.softspark/ai-toolkit
"${EDITOR:-vi}" ~/.softspark/ai-toolkit/private-names   # one name per line
ai-toolkit private-names install                        # in each public repository
ai-toolkit private-names check                          # all files, now
```

| Command | What it does |
|---|---|
| `private-names check` | Tracked files, and new ones git does not ignore |
| `private-names check --staged` | What the next commit would contain |
| `private-names check --outgoing <remote>` | All files of every commit of `HEAD` the remote does not have |
| `private-names install [dir]` | Adds the check to the pre-commit and pre-push hooks |
| `private-names remove [dir]` | Takes it out again; the lists stay |

## Lists

Two lists are read and joined, in this order:

1. `~/.softspark/ai-toolkit/private-names`, the shared list for all repositories
   of the user. `AI_TOOLKIT_HOME` moves it with the other toolkit data.
2. `.private-names` in the repository root, for names that matter only there. A
   linked worktree without one uses the list of the main checkout.

The project list only adds names. It cannot remove a shared one, and an empty
project list does not switch the shared list off. A name in both lists is reported
once, with its line in the shared list. When either list is unreadable or has an
invalid line, the check stops with exit code 2.

Both lists use the format described in `.private-names.example` of this
repository: one name per line, UTF-8, comments on their own lines starting with
`#`, at least 3 letters or digits. Case and separators do not matter: `acme shop`
also finds `acme-shop` and `AcmeShop`.

Never commit a list. `install` adds `/.private-names` to `.git/info/exclude`.
`ai-toolkit sync` does not export the shared list. `ai-toolkit uninstall` archives
it with the rest of the toolkit data before it deletes the directory.

## Exit codes

| Code | Meaning | Hook | Release gate of this repository |
|---|---|---|---|
| 0 | Checked, no name found | continues | continues |
| 1 | A name was found | blocks | stops with 1 |
| 2 | The check could not run | blocks | stops with 1 |
| 3 | `NOT CHECKED`: no names to look for, or a private repository | continues | stops with 3 |

Code 3 lets a contributor without a list commit and push. It is not a pass: the
output says `NOT CHECKED` and why. Report it that way.

A finding is printed as `file:line` with the line of the list, never with the name.
Change the text, not the list.

## Hooks

`install` works in the directory git really uses, `git rev-parse --git-path hooks`.
That is `.git/hooks`, or the directory of `core.hooksPath`, which a global setting
shares between all repositories. It never changes `core.hooksPath`.

- The check is a block between two `ai-toolkit private-names` markers, right after
  the first line of the hook. The hook that was there runs after it, with the same
  arguments, input and exit code.
- The block acts only where `git config ai-toolkit.privateNames` is `true`, which
  `install` sets in the repository. In a shared directory the other repositories
  notice nothing.
- A hook that is not a shell script, is a symlink, is not executable or has Windows
  line endings is refused: it stays as it is, the reason is printed and the exit
  code is 1. The other hook still gets the check.
- A tool that later rewrites the pre-push hook removes the block. The pre-commit
  hook notices that and asks you to run `install` again. When both hooks are
  rewritten, nothing notices.
- The hooks run the check installed in `~/.softspark/ai-toolkit/scripts/`. Without
  it they use the copy of a checkout of ai-toolkit, and elsewhere say `NOT CHECKED`.

`ai-toolkit install --local` does not turn the check on in other projects. In
ai-toolkit itself it does, unless the hooks directory is shared; it then prints the
command to run.

The fallback pre-commit hook of `install --local` follows the same idea. In front of
a hook of someone else it is a block of its own. Up to 6.10.0 it renamed that hook to
`pre-commit.backup`, and git no longer ran it. The installer now points such a file
out and leaves it alone.

`remove` deletes the blocks from `.git/hooks`. In a shared directory it only turns
the check off for the repository, because others may use the block. `ai-toolkit
uninstall` removes the blocks from the global `core.hooksPath` directory too.

## Visibility

Private names are allowed in a private repository, so the check does not run there.
It decides in this order:

1. `git config ai-toolkit.visibility public` means public, and nobody is asked.
2. For each remote on github.com it asks `gh`. A push looks only at the remote it
   goes to, the other checks at all of them. One public remote makes the
   repository public.
3. When no remote is public and one cannot be asked (another host, no `gh`, no
   access, no remote), `git config ai-toolkit.visibility private` decides.
4. Without that setting the repository is treated as public, and the output says
   `visibility unknown (reason), treated as public`.

`install` records `public` when GitHub says so, which saves the question at each
commit. It never records `private`, because a repository can be made public later.
Before you do that, set `ai-toolkit.visibility` to `public` and check the files. The
history needs its own review: commits the remote already has are not checked again.

## Limits

- Commit messages, branch names, tags, UTF-16 and compressed files are not checked.
- Only listed names are found. An entry written as one lowercase word (`acmeshop`)
  does not find `acme-shop`.
- `git commit --no-verify` and `git push --no-verify` skip the hooks.
