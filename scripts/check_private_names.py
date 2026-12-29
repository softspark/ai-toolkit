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
path is masked. Text is read as UTF-8, so a name in a UTF-16 or compressed file
is not found.

Usage:
    check_private_names.py                    tracked files, and new ones git does not ignore
    check_private_names.py --staged           what the next commit would contain
    check_private_names.py --pre-push REMOTE  every commit REMOTE does not have yet;
                                              reads the ref lines git gives a pre-push hook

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
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

LIST_NAME = ".private-names"
MASK = "[private name]"
GITLINK_MODE = "160000"
MIN_NAME_LENGTH = 3
# Between two words of a name: a line break with indentation, a quote or comment mark, " - ".
SEPARATOR = r"[\W_]{0,8}"


class CheckError(Exception):
    """The check could not run, so its result is unknown."""


@dataclass(frozen=True)
class Name:
    list_line: int
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class Source:
    """One file to check. ``commit`` is empty outside the pre-push check."""

    path: str
    content: bytes
    commit: str = ""


def git(root: Path, *arguments: str, stdin: bytes = b"") -> bytes:
    try:
        result = subprocess.run(["git", "-C", str(root), *arguments], input=stdin, capture_output=True, check=False)
    except OSError as error:
        raise CheckError(f"cannot run git: {error.strerror}") from error
    if result.returncode != 0:
        raise CheckError(f"git {arguments[0]} failed: {result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def find_list(root: Path) -> Path | None:
    """The list of this checkout, else the one of the main checkout."""
    common = os.fsdecode(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").rstrip(b"\n"))
    for directory in (root, Path(common).parent):
        candidate = directory / LIST_NAME
        if os.path.lexists(candidate):
            return candidate
    return None


def split_words(entry: str) -> list[str]:
    """Words of a list entry: ``acme shop``, ``acme-shop`` and ``AcmeShop`` are two each."""
    words = []
    for run in re.findall(r"[^\W_]+", entry):
        start = 0
        for i in range(1, len(run)):
            after_acronym = run[i - 1].isupper() and run[i + 1:i + 2].islower()
            if run[i].isupper() and (not run[i - 1].isupper() or after_acronym):
                words.append(run[start:i])
                start = i
        words.append(run[start:])
    return words


def parse_names(text: str) -> list[Name]:
    """One name per line. Case and the separators between words do not matter."""
    names = []
    for number, line in enumerate(unicodedata.normalize("NFC", text).splitlines(), 1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if re.search(r"\s#", entry):
            raise CheckError(f"{LIST_NAME} line {number}: a comment needs its own line, starting with #")
        words = split_words(entry)
        if sum(map(len, words)) < MIN_NAME_LENGTH:
            raise CheckError(f"{LIST_NAME} line {number}: a name needs at least {MIN_NAME_LENGTH} letters or digits")
        names.append(Name(number, re.compile(SEPARATOR.join(map(re.escape, words)), re.IGNORECASE)))
    return names


def mask(path: str, names: list[Name]) -> str:
    """The path with every name hidden. Names that overlap are hidden together."""
    merged: list[tuple[int, int]] = []
    for start, end in sorted(match.span() for name in names for match in name.pattern.finditer(path)):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    for start, end in reversed(merged):
        path = path[:start] + MASK + path[end:]
    return path


def decode_path(raw: bytes) -> str:
    return unicodedata.normalize("NFC", raw.decode("utf-8", "replace"))


def working_tree(root: Path, names: list[Name]) -> Iterator[Source]:
    listed = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    for raw in sorted(set(listed.split(b"\0")) - {b""}):
        path = root / os.fsdecode(raw)
        try:
            if path.is_symlink():
                content = os.fsencode(os.readlink(path))
            elif path.is_file():
                content = path.read_bytes()
            else:
                continue  # deleted but not staged, or a submodule
        except OSError as error:
            raise CheckError(f"cannot read {mask(decode_path(raw), names)}: {error.strerror}") from error
        yield Source(decode_path(raw), content)


def blobs(root: Path, entries: list[tuple[str, str]], commit: str = "") -> Iterator[Source]:
    """Contents of (path, object id) entries."""
    output = git(root, "cat-file", "--batch", stdin="".join(f"{blob}\n" for _, blob in entries).encode("ascii"))
    position = 0
    for path, blob in entries:
        header_end = output.index(b"\n", position)
        header = output[position:header_end].split()
        if len(header) != 3:  # "<id> missing"
            raise CheckError(f"git object {blob} is missing")
        size = int(header[2])
        yield Source(path, output[header_end + 1:header_end + 1 + size], commit)
        position = header_end + 1 + size + 1


def index(root: Path) -> Iterator[Source]:
    entries = []
    for record in git(root, "ls-files", "-z", "--stage").split(b"\0"):
        if record:
            meta, raw = record.split(b"\t", 1)
            mode, blob, _stage = meta.decode("ascii").split()
            if mode != GITLINK_MODE:
                entries.append((decode_path(raw), blob))
    yield from blobs(root, entries)


def outgoing_commits(root: Path, remote: str, ref_lines: str) -> list[str]:
    """Commits of a push that the remote does not have, oldest first."""
    commits: dict[str, None] = {}
    for line in ref_lines.splitlines():
        if not line.strip():
            continue
        try:
            _local_ref, local_id, _remote_ref, remote_id = line.split()
        except ValueError as error:
            raise CheckError("unexpected input, expected the ref lines of a pre-push hook") from error
        if not local_id.strip("0"):
            continue  # the push deletes this ref
        known = [f"--remotes={remote}"]
        if remote_id.strip("0"):
            known.append(remote_id)  # --ignore-missing: it may not have been fetched
        listed = git(root, "rev-list", "--reverse", "--ignore-missing", local_id, "--not", *known)
        commits.update(dict.fromkeys(listed.decode("ascii").split()))
    return list(commits)


def pushed(root: Path, remote: str, ref_lines: str) -> Iterator[Source]:
    """Every file of every outgoing commit; one that did not change is read once."""
    seen: set[tuple[str, str]] = set()
    for commit in outgoing_commits(root, remote, ref_lines):
        entries = []
        for record in git(root, "ls-tree", "-r", "-z", commit).split(b"\0"):
            if record:
                meta, raw = record.split(b"\t", 1)
                mode, _type, blob = meta.decode("ascii").split()
                entry = (decode_path(raw), blob)
                if mode != GITLINK_MODE and entry not in seen:
                    seen.add(entry)
                    entries.append(entry)
        yield from blobs(root, entries, commit)


def findings(source: Source, names: list[Name]) -> list[str]:
    shown = mask(source.path, names)
    if source.commit:
        shown = f"commit {source.commit[:10]} {shown}"
    found = [f"{shown}: the path matches {LIST_NAME} line {name.list_line}"
             for name in names if name.pattern.search(source.path)]
    text = unicodedata.normalize("NFC", source.content.decode("utf-8", "replace"))
    hits = {(text.count("\n", 0, match.start()) + 1, name.list_line)
            for name in names for match in name.pattern.finditer(text)}
    found += [f"{shown}:{line}: matches {LIST_NAME} line {list_line}" for line, list_line in sorted(hits)]
    return found


def run(staged: bool, remote: str | None) -> int:
    root = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel").rstrip(b"\n")))
    source = find_list(root)
    if source is None:
        print(f"private-names: nothing to check, there is no {LIST_NAME} file (format: {LIST_NAME}.example)")
        return 0
    try:
        names = parse_names(source.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError) as error:
        raise CheckError(f"cannot read {LIST_NAME}: {type(error).__name__}") from error
    if not names:
        print(f"private-names: nothing to check, {LIST_NAME} has no names")
        return 0
    if remote is not None:
        files = pushed(root, remote, sys.stdin.read())
    else:
        files = index(root) if staged else working_tree(root, names)
    checked = 0
    found: list[str] = []
    for file in files:
        checked += 1
        found += findings(file, names)
    if found:
        print("\n".join(found), file=sys.stderr)
        print(f"private-names: {len(found)} found. This repository is public: use an invented name"
              " such as acme-app.", file=sys.stderr)
        return 1
    print(f"private-names: OK, {checked} files, {len(names)} names on the list")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Refuse names of private projects in this public repository.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="check what the next commit would contain")
    mode.add_argument("--pre-push", metavar="REMOTE",
                      help="check every commit REMOTE does not have; reads pre-push ref lines from stdin")
    arguments = parser.parse_args()
    try:
        return run(arguments.staged, arguments.pre_push)
    except CheckError as error:
        print(f"private-names: the check could not run: {error}", file=sys.stderr)
    except OSError as error:  # without the file name, which could hold a private name
        print(f"private-names: the check could not run: {error.strerror}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
