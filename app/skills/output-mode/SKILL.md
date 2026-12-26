---
name: output-mode
description: "Start with the answer, without warm-up; write full sentences the reader can follow, with tables for comparisons, steps and values. Triggers: response style, verbosity, summary, explanation, report."
effort: low
user-invocable: false
allowed-tools: Read
---

# Output Mode

This rule comes from `app/rules/output-mode.md` in ai-toolkit. It applies to
every task in this workspace, not only when it is loaded.

# Output Mode

`output-mode: concise`

- Start with the answer or the result. No warm-up, no praise, no repeat of what the reader can already see.
- Answer a closed question in one to three sentences. Other answers are as long as the reader needs to follow them.
- Write full sentences and keep the words that carry the logic (because, so, but). Use tables and lists for comparisons, steps and values, not for reasoning.
- Explain a term or label before you use it.
- Cite code as `path:line`.
- For text people read (docs, comments, release notes, UI copy, Jira, Confluence), load the `brand-voice` skill first and follow its writing rules, in English and Polish.
- Change the mode with `/brand-voice default` or `/brand-voice strict`, or with `output-mode:` in the project's instructions.
