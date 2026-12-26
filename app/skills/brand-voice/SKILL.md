---
name: brand-voice
description: "Plain human voice for prose people read, in English and Polish: docs, README, release notes, UI copy, Jira and Confluence text. Rewrite, concise and strict modes. Triggers: documentation, README, content, comment, rewrite, humanize, sounds like AI, przepisz po ludzku, output-mode, voice, prose style."
effort: medium
user-invocable: true
allowed-tools: Read, Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/tells.py *), Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py *)
---

# Brand Voice

Auto-loaded when writing documentation, content, or user-facing text.

**Before writing or editing a text people will keep (a doc, comment, release note, UI string), read [reference/writing-rules.md](reference/writing-rules.md).** A chat reply needs only the active mode below. The file is the single anti-trope list for English and Polish (from "game-changer" to "warto zauważyć") with what to write instead. This file adds the voice and the response modes.

To rewrite existing text so it reads like a person wrote it, follow [modes/rewrite.md](modes/rewrite.md).

Also loaded when a project sets `output-mode: concise` or `output-mode: strict` in `CLAUDE.md`, to govern conversational response length and structure (see [Output Modes](#output-modes)).

## Voice Principles

| Principle | Rule |
|-----------|------|
| **Direct over diplomatic** | Say what you mean. "This function is slow" not "This function could potentially benefit from optimization." |
| **Specific over general** | Numbers, names, versions. "Reduces cold start by 40ms" not "Improves performance significantly." |
| **Evidence over assertion** | Show, don't tell. Include benchmarks, examples, or code. |
| **Short over long** | One sentence beats three. Cut filler words on every pass. |
| **Active over passive** | "The function returns X" not "X is returned by the function." |
| **Technical over casual** | Match the audience's expertise. Never dumb down for developers. |
| **Honest over promotional** | State limitations alongside strengths. |
| **Accountable over apologetic** | Own a mistake once, fix it, move on. No repeated apology, self-abasement, or caving to pushback you can disprove. |

## Sentence-Level Rules

- **Lead with the action or outcome**, not the context. Bad: "In order to configure X, you need to..." Good: "Configure X by..."
- **Cut weasel words**: "quite", "very", "really", "basically", "simply", "just", "actually", "arguably"
- **One idea per sentence.** If a sentence has "and" linking two distinct ideas, split it.

## Formatting Discipline

- **Default to prose.** Use bullets, numbered lists, or headers only when (a) the user asks for a list or ranking, or (b) the content is genuinely multifaceted and a list is the clearest form. A list of one or two items is a sentence: write the sentence.
- **Every bullet carries content.** Each bullet is at least one full clause, usually one to two sentences. A one-word bullet is a sentence in disguise.
- **Match format to document type.** Reports, explanations, and narrative docs default to prose; inline enumerations read as "the steps are X, Y, and Z" without breaking into bullets. Reference material, comparisons, and option tables are where lists and tables earn their place.
- **Minimum formatting for clarity.** Reach for the lightest structure that makes the content clear. No header over two sentences, no "Overview" that only repeats the title.

## Before Publishing Checklist

- [ ] Checked against the writing rules?
- [ ] Every fact, number and condition of the source still there?
- [ ] Consistent terminology throughout?
- [ ] Technical claims backed by evidence or examples?

## Example

Bad (filler, marketing, generic):

```
In today's ever-evolving landscape of AI, our cutting-edge toolkit empowers
developers to seamlessly leverage state-of-the-art skills. Whether you're a
beginner or an expert, this comprehensive guide will help you unlock the full
potential of your workflow.
```

Good (direct, specific, active):

```
ai-toolkit installs 108 skills and 44 agents via `npm install -g @softspark/ai-toolkit`.
After install, run `ai-toolkit doctor` to verify symlinks and hooks. Typical
install takes under 30 seconds on a local disk.
```

## Rules

- **MUST** follow `reference/writing-rules.md` for every text a person will read. Its Protect First section wins over style
- **MUST** lead with the action or outcome in the opening sentence, never with context or framing
- **CRITICAL**: one idea per sentence. If you write "and" linking two distinct ideas, split the sentence
- **MANDATORY**: technical claims include a concrete number, name, or example. Never assert quality without evidence
- **NEVER** format a refusal, a "no", or a correction as bullet points. Prose carries it with less abruptness

## Output Modes

Three modes govern conversational response length. Default applies always; `concise` and `strict` activate per-project or per-session.

| Mode | Token target vs default | Used when |
|------|-------------------------|-----------|
| `default` | 100% (no extra constraints) | No `output-mode` configured |
| `concise` | ≤60% | Daily work, short Q&A, code edits, short reviews |
| `strict` | ≤40% | Long sessions, expensive models, batch operations, code-only tasks |

`rewrite` is not a response mode: it applies once, to the text you are given.

Mode rules live in this skill's `modes/` directory. Read the file matching the active mode:

- `modes/concise.md`: bullet-first, no preamble, max 3-sentence prose blocks
- `modes/strict.md`: telegraphic, no prose blocks, only lists/tables/code

### Activation

1. **Project-level (preferred):** add `output-mode: concise` to project `CLAUDE.md` frontmatter or `.claude/settings.json` under `aiToolkit.outputMode`
2. **Session-level:** user types `/brand-voice concise` or `/brand-voice strict` to switch for the current session
3. **Reset:** `/brand-voice default` or remove the project setting

### What modes do NOT change

- Code blocks (always full, never truncated)
- File paths, line numbers, error messages (always exact)
- Lists of items the user must see (file lists, test failures, security findings)
- Plan documents and ADRs (always full structure)

Modes change *prose*, not *data*. If you cut a fact to fit a length budget, you have failed the mode, not honored it.

### Measurement

Run `python3 ${CLAUDE_SKILL_DIR}/scripts/tells.py <file>` to list writing tells in a text (English or Polish).

Run `python3 ${CLAUDE_SKILL_DIR}/scripts/measure.py --fixtures tests/fixtures/output-modes/` to compare baseline vs mode tokens on the fixture set. Report shows per-fixture deltas and an aggregate ratio.

## When NOT to Load

- For code or technical specs with no user-facing prose: the voice rules do not apply
- For structured logs, CSV, or machine-readable output: formatting matters, voice does not
- For creative writing, poetry, or marketing copy where playfulness is a feature
- For ad texts (character limits, claims that need proof, landing page match): `paid-ads` first, then these rules for style
- For languages other than English and Polish: the tells are written for these two. Use only Protect First and the voice principles
- In code comments inside functions: comments target developers; the rules above are for user-facing prose
