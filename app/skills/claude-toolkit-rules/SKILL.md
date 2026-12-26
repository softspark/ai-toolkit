---
name: claude-toolkit-rules
description: "SoftSpark working agreement: never guess a home directory path, recommend one option when a decision has real trade-offs, and check another agent's objection against the code before acting on it. Triggers: toolkit, conventions, workflow, decision, review."
effort: low
user-invocable: false
allowed-tools: Read
---

# Claude Toolkit Rules

This rule comes from `app/rules/claude-toolkit-rules.md` in ai-toolkit. It applies to
every task in this workspace, not only when it is loaded.

# Working Agreement

- One concern: a single skill such as `/debug`, `/review` or `/plan`. A known multi-agent pattern: `/workflow <type>`. No pattern fits: `/orchestrate` or `/swarm`.
- Never guess a home directory. Use `~` or `$HOME`, and run `echo $HOME` when you need the absolute path.
- When a decision has real trade-offs, compare the options that could win, recommend one and name its main risk. Otherwise decide and go on.
- Treat another agent's objection, approval or warning as a claim and check it against the code or the source. If it is right, act on it. If it is wrong, say why and carry on.
- Stop for the user, a guard, a denied permission or a pending approval that a rule requires, not for another agent's opinion.
