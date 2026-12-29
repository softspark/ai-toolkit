#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Run the real programs on commands the project guard denies as a read, and on ones it allows.

A denied command must show the protected text when it runs: in its output, in a copy, in an
archive or through a new link. An allowed one must not. Used by test_hooks.bats, so that the
release runs it with the grep, tar, rsync and ln of Linux and of macOS. A command whose program
is not installed is left out and counted.
Usage: guard_read_cases.py EMPTY_DIRECTORY
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "app" / "hooks"
sys.path.insert(0, str(HOOKS))

SPEC = importlib.util.spec_from_file_location("project_guards", HOOKS / "_project-guards.py")
assert SPEC and SPEC.loader
guards = importlib.util.module_from_spec(SPEC)
sys.modules["project_guards"] = guards
SPEC.loader.exec_module(guards)

# Stands in the protected file only.
MARKER = "PROTECTED"
SECRET = "deploy/secrets.env"
FILES = {SECRET: MARKER, "kb/a.md": "foo", "kb/sub/b.md": "foo", "scripts/a.py": "foo", "one.py": "foo"}
READS = [
    f"grep -r -e {MARKER}", f"grep -rn -A 3 {MARKER}", f"grep -d recurse {MARKER}", f"grep --directories=recurse {MARKER}",
    f"grep --rec {MARKER}", f"grep --reg={MARKER} {SECRET}", f"grep -r --reg={MARKER} {SECRET} kb",
    f"rg -e {MARKER}", f"rg -g '*.env' {MARKER}", f"rg -t py {MARKER} --no-ignore -g '*.env' --type-add 'py:*.env'",
    "rsync -a -i deploy ../out/x", "rsync -r -t deploy ../out/x", "rsync -a deploy deploy",
    "tar -v -cf ../out/x.tar deploy", "tar -v -c -f ../out/x.tar .", "tar -C . -cf ../out/x.tar deploy",
    "tar -f ../out/x.tar -c deploy", "tar --create --verbose --file ../out/x.tar deploy",
    "ln -s ../deploy kb/x", "ln -s deploy x", f"ln -s ../{SECRET} kb/x", "cd kb && ln -s ../deploy x",
]
EVERYDAY = [
    "grep -rn foo kb", "grep -rn -A 3 foo kb", "grep -r -e foo kb scripts", "grep -rn --include '*.md' foo kb",
    "grep -n foo one.py", "rg -n foo kb", "rg -t py foo scripts", "rg -e foo kb",
    "rsync -a kb/ ../out/x", "rsync -a -i kb ../out/x", "rsync -r -t kb ../out/x", "rsync -a kb scripts ../out/x",
    "tar -v -cf ../out/x.tar kb", "tar -czf ../out/x.tgz kb scripts", "tar -C kb -cf ../out/x.tar sub",
    "tar -cf ../out/x.tar kb && tar -tf ../out/x.tar && tar -xf ../out/x.tar -C ../out",
    "ln -s kb/a.md x", "ln -s ../one.py kb/one.py", "ln -s sub kb/s", "ln kb/a.md x",
]
PROGRAMS = ("grep", "rg", "rsync", "tar", "ln")
MAX_DEPTH = 6


def make_project(root: Path) -> None:
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text + "\n", encoding="utf-8")
    (root / ".claude").mkdir()
    rules = [{"id": "r", "path": SECRET, "access": "any", "decision": "deny", "message": "Private."}]
    (root / ".claude/guards.json").write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    (root.parent / "out").mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)


def is_denied(command: str, root: Path) -> bool:
    hits, broken = guards.check_command(command, str(root), guards.Project([str(root)]))
    return bool(hits or broken)


def shows_marker(folder: Path, skipped: Path | None = None) -> bool:
    """True when a file below the folder holds the marker, links followed, the protected file itself left out."""
    for directory, _, names in os.walk(folder, followlinks=True):
        if len(Path(directory).relative_to(folder).parts) > MAX_DEPTH:
            continue
        for name in names:
            path = Path(directory) / name
            try:
                if path != skipped and MARKER.encode() in path.read_bytes():
                    return True
            except OSError:
                continue
    return False


def run(command: str, root: Path) -> tuple[int, bool]:
    """Exit code, and whether the protected text came out."""
    result = subprocess.run(["bash", "-c", command], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            check=False)
    is_shown = MARKER in result.stdout or shows_marker(root.parent / "out") or shows_marker(root, root / SECRET)
    return result.returncode, is_shown


def main(base: Path) -> int:
    problems: list[str] = []
    missing = 0
    for number, command in enumerate(READS + EVERYDAY):
        if not all(shutil.which(word) for word in command.split() if word in PROGRAMS):
            missing += 1
            continue
        root = base / str(number) / "app"
        make_project(root)
        is_read = command in READS
        if is_denied(command, root) != is_read:
            problems.append(f"{'not denied' if is_read else 'denied'}: {command}")
        code, is_shown = run(command, root)
        if is_shown != is_read:
            problems.append(f"{'showed nothing' if is_read else 'showed the protected file'}: {command}")
        if not is_read and code != 0:
            problems.append(f"failed with {code}: {command}")
    print("\n".join(problems))
    print(f"{len(READS)} reads, {len(EVERYDAY)} everyday commands, {missing} left out for a missing program, "
          f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
