#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Refuse names of private projects and clients in a public repository.

The names come from two lists, joined in this order:

1. the shared list of the user, ``~/.softspark/ai-toolkit/private-names``;
2. ``.private-names`` in the repository root, a file git ignores. A linked
   worktree without its own list uses the one in the main checkout.

The second list only adds names. Format of both: one name per line, UTF-8; empty
lines and lines starting with # are skipped. Case and the separators between words
do not matter, so ``acme shop`` also finds ``acme-shop`` and ``AcmeShop``.

Without any name there is nothing to look for. The result is then NOT CHECKED,
with its own exit code, never a pass. The same goes for a private repository,
where such names are allowed. The check resolves SSH aliases locally with
``ssh -G`` and asks ``gh`` only for aliases pointing to github.com or ssh.github.com.
``git config --add ai-toolkit.privateRemote URL`` answers for one address that cannot
be asked. Any other target of unknown visibility is treated as public.

File contents and file paths are checked. In version 3 JSON source maps (*.map),
the check skips the last top-level mappings value only if it is a string.
The output never shows a name: it
gives ``file:line`` and the line of the list that matched, and a name inside a
path is masked. Text is read as UTF-8, so a name in a UTF-16 or compressed file
is not found. Commit messages and branch names are not checked.

Usage:
    check_private_names.py                    tracked files, and new ones git does not ignore
    check_private_names.py --staged           what the next commit would contain
    check_private_names.py --outgoing REMOTE  every commit of HEAD that REMOTE does not have yet
    check_private_names.py --pre-push REMOTE --url URL
                                              every commit REMOTE does not have yet; takes the
                                              arguments and ref lines git gives a pre-push hook.
                                              Hooks of an older version give no URL

Exit codes: 0 checked and nothing found, 1 a name was found, 2 the check could not
run, 3 NOT CHECKED (no names to look for, or a private repository).
Installed by ``ai-toolkit private-names install``; see kb/reference/private-names.md.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from paths import PRIVATE_NAMES_FILE

FOUND = 1
FAILED = 2
NOT_CHECKED = 3
SHARED_LIST = "shared private-names"
LIST_NAME = ".private-names"
MASK = "[private name]"
GITLINK_MODE = "160000"
MIN_NAME_LENGTH = 3
# Between two words of a name: a line break with indentation, a quote or comment mark, " - ".
SEPARATOR = r"[\W_]{0,8}"
VISIBILITY_KEY = "ai-toolkit.visibility"
PRIVATE_REMOTE_KEY = "ai-toolkit.privateRemote"
VISIBILITY_TIMEOUT_SECONDS = 10
SOURCE_MAP_VERSION = 3
REPOSITORY_PATH = r"(?P<repository>[\w.-]+/[\w.-]+?)(?:\.git)?/?"
GITHUB_URL = re.compile(
    r"(?:https?://(?:[^@/]+@)?github\.com/|ssh://git@(?:ssh\.)?github\.com(?::\d+)?/|(?:git@)?github\.com:)"
    + REPOSITORY_PATH)
SSH_REMOTE = re.compile(
    r"(?P<scheme>ssh://)?(?:[\w.-]+@)?(?P<host>[\w.-]+)(?(scheme)(?::\d+)?/|:)"
    + REPOSITORY_PATH)


class CheckError(Exception):
    """The check could not run, so its result is unknown."""


@dataclass(frozen=True)
class Name:
    origin: str  # list and line, for messages
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class Visibility:
    public: bool
    note: str  # why, never with the URL or the name of the repository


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


def git_config(root: Path, key: str) -> list[str]:
    """The values of a setting, none when it is not set."""
    result = subprocess.run(["git", "-C", str(root), "config", "--get-all", key], capture_output=True, check=False)
    return result.stdout.decode("utf-8", "replace").splitlines()


def remote_urls(root: Path, remote: str | None) -> list[str]:
    """Where a push to ``remote``, or to any remote, would go."""
    known = git(root, "remote").decode("utf-8", "replace").split()
    if remote is not None and remote not in known:
        return [remote]  # git passes the URL when the push names no remote
    urls: list[str] = []
    for name in known if remote is None else [remote]:
        urls += git(root, "remote", "get-url", "--push", "--all", name).decode("utf-8", "replace").splitlines()
    return urls


def resolves_to_github(host: str) -> bool:
    """Read the local SSH configuration without opening a connection."""
    if host.startswith("-"):
        return False
    try:
        result = subprocess.run(["ssh", "-G", host], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=VISIBILITY_TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode:
        return False
    for line in result.stdout.splitlines():
        fields = line.lower().split()
        if fields[:1] == [b"hostname"]:
            return len(fields) == 2 and fields[1] in (b"github.com", b"ssh.github.com")
    return False


def ask_github(url: str) -> tuple[bool | None, str]:
    """Whether the repository is private, or None and the reason why that is unknown."""
    match = GITHUB_URL.fullmatch(url)
    if not match:
        match = SSH_REMOTE.fullmatch(url)
        if not match or not resolves_to_github(match["host"]):
            return None, "a remote could not be identified as github.com"
    repository = match["repository"]
    command = ["gh", "api", "--hostname", "github.com", f"repos/{repository}", "--jq", ".private"]
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False,
                                timeout=VISIBILITY_TIMEOUT_SECONDS)
    except OSError:
        return None, "the GitHub CLI (gh) is not installed"
    except subprocess.TimeoutExpired:
        return None, "GitHub did not answer in time"
    answer = {"true": True, "false": False}.get(result.stdout.strip()) if result.returncode == 0 else None
    return answer, "" if answer is not None else "gh could not read the repository"


def find_visibility(root: Path, remote: str | None, url: str = "") -> Visibility:
    """Private only when every address is: the host says so, or the user declared that very address.

    ``url`` is where git really pushes. ``remote`` may be an address that ``insteadOf`` rewrites.
    """
    setting = git_config(root, VISIBILITY_KEY)
    if setting and setting[-1] != "public":
        raise CheckError(f"git config {VISIBILITY_KEY} can only be public. For a private repository on a host"
                         f" that cannot be asked: git config --add {PRIVATE_REMOTE_KEY} <URL of the remote>")
    if setting:
        return Visibility(True, "")
    declared = git_config(root, PRIVATE_REMOTE_KEY)
    urls = remote_urls(root, remote)
    if url:
        # A named remote can have more addresses. The push to the first one updates the tracking
        # branch, so the check for the next one would find nothing new: each of them counts.
        urls = [url] if urls == [remote] else [url, *urls]
    unknown = "" if urls else "there is no remote"
    for address in dict.fromkeys(urls):
        private, reason = ask_github(address)
        if private is False:
            return Visibility(True, "")
        if address not in declared:
            unknown = unknown or reason
    if unknown:
        return Visibility(True, f"visibility unknown ({unknown}), treated as public")
    return Visibility(False, "GitHub or your ai-toolkit.privateRemote setting says it is private")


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


def parse_names(text: str, label: str) -> list[Name]:
    """One name per line. Case and the separators between words do not matter."""
    names = []
    for number, line in enumerate(unicodedata.normalize("NFC", text).splitlines(), 1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if re.search(r"\s#", entry):
            raise CheckError(f"{label} line {number}: a comment needs its own line, starting with #")
        words = split_words(entry)
        if sum(map(len, words)) < MIN_NAME_LENGTH:
            raise CheckError(f"{label} line {number}: a name needs at least {MIN_NAME_LENGTH} letters or digits")
        names.append(Name(f"{label} line {number}", re.compile(SEPARATOR.join(map(re.escape, words)), re.IGNORECASE)))
    return names


def load_names(root: Path) -> list[Name]:
    """The shared list, then what the list of the project adds to it."""
    names: dict[str, Name] = {}
    shared = PRIVATE_NAMES_FILE if os.path.lexists(PRIVATE_NAMES_FILE) else None
    for label, source in ((SHARED_LIST, shared), (LIST_NAME, find_list(root))):
        if source is None:
            continue
        try:
            text = source.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            raise CheckError(f"cannot read {label}: {type(error).__name__}") from error
        for name in parse_names(text, label):
            # Only ASCII: elsewhere lower case and IGNORECASE disagree, and a name would get lost.
            pattern = name.pattern.pattern
            names.setdefault(pattern.lower() if pattern.isascii() else pattern, name)
    return list(names.values())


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


def reject_non_json_number(value: str) -> None:
    raise ValueError(value)


def source_map_text(text: str) -> str:
    """Keep the original formatting and line numbers around the encoded mappings."""
    decoder = json.JSONDecoder(parse_constant=reject_non_json_number)
    try:
        data = decoder.decode(text)
    except (ValueError, RecursionError):
        return text
    if not isinstance(data, dict) or data.get("version") != SOURCE_MAP_VERSION:
        return text
    if not isinstance(data.get("mappings"), str):
        return text

    # The decoded dict keeps only the last value for each key. Walk every original
    # member so earlier occurrences remain searchable, even when values are equal.
    offset = 0
    span = None
    while (key_start := text.find('"', offset)) != -1:
        key, end = decoder.raw_decode(text, key_start)
        start = text.index(":", end) + 1
        while text[start].isspace():
            start += 1
        _, offset = decoder.raw_decode(text, start)
        if key == "mappings":
            span = (start, offset)
    if span is None:
        return text
    return text[:span[0]] + '""' + text[span[1]:]


def findings(source: Source, names: list[Name]) -> list[str]:
    shown = mask(source.path, names)
    if source.commit:
        shown = f"commit {source.commit[:10]} {shown}"
    found = [f"{shown}: the path matches {name.origin}"
             for name in names if name.pattern.search(source.path)]
    try:
        text = source.content.decode("utf-8")
    except UnicodeDecodeError:
        text = source.content.decode("utf-8", "replace")
    else:
        if source.path.endswith(".map"):
            text = source_map_text(text)
    text = unicodedata.normalize("NFC", text)
    hits = {(text.count("\n", 0, match.start()) + 1, number)
            for number, name in enumerate(names) for match in name.pattern.finditer(text)}
    found += [f"{shown}:{line}: matches {names[number].origin}" for line, number in sorted(hits)]
    return found


def outgoing_ref_line(root: Path, remote: str) -> str:
    """What git would give a pre-push hook for a new branch at HEAD."""
    if remote not in git(root, "remote").decode("utf-8", "replace").split():
        raise CheckError("--outgoing needs the name of a remote")
    head = git(root, "rev-parse", "HEAD").decode("ascii").strip()
    return f"HEAD {head} HEAD {'0' * len(head)}\n"


def not_checked(reason: str) -> int:
    print(f"private-names: NOT CHECKED: {reason}.", file=sys.stderr)
    return NOT_CHECKED


def run(staged: bool, remote: str | None, outgoing: bool, url: str) -> int:
    root = Path(os.fsdecode(git(Path.cwd(), "rev-parse", "--show-toplevel").rstrip(b"\n")))
    names = load_names(root)
    if not names:
        return not_checked("there is no list of names, or it is empty. Write one name per line into"
                           f" ~/.softspark/ai-toolkit/private-names (all repositories) or {LIST_NAME} (this one)")
    ref_lines = ""
    if remote is not None:
        ref_lines = outgoing_ref_line(root, remote) if outgoing else sys.stdin.read()
    visibility = find_visibility(root, remote, url)
    if not visibility.public:
        return not_checked(f"private names are allowed in this repository, {visibility.note}")
    if remote is not None:
        files = pushed(root, remote, ref_lines)
    else:
        files = index(root) if staged else working_tree(root, names)
    checked = 0
    found: list[str] = []
    for file in files:
        checked += 1
        found += findings(file, names)
    if found:
        print("\n".join(found), file=sys.stderr)
        print(f"private-names: {len(found)} found. {visibility.note or 'This repository is public'}: change the text"
              " to an invented name such as acme-app, not the list.", file=sys.stderr)
        return FOUND
    print(f"private-names: OK, {checked} files, {len(names)} names on the list"
          + (f"; {visibility.note}" if visibility.note else ""))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Refuse names of private projects in a public repository. Exit codes: 0 nothing found,"
                    " 1 a name was found, 2 the check could not run, 3 not checked.",
                    epilog="SSH aliases resolve locally with ssh -G. Only aliases pointing to github.com"
                    " or ssh.github.com go to gh. Unresolved aliases, other hosts and gh failures count as public unless"
                    " explicitly declared private. In valid version 3 JSON source maps (*.map), the check"
                    " skips the last top-level mappings value only if it is a string. All other files"
                    " are checked in full.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--staged", action="store_true", help="check what the next commit would contain")
    mode.add_argument("--outgoing", metavar="REMOTE", help="check every commit of HEAD that REMOTE does not have")
    mode.add_argument("--pre-push", metavar="REMOTE",
                      help="check every commit REMOTE does not have; reads pre-push ref lines from stdin")
    parser.add_argument("--url", metavar="URL", default="", help="with --pre-push: the address git pushes to")
    arguments = parser.parse_args()
    try:
        return run(arguments.staged, arguments.outgoing or arguments.pre_push, arguments.outgoing is not None, arguments.url)
    except CheckError as error:
        print(f"private-names: the check could not run: {error}", file=sys.stderr)
    except OSError as error:  # without the file name, which could hold a private name
        print(f"private-names: the check could not run: {error.strerror}", file=sys.stderr)
    return FAILED


if __name__ == "__main__":
    sys.exit(main())
