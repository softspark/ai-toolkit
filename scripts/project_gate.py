#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Run the toolkit's own gates on a project: file size and line length.

Usage:
    ai-toolkit gate run [fileSize] [lineLength] [--changed | --files-from -] [--json]

Without names every gate runs that is not off. Limits, exclusions and modes come
from .ai-toolkit/config.json (`ai-toolkit config show`); by default both are off.

  --changed       only files that differ from HEAD, untracked ones included
  --files-from -  only the files named on stdin, one per line (the Stop hook);
                  another pinned toolkit version is not an error here, because
                  the hook reports it and still has to check the files
  --json          machine-readable result

Exit codes: 0 passed (a gate in `warn` mode never fails), 1 a gate in `block`
mode failed, 2 bad usage, invalid settings or another toolkit version pinned.

Stdlib-only. Deployed to ~/.softspark/ai-toolkit/scripts/ with the hooks.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project_settings import CONFIG_PATH, ProjectSettings, load_project_settings  # noqa: E402

EXIT_FAILED = 1
EXIT_INVALID = 2
MAX_SHOWN = 20

# The same file selection as `refactor-scan.py --oversized` in app/skills/refactor,
# which has to stay self-contained; tests/python/test_project_gate.py compares them.
SOURCE_EXTS = frozenset({
    ".py", ".ts", ".js", ".tsx", ".jsx", ".go", ".php", ".dart",
    ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".java", ".kt", ".kts", ".swift", ".m", ".mm",
    ".c", ".cc", ".cpp", ".cxx", ".h", ".hpp", ".cs", ".rs", ".rb", ".scala", ".sh", ".css", ".scss",
})
IGNORE_DIRS = frozenset({
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "vendor", ".cache",
    "migrations", "Migrations", "vendored", "third_party", "Pods", ".dart_tool", ".nuxt", ".output", "coverage",
})
GENERATED_NAME = re.compile(
    r"\.(?:g|freezed|gr|mocks|pb|pbenum|pbgrpc|pbjson)\.dart$"
    r"|^app_localizations(?:_\w+)?\.dart$"
    r"|\.generated\.\w+$|\.min\.(?:js|css)$|\.pb\.go$|_pb2(?:_grpc)?\.py$"
)
GENERATED_HEADER = re.compile(r"@generated\b|\bGENERATED CODE\b|\bCode generated\b.*\bDO NOT EDIT\b")
GENERATED_HEADER_LINES = 10


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    actual: int
    limit: int


@dataclass
class GateResult:
    name: str
    mode: str
    checked: int = 0
    skipped: int = 0  # source files left out: excluded, generated, vendored or a link
    findings: list[Finding] = field(default_factory=list)

    @property
    def is_failed(self) -> bool:
        return self.mode == "block" and bool(self.findings)


# ---------------------------------------------------------------------------
# File selection
# ---------------------------------------------------------------------------

def project_files(root: Path, is_changed_only: bool) -> list[str]:
    """Paths relative to the root: tracked and new files, or only changed ones."""
    others = _git(root, "ls-files", "-z", "--others", "--exclude-standard")
    if others is None:
        if is_changed_only:
            raise ValueError("--changed needs a git repository")
        return sorted(_walk(root))
    if is_changed_only:
        # A repository without a commit has no HEAD; everything staged is new there.
        tracked = _git(root, "diff", "--name-only", "-z", "--relative", "HEAD")
        if tracked is None:
            tracked = _git(root, "ls-files", "-z")
    else:
        tracked = _git(root, "ls-files", "-z")
    return sorted({*others, *(tracked or [])})


def _git(root: Path, *args: str) -> list[str] | None:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)
    except FileNotFoundError:
        return None
    if result.returncode != 0:
        return None
    return [os.fsdecode(name) for name in result.stdout.split(b"\0") if name]


def _walk(root: Path) -> Iterator[str]:
    for folder, names, files in os.walk(root):
        names[:] = [name for name in names if name not in IGNORE_DIRS]
        for name in files:
            yield Path(folder, name).relative_to(root).as_posix()


def named_files(root: Path, names: Iterable[str]) -> list[str]:
    """Named files inside the project, relative to its root."""
    real_root = Path(os.path.realpath(root))
    found = set()
    for name in names:
        # Resolve the folder only, so that a link is still seen as a link.
        folder, base = os.path.split(os.path.join(root, name))
        path = Path(os.path.realpath(folder), base)
        if base and path.is_relative_to(real_root):
            found.add(path.relative_to(real_root).as_posix())
    return sorted(found)


def is_checked(relative: str, exclude: list[str]) -> bool:
    path = PurePosixPath(relative)
    return (IGNORE_DIRS.isdisjoint(path.parts[:-1])
            and not GENERATED_NAME.search(path.name)
            and not any(fnmatch.fnmatchcase(relative, pattern) for pattern in exclude))


def read_source(path: Path) -> list[str] | None:
    """Lines of a hand-written source file; None for a link or a generated one."""
    if path.is_symlink() or not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as handle:
        lines = handle.readlines()
    if any(GENERATED_HEADER.search(line) for line in lines[:GENERATED_HEADER_LINES]):
        return None
    return lines


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------

def check_file_size(relative: str, lines: list[str], project: ProjectSettings) -> list[Finding]:
    limit = project.project_value("files.perPath").get(relative, project.project_value("files.maxLines"))
    return [Finding(relative, 0, len(lines), limit)] if len(lines) > limit else []


def check_line_length(relative: str, lines: list[str], project: ProjectSettings) -> list[Finding]:
    limit = project.project_value("lines.maxLength")
    findings = []
    for number, line in enumerate(lines, 1):
        text = line.rstrip("\r\n")
        # Up to two words, such as a comment mark and an address, cannot be wrapped.
        if len(text) > limit and len(text.split()) > 2:
            findings.append(Finding(relative, number, len(text), limit))
    return findings


GATES: dict[str, Callable[[str, list[str], ProjectSettings], list[Finding]]] = {
    "fileSize": check_file_size,
    "lineLength": check_line_length,
}


def run_gates(project: ProjectSettings, names: list[str], files: list[str]) -> list[GateResult]:
    results = [GateResult(name, project.project_value(f"gates.{name}.mode")) for name in names]
    active = [result for result in results if result.mode != "off"]
    if active:
        exclude = project.project_value("files.exclude")
        for relative in files:
            path = project.root / relative
            # A deleted file is neither checked nor skipped.
            if path.suffix not in SOURCE_EXTS or not os.path.lexists(path):
                continue
            lines = read_source(path) if is_checked(relative, exclude) else None
            for result in active:
                if lines is None:
                    result.skipped += 1
                    continue
                result.checked += 1
                result.findings += GATES[result.name](relative, lines, project)
    return results


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def print_results(results: list[GateResult], loosened: list[str]) -> None:
    for result in results:
        if result.mode == "off":
            print(f"{result.name}: off, not checked")
            continue
        state = "passed"
        if result.findings:
            state = f"{'FAILED' if result.is_failed else 'warning'}, {len(result.findings)} over the limit"
        print(f"{result.name}: {state}")
        for item in result.findings[:MAX_SHOWN]:
            place, unit = (f"{item.file}:{item.line}", "characters") if item.line else (item.file, "lines")
            print(f"  {place}: {item.actual} {unit}, limit {item.limit}")
        if len(result.findings) > MAX_SHOWN:
            print(f"  ... and {len(result.findings) - MAX_SHOWN} more")
    active = [result for result in results if result.mode != "off"]
    if not active:
        print(f"No gate is on. Set gates.fileSize.mode or gates.lineLength.mode in {CONFIG_PATH}.")
        return
    print(f"{active[0].checked} source files checked, {active[0].skipped} skipped "
          "(generated, vendored, excluded or a link)")
    if loosened:
        print(f"Loosened by this project: {', '.join(loosened)}")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="ai-toolkit gate", description="Run the toolkit's file size and line length gates.",
        epilog="Exit codes: 0 passed, 1 a blocking gate failed, 2 bad usage, invalid settings or wrong version.")
    parser.add_argument("command", choices=["run"])
    parser.add_argument("names", nargs="*", metavar="gate", help=f"{' or '.join(GATES)}; default: both")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--changed", action="store_true", help="only files that differ from HEAD")
    selection.add_argument("--files-from", choices=["-"], help="only the files named on stdin, one per line")
    parser.add_argument("--json", action="store_true", help="machine-readable result")
    args = parser.parse_args(argv)
    unknown = [name for name in args.names if name not in GATES]
    if unknown:
        parser.error(f"unknown gate: {', '.join(unknown)} (known: {', '.join(GATES)})")
    return args


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    project = load_project_settings(Path.cwd())
    problems = [f"{project.path}: {error}" for error in project.errors]
    if project.pin_error() and not args.files_from:
        problems.insert(0, project.pin_error())
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return EXIT_INVALID
    try:
        if args.files_from:
            files = named_files(project.root, sys.stdin.read().splitlines())
        else:
            files = project_files(project.root, args.changed)
    except ValueError as error:
        print(error, file=sys.stderr)
        return EXIT_INVALID
    results = run_gates(project, list(dict.fromkeys(args.names)) or list(GATES), files)
    if args.json:
        print(json.dumps([asdict(result) | {"failed": result.is_failed} for result in results], indent=2))
    else:
        keys = ("files.maxLines", "files.perPath", "files.exclude", "lines.maxLength")
        print_results(results, [key for key in keys if project.effective(key).is_looser])
    return EXIT_FAILED if any(result.is_failed for result in results) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
