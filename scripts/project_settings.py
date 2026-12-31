#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Read a project's .ai-toolkit/config.json: pinned version and setting overrides.

SETTINGS is the closed list of values a project may override, with the toolkit
default of each. Everything else in the file is an error, so a guard, a security
check or the constitution cannot be switched off from here. The file holds data
only; nothing in it is ever executed.

Precedence: toolkit default < project file < the setting's environment variable.
An invalid file changes nothing: callers get the defaults and the errors.

Hook use (through app/hooks/_project-settings.sh), run in the project:
    project_settings.py hook-values
Prints `key=value` for each scalar the project overrides, `?text` for another
pinned toolkit version and `!text` for an invalid file. Always exits 0.

Stdlib-only. Deployed to ~/.softspark/ai-toolkit/scripts/ with the hooks.
"""
from __future__ import annotations

import difflib
import io
import json
import os
import re
import sys
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import STATE_FILE  # noqa: E402

CONFIG_PATH = Path(".ai-toolkit") / "config.json"
SCHEMA_VERSION = 1
MAX_CONFIG_BYTES = 256 * 1024
MIN_REASON_LENGTH = 20
MIN_REASON_WORDS = 3
MAX_SHOWN_KEY = 80
MAX_HOOK_PROBLEMS = 10
PACKAGE_NAME = "@softspark/ai-toolkit"
TOP_LEVEL_KEYS = frozenset({"version", "toolkit", "settings", "reasons"})
EXACT_VERSION = re.compile(r"\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?")
# Letters and symbols by Unicode category, yet shown as nothing.
BLANK_CHARACTERS = "\u115f\u1160\u2800\u3164\uffa0"
MEMORY_LIMIT = re.compile(r"-1|[1-9]\d*[KMG]?")

# Weakest first: moving left of the default loosens the check.
MODES = ("off", "warn", "block")
# "profile" blocks under TOOLKIT_HOOK_PROFILE=strict and is off otherwise.
MYPY_MODES = ("off", "warn", "profile", "block")

# Named in a config file these get a clearer answer than "unknown setting".
PROTECTED_AREAS = ("guard", "constitution", "security", "secret", "testCohesion", "toolkit")

SOURCE_DEFAULT = "default"
SOURCE_PROJECT = "project"
SOURCE_ENVIRONMENT = "environment"


@dataclass(frozen=True)
class Setting:
    """One overridable value. `looser` says which direction weakens the check."""

    kind: str  # int, choice, memory, globs, line_limits
    default: Any
    description: str
    minimum: int = 0
    maximum: int = 0
    choices: tuple[str, ...] = ()
    looser: str = ""  # higher, lower or "" when neither direction weakens it
    env: str = ""


def _mode(default: str, description: str, choices: tuple[str, ...] = MODES) -> Setting:
    return Setting("choice", default, description, choices=choices)


SETTINGS: dict[str, Setting] = {
    "files.maxLines": Setting(
        "int", 1000, "Longest source file, in lines.", 1, 100_000, looser="higher"),
    "files.perPath": Setting(
        "line_limits", {}, "Own line limit for single files: {\"path\": lines}."),
    "files.exclude": Setting(
        "globs", [], "Glob patterns of files the size gates skip; * also matches /."),
    "lines.maxLength": Setting(
        "int", 120, "Longest source line, in characters.", 20, 1000, looser="higher"),
    "gates.fileSize.mode": _mode("off", "Gate for files.maxLines."),
    "gates.lineLength.mode": _mode("off", "Gate for lines.maxLength."),
    "gates.ruff.mode": _mode("block", "ruff, when the project configures it."),
    "gates.mypy.mode": _mode(
        "profile", "mypy --strict src/; 'profile' runs it only under the strict hook profile.", MYPY_MODES),
    "gates.typescript.mode": _mode("block", "tsc --noEmit."),
    "gates.dart.mode": _mode("block", "dart analyze."),
    "gates.go.mode": _mode("block", "go vet ./..."),
    "gates.phpstan.mode": _mode("warn", "PHPStan at the end of a turn."),
    "phpstan.memory": Setting(
        "memory", "1G", "--memory-limit for PHPStan run on the host.", env="AI_TOOLKIT_PHPSTAN_MEMORY"),
    "loopGuard.window": Setting(
        "int", 6, "How many recent actions the loop guard compares.", 2, 100,
        looser="lower", env="AI_TOOLKIT_LOOP_WINDOW"),
    "loopGuard.threshold": Setting(
        "int", 3, "Identical actions in the window before it warns.", 2, 100,
        looser="higher", env="AI_TOOLKIT_LOOP_THRESHOLD"),
}


@dataclass(frozen=True)
class EffectiveValue:
    key: str
    value: Any
    source: str
    default: Any
    is_looser: bool = False
    reason: str = ""


@dataclass
class ProjectSettings:
    """The project's file as read, or the defaults when there is none."""

    root: Path
    path: Path | None = None
    pin: str = ""
    values: dict[str, Any] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def project_value(self, key: str) -> Any:
        """Default or project value; environment variables are left out."""
        return self.values.get(key, SETTINGS[key].default)

    def effective(self, key: str, env: Mapping[str, str] | None = None) -> EffectiveValue:
        setting = SETTINGS[key]
        raw = (os.environ if env is None else env).get(setting.env, "") if setting.env else ""
        value, source = self.project_value(key), SOURCE_DEFAULT
        if key in self.values:
            source = SOURCE_PROJECT
        if raw and not _value_errors(key, _from_text(setting, raw)):
            value, source = _from_text(setting, raw), SOURCE_ENVIRONMENT
        return EffectiveValue(
            key, value, source, setting.default,
            is_looser(key, value, self.project_value("files.maxLines")),
            self.reasons.get(key, "") if source == SOURCE_PROJECT else "")

    def pin_error(self, version: str | None = None) -> str:
        """Why the running toolkit is not the pinned one; empty when it is."""
        if not self.pin:
            return ""
        running = toolkit_version() if version is None else version
        if running == self.pin:
            return ""
        return (
            f"This project pins ai-toolkit {self.pin}, but {running or 'an unknown version'} is running. "
            f"Run 'npm install -g {PACKAGE_NAME}@{self.pin} && ai-toolkit update', "
            f"or change \"toolkit\" in {CONFIG_PATH}."
        )


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def find_config(start: Path) -> Path | None:
    """Nearest config from `start` up to its git root; never the home directory's.

    find_project_settings in app/hooks/_project-settings.sh walks the same way.
    """
    homes = (Path.home(), Path(os.path.realpath(Path.home())))
    current = Path(os.path.abspath(start))
    for folder in (current, *current.parents):
        if folder in homes:
            return None
        if os.path.lexists(folder / CONFIG_PATH):
            return folder / CONFIG_PATH
        if (folder / ".git").exists():
            return None
    return None


def load_project_settings(start: Path) -> ProjectSettings:
    path = find_config(start)
    if path is None:
        return ProjectSettings(Path(os.path.abspath(start)))
    result = ProjectSettings(path.parent.parent, path)
    try:
        data = _read_json(path)
    except OSError as error:  # its own text would show the full path
        result.errors.append(f"cannot be read: {error.strerror or type(error).__name__}")
        return result
    except ValueError as error:
        result.errors.append(f"cannot be read: {error}")
        return result
    if not isinstance(data, dict):
        result.errors.append("must hold a JSON object")
        return result
    # Kept even when the rest is invalid: a setting this version does not know
    # is usually explained by the pin.
    pin = data.get("toolkit")
    if isinstance(pin, str) and EXACT_VERSION.fullmatch(pin):
        result.pin = pin
    result.errors = config_errors(data)
    if not result.errors:
        result.values = data.get("settings", {})
        result.reasons = {key: _visible_text(text) for key, text in data.get("reasons", {}).items()}
    return result


def _read_json(path: Path) -> object:
    if not path.is_file():
        raise ValueError("not a regular file")
    if path.stat().st_size > MAX_CONFIG_BYTES:
        raise ValueError(f"larger than {MAX_CONFIG_BYTES} bytes")
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except RecursionError:
        raise ValueError("nested too deeply") from None


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"key {_shown_key(key)} appears twice")
        found[key] = value
    return found


def toolkit_version() -> str:
    """Version of the toolkit this file belongs to; empty when unknown.

    In the npm package that is package.json. The copy deployed for the hooks has
    none next to it, so there the version of the last install or update counts.
    """
    package = _json_object(Path(__file__).resolve().parent.parent / "package.json")
    if package.get("name") == PACKAGE_NAME:
        return str(package.get("version") or "")
    return str(_json_object(STATE_FILE).get("installed_version") or "")


def _json_object(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def config_errors(data: dict[str, Any]) -> list[str]:
    errors = [f"unknown key {_shown_key(key)}" for key in data if key not in TOP_LEVEL_KEYS]
    version = data.get("version")
    if type(version) is not int or version != SCHEMA_VERSION:
        errors.append(f"'version' must be {SCHEMA_VERSION}")
    if "toolkit" in data:
        errors += _pin_errors(data["toolkit"])
    settings, reasons = data.get("settings", {}), data.get("reasons", {})
    if not isinstance(settings, dict):
        return [*errors, "'settings' must be an object"]
    if not isinstance(reasons, dict):
        return [*errors, "'reasons' must be an object"]
    found = [error for key, value in settings.items() for error in _setting_errors(key, value)]
    errors += found
    if not found:
        errors += _loop_guard_errors(settings)
        errors += _reason_errors(settings, reasons)
    return errors


def _pin_errors(pin: object) -> list[str]:
    if isinstance(pin, str) and EXACT_VERSION.fullmatch(pin):
        return []
    hint = "ranges are not supported"
    if isinstance(pin, str) and EXACT_VERSION.fullmatch(pin.removeprefix("v")):
        hint = "write it without the 'v'"
    return [f"'toolkit' must be one exact version such as \"6.11.0\"; {hint}"]


def _setting_errors(key: str, value: object) -> list[str]:
    if key in SETTINGS:
        return _value_errors(key, value)
    if key.removeprefix("gates.").startswith(PROTECTED_AREAS):
        return [f"{_shown_key(key)} cannot be overridden by a project"]
    close = difflib.get_close_matches(key, SETTINGS, n=1)
    return [f"unknown setting {_shown_key(key)}" + (f"; did you mean '{close[0]}'?" if close else "")]


def _value_errors(key: str, value: object) -> list[str]:
    setting = SETTINGS[key]
    if setting.kind == "int":
        if type(value) is not int or not setting.minimum <= value <= setting.maximum:
            return [f"'{key}' must be a whole number from {setting.minimum} to {setting.maximum}"]
    elif setting.kind == "choice":
        if value not in setting.choices:
            return [f"'{key}' must be one of: {', '.join(setting.choices)}"]
    elif setting.kind == "memory":
        if not isinstance(value, str) or not MEMORY_LIMIT.fullmatch(value):
            return [f"'{key}' must be a PHP memory limit such as \"512M\", \"2G\" or \"-1\""]
    elif setting.kind == "globs":
        if not isinstance(value, list) or not all(_is_project_path(item) for item in value):
            return [f"'{key}' must be a list of patterns relative to the project"]
    elif not isinstance(value, dict) or not all(
            _is_project_path(path) and not _value_errors("files.maxLines", limit)
            for path, limit in value.items()):
        return [f"'{key}' must map paths relative to the project to a number of lines"]
    return []


def _is_project_path(value: object) -> bool:
    if not isinstance(value, str) or not value.strip() or value.startswith(("/", "~", "./")):
        return False
    return ".." not in PurePosixPath(value).parts and "\\" not in value and "\n" not in value


def _loop_guard_errors(settings: dict[str, Any]) -> list[str]:
    window, threshold = (
        settings.get(key, SETTINGS[key].default) for key in ("loopGuard.window", "loopGuard.threshold"))
    if threshold > window:
        return ["'loopGuard.threshold' must not exceed 'loopGuard.window', or the guard never warns"]
    return []


def _reason_errors(settings: dict[str, Any], reasons: dict[str, Any]) -> list[str]:
    errors = [
        f"'reasons' names {_shown_key(key)}, which 'settings' does not override"
        for key in reasons if key not in settings]
    max_lines = settings.get("files.maxLines", SETTINGS["files.maxLines"].default)
    for key, value in settings.items():
        reason = reasons.get(key, "")
        if not isinstance(reason, str):
            errors.append(f"the reason for '{key}' must be text")
        elif is_looser(key, value, max_lines) and not _is_reason(reason):
            errors.append(
                f"'{key}' loosens the toolkit default, so 'reasons' must say why "
                f"(at least {MIN_REASON_LENGTH} characters and {MIN_REASON_WORDS} words)")
    return errors


def _is_reason(text: str) -> bool:
    visible = _visible_text(text)
    words = [word for word in visible.split() if any(character.isalnum() for character in word)]
    return len(visible) >= MIN_REASON_LENGTH and len(words) >= MIN_REASON_WORDS


def _visible_text(text: str) -> str:
    """The text on one line, without control characters and characters that show nothing."""
    visible = (
        character for character in " ".join(text.split())
        if unicodedata.category(character)[0] != "C" and character not in BLANK_CHARACTERS)
    return " ".join("".join(visible).split())


def _shown_key(key: str) -> str:
    """A key from the file, quoted for a message: one line, no control characters, not endless."""
    visible = _visible_text(key)
    note = "" if visible == key else " (with hidden characters)"
    if len(visible) > MAX_SHOWN_KEY:
        visible = visible[:MAX_SHOWN_KEY - 3] + "..."
    return f"'{visible}'{note}"


def is_looser(key: str, value: Any, max_lines: int) -> bool:
    """True when the value checks less than the toolkit default does."""
    setting = SETTINGS[key]
    if setting.kind == "choice":
        return setting.choices.index(value) < setting.choices.index(setting.default)
    if setting.kind == "globs":
        return bool(value)
    if setting.kind == "line_limits":
        return any(limit > max_lines for limit in value.values())
    if setting.looser == "higher":
        return bool(value > setting.default)
    return setting.looser == "lower" and bool(value < setting.default)


def _from_text(setting: Setting, text: str) -> object:
    if setting.kind == "int":
        return int(text) if text.isascii() and text.isdigit() else text
    return text


# ---------------------------------------------------------------------------
# Hook interface
# ---------------------------------------------------------------------------

def hook_lines(project: ProjectSettings) -> list[str]:
    lines = [f"{key}={value}" for key, value in project.values.items() if isinstance(value, (int, str))]
    if project.pin_error():
        lines.append(f"?{project.pin_error()}")
    if project.errors:
        lines.append(f"!{_invalid_text(project)}")
    return lines


def _invalid_text(project: ProjectSettings) -> str:
    """What is wrong with the file and what to do; one line, because the shell reads lines."""
    problems = project.errors[:MAX_HOOK_PROBLEMS]
    if len(project.errors) > len(problems):
        problems.append(f"and {len(project.errors) - len(problems)} more")
    text = (
        f"{CONFIG_PATH} is invalid, so the toolkit defaults apply and stricter modes this project sets "
        f"are off too: {'; '.join(problems)}. Only the owner edits this file: tell them what is wrong "
        "and propose the corrected content.")
    if project.pin_error():
        return f"{text} First install the pinned version {project.pin}; do not remove settings."
    if any(error.startswith("unknown ") for error in project.errors):
        return f"{text} An unknown setting may come from a newer toolkit version."
    return text


def main(argv: list[str]) -> int:
    if argv != ["hook-values"]:
        print(__doc__, file=sys.stderr)
        return 2
    # A key this terminal encoding cannot show must not hide that the file is invalid.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="backslashreplace")
    for line in hook_lines(load_project_settings(Path.cwd())):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
