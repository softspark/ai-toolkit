Some toolkits put safety rules in documentation only. ai-toolkit enforces its 7-article constitution with hooks, which **block** mass deletion and blind overwrites of uncommitted work.

Hook logic lives in scripts, `app/hooks/*.sh`, instead of inline JSON one-liners, so it is easy to read, debug and extend. Install copies the scripts to `~/.softspark/ai-toolkit/hooks/`, and `~/.claude/settings.json` refers to them there.
