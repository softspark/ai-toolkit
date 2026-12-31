# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Find the module that a python command line starts.

A rule for `python* -m module` must not match the arguments of a script.
Used by _guard_rules.py.
"""

from __future__ import annotations

import re

from _guard_state import PART, UNSURE, WORDS, is_open

PYTHON = re.compile(r"python[0-9.]*t?")
# Options of the interpreter without a value; `-W` and `-X` take one, `-c` and `-m` end the options.
PYTHON_FLAGS = "bBdEhiIOPqRsSuvVx?"
# A path that starts with a value: `$DIR/x.py`, `${DIR}/x.py`, `$(...)/x.py`.
PATH_BEHIND_VALUE = re.compile(rf"[{PART}{WORDS}](?:\$\w+|\$\{{[^{{}}]*\}}|\$\(\.\.\.\))/")
MODULE_OPTION = re.compile(r"-[a-zA-Z]*m")


def python_words(words: list[str]) -> list[str]:
    """The arguments of python with its module as `-m name`; none when they cannot start a module.

    Behind a script, `-c code` or `-` every word goes to the program, so what is not known there
    is no option of python. A written `-m` there still counts, as a wrapper may pass it on.
    Whatever is in doubt returns the words as they are.
    """
    index = 0
    while index < len(words):
        word = words[index]
        index += 1
        # A list in braces may start with an option.
        is_path = not is_open(word) or not (is_open(word[:1]) or word[:1] == "{") or PATH_BEHIND_VALUE.match(word)
        if UNSURE in word or not is_path or word.startswith("--") or (word[:1] == "-" and is_open(word)):
            return words
        if not word.startswith("-") or word == "-":
            break
        letters = word[1:].lstrip(PYTHON_FLAGS)
        if letters[:1] == "m":
            return ["-m", *([letters[1:]] if letters[1:] else []), *words[index:]]
        if letters[:1] == "c":
            break
        if letters in ("W", "X"):
            if index < len(words) and (UNSURE in words[index] or WORDS in words[index]):
                return words
            index += 1
        elif letters[:1] not in ("", "W", "X"):
            return words
    return words if any(MODULE_OPTION.match(word) for word in words[index:]) else []
