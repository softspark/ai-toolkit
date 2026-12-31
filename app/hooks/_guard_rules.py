# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Load, validate and match the rules of a project's .claude/guards.json.

Schema and matching are documented in kb/procedures/sop-project-guard-rules.md.
Used by _project-guards.py.
"""

from __future__ import annotations

import fnmatch
import functools
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

from _guard_commands import Segment, git_path, push_destinations, seen_branches
from _guard_python import PYTHON, python_words
from _guard_sql import psql_may_write
from _guard_state import PART, UNSURE, WORDS, is_open, plain

RULE_FILE = os.path.join(".claude", "guards.json")
SCHEMA_VERSION = 1
DECISIONS = ("deny", "ask")
CHECKOUTS = ("main", "worktree")
REQUIRED = ("id", "decision", "message")
CONDITIONS = ("branch", "checkout", "host", "container", "contains", "sql")
# These take one pattern or a list of them.
LISTS = ("host", "container")
CONTAINER_PROGRAMS = ("docker", "podman", "nerdctl")
ACCESSES = ("write", "any")
KNOWN_KEYS = frozenset({*REQUIRED, *CONDITIONS, "command", "path", "access", "unless"})
NOT_TEXT = (*LISTS, "unless")
# Plain names and values only: make expands `$`, and spaces hide a second assignment.
MAKE_VARIABLE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
MAKE_VALUE = re.compile(r"[A-Za-z0-9_.,:/@%+-]+")
# A path rule may name files in the user's home directory, never a fixed user.
HOME_PREFIX = "$HOME/"
GUARD_DIR = os.path.dirname(os.path.abspath(__file__))
GUARD_SCRIPT = re.compile(r"(guard-|_guard_|_project-guards|_hook-io)[^/]*", re.IGNORECASE)


@dataclass(frozen=True)
class Rule:
    id: str
    decision: str
    message: str
    command: str = ""
    path: str = ""
    access: str = "write"
    branch: str = ""
    checkout: str = ""
    host: tuple[str, ...] = ()
    container: tuple[str, ...] = ()
    contains: str = ""
    sql: str = ""
    # Make variables and the only values that lift the rule.
    unless: dict[str, str] = field(default_factory=dict)


# Built in: the rules would mean little if they could be edited away.
SELF_RULE = Rule("guard-files", "ask", "This changes the project's guard rules or the guard scripts. "
                                       "Only the owner decides that.")


@dataclass
class RuleFile:
    """One guards.json and the project directory it belongs to."""

    file: str
    root: str
    rules: list[Rule] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _unless_errors(entry: dict[str, Any], label: str) -> list[str]:
    if "unless" not in entry:
        return []
    if str(entry.get("command", "")).split()[:1] != ["make"]:
        return [f"{label}: 'unless' works only with the command 'make'"]
    wanted = entry["unless"]
    if (isinstance(wanted, dict) and wanted
            and all(MAKE_VARIABLE.fullmatch(name) and isinstance(value, str) and MAKE_VALUE.fullmatch(value)
                    for name, value in wanted.items())):
        return []
    return [f"{label}: 'unless' must be an object of make variables, each with one plain, non-empty string value"]


def _rule_errors(entry: object, label: str) -> list[str]:
    if not isinstance(entry, dict):
        return [f"{label}: must be an object"]
    errors = [f"{label}: unknown key '{key}'" for key in entry if key not in KNOWN_KEYS]
    errors += [f"{label}: '{key}' must be a non-empty string" for key in sorted(KNOWN_KEYS.difference(NOT_TEXT))
               if (key in entry or key in REQUIRED) and not _is_text(entry.get(key))]
    for key in LISTS:
        value = entry.get(key, "*")
        if not (value and all(map(_is_text, value)) if isinstance(value, list) else _is_text(value)):
            errors.append(f"{label}: '{key}' must be a non-empty string or a list of them")
    if ("command" in entry) == ("path" in entry):
        errors.append(f"{label}: needs exactly one of 'command' and 'path'")
    if "path" in entry:
        errors += [f"{label}: '{key}' works only with 'command'" for key in CONDITIONS if key in entry]
    elif "access" in entry:
        errors.append(f"{label}: 'access' works only with 'path'")
    errors += _unless_errors(entry, label)
    if errors:
        return errors
    if entry["decision"] not in DECISIONS:
        errors.append(f"{label}: 'decision' must be one of: {', '.join(DECISIONS)}")
    if entry.get("checkout", "main") not in CHECKOUTS:
        errors.append(f"{label}: 'checkout' must be one of: {', '.join(CHECKOUTS)}")
    if "sql" in entry and (entry["sql"] != "write" or entry.get("command", "").split()[0] != "psql"):
        errors.append(f"{label}: 'sql' must be 'write' and works only with the command 'psql'")
    if entry.get("access", "write") not in ACCESSES:
        errors.append(f"{label}: 'access' must be one of: {', '.join(ACCESSES)}")
    if entry.get("path", "").removeprefix(HOME_PREFIX).startswith(("/", "~", "$", "./", "../")):
        errors.append(f"{label}: 'path' must be relative to the project root, without a leading './', "
                      f"or start with '{HOME_PREFIX}'")
    try:
        re.compile(entry.get("contains", ""))
    except (re.error, OverflowError, RecursionError) as error:
        errors.append(f"{label}: 'contains' is not a valid regular expression: {error}")
    return errors


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Refuse a repeated key; JSON would silently keep only the last value."""
    found: dict[str, object] = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"duplicate key '{key}'")
        found[key] = value
    return found


def parse_rules(text: str) -> tuple[list[Rule], list[str]]:
    """Return the rules and every problem found; rules are empty on any problem."""
    try:
        data = json.loads(text, object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as error:
        return [], [f"not valid JSON: {error}"]
    if not isinstance(data, dict):
        return [], ["the top level must be an object"]
    errors = [f"unknown top-level key '{key}'" for key in data if key not in ("version", "rules")]
    if data.get("version") != SCHEMA_VERSION or isinstance(data.get("version"), bool):
        errors.append(f"'version' must be {SCHEMA_VERSION}")
    entries = data.get("rules")
    if not isinstance(entries, list):
        return [], [*errors, "'rules' must be a list"]
    seen: set[str] = set()
    for number, entry in enumerate(entries):
        name = entry.get("id") if isinstance(entry, dict) else None
        label = f"rule '{name}'" if isinstance(name, str) and name else f"rule #{number + 1}"
        errors += _rule_errors(entry, label)
        if isinstance(name, str):
            if name in seen:
                errors.append(f"{label}: duplicate id")
            seen.add(name)
    return ([] if errors else [_rule(entry) for entry in entries]), errors


def _rule(entry: dict[str, Any]) -> Rule:
    lists = {key: tuple([entry[key]] if isinstance(entry[key], str) else entry[key]) for key in LISTS if key in entry}
    return Rule(**{**entry, **lists})


def load_rule_file(path: str) -> RuleFile:
    root = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    try:
        with open(path, encoding="utf-8") as handle:
            rules, errors = parse_rules(handle.read())
    except (OSError, UnicodeDecodeError) as error:
        rules, errors = [], [f"cannot be read: {error}"]
    return RuleFile(path, root, rules, errors)


# A command may name thousands of files, mostly in the same few directories, and
# on a mounted disk every look at one takes long.
_real_folder = functools.lru_cache(maxsize=None)(os.path.realpath)


@functools.lru_cache(maxsize=None)
def real_path(path: str) -> str:
    """`os.path.realpath` that resolves each directory once."""
    folder, name = os.path.split(path)
    if not folder or name in ("", ".", ".."):
        return os.path.realpath(path)
    found = os.path.join(_real_folder(folder), name)
    return os.path.realpath(found) if os.path.islink(found) else found


@functools.lru_cache(maxsize=None)
def find_rule_files(start: str) -> tuple[str, ...]:
    """Rule files from `start` up to the root of its git work tree.

    $HOME is never a project: ~/.claude holds user-level configuration.
    """
    found: list[str] = []
    directory = os.path.normpath(start)
    home = os.path.normpath(os.path.expanduser("~"))
    while directory != home:
        candidate = os.path.join(directory, RULE_FILE)
        if os.path.lexists(candidate):
            found.append(candidate)
        parent = os.path.dirname(directory)
        if parent == directory or os.path.lexists(os.path.join(directory, ".git")):
            break
        directory = parent
    return tuple(found)


# -- matching ----------------------------------------------------------------

def _path_regex(pattern: str) -> re.Pattern[str]:
    """`*` and `?` stay inside one directory, `**` crosses directories."""
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern)
    table = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    return re.compile("".join(table.get(part, re.escape(part)) for part in parts), re.IGNORECASE | re.DOTALL)


def _relative(rule: Rule, root: str, target: str) -> tuple[str, list[str]]:
    """Pattern and target below the same directory, the target as written and with symlinks resolved."""
    if rule.path.startswith(HOME_PREFIX):
        root = os.path.expanduser("~")
    pairs = ((os.path.normpath(target), root), (real_path(target), real_path(root)))
    return rule.path.removeprefix(HOME_PREFIX), [os.path.relpath(path, base) for path, base in pairs]


def path_matches(rule: Rule, root: str, target: str) -> bool:
    if UNSURE in target:
        return True
    pattern, names = _relative(rule, root, target)
    regex = _path_regex(pattern)
    return any(regex.fullmatch(name) for name in names)


def read_matches(rule: Rule, root: str, target: str, walks: bool) -> bool:
    """True when reading the target shows a file that nobody but the user may read."""
    if rule.access != "any" or UNSURE in target:
        return rule.access == "any"
    pattern, names = _relative(rule, root, target)
    regex = _path_regex(pattern)
    fixed = re.split(r"[*?]", pattern.lower())[0]
    for name in names:
        # The directory that holds the protected files counts as the files.
        if regex.fullmatch(name) or regex.fullmatch(name + "/"):
            return True
        if walks and (set(name.split("/")) <= {".", ".."} or fixed.startswith(name.lower() + "/")):
            return True
    return False


def is_guard_file(target: str, removed: bool) -> bool:
    """True for an existing rule file and for the scripts that apply it.

    `removed` also covers taking away a directory that holds them.
    """
    if UNSURE in target:
        return True
    rule_folder, rule_name = os.path.split(RULE_FILE)
    for path in (os.path.normpath(target), real_path(target)):
        folder, name = os.path.split(path)
        if name.lower() == rule_name and os.path.basename(folder).lower() == rule_folder and os.path.lexists(path):
            return True
        if folder.lower() == GUARD_DIR.lower() and GUARD_SCRIPT.fullmatch(name):
            return True
        if removed and ((GUARD_DIR + "/").lower().startswith(path.lower().rstrip("/") + "/")
                        or (name.lower() == rule_folder and os.path.lexists(os.path.join(path, rule_name)))):
            return True
    return False


def _may_become(program: str, words: list[str], wanted: list[str]) -> bool:
    """Whether words that only the shell knows leave the rule possible."""
    # `git commit $message` is a commit whatever the message holds.
    if program == "git" and wanted and UNSURE not in words[0]:
        return fnmatch.fnmatchcase(words[0], wanted[0])
    return True


def _may_be(word: str, item: str) -> bool:
    """Whether the word is what one part of a pattern names, or can turn out to be it."""
    if not is_open(word):
        return fnmatch.fnmatchcase(word, item)
    before, fixed = re.split(f"[{PART}{WORDS}]", word)[0], re.split(r"[*?\[]", item)[0]
    return fixed.startswith(before) or (fixed != item and before.startswith(fixed))


def _argv_matches(pattern: str, segment: Segment) -> bool:
    """True when the command is the one the rule names, or may be it for all that can be told."""
    program, *wanted = pattern.split()
    if "/" in program:
        script = os.path.normpath(os.path.join(segment.cwd, segment.argv[0]))
        if not fnmatch.fnmatchcase(script, "*/" + program.removeprefix("./")):
            return False
    elif not fnmatch.fnmatchcase(os.path.basename(segment.argv[0]), program):
        return False
    words = list(segment.argv[1:])
    if wanted[:1] == ["-m"] and PYTHON.fullmatch(os.path.basename(segment.argv[0])):
        words = python_words(words)
    if any(UNSURE in word for word in words) and _may_become(program, words, wanted):
        return True
    # The subcommand has a fixed place: `git log commit` is not a commit, and
    # `docker compose exec app npm run build` is not a `docker compose build`.
    fixed = 1 if program == "git" else 0
    if program in CONTAINER_PROGRAMS:
        fixed = 2 if words[:1] in (["compose"], ["container"]) else 1
    for _ in range(min(fixed, len(wanted))):
        if words and WORDS in words[0]:
            return True
        if not words or not _may_be(words.pop(0), wanted.pop(0)):
            return False
    # Without quotes one word may become all the missing ones.
    if any(WORDS in word for word in words):
        return True
    remaining = iter(words)
    return all(any(_may_be(word, item) for word in remaining) for item in wanted)


# What git cannot tell counts as a match: a rule must not be skipped because git
# timed out or refused the repository.

def _has_repository(directory: str) -> bool:
    """True below a `.git` entry, also when git itself cannot read it."""
    while not os.path.lexists(os.path.join(directory, ".git")):
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent
    return True


def _same_repository(directory: str, root: str) -> bool | None:
    """None when git fails in a repository, so the answer is unknown."""
    places = (os.path.abspath(directory), os.path.abspath(root))
    found = [git_path(place, "--git-common-dir") for place in places]
    if None not in found:
        return found[0] == found[1]
    outside = any(path is None and not _has_repository(place) for path, place in zip(found, places))
    return False if outside else None


def _branch_matches(rule: Rule, root: str, segment: Segment) -> bool:
    if segment.host is None:
        same = _same_repository(segment.cwd, root)
        if same is not True:
            return same is None
    is_push = segment.argv[:2] == ("git", "push")
    if UNSURE in "".join(segment.argv if is_push else segment.argv[:2]) or is_open("".join(segment.argv[1:2])):
        return True
    for branch in push_destinations(segment) if is_push else seen_branches(segment):
        if branch is None:
            return True
        # An empty name is a detached HEAD, which is on no branch.
        if branch and (fnmatch.fnmatchcase(branch, rule.branch) or fnmatch.fnmatchcase(rule.branch, branch)):
            return True
    return False


def _checkout_matches(rule: Rule, root: str, segment: Segment) -> bool:
    if segment.host is not None:
        return True
    same = _same_repository(segment.cwd, root)
    directory = segment.cwd if same else root
    own, common = git_path(directory, "--git-dir"), git_path(directory, "--git-common-dir")
    if same is None or ((own is None or common is None) and _has_repository(os.path.abspath(directory))):
        return True
    return rule.checkout == ("worktree" if own != common else "main")


def _any_matches(names: tuple[str, ...], patterns: tuple[str, ...]) -> bool:
    return any(name and fnmatch.fnmatchcase(name, pattern.lower()) for name in names for pattern in patterns)


def _is_lifted(rule: Rule, root: str, segment: Segment) -> bool:
    """True only when every `unless` variable has its value for certain.

    The rule vouches for the makefile next to it; one in another directory may
    override the variable.
    """
    given = segment.variables
    if any(UNSURE in word for word in segment.argv):
        return False
    return (bool(rule.unless) and given is not None
            and all(given.get(name) == {value} for name, value in rule.unless.items())
            and os.path.realpath(segment.cwd) == os.path.realpath(root))


def command_matches(rule: Rule, root: str, segment: Segment) -> bool:
    if UNSURE in segment.argv[0]:
        # Any program, on any host.
        return not rule.checkout or _checkout_matches(rule, root, segment)
    if not _argv_matches(rule.command, segment) or _is_lifted(rule, root, segment):
        return False
    if rule.host:
        host = (segment.host or "").lower()
        if not host or not _any_matches((host, host.rpartition("@")[2]), rule.host):
            return False
    if rule.container and not _any_matches((segment.container or "",), rule.container):
        return False
    if UNSURE in "\n".join([*segment.argv, segment.stdin]):
        return ((not rule.branch or _branch_matches(rule, root, segment))
                and (not rule.checkout or _checkout_matches(rule, root, segment)))
    if rule.sql and not (any(WORDS in word for word in segment.argv)
                         or psql_may_write([plain(word) for word in segment.argv], segment.stdin, segment.stdin_known)):
        return False
    # An open argument may hold any text.
    if rule.contains and not is_open("".join(segment.argv)):
        text = " ".join(segment.argv) + "\n" + segment.stdin
        if not re.search(rule.contains, text, re.IGNORECASE):
            return False
    if rule.branch and not _branch_matches(rule, root, segment):
        return False
    return not rule.checkout or _checkout_matches(rule, root, segment)
