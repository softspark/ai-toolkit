#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Run the real programs on copies the project guard denies as a write, and on ones it allows.

The rule protects one file against changes only. A denied command must change that file when it
runs, or fail: where a program takes no options behind its paths, it stops. An allowed command must
leave the file as it is. Used by test_hooks.bats, so that the release runs it with the rsync, cp and
install of Linux and of macOS. A command whose program is not installed is still decided by the
guard, but not run: the output then says NOT CHECKED with the name of the program.
Usage: guard_write_cases.py EMPTY_DIRECTORY
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from guard_read_cases import guards

MARKER = "PROTECTED\n"
SECRET = "deploy/secrets.env"
FILES = {SECRET: MARKER, "kb/a.md": "foo\n", "kb/sub/b.md": "foo\n", "one.py": "foo\n",
         "../in/new": "new\n", "../in/secrets.env": "new\n"}
WRITES = [
    f"rsync -a ../in/new {SECRET} -e ssh", f"rsync -a ../in/new {SECRET} --exclude y", f"rsync -t ../in/new {SECRET}",
    f"rsync -tv ../in/new {SECRET}", "rsync -a ../in/secrets.env deploy --timeout 5", f"rsync ../in/new {SECRET} -ve ssh",
    f"cp ../in/new {SECRET} -S .bak", f"cp ../in/new {SECRET} --no-preserve mode", "cp -at deploy ../in/secrets.env",
    "cp --target deploy ../in/secrets.env", f"install ../in/new {SECRET} -m 600", "install -Dt deploy ../in/secrets.env",
    f"ln -sfb ../in/new {SECRET} -S .bak", "mv -vt deploy ../in/secrets.env",
]
EVERYDAY = [
    f"rsync -a {SECRET} ../out/", f"rsync -a -e ssh {SECRET} ../out/", "rsync -t one.py ../out/", "rsync -a kb/ ../out/x",
    f"cp -p {SECRET} ../out/", f"cp {SECRET} ../out/copy", f"install -m 600 {SECRET} ../out/copy", "mv kb/a.md kb/b.md",
    "cp ../in/new kb/new",
]
# Options behind the paths: not every program takes them there, so one of these may fail.
OPTIONS_BEHIND = [
    f"rsync -a {SECRET} ../out/ -e ssh", f"rsync -a {SECRET} ../out/ --exclude y", "rsync -a kb/ ../out/x --exclude sub",
    "rsync -a ../in/new kb/ -e ssh", f"cp {SECRET} ../out/ -S .bak", f"cp -p {SECRET} ../out/ -v",
    f"install {SECRET} ../out/copy -m 600", "cp -at kb ../in/new",
]


def make_project(root: Path) -> None:
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    (root / ".claude").mkdir()
    rules = [{"id": "r", "path": SECRET, "decision": "deny", "message": "Private."}]
    (root / ".claude/guards.json").write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    (root.parent / "out").mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)


def is_denied(command: str, root: Path) -> bool:
    hits, broken = guards.check_command(command, str(root), guards.Project([str(root)]))
    return bool(hits or broken)


def run(command: str, root: Path) -> tuple[int, bool]:
    """Exit code, and whether the protected file is no longer what it was."""
    result = subprocess.run(["bash", "-c", command], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    secret = root / SECRET
    is_changed = secret.is_symlink() or not secret.is_file() or secret.read_bytes() != MARKER.encode()
    return result.returncode, is_changed


def main(base: Path) -> int:
    problems: list[str] = []
    failed = 0
    missing: dict[str, int] = {}
    for number, command in enumerate(WRITES + EVERYDAY + OPTIONS_BEHIND):
        root = base / str(number) / "app"
        make_project(root)
        is_write = command in WRITES
        if is_denied(command, root) != is_write:
            problems.append(f"{'not denied' if is_write else 'denied'}: {command}")
        program = command.split()[0]
        if not shutil.which(program):
            missing[program] = missing.get(program, 0) + 1
            continue
        code, is_changed = run(command, root)
        if is_write and not is_changed and code == 0:
            problems.append(f"ran and changed nothing: {command}")
        if not is_write and is_changed:
            problems.append(f"changed the protected file: {command}")
        if command in EVERYDAY and code != 0:
            problems.append(f"failed with {code}: {command}")
        failed += command in OPTIONS_BEHIND and code != 0
    print("\n".join(problems))
    for program, count in missing.items():
        print(f"NOT CHECKED: {program} is not installed, so {count} commands were decided by the guard but not run")
    print(f"{len(WRITES)} writes, {len(EVERYDAY) + len(OPTIONS_BEHIND)} everyday commands, {sum(missing.values())} not run "
          f"for a missing program, {failed} with options behind the paths that the program refused, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
