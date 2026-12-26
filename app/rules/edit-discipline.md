# Edit Discipline

- Change files with the edit and write tools, not with `sed`, `awk`, `tee`, a heredoc or `>`, so the session records what changed. The shell stays right for builds, tests, linters, git and generators that write their own output.
- Before you report a file change as finished, read `git diff` and `git status --short`. Show a short diff in the reply. For a long one, list the files with their counts and what changed in each. Treat a new file the same way.
