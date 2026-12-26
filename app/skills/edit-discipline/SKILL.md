---
name: edit-discipline
description: "Change files with the edit and write tools, never by rewriting them through bash (sed, awk, tee, heredoc, redirection), and show `git diff` or the list of changed files before reporting a file change as done. Triggers: edit, write, modify, refactor, patch, fix, diff, review changes."
effort: low
user-invocable: false
allowed-tools: Read
---

# Edit Discipline

This rule comes from `app/rules/edit-discipline.md` in ai-toolkit. It applies to
every task in this workspace, not only when it is loaded.

# Edit Discipline

- Change files with the edit and write tools, not with `sed`, `awk`, `tee`, a heredoc or `>`, so the session records what changed. The shell stays right for builds, tests, linters, git and generators that write their own output.
- Before you report a file change as finished, read `git diff` and `git status --short`. Show a short diff in the reply. For a long one, list the files with their counts and what changed in each. Treat a new file the same way.
