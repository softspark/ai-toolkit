# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Tell which make variables a command line sets for certain.

A rule with `unless` stays in force on any doubt, so everything that is not
listed here as harmless makes the answer None. Used by _guard_commands.py.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

# `:=`, `+=`, `?=`, `!=` and a name with spaces fail this on purpose.
ASSIGNMENT = re.compile(r"([A-Za-z_][A-Za-z0-9_.-]*)=(.*)", re.DOTALL)
# Options that change neither the variables nor what make reads.
HARMLESS = re.compile(
    r"-[BiknsSw]+(j[0-9]*)?|-j[0-9]*|--(jobs|output-sync)(=.*)?|--(always-make|ignore-errors|keep-going|just-print|"
    r"dry-run|recon|silent|quiet|no-keep-going|stop|print-directory|no-print-directory)")
VALUED = ("-C", "--directory", "-f", "--file", "--makefile")
ATTACHED = re.compile(r"(?:-[Cf]|--(?:directory|file|makefile)=)(.+)", re.DOTALL)
# These carry options, assignments or whole makefiles into make.
CARRIERS = ("MAKEFLAGS", "GNUMAKEFLAGS", "MFLAGS", "MAKEOVERRIDES", "MAKEFILES")
# A carrier may be set in ways the reader does not follow (read, source, +=),
# `make` may be redefined, and the shell keeps a carriage return in the value.
DOUBTFUL = re.compile(r"MAKEFLAGS|MFLAGS|MAKEOVERRIDES|MAKEFILES|\balias\b|\bg?make\s*\(\s*\)"
                      r"|\bfunction\s+g?make\b|\r")


def certain_variables(argv: Sequence[str], environment: Sequence[tuple[str, str]],
                      ambient: Mapping[str, set[str]]) -> dict[str, set[str]] | None:
    """Every value given to each variable of one make call, None when that is not certain.

    `environment` is what stands before the command. `ambient` is what the
    session or an earlier command may have set: it can contradict a value, but
    a variable found only there is left out, as it may not be exported.
    """
    given = list(environment)
    words = iter(argv[1:])
    for word in words:
        attached = ATTACHED.fullmatch(word)
        if word in VALUED or attached:
            value = attached.group(1) if attached else next(words, "-")
            # A makefile from stdin or a file descriptor is not the project's.
            if value.startswith(("-", "/dev/")):
                return None
        elif word.startswith("-"):
            if not HARMLESS.fullmatch(word):
                return None
        elif "=" in word:
            assignment = ASSIGNMENT.fullmatch(word)
            if assignment is None:
                return None
            given.append((assignment.group(1), assignment.group(2)))
    if any(name in CARRIERS for name, _ in given) or any(name in ambient for name in CARRIERS):
        return None
    values: dict[str, set[str]] = {}
    for name, value in given:
        values.setdefault(name, set(ambient.get(name, ()))).add(value)
    return values
