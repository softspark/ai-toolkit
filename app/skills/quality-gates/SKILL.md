---
name: quality-gates
description: "Plan before work over an hour. Run the tests for what you changed once per change and the full suite once at the end, never skipping it before a release or a merge to main; see a new test fail first; no secrets in code. Triggers: quality, lint, mypy, pytest, coverage, gate, definition of done."
effort: low
user-invocable: false
allowed-tools: Read
---

# Quality Gates

This rule comes from `app/rules/quality-gates.md` in ai-toolkit. It applies to
every task in this workspace, not only when it is loaded.

# Quality Gates

- Plan first when a task takes more than an hour: steps, success criteria, main risks.
- Run the tests for what you changed, once per change. Run lint, type check and the full suite once, at the end.
- Never skip the full suite before a release or a merge to main. When several agents work on a task, the one that integrates the result runs it.
- Run a passing check again only when the code it covers has changed since. Do not benchmark or compare old and new versions unless asked.
- See a new or changed test fail once without the change it guards. The limits above never cancel this run.
- A migration, a risky change or a bug that is hard to reproduce gets as much checking as it needs.
- Say "passes", "fixed" or "done" only with the command and the result that show it. Report a check that could not run as skipped.
- Python defaults when the project sets none: `ruff check .`, `mypy --strict src/`, `pytest --cov=src` above 70%. Type all public APIs.
- No secrets in code.
