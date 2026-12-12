#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Pin an explainer's `path:line` sources to the commit they were read at.

Usage: pin_sources.py [--repo DIR] path:LINE path:START-END ...

Each source is checked against HEAD: the file must be in that commit, the
lines must exist there, and the working copy must not differ from it (or the
cited lines may not be the committed ones). Prints JSON with the commit, one
entry per source (status, the first cited line, a permalink for GitHub and
GitLab remotes) and exits 1 when any source is not backed by the commit.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any

REF = re.compile(r"^(?P<path>.+):(?P<start>\d+)(?:-(?P<end>\d+))?$")
REMOTE = re.compile(r"^(?:[a-z+]+://)?(?:[^@/]+@)?(?P<host>[^/:]+)[:/](?P<repo>.+?)(?:\.git)?/?$")
EXCERPT = 120


def git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)


def ssh_hostname(alias: str) -> str:
    """The host an SSH config alias stands for (`ssh -G` reads config, never connects)."""
    try:
        shown = subprocess.run(["ssh", "-G", alias], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return alias
    for line in shown.stdout.splitlines():
        key, _, value = line.partition(" ")
        if key == "hostname" and value:
            return value.strip()
    return alias


def permalink(remote: str, sha: str, path: str, start: int, end: int) -> str | None:
    match = REMOTE.match(remote.strip())
    if not match:
        return None
    host, name = match["host"], match["repo"]
    if not remote.startswith(("http://", "https://")):
        host = ssh_hostname(host)  # an alias such as `work` or `github.com-work`
    if host == "github.com":
        lines = f"L{start}" if start == end else f"L{start}-L{end}"
        return f"https://github.com/{name}/blob/{sha}/{path}#{lines}"
    if "gitlab" in host:
        lines = f"L{start}" if start == end else f"L{start}-{end}"
        return f"https://{host}/{name}/-/blob/{sha}/{path}#{lines}"
    return None


def parse(ref: str) -> tuple[str, int, int] | None:
    match = REF.match(ref)
    if not match:
        return None
    path = PurePosixPath(match["path"])
    start = int(match["start"])
    end = int(match["end"] or start)
    if path.is_absolute() or ".." in path.parts or start < 1 or end < start:
        return None
    return str(path), start, end


def check(repo: Path, sha: str, remote: str, ref: str) -> dict[str, Any]:
    entry: dict[str, Any] = {"ref": ref, "status": "BAD_REF", "url": None}
    parsed = parse(ref)
    if parsed is None:
        return entry
    path, start, end = parsed
    entry.update(path=path, start=start, end=end)
    shown = git(repo, "show", f"{sha}:{path}")
    if shown.returncode != 0:
        entry["status"] = "NOT_IN_COMMIT"
        return entry
    lines = shown.stdout.splitlines()
    if end > len(lines):
        entry["status"] = "OUT_OF_RANGE"
        return entry
    entry["firstLine"] = lines[start - 1].strip()[:EXCERPT]
    if git(repo, "diff", "--quiet", sha, "--", path).returncode != 0:
        entry["status"] = "CHANGED_SINCE_COMMIT"
        return entry
    entry["status"] = "OK"
    entry["url"] = permalink(remote, sha, path, start, end)
    return entry


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Pin path:line sources to the HEAD commit.")
    parser.add_argument("--repo", default=".", help="repository the sources are in (default: .)")
    parser.add_argument("refs", nargs="+", metavar="path:LINE[-END]")
    args = parser.parse_args(argv)
    top = git(Path(args.repo), "rev-parse", "--show-toplevel")
    if top.returncode != 0:
        print(json.dumps({"error": "not a git repository"}))
        return 2
    repo = Path(top.stdout.strip())
    sha = git(repo, "rev-parse", "HEAD").stdout.strip()
    remote = git(repo, "remote", "get-url", "origin").stdout
    sources = [check(repo, sha, remote, ref) for ref in args.refs]
    print(json.dumps({"commit": sha, "sources": sources}, indent=2))
    return 0 if all(s["status"] == "OK" for s in sources) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
