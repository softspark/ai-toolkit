#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Count the machine-writing tells of reference/writing-rules.md in prose.

Reads English or Polish text, skips what the rules protect (frontmatter, code,
URLs, quoted phrases) and lists each tell with its line. A tell marked weak
counts only when its paragraph holds two or more weak tells, because one alone
proves nothing.

Usage:
    tells.py FILE [FILE ...]            list the tells ("-" reads stdin)
    tells.py --pairs DIR                compare DIR/*/before.md with after.md

Options:
    --lang en|pl|auto   language of the text (default auto)
    --skip CATEGORY     ignore a category, repeatable (legal text: officialese)
    --max N             exit 1 when a file has more than N tells
    --json              machine-readable output

Exit codes:
    0  within --max (or no --max); every pair has fewer tells and equal facts
    1  over --max; a pair kept its tells or changed a fact
    2  usage error: missing file, empty input, no pairs
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import NamedTuple


class Pattern(NamedTuple):
    category: str
    lang: str  # "en", "pl" or "any"
    weak: bool
    regex: re.Pattern[str]


class Tell(NamedTuple):
    category: str
    line: int
    text: str


def _pattern(category: str, lang: str, expression: str, *, weak: bool = False) -> Pattern:
    return Pattern(category, lang, weak, re.compile(expression, re.IGNORECASE))


PATTERNS: tuple[Pattern, ...] = (
    # Rule 1: staged contrast
    _pattern("contrast", "en", r"\bnot (?:just|only|merely|simply)\b[^.!?\n]{1,90}?(?:\bbut\b|[,;] (?:it|they|this)\b)"),
    _pattern("contrast", "en", r"\b(?:it|this|that)(?:'s| is)(?: not|n't) [^.!?\n]{1,60}[,;.] (?:it|this|that)(?:'s| is)\b"),
    _pattern("contrast", "en", r"[,—–] not just\b"),
    _pattern("contrast", "pl", r"\bnie (?:tylko|jedynie|wyłącznie)\b[^.!?\n]{1,90}?\b(?:ale|lecz)\b"),
    _pattern("contrast", "pl", r"\bnie [^.,!?\n]{1,60}, lecz\b|\bnie sam[aoe]? [^.,!?\n]{1,40}, (?:tylko|ale)\b"),
    _pattern("contrast", "pl", r"[,—–] nie tylko\b"),
    # Rule 2: staged opening
    _pattern("opening", "en", r"\bin today's [\w-]+|\bever-(?:evolving|changing)\b|\blet's (?:dive|explore|unpack)\b|\bhere's the thing\b"),
    _pattern("opening", "en", r"\b(?:it(?:'s| is) )?(?:worth noting|important to (?:note|understand|remember))\b|\bwhether you're an?\b|\bunlike other\b"),
    _pattern("opening", "pl", r"\bw dzisiejsz\w+ (?:czas\w+|świecie)|\bw dobie\b|\bzastanawiasz się\b|\bczy wiesz, że\b"),
    _pattern("opening", "pl", r"\bwarto (?:zauważyć|podkreślić|wspomnieć|pamiętać|dodać|zaznaczyć)\b|\bnależy (?:podkreślić|zauważyć|pamiętać|zaznaczyć)\b|\bco (?:ważne|istotne|więcej),"),
    # Rule 3: closing recap or cheer
    _pattern("closing", "en", r"(?:^|[.!?] )(?:overall|in (?:conclusion|summary)|to sum up|ultimately),|\bthat's it[.!]|\bhappy coding\b|\blet that sink in\b"),
    _pattern("closing", "pl", r"\b(?:podsumowując|reasumując)\b|\bi to robi różnicę\b|\bto wszystko!|(?:^|\n)\W*efekt:"),
    # Rule 4: inflated importance
    _pattern("inflation", "en", r"\bgame-?changer\b|\bmilestone\b|\bparadigm shift\b|\brevolutionary\b|\bpivotal\b|\bplays? an? (?:key|crucial|vital|central) role\b|\btestament to\b"),
    _pattern("inflation", "pl", r"\bzmienia\w* zasady gry\b|\bkamie\w+ milow\w+|\bprzełomow\w+|\brewolucyjn\w+|\bodgrywa\w* (?:kluczową|istotną|ważną) rolę\b|\bsercem \w+ jest\b"),
    # Rule 5: effect glued to the end of a sentence
    _pattern("tail", "en", r", (?:thereby |thus )?(?:ensuring|highlighting|underscoring|enabling|showcasing|reflecting|emphasizing|fostering|empowering)\b"),
    _pattern("tail", "pl", r", (?:zapewniając|umożliwiając|podkreślając|gwarantując|pozwalając)\b|\bco (?:pozwala|pozwoli|umożliwia|przekłada się|ma na celu|ułatwia)\b|\bma(?:ją)? na celu\b"),
    # Rule 6: stock words
    _pattern("stock-word", "en", r"\b(?:robust|seamless(?:ly)?|cutting-edge|state-of-the-art|best-in-class|professional-grade|industry-standard|holistic|synergy|delv\w+|leverag\w+|harness(?:es|ing)|utiliz\w+|empower\w*|streamlin\w+|tapestry)\b"),
    _pattern("stock-word", "en", r"\b(?:comprehensive|crucial|enhance[sd]?|elevate[sd]?|unlock(?:s|ed)?|vibrant|landscape|additionally|moreover|powerful|safeguard)\b", weak=True),
    _pattern("stock-word", "pl", r"\b(?:kompleksow\w+|innowacyjn\w+|synergi\w+|holistyczn\w+)\b|\bszerok\w+ (?:wachlarz\w*|gam\w+)|\bdoświadczeni\w+ (?:klienta|użytkownika)\b|\befektywności operacyjnej\b"),
    _pattern("stock-word", "pl", r"\b(?:kluczow\w+|dedykowan\w+|istotn\w+|efektywn\w+|elastyczn\w+|intuicyjn\w+|optymaln\w+|ponadto|dodatkowo)\b", weak=True),
    # Rule 7: avoiding "is" and "has"
    _pattern("copula", "en", r"\b(?:serves|stands|acts) as an?\b|\bboasts?\b"),
    _pattern("copula", "pl", r"\bpełni\w* (?:rolę|funkcję)\b|\bposiada(?:ją|my)?\b|\bstanowi(?:ą)?\b"),
    # Rules 9 to 11: borrowed authority, imagined objection, stacked hedges
    _pattern("authority", "en", r"\b(?:experts (?:say|agree|argue)|studies show|industry reports)\b"),
    _pattern("authority", "pl", r"\b(?:eksperci (?:podkreślają|wskazują|są zgodni)|badania (?:pokazują|wskazują)|powszechnie wiadomo)\b"),
    _pattern("objection", "en", r"\b(?:some (?:might|may) (?:say|argue)|don't get me wrong|i'm not saying)\b"),
    _pattern("objection", "pl", r"\b(?:ktoś (?:mógłby|może) powiedzieć|nie zrozum mnie źle)\b"),
    _pattern("hedge", "en", r"\b(?:could|may|might) (?:potentially|possibly|arguably)\b"),
    _pattern("hedge", "pl", r"\bmo(?:że|gą|głoby) potencjalnie\b|\bwydaje się, że może\b"),
    # Rule 12: dash as a connector
    _pattern("dash", "any", r"(?<=\S) ?— ?(?=\S)|(?<=\S) (?:–|--) (?=\S)"),
    # Rule 14: decoration
    _pattern("decoration", "any", r"^#{1,6} .*[\U0001F300-\U0001FAFF\u2600-\u27BF]"),
    # Rule 15: chat residue
    _pattern("chat", "en", r"\bgreat question\b|\bi hope this helps\b|\bfeel free to\b|\byou're absolutely right\b|\bas of my last (?:knowledge |training )?update\b"),
    _pattern("chat", "pl", r"\bświetne pytanie\b|\bmam nadzieję, że (?:to )?pomo\w+|\bnie wahaj się\b|\boczywiście! oto\b"),
    # Rule 16: writing about the document
    _pattern("meta", "en", r"\bthis (?:section|document|page|guide) (?:describes|explains|covers|provides|outlines)\b"),
    _pattern("meta", "pl", r"\bw niniejszym (?:dokumencie|rozdziale)\b|\bponiższa (?:tabela|sekcja) (?:przedstawia|opisuje)\b|^\W*zakres obejmuje\b"),
    # Polish only
    _pattern("calque", "pl", r"\brobi(?:ć)? sens\b|\badres(?:ować|uje|ujemy) (?:problem\w*|potrzeb\w*|kwesti\w*)\b|\bw oparciu o\b|\bna koniec dnia\b|\bdedykowan\w+ dla\b"),
    _pattern("officialese", "pl", r"\bdokon(?:ać|uje|ano|ania) \w+|\bw celu \w+(?:nia|cia|cji)\b|\bcelem \w+(?:nia|cia|cji)\b|\bprzy wykorzystaniu\b|\bzosta(?:ł|ła|ło|ły|nie|ną) \w+(?:ny|na|ne|ty|ta|te)\b"),
    _pattern("officialese", "pl", r"\b(?:należy|niniejsz\w+|przedmiotow\w+|powin(?:ien|na|no|ny|ni)|w zakresie|w ramach|w przypadku gdy|poprzez)\b", weak=True),
)

CATEGORIES = sorted({p.category for p in PATTERNS} | {"triad", "repetition", "bold-label"})

# "a, b and c", up to three words an item. A weak sign: many such lists are real.
TRIAD_RE = re.compile(r"\b\w+(?: \w+){0,2}, \w+(?: \w+){0,2},? (?:and|or|i|oraz|lub) \w+", re.IGNORECASE)
BOLD_LABEL_RE = re.compile(r"^\s*(?:[-*+]|\d+\.) \*\*[^*\n]+\*\*")
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
POLISH_RE = re.compile(r"[ąćęłńśźż]|\b(?:się|nie|jest|oraz|dla|przez)\b", re.IGNORECASE)
WORD_RE = re.compile(r"\w+")
POLISH_SHARE = 0.05
MIN_WEAK = 2
MIN_REPEAT = 3

FRONTMATTER_RE = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
PROTECTED_RES = (
    re.compile(r"```.*?```", re.DOTALL),
    re.compile(r"`[^`\n]+`"),
    re.compile(r"(?<=\|) *[—–-] *(?=\|)"),  # empty table cell
    re.compile(r"https?://[^\s)>\]]+"),
    re.compile(r"„[^”\"\n]{1,200}[”\"]|“[^”\n]{1,200}”|\"[^\"\n]{1,200}\""),
)

NUMBER_RE = re.compile(r"\d+(?:[.,:]\d+)*")
NAME_RE = re.compile(r"\b[A-Z][A-Z0-9_]+\b|\b[A-Za-z]+[a-z][A-Z]\w*\b")
PROTECTED_FACT_RES = (re.compile(r"`([^`\n]+)`"), re.compile(r"(https?://[^\s)>\]]+)"))


def detect_language(text: str) -> str:
    """Return "pl" when enough words look Polish, else "en"."""
    words = WORD_RE.findall(text)
    polish = sum(1 for word in words if POLISH_RE.search(word))
    return "pl" if words and polish / len(words) >= POLISH_SHARE else "en"


def mask_protected(text: str) -> str:
    """Replace protected spans with "x", keeping every line where it was."""

    def blank(match: re.Match[str]) -> str:
        return "x" + "\n" * match.group(0).count("\n")

    text = FRONTMATTER_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    for regex in PROTECTED_RES:
        text = regex.sub(blank, text)
    return text


def _paragraphs(text: str) -> list[tuple[int, str]]:
    """Split into (first line number, paragraph); a list item is a paragraph."""
    paragraphs: list[tuple[int, str]] = []
    current: list[str] = []
    start = 1
    for number, line in enumerate(text.splitlines(), 1):
        starts_item = re.match(r"\s*(?:[-*+]|\d+\.|#{1,6}|\|) ?", line)
        if current and (not line.strip() or starts_item):
            paragraphs.append((start, "\n".join(current)))
            current = []
        if line.strip():
            if not current:
                start = number
            current.append(line)
    if current:
        paragraphs.append((start, "\n".join(current)))
    return paragraphs


def _repeated_openings(start: int, paragraph: str) -> list[Tell]:
    openings = []
    for sentence in SENTENCE_RE.split(paragraph):
        word = WORD_RE.search(sentence)
        openings.append(word.group(0).lower() if word else "")
    run = 1
    for previous, current in zip(openings, openings[1:]):
        run = run + 1 if current and current == previous else 1
        if run == MIN_REPEAT:
            return [Tell("repetition", start, f"{MIN_REPEAT} sentences open with: {current}")]
    return []


def _bold_labels(text: str) -> list[Tell]:
    """Three list items in a row that open with a bold label count once."""
    tells: list[Tell] = []
    run = 0
    for number, line in enumerate(text.splitlines(), 1):
        if BOLD_LABEL_RE.match(line):
            run += 1
            if run == MIN_REPEAT:
                tells.append(Tell("bold-label", number, f"{MIN_REPEAT} list items open with a bold label"))
        elif re.match(r"\s*(?:[-*+]|\d+\.) ", line):
            run = 0
    return tells


def _paragraph_tells(start: int, paragraph: str, patterns: list[Pattern]) -> list[Tell]:
    strong: list[Tell] = []
    weak: list[Tell] = []
    flat = paragraph.replace("\n", " ")

    def line_of(offset: int) -> int:
        return start + paragraph.count("\n", 0, offset)

    counted: dict[str, list[tuple[int, int]]] = {}
    for pattern in patterns:
        for match in pattern.regex.finditer(flat):
            spans = counted.setdefault(pattern.category, [])
            if any(match.start() < end and begin < match.end() for begin, end in spans):
                continue  # two patterns of one category found the same words
            spans.append(match.span())
            tell = Tell(pattern.category, line_of(match.start()), match.group(0).strip())
            (weak if pattern.weak else strong).append(tell)
    for match in TRIAD_RE.finditer(flat):
        weak.append(Tell("triad", line_of(match.start()), match.group(0)))
    if len(weak) >= MIN_WEAK:
        strong.extend(weak)
    return strong + _repeated_openings(start, flat)


def find_tells(text: str, lang: str = "auto", skip: frozenset[str] = frozenset()) -> list[Tell]:
    """Return the tells of `text` in line order."""
    if lang == "auto":
        lang = detect_language(text)
    masked = mask_protected(text)
    patterns = [p for p in PATTERNS if p.lang in ("any", lang) and p.category not in skip]
    tells = _bold_labels(masked)
    for start, paragraph in _paragraphs(masked):
        tells.extend(_paragraph_tells(start, paragraph, patterns))
    return sorted((t for t in tells if t.category not in skip), key=lambda t: (t.line, t.category))


def extract_facts(text: str) -> set[str]:
    """Return numbers, acronyms, CamelCase names, code spans and URLs."""
    facts: set[str] = set()
    for regex in PROTECTED_FACT_RES:
        facts.update(m.rstrip(".,") for m in regex.findall(text))
        text = regex.sub(" ", text)
    facts.update(NUMBER_RE.findall(re.sub(r"^\s*\d+\. ", "", text, flags=re.MULTILINE)))
    facts.update(NAME_RE.findall(text))
    return facts


def compare_pair(directory: Path, lang: str, skip: frozenset[str]) -> dict[str, object]:
    """Compare before.md with after.md: tells must drop, facts must match."""
    before = (directory / "before.md").read_text(encoding="utf-8")
    after = (directory / "after.md").read_text(encoding="utf-8")
    lang = detect_language(before) if lang == "auto" else lang
    count_before = len(find_tells(before, lang, skip))
    tells_after = find_tells(after, lang, skip)
    facts_before, facts_after = extract_facts(before), extract_facts(after)
    lost = sorted(facts_before - facts_after)
    added = sorted(facts_after - facts_before)
    return {
        "pair": directory.name,
        "lang": lang,
        "before": count_before,
        "after": len(tells_after),
        "remaining": [t._asdict() for t in tells_after],
        "factsLost": lost,
        "factsAdded": added,
        "ok": len(tells_after) < count_before and not lost and not added,
    }


def _run_pairs(root: Path, lang: str, skip: frozenset[str], as_json: bool) -> int:
    directories = sorted(p.parent for p in root.glob("*/before.md") if (p.parent / "after.md").is_file())
    if not directories:
        print(f"error: no before.md/after.md pairs under {root}", file=sys.stderr)
        return 2
    results = [compare_pair(directory, lang, skip) for directory in directories]
    if as_json:
        print(json.dumps({"pairs": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"{r['pair']:<34} {r['lang']}  tells {r['before']} -> {r['after']}  {'ok' if r['ok'] else 'FAIL'}")
            for key in ("factsLost", "factsAdded"):
                if r[key]:
                    print(f"  {key}: {r[key]}")
    return 0 if all(r["ok"] for r in results) else 1


def _read(name: str) -> str:
    return sys.stdin.read() if name == "-" else Path(name).read_text(encoding="utf-8")


def _run_files(names: list[str], lang: str, skip: frozenset[str], limit: int | None, as_json: bool) -> int:
    report: dict[str, list[Tell]] = {}
    for name in names:
        try:
            text = _read(name)
        except (OSError, UnicodeDecodeError) as exc:
            print(f"error: cannot read {name}: {exc}", file=sys.stderr)
            return 2
        if not text.strip():
            print(f"error: {name} is empty", file=sys.stderr)
            return 2
        report[name] = find_tells(text, lang, skip)
    if as_json:
        print(json.dumps({n: [t._asdict() for t in ts] for n, ts in report.items()}, ensure_ascii=False, indent=2))
    else:
        for name, tells in report.items():
            for tell in tells:
                print(f"{name}:{tell.line}: {tell.category}: {tell.text}")
            summary = ", ".join(f"{c} {n}" for c, n in Counter(t.category for t in tells).most_common())
            print(f"{name}: {len(tells)} tells" + (f" ({summary})" if summary else ""))
    return 1 if limit is not None and any(len(t) > limit for t in report.values()) else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", metavar="FILE")
    parser.add_argument("--pairs", type=Path, metavar="DIR")
    parser.add_argument("--lang", choices=("auto", "en", "pl"), default="auto")
    parser.add_argument("--skip", action="append", choices=CATEGORIES, default=[], metavar="CATEGORY")
    parser.add_argument("--max", type=int, metavar="N")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    skip = frozenset(args.skip)
    if args.pairs and not args.files:
        return _run_pairs(args.pairs, args.lang, skip, args.json)
    if args.files and not args.pairs:
        return _run_files(args.files, args.lang, skip, args.max, args.json)
    print("error: give FILE arguments or --pairs DIR", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
