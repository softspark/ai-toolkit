# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""`ai-toolkit config show` and `config get`: effective project settings.

Also the .ai-toolkit/config.json part of `config check`, `config validate`,
`install --local` and `update`. Reading and validation live in
project_settings.py. Stdlib-only.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from project_settings import (
    CONFIG_PATH,
    SETTINGS,
    SOURCE_ENVIRONMENT,
    EffectiveValue,
    ProjectSettings,
    load_project_settings,
    toolkit_version,
)

EXIT_INVALID = 2


def settings_problems(project: ProjectSettings) -> list[str]:
    """Everything that makes the project's file unusable with this toolkit."""
    problems = [f"{CONFIG_PATH}: {error}" for error in project.errors]
    pin_error = project.pin_error()
    # The pin comes first: it usually explains a setting this version rejects.
    return [pin_error, *problems] if pin_error else problems


def cmd_show(args: list[str]) -> int:
    """Print every setting with its effective value and where it comes from."""
    if args not in ([], ["--json"]):
        print("Usage: ai-toolkit config show [--json]", file=sys.stderr)
        return EXIT_INVALID
    project = load_project_settings(Path.cwd())
    values = [project.effective(key) for key in SETTINGS]
    problems = settings_problems(project)
    if args:
        print(json.dumps(_as_json(project, values, problems), indent=2))
    else:
        _print_table(project, values, problems)
    return EXIT_INVALID if problems else 0


def cmd_get(args: list[str]) -> int:
    """Print one effective value, for scripts and skills."""
    if len(args) != 1 or args[0] not in SETTINGS:
        print(f"Usage: ai-toolkit config get <key>\nKeys: {', '.join(SETTINGS)}", file=sys.stderr)
        return EXIT_INVALID
    project = load_project_settings(Path.cwd())
    for problem in settings_problems(project):
        print(problem, file=sys.stderr)
    if project.errors:
        return EXIT_INVALID
    print(_as_text(project.effective(args[0]).value))
    return 0


def _as_json(project: ProjectSettings, values: list[EffectiveValue], problems: list[str]) -> dict[str, Any]:
    return {
        "file": str(project.path) if project.path else None,
        "toolkit": {"pinned": project.pin or None, "running": toolkit_version() or None},
        "problems": problems,
        "settings": [
            {"key": item.key, "value": item.value, "source": item.source, "default": item.default,
             "loosened": item.is_looser, "reason": item.reason or None,
             "description": SETTINGS[item.key].description}
            for item in values
        ],
    }


def _print_table(project: ProjectSettings, values: list[EffectiveValue], problems: list[str]) -> None:
    print(f"File:    {project.path or f'none ({CONFIG_PATH} not found, toolkit defaults apply)'}")
    print(f"Toolkit: {toolkit_version() or 'unknown'} running, {project.pin or 'not'} pinned")
    print()
    width = max(len(key) for key in SETTINGS)
    for item in values:
        source = item.source
        if source == SOURCE_ENVIRONMENT:
            source = f"{source} {SETTINGS[item.key].env}"
        if item.value != item.default:
            source += f", default {_as_text(item.default)}"
        print(f"{item.key:<{width}}  {_as_text(item.value)}  ({source})")
        if item.is_looser:
            print(f"{'':<{width}}  loosened: {item.reason or 'no reason given'}")
    for name in ("TOOLKIT_HOOK_PROFILE", "AI_TOOLKIT_DISABLED_HOOKS"):
        if os.environ.get(name):
            print(f"\nNote: {name}={os.environ[name]} on this machine also decides which hooks run.")
    for problem in problems:
        print(f"\nProblem: {problem}")


def _as_text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value)
