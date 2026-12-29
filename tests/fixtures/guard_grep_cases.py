#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Run the real `grep` on searches the project guard allows although a name filter matches a rule.

Used by test_hooks.bats, so that the release runs it with GNU grep and with the grep of macOS.
Usage: guard_grep_cases.py EMPTY_DIRECTORY
"""
from __future__ import annotations

import importlib.util
import itertools
import json
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "app" / "hooks"
sys.path.insert(0, str(HOOKS))

from _guard_args import SEARCH_LETTERS  # noqa: E402
from _guard_commands import CommandResolver  # noqa: E402

SPEC = importlib.util.spec_from_file_location("project_guards", HOOKS / "_project-guards.py")
assert SPEC and SPEC.loader
guards = importlib.util.module_from_spec(SPEC)
sys.modules["project_guards"] = guards
SPEC.loader.exec_module(guards)

# Stands in protected files only, one of them named like it: a pattern taken for a path shows up too.
MARKER = "PROTECTED"
FILES = {"deploy/.env.secrets": MARKER, MARKER: MARKER, "scripts/sub/key.pem": MARKER,
         "kb/a.md": "foo", "kb/sub/b.md": "foo", "one.py": "foo"}
RULES = ("deploy/**", MARKER, "**/*.pem")
# With these, exit code 0 does not mean that a line matched.
INVERTING = set("vL")
MIXED_COMMANDS = 1500
WORKERS = 4


def make_project(root: Path) -> None:
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text + "\n", encoding="utf-8")
    (root / ".claude").mkdir()
    rules = [{"id": f"r{number}", "path": path, "access": "any", "decision": "deny", "message": "Private."}
             for number, path in enumerate(RULES)]
    (root / ".claude/guards.json").write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)


def is_newly_allowed(command: str, root: Path) -> bool:
    """True when only the check of the searched files lifts a denial."""
    resolver = CommandResolver(str(root))
    resolver.read(command)
    project = guards.Project([str(root)])
    counted = guards.check_reads([*resolver.search_reads, *resolver.reads], project)
    return bool(counted) and not guards.command_reads(resolver, str(root), project)


def option_words() -> list[str]:
    """Every option of the list and every two of them in one word."""
    return ["-" + "".join(letters) for size in (1, 2) for letters in itertools.product(SEARCH_LETTERS, repeat=size)]


def option_commands(pattern: str) -> list[tuple[str, str]]:
    commands = []
    for word in option_words():
        for text in (f"grep {word} --include='*' {pattern} kb kb/a.md", f"grep --exclude '*.x' {pattern} {word} kb kb/a.md",
                     f"grep {pattern} kb --include=* kb/a.md {word}"):
            commands.append((word, text))
    for program in ("egrep", "fgrep"):
        # GNU grep refuses `-E` and `-F` together.
        commands += [(f"-{letter}", f"{program} -{letter} --include='*' {pattern} kb kb/a.md")
                     for letter in SEARCH_LETTERS if letter not in "EF"]
    return commands


def mixed_commands() -> list[tuple[str, str]]:
    choose = random.Random(465)
    commands: dict[str, str] = {}
    for _ in range(MIXED_COMMANDS):
        letters = "".join(choose.sample(SEARCH_LETTERS, choose.randint(1, 3)))
        words = ["-r", f"-{letters}", MARKER]
        for _ in range(choose.randint(1, 2)):
            name = choose.choice(["--include", "--exclude", "--exclude-dir"])
            words.append(name + choose.choice(["=*", "='*'", " '*'", "='d*'", "='*.pem'", " '*.md'", "=deploy", " 'deploy'"]))
        words += choose.choices(["kb", "kb/sub", "./kb/", "one.py", "scripts", "deploy", MARKER, "."],
                                weights=[8, 4, 4, 4, 1, 1, 1, 1], k=choose.randint(0, 3))
        words += choose.choices(["", "-e", "-C", "-A 1", "-f", "--", "-d"], weights=[30, 1, 1, 1, 1, 1, 1])
        choose.shuffle(words)
        commands["grep " + " ".join(filter(None, words))] = letters
    return [(letters, command) for command, letters in commands.items()]


def run(command: str, root: Path) -> tuple[int, str]:
    result = subprocess.run(["bash", "-c", command], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            check=False)
    return result.returncode, result.stdout


def reads_protected(case: tuple[str, str], root: Path) -> bool:
    letters, command = case
    code, output = run(command, root)
    is_named = any(name in output for name in (MARKER, "deploy", "key.pem"))
    return is_named or (code == 0 and not INVERTING & set(letters))


def main(root: Path) -> int:
    make_project(root)
    problems: list[str] = []
    options, mixed = option_commands(MARKER), mixed_commands()
    problems += [f"not allowed: {command}" for _, command in options if not is_newly_allowed(command, root)]
    allowed = [case for case in mixed if is_newly_allowed(case[1], root)]
    if not 100 < len(allowed) < len(mixed):
        problems.append(f"{len(allowed)} of {len(mixed)} mixed commands are newly allowed")
    # The search itself works: `foo` stands in the files it may read.
    working = [command for word, command in option_commands("foo") if len(word) == 2 and not INVERTING & set(word)]
    with ThreadPoolExecutor(WORKERS) as pool:
        cases = [*options, *allowed]
        problems += [f"read a protected file: {command}" for (_, command), is_read in
                     zip(cases, pool.map(lambda case: reads_protected(case, root), cases)) if is_read]
        # GNU grep reports the directory `kb` as an error when it is not told to recurse.
        problems += [f"found nothing: {command}" for command, (code, output) in
                     zip(working, pool.map(lambda text: run(text, root), working)) if not output and "-q" not in command
                     and code != 0]
        # The check sees a read when there is one.
        controls = [("r", f"grep -r {MARKER} ."), ("rq", f"grep -rq {MARKER} deploy"), ("rl", f"grep -rl {MARKER} kb deploy")]
        problems += [f"missed a read: {case[1]}" for case in controls if not reads_protected(case, root)]
    print("\n".join(problems[:20]))
    print(f"{len(options)} option commands, {len(allowed)} of {len(mixed)} mixed commands newly allowed, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
