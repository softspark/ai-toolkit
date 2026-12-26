# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Decide whether a PL/EN prompt asks something the knowledge base might answer."""

import re
import sys
import unicodedata

FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
BLOCK_START = re.compile(
    r"^\s*<(?P<tag>task-notification|ci-monitor-event|system-reminder|"
    r"hook_prompt|local-command-[\w-]+|command-name|command-message)(?:\s[^>]*|)>",
    re.IGNORECASE,
)
CONVERSATIONAL = re.compile(
    r"(?:"
    r"jak (?:zrobisz|skonczysz|skończysz|zakonczysz|zakończysz) [^.?!\n]+ "
    r"(?:jeszcze jedna|kolejna|następna|nastepna) (?:rzecz|sprawa|zadanie)"
    r"(?: do (?:sprawdzenia|zrobienia))?(?: (?:będzie|bedzie))?|"
    r"(?:once|when) you (?:finish|are done)[,. ]+(?:i have|there is|there's) "
    r"(?:another|one more) (?:thing|task)(?: for you)?(?: to (?:check|do))?|"
    r"tak[, ]+(?:masz|daję|daje) (?:zgodę|zgode)(?: na (?:merge|scalenie)(?: z --admin)?)?|"
    r"(?:yes[, ]+)?(?:you have my approval|approved)(?: to merge(?: with --admin)?)?"
    r")[.! ]*", re.IGNORECASE,
)


def requires_search(prompt: str) -> bool:
    """Exclude filler-only handoffs and our continuation, not embedded tasks."""
    normalized = unicodedata.normalize("NFKC", prompt).strip()
    if normalized.startswith("Step 0 violated: you responded to a technical prompt"):
        return False
    intent = strip_blocks(normalized).strip()
    return bool(intent) and CONVERSATIONAL.fullmatch(intent) is None


def strip_blocks(prompt: str) -> str:
    """Ignore marked blocks, preserving text outside their delimiters."""
    lines = []
    fence = ""
    closing_tag = ""
    for line in prompt.splitlines():
        if closing_tag:
            _, found, line = line.partition(closing_tag)
            if not found:
                continue
            closing_tag = ""
        if fence:
            closing_fence = r" {0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*"
            if re.fullmatch(closing_fence, line):
                fence = ""
            continue
        marker = FENCE.match(line)
        if marker:
            fence = marker.group(1)
            continue
        if line.lstrip().startswith(">"):
            continue
        block = BLOCK_START.match(line)
        while block:
            closing_tag = "</" + block.group("tag") + ">"
            _, found, line = line[block.end():].partition(closing_tag)
            if not found:
                break
            closing_tag = ""
            block = BLOCK_START.match(line)
        if not closing_tag:
            lines.append(line)
    return "\n".join(lines)


if __name__ == "__main__":
    print("yes" if requires_search(sys.stdin.read()) else "no")
