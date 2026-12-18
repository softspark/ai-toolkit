When you combine `--editors` with `--lang` (or auto-detected languages), every configured editor gets the language rules as `ai-toolkit-lang-<lang>` files, in addition to Claude's `CLAUDE.md`. Registered custom rules (`~/.softspark/ai-toolkit/rules/`) reach directory-based editor configs as `ai-toolkit-custom-<name>` files.

Re-running `install --local` is idempotent. It replaces the existing block instead of adding a second one, and writes or removes only the managed `.claude/rules/ai-toolkit-*.md` files.
