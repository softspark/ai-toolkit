# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Long but ordinary tool calls: the guards decide them in time and refuse only a command that is too long.

Run: npm run test:py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from test_project_guards import HOOKS, INTERACTIVE, Places, bash, decision, file_tool, places, rule, run_hook, write_rules  # noqa: F401,E501

sys.path.insert(0, str(HOOKS))
import _guard_rules  # noqa: E402
import _guard_shell  # noqa: E402
from _guard_commands import CommandResolver  # noqa: E402

LIMIT = 1_000_000
MANY = 20_000


@pytest.fixture
def project(places: Places) -> Path:  # noqa: F811
    (places.other / ".claude").mkdir(exist_ok=True)
    write_rules(places.other, json.dumps({"version": 1, "rules": [
        {"id": "release", "command": "make release", "decision": "deny", "message": "No."},
        {"id": "secrets", "path": "deploy/*.secrets", "decision": "deny", "message": "No."}]}))
    return places.other


def filled(start: str, filler: str, size: int) -> str:
    """`start` and as many fillers as fit, `size` bytes in UTF-8."""
    count, rest = divmod(size - len(start.encode()), len(filler.encode()))
    return start + filler * count + "x" * rest


# -- the limit counts the command, not the JSON around it ----------------------

@pytest.mark.parametrize("filler", ["x", "ą", '"\\"\n', "\n"], ids=["ascii", "two bytes", "escaped", "line ends"])
@pytest.mark.parametrize(("size", "is_checked"), [(LIMIT, True), (LIMIT + 1, False)])
def test_the_limit_is_the_length_of_the_command(size: int, is_checked: bool, filler: str,
                                                places: Places) -> None:  # noqa: F811
    result = bash(filled("cat > notes.txt <<'EOF'\n", filler, size), places.home, places)
    assert decision(result) == ("allow" if is_checked else "deny")
    assert ("too long to check" in result.stderr) != is_checked


@pytest.mark.parametrize(("command", "expected"), [("make build", "allow"), ("make release", "deny")])
def test_other_fields_do_not_count(command: str, expected: str, project: Path, places: Places) -> None:  # noqa: F811
    result = bash(command, project, places, context="x" * 3 * LIMIT)
    assert decision(result) == expected
    assert "too long" not in result.stderr


@pytest.mark.parametrize("hook", ["guard-path.sh", "guard-destructive.sh"])
def test_a_large_file_can_be_written(hook: str, project: Path, places: Places) -> None:  # noqa: F811
    payload: dict[str, object] = {
        "hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(project),
        "tool_input": {"file_path": str(project / "data.json"), "content": '{"a": "ą"}\n' * 500_000}}
    result = run_hook(hook, payload, places, INTERACTIVE)
    assert decision(result) == "allow"
    assert result.stderr == ""


def test_a_rule_holds_for_a_large_file(project: Path, places: Places) -> None:  # noqa: F811
    fields: dict[str, object] = {"file_path": str(project / "deploy/a.secrets"), "content": "x" * 5 * LIMIT}
    assert decision(file_tool("Write", fields, project, places)) == "deny"


def test_input_without_end_is_refused(places: Places) -> None:  # noqa: F811
    """The writer keeps the pipe open, so waiting for its end would take for ever."""
    with subprocess.Popen(["bash", str(HOOKS / "guard-destructive.sh")], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=places.home,
                          env={"HOME": str(places.home), "PATH": os.environ["PATH"]}) as process:
        assert process.stdin and process.stderr
        pipe = process.stdin

        def write() -> None:
            for _ in range(65):
                pipe.write(b"x" * LIMIT)
            pipe.flush()

        writer = threading.Thread(target=write)
        writer.start()
        try:
            assert process.wait(timeout=20) == 2
            assert b"too long to check" in process.stderr.read()
        finally:
            process.kill()
            writer.join()


# -- thousands of ordinary paths -----------------------------------------------

@pytest.mark.parametrize("root", ["/Users", "/home"])
@pytest.mark.parametrize("separator", [" ", "\nls "], ids=["one line", "lines"])
@pytest.mark.parametrize(("last", "expected"), [("", "allow"), ("nobody-here", "deny")])
def test_many_home_paths_are_checked_in_time(last: str, expected: str, separator: str, root: str,
                                             places: Places) -> None:  # noqa: F811
    paths = [f"{root}/{places.home.name}/app/f{number}.txt" for number in range(MANY)]
    start = time.monotonic()
    result = file_tool("Bash", {"command": "ls " + separator.join([*paths, *([f"{root}/{last}/a"] if last else [])])},
                       places.home, places)
    # A process for each path takes minutes.
    assert time.monotonic() - start < 8
    assert decision(result) == expected
    assert (f"'{last}'" in result.stderr) == bool(last)


def test_many_paths_pass_in_a_project_without_rules(places: Places, tmp_path: Path) -> None:  # noqa: F811
    # More than the words the shell part of the hook looks at by itself.
    paths = " ".join(f"{tmp_path}/src/f{number}.txt" for number in range(5000))
    assert decision(bash(f"ls {paths}", tmp_path, places)) == "allow"


def test_a_path_pattern_is_expanded_before_the_check(places: Places, tmp_path: Path) -> None:  # noqa: F811
    (tmp_path / "home/zoe").mkdir(parents=True)
    session = {**INTERACTIVE, "GUARD_PATH_FS_ROOT": str(tmp_path)}
    for name, expected in (("zoe", "allow"), ("nobody-here", "deny"), ("nobody-*", "deny")):
        result = file_tool("Bash", {"command": f"ls /home/{name}/src"}, places.home, places, session)
        assert decision(result) == expected


@pytest.mark.parametrize("before", ["{home}/a/b/c", "{inner}/src/a/b", "{outer}/x/y", "/a", ""])
def test_a_path_without_rules_does_not_hide_the_next_one(before: str, places: Places,  # noqa: F811
                                                         tmp_path: Path) -> None:
    """The search ends at a git root, so it says nothing about the directories above it."""
    outer, inner = tmp_path / "outer", tmp_path / "outer/inner"
    (inner / ".git").mkdir(parents=True)
    (inner / "src/a/b").mkdir(parents=True)
    (outer / ".claude").mkdir()
    write_rules(outer, rule(path="deploy/*.secrets"))
    first = before.format(home=places.home, inner=inner, outer=outer)
    for target, expected in ((outer / "deploy/a.secrets", "deny"), (inner / "deploy/a.secrets", "allow")):
        if before.startswith("{outer}") and expected == "allow":
            continue
        result = bash(f"touch {first} {target}", places.home, places)
        assert decision(result) == expected, result.stderr


# -- files are read only where their content counts ------------------------------

@pytest.mark.parametrize(("line", "is_read"), [
    ("grep x a.txt", False), ("true | sort; cat a.txt", False), ("bash -c 'cat a.txt' > b", True),
    ("cat a.txt | sh", True), ("sh -c \"$(cat a.txt)\"", True), ("{ cat a.txt; } | sh", True),
    ("for i in 1; do cat a.txt; done | sh", True), ("if :; then cat a.txt; fi |\nsh", True),
])
def test_a_file_is_read_only_for_another_command(line: str, is_read: bool, tmp_path: Path,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "a.txt").write_text("make release\n", encoding="utf-8")
    seen: list[str] = []
    read_text = _guard_shell.read_text

    def recorded(path: str) -> str:
        seen.append(path)
        return read_text(path)

    monkeypatch.setattr(_guard_shell, "read_text", recorded)
    resolver = CommandResolver(str(tmp_path))
    resolver.read(line)
    assert bool(seen) == is_read


def test_a_path_is_resolved_like_the_system_does(tmp_path: Path) -> None:
    base = tmp_path / "base"
    (base / "real/deep").mkdir(parents=True)
    (base / "real/file").write_text("", encoding="utf-8")
    for name, target in (("link", "real"), ("file-link", "real/file"), ("broken", "gone/x"), ("loop", "loop")):
        (base / name).symlink_to(target)
    names = ["", "real", "real/file", "link", "link/file", "link/deep/..", "link/.", "link/../real", "file-link",
             "broken", "broken/y", "loop", "loop/z", "gone", "gone/deep", "link/", "real//file"]
    for path in [f"{base}/{name}" for name in names] + ["/", "/a", "", "a", "..", "//a"]:
        assert _guard_rules.real_path(path) == os.path.realpath(path), path
