#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Refuse names of private projects and clients in this public repository.

The names come from ``.private-names`` in the repository root, a file git
ignores; ``.private-names.example`` describes the format. A linked worktree
without its own list uses the one in the main checkout. Without a list there is
nothing to check and the script passes, saying so.

File contents and file paths are checked. The output never shows a name: it
gives ``file:line`` and the line of the list that matched, and a name inside a
path is masked.

Usage:
    check_private_names.py            tracked files, and new ones git does not ignore
    check_private_names.py --staged   what the next commit would contain

Exit codes: 0 nothing found or nothing to check, 1 a name was found,
2 the list or the repository could not be read.
Repository tooling, not shipped: package.json "files" excludes this file.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

LIST_NAME = ".private-names"
MASK = "[private name]"
GITLINK_MODE = "160000"


class CheckError(Exception):
    """The check could not run, so its result is unknown."""


@dataclass(frozen=True)
class Name:
    list_line: int
    pattern: re.Pattern[str]


def git(root: Path, *arguments: str, stdin: bytes = b"") -> bytes:
    result = subprocess.run(["git", "-C", str(root), *arguments], input=stdin, capture_output=True, check=False)
    if result.returncode != 0:
        raise CheckError(f"git {arguments[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def find_list(root: Path) -> Path | None:
    """The list of this checkout, else the one of the main checkout."""
    common = os.fsdecode(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip(b"\n"))
    for directory in (root, Path(common).parent):
        candidate = directory / LIST_NAME
        if candidate.exists():
            return candidate
    return None


def parse_names(text: str) -> list[Name]:
    """One name per line. Case and the separators between words do not matter."""
    names = []
    for number, line in enumerate(text.splitlines(), 1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        words = re.findall(r"[^\W_]+", entry)
        if sum(map(len, words)) < 3:
            raise CheckError(f"{LIST_NAME} line {number}: a name needs at least 3 letters or digits")
        names.append(Name(number, re.compile(r"[\W_]?".join(map(re.escape, words)), re.IGNORECASE)))
    return names


def working_tree(root: Path) -> Iterator[tuple[str, bytes]]:
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for raw in sorted(set(listed.split(b"\0")) - {b""}):
        path = root / os.fsdecode(raw)
        if path.is_symlink():
            content = os.fsencode(os.readlink(path))
        elif path.is_file():
            content = path.read_bytes()
        else:
            continue  # deleted but not staged, or a submodule
        yield raw.decode("utf-8", "replace"), content


def index(root: Path) -> Iterator[tuple[str, bytes]]:
    entries = []
    for record in git(root, "ls-files", "-z", "--stage").split(b"\0"):
        if record:
            meta, raw = record.split(b"\t", 1)
            mode, blob, _stage = meta.decode("ascii").split()
            if mode != GITLINK_MODE:
                entries.append((raw.decode("utf-8", "replace"), blob))
    output = git(root, "cat-file", "--batch", stdin="".join(f"{blob}\n" for _, blob in entries).encode("ascii"))
    position = 0
    for path, _ in entries:
        header_end = output.index(b"\n", position)
        size = int(output[position:header_end].split()[-1])
        yield path, output[header_end + 1:header_end + 1 + size]
        position = header_end + 1 + size + 1


def findings(path: str, content: bytes, names: list[Name]) -> list[str]:
    shown = path
    for name in names:
        shown = name.pattern.sub(MASK, shown)
    found = [f"{shown}: the path matches {LIST_NAME} line {name.list_line}"
             for name in names if name.pattern.search(path)]
    text = content.decode("utf-8", "replace")
    hits = {(text.count("\n", 0, match.start()) + 1, name.list_line)
            for name in names for match in name.pattern.finditer(text)}
    found += [f"{shown}:{line}: matches {LIST_NAME} line {list_line}" for line, list_line in sorted(hits)]
    return found


def run(staged: bool) -> int:
    root = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel").rstrip(b"\n")))
    source = find_list(root)
    if source is None:
        print(f"private-names: nothing to check, there is no {LIST_NAME} file (format: {LIST_NAME}.example)")
        return 0
    try:
        names = parse_names(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as error:
        raise CheckError(f"cannot read {LIST_NAME}: {type(error).__name__}") from error
    if not names:
        print(f"private-names: nothing to check, {LIST_NAME} has no names")
        return 0
    checked = 0
    found: list[str] = []
    for path, content in index(root) if staged else working_tree(root):
        checked += 1
        found += findings(path, content, names)
    if found:
        print("\n".join(found), file=sys.stderr)
        print(f"private-names: {len(found)} found. This repository is public: use an invented name"
              " such as acme-app.", file=sys.stderr)
        return 1
    print(f"private-names: OK, {checked} files, {len(names)} names on the list")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Refuse names of private projects in this public repository.")
    parser.add_argument("--staged", action="store_true", help="check what the next commit would contain")
    try:
        return run(parser.parse_args().staged)
    except CheckError as error:
        print(f"private-names: the check could not run: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
