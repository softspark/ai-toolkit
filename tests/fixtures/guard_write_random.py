#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Run random copies with the real programs and compare them with what the project guard decides.

Not part of any gate: run it by hand after a change to the files a copy is said to write. The rule
protects one file against changes only. Every command gets a new project, is decided by the guard
and is then run. A command the guard allows must leave the protected file as it is. With --before,
the decisions (deny, ask or allow) are compared with those of another copy of the hooks, saved earlier
with --save for the same commands: none may be milder here. Sources are single files; a copy of a whole directory
over the one that holds the file is a known limit and is not drawn.
Usage: guard_write_random.py EMPTY_DIRECTORY [--count N] [--seed N] [--hooks DIR] [--save FILE] [--before FILE]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

MARKER = "PROTECTED\n"
SECRET = "deploy/secrets.env"
FILES = {SECRET: MARKER, "kb/a.md": "foo\n", "one.py": "foo\n", "deploy/app.conf": "foo\n",
         "../in/new": "new\n", "../in/secrets.env": "new\n"}
SOURCES = ["../in/new", "../in/secrets.env", "kb/a.md", "one.py", SECRET, "deploy/app.conf"]
TARGETS = [SECRET, SECRET, "./" + SECRET, "kb/../" + SECRET, "deploy/", "deploy", "../out/", "../out/copy", "kb/", "kb/a.md"]
SHELL_MADE = ["$OPTS", "${OPTS:-}", "{-e,ssh}", '${OPTS[@]+"${OPTS[@]}"}', "$(true)"]
# Per program: options without a value, and options with one.
OPTIONS = {
    "rsync": (["-a", "-v", "-t", "-r", "-tv", "-av", "-rt", "-c", "-I", "-i", "--times", "--checksum", "--delete", "--inplace"],
              ["-e ssh", "--rsh ssh", "--exclude y", "--exclude=y", "--timeout 5", "--bwlimit 1000", "-f '- y'",
               "--chmod u+rw", "-B 1024", "--max-size 1m", "--include one", "--modify-window 1"]),
    "cp": (["-p", "-f", "-v", "-a", "-b"], ["-S .bak", "--suffix .bak", "--no-preserve mode", "--sparse always", "-S -tmp"]),
    "install": (["-p", "-v", "-b"], ["-m 600", "--mode 600", "-S .bak"]),
    "ln": (["-f", "-s", "-sf", "-v", "-sfb"], ["-S .bak", "--suffix .bak"]),
    "mv": (["-f", "-v", "-b"], ["-S .bak", "--suffix .bak"]),
}
TARGET_OPTIONS = ["-t", "-vt", "--target-directory", "--target"]
STRICTNESS = {"allow": 0, "ask": 1, "deny": 2}


def load_guard(hooks: Path) -> Any:
    sys.path.insert(0, str(hooks))
    spec = importlib.util.spec_from_file_location("project_guards", hooks / "_project-guards.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["project_guards"] = module
    spec.loader.exec_module(module)
    return module


def draw(rng: random.Random) -> str:
    program = "rsync" if rng.random() < 0.6 else rng.choice(["cp", "install", "ln", "mv"])
    plain, valued = OPTIONS[program]

    def options(most: int) -> list[str]:
        return [rng.choice(valued if rng.random() < 0.5 else plain) for _ in range(rng.randint(0, most))]

    words = [program, *options(2)]
    sources = [rng.choice(SOURCES) for _ in range(rng.choice([1, 1, 1, 2]))]
    if program != "rsync" and rng.random() < 0.2:
        named = [rng.choice(TARGET_OPTIONS), rng.choice(["deploy", "deploy/", "../out", "kb"])]
        words += [*named, *sources] if rng.random() < 0.5 else [*sources, *named]
    else:
        for source in sources:
            words += [source, *options(1 if rng.random() < 0.3 else 0)]
        words += [rng.choice(TARGETS), *options(2 if rng.random() < 0.6 else 0)]
    roll = rng.random()
    if roll < 0.06:
        words.insert(rng.randint(1, len(words)), "--")
    elif roll < 0.18:
        words.append(rng.choice(SHELL_MADE))
    return " ".join(words)


def make_project(root: Path) -> None:
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    (root / ".claude").mkdir()
    rules = [{"id": "r", "path": SECRET, "decision": "deny", "message": "Private."}]
    (root / ".claude/guards.json").write_text(json.dumps({"version": 1, "rules": rules}), encoding="utf-8")
    (root.parent / "out").mkdir()
    subprocess.run(["git", "init", "-q", str(root)], check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare random copies run for real with the decisions of the guard.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--count", type=int, default=300)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--hooks", type=Path, default=Path(__file__).resolve().parents[2] / "app" / "hooks")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--before", type=Path)
    args = parser.parse_args()
    missing = [program for program in OPTIONS if not shutil.which(program)]
    if missing:
        print(f"NOT CHECKED: {', '.join(missing)} not installed")
        return 3
    guards = load_guard(args.hooks.resolve())
    rng = random.Random(args.seed)
    commands = list(dict.fromkeys(draw(rng) for _ in range(args.count)))
    rows: dict[str, dict[str, object]] = {}
    for number, command in enumerate(commands):
        root = args.directory / str(number) / "app"
        make_project(root)
        hits, broken = guards.check_command(command, str(root), guards.Project([str(root)]))
        result = subprocess.run(["bash", "-c", command], cwd=root, stdin=subprocess.DEVNULL, capture_output=True, check=False)
        secret = root / SECRET
        is_changed = secret.is_symlink() or not secret.is_file() or secret.read_bytes() != MARKER.encode()
        is_denied = bool(broken) or any(rule.decision == "deny" for rule in hits)
        rows[command] = {"decision": "deny" if is_denied else "ask" if hits else "allow",
                         "denied": bool(hits or broken), "changed": is_changed, "exit": result.returncode}
        shutil.rmtree(args.directory / str(number))
    if args.save:
        args.save.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    unsafe = [command for command, row in rows.items() if not row["denied"] and row["changed"]]
    strict = sum(1 for row in rows.values() if row["denied"] and not row["changed"])
    print(f"{len(rows)} commands, {sum(1 for row in rows.values() if row['denied'])} denied, "
          f"{len(unsafe)} allowed that changed the protected file, {strict} denied that left it as it was")
    print("\n".join(f"allowed and changed the file: {command}" for command in unsafe))
    loosened: list[str] = []
    if args.before:
        before = json.loads(args.before.read_text(encoding="utf-8"))
        if not rows or set(rows) != set(before):
            print(f"NOT COMPARED: {args.before} holds other commands; save it with the same --count and --seed")
            return 3
        change = {command: STRICTNESS[str(rows[command]["decision"])] - STRICTNESS[before[command]["decision"]]
                  for command in rows}
        loosened = [command for command in rows if change[command] < 0]
        tightened = [command for command in rows if change[command] > 0]
        needed = sum(1 for command in tightened if rows[command]["changed"])
        print(f"against {args.before}: {len(rows)} commands, {len(tightened)} stricter "
              f"({needed} of them change the file), {len(loosened)} milder")
        print("\n".join(f"milder, {before[command]['decision']} -> {rows[command]['decision']}: {command}"
                        for command in loosened))
        print("\n".join(f"stricter, file intact: {command}" for command in tightened if not rows[command]["changed"]))
    return 1 if unsafe or loosened else 0


if __name__ == "__main__":
    sys.exit(main())
