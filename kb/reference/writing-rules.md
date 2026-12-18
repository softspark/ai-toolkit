---
title: "Writing Rules: Plain Prose in English and Polish"
category: reference
service: ai-toolkit
tags: [brand-voice, writing, polish, prose, rewrite, output-mode]
version: "1.0.0"
created: "2026-12-18"
last_updated: "2026-12-18"
description: "Where the shared writing rules live, how the rewrite mode and the tells.py checker work, which patterns from humanizer and Wikipedia we took or left out, and the before/after results."
---

# Writing Rules: Plain Prose in English and Polish

The rules are in `app/skills/brand-voice/reference/writing-rules.md`. This page explains the choices behind them and does not repeat them.

## Who Loads What

| File | Loaded | Role |
|------|--------|------|
| `app/rules/output-mode.md` | every session | One line that sends prose tasks to `brand-voice` |
| `app/skills/brand-voice/SKILL.md` | prose tasks, output modes | Voice principles and response modes |
| `app/skills/brand-voice/reference/writing-rules.md` | when text for people is written | The rules, English and Polish tells |
| `app/skills/brand-voice/modes/rewrite.md` | rewrite requests | Steps, output and limits of a rewrite |
| `app/skills/documentation-standards/SKILL.md` | KB work | One checklist line that points to the rules |

Editors that get a generated instruction file receive the same one-line pointer from `scripts/generator_base.py` and `scripts/dir_rules_shared.py`. Change a writing rule in `writing-rules.md` only.

## Rewriting a Text

`/brand-voice rewrite <text or file>` in either language. The rewrite keeps facts, conditions and certainty, and leaves good text alone.

## Checking a Text

```bash
python3 app/skills/brand-voice/scripts/tells.py FILE            # list the tells
python3 app/skills/brand-voice/scripts/tells.py FILE --max 3    # exit 1 above 3
python3 app/skills/brand-voice/scripts/tells.py contract.md --skip officialese
python3 app/skills/brand-voice/scripts/tells.py --pairs tests/fixtures/writing-rules
```

The checker skips frontmatter, code, links, quoted phrases and empty table cells. Words that are often correct ("comprehensive", "należy", a three-item list) count only when a paragraph holds two of them. `--pairs` also compares numbers, acronyms, CamelCase names, code spans and links between the two versions. It cannot see a changed duty or a weaker claim, so a person still reads both.

The count does not say who wrote a text. People use these phrases too.

## Inventory

Pattern numbers follow humanizer 5.0.0, read on 2026-12-18. "Before" is the state of ai-toolkit 6.4.0 and of the Writing Style sections in the jira-mcp and confluence-mcp rules. Rule numbers point to `writing-rules.md`.

| # | Pattern | Before | Now |
|---|---------|--------|-----|
| 1 | Not X but Y | missing | rule 1 |
| 2 | One-line closers, dramatic fragments | partly (closing phrases) | rules 3 and 13 |
| 3 | Sayings that sound deep | missing | rule 4 |
| 4 | Staged run-up | covered in English | rule 2, Polish added |
| 5 | Arguing with no one | missing | rule 10 |
| 6 | Forced triads | partly ("do not pad lists") | rule 8 |
| 7 | Repeated openings | partly (Jira, Confluence) | rule 13 |
| 8 | Dashes as connector | covered | rule 12, stricter than the source: house style bans them |
| 9 | Stacked qualifiers | covered in concise mode | rule 11 |
| 10 | Hyphenated pairs | missing | left out: spelling, and Polish does not form them |
| 11 | Passive, missing subject | covered in English | rule 18, Polish added |
| 12 | Overused AI words | covered in English | rule 6, Polish added |
| 13 | Inflated significance | partly (single words) | rule 4 |
| 14 | Vague association | partly ("concrete wording") | covered by Protect First (cut or ask), no rule of its own |
| 15 | Shallow -ing phrases | missing | rule 5 |
| 16 | Sales language | covered in English | rule 6 |
| 17 | Borrowed authority | partly ("evidence over assertion") | rule 9 |
| 18 | Avoiding is and has | missing | rule 7 |
| 19 | Bold as decoration | partly (formatting discipline) | rule 14 |
| 20 | Decorative headings | partly | rule 14, without sentence case: our KB uses title case in English |
| 21 | Curly quotation marks | missing | left out: editors set them, and Polish needs „ ” |
| 22 | Chatbot residue | covered in English | rule 15, Polish added |
| 23 | Knowledge-limit disclaimers | missing | rule 15 |
| 24 | Heading repeated in the first sentence | partly (Overview sections) | rule 14 |
| 25 | Writing about the document | missing | rule 16 |
| 26 | Re-explaining what the reader knows | covered in concise mode | rule 17 |

Wikipedia's page adds signs that humanizer does not list. We took none as a rule:

| Sign | Decision |
|------|----------|
| "Challenges and future prospects" sections, awards sections | rules 3 and 4 cover the habit |
| Swapping synonyms to avoid repeating a word | covered by "consistent terminology" in `brand-voice` |
| Placeholder text, invented citations, dead links | an accuracy problem, covered by the constitution (Article VII) |
| Only short sentences with commas and full stops, seen in 2026 models | rule 13 names a run of short sentences |
| Wiki markup, edit summaries, draft templates, notability claims | Wikipedia only |

The page also warns that single words prove little and that tells change with each model generation. Hence Protect First and the weak tells in the checker.

### Polish Tells With No English Match

| Tell | Plain form |
|------|------------|
| Calques: "robi sens", "adresować problem", "w oparciu o", "na koniec dnia" | "ma sens", "rozwiązać", "na podstawie", "ostatecznie" |
| "dedykowany" in the sense of the English "dedicated" | "osobny", "przeznaczony dla" |
| Verb hidden in a noun: "dokonać weryfikacji", "w celu zapewnienia" | "sprawdzić", "żeby" |
| Officialese: "należy", "niniejszy", "przedmiotowy", "celem" | an instruction, "ten", "żeby" |
| "Zostać" passive: "zostało odłączone przez administratora" | "administrator odłączył" |
| English capitals in headings | one capital |

## Before and After

Excerpts from our KB, changelog, interface copy and legal commentary, plus invented ticket texts, in `tests/fixtures/writing-rules/`. No fixture carries client material. Counts come from `tells.py --pairs`.

| Text | Tells before | Tells after |
|------|--------------|-------------|
| `en-kb-constitution` | 2 | 0 |
| `en-kb-language-rules` | 3 | 0 |
| `en-legal-privacy` | 3 | 2 |
| `en-readme-pitch` | 3 | 2 |
| `en-release-output-filter` | 4 | 0 |
| `en-release-review-skill` | 4 | 0 |
| `pl-legal-ai-policy` | 4 | 2 |
| `pl-legal-ai-tools` | 4 | 0 |
| `pl-legal-data` | 3 | 0 |
| `pl-ticket-meeting-notes` | 6 | 0 |
| `pl-ticket-monitoring` | 8 | 0 |
| `pl-ticket-query-analysis` | 3 | 0 |
| `pl-ui-devices` | 2 | 0 |
| `pl-ui-queue` | 2 | 0 |
| **Total, 14 texts** | **51** | **6** |

Every pair kept the same numbers, names, code spans and links. A second reader also compared the meaning and found shifts that the checker cannot see: "is crucial" had become "must", "some toolkits" had become "other toolkits", a goal had become a legal requirement, and a security claim was gone from the privacy text. The rewrites were corrected, and Protect First now names the first two.

The remaining hits are real content: product and feature lists in the README pitch, the GDPR verbs in the privacy text, and the statutory wording "w zakresie AI" next to the three documents the policy requires. `keep/` holds three texts that need no edit, and the checker finds nothing in them.

Example (`pl-ui-devices`):

> To urządzenie zostało odłączone przez administratora.

> Administrator odłączył to urządzenie.

Example (`en-release-review-skill`):

> **Confidence scoring** (`/review`) — review findings now include per-issue confidence scores (1-10) and severity classification (critical/major/minor/nit) with a calibration guide.

> `/review` now gives every finding a confidence score (1-10) and a severity (critical/major/minor/nit), with a calibration guide.

## Sources

- [blader/humanizer](https://github.com/blader/humanizer) 5.0.0 by Siqi Chen, MIT licence. Source of the pattern list and of the idea to protect meaning before style. Not installed, no text copied.
- Wikipedia, [Signs of AI writing](https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing), CC BY-SA 4.0, read on 2026-12-18. No text copied.
- The Polish tells come from our own texts and are not based on a study.

## Related

- [Skills catalog](skills-catalog.md)
- [Integrations](integrations.md)
