# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""`ai-toolkit gate run`: file size and line length on a real temporary project.

Run: npm run test:py (pytest, config in pytest.ini).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "project_gate.py"
sys.path.insert(0, str(ROOT / "scripts"))

import project_gate  # noqa: E402

REASON = "Kept in one piece until the module is split."
BLOCK = {"files.maxLines": 10, "gates.fileSize.mode": "block"}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    return root


def git(root: Path, *args: str) -> None:
    identity = ["-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", "-C", str(root), *identity, *args], check=True, capture_output=True)


def configure(root: Path, settings: dict[str, Any], **top: Any) -> None:
    (root / ".ai-toolkit").mkdir(exist_ok=True)
    data = {"version": 1, "settings": settings, **top}
    (root / ".ai-toolkit" / "config.json").write_text(json.dumps(data), encoding="utf-8")


def write(root: Path, name: str, lines: int, text: str = "x = 1") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{text}\n" * lines, encoding="utf-8")


def run(root: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "HOME": str(root.parent / "home")}
    return subprocess.run([sys.executable, str(SCRIPT), "run", *args], cwd=root, input=stdin,
                          capture_output=True, text=True, check=False, env=env)


def found(root: Path, *args: str, stdin: str = "") -> list[str]:
    results = json.loads(run(root, *args, "--json", stdin=stdin).stdout)
    return [item["file"] for result in results for item in result["findings"]]


def test_without_settings_nothing_is_checked(project: Path) -> None:
    write(project, "big.py", 5000)
    result = run(project)
    assert result.returncode == 0
    assert "No gate is on" in result.stdout


def test_block_fails_warn_does_not_and_the_limit_itself_passes(project: Path) -> None:
    write(project, "at.py", 10)
    write(project, "over.py", 11)
    configure(project, BLOCK)
    result = run(project)
    assert result.returncode == 1
    assert "over.py: 11 lines, limit 10" in result.stdout and "at.py" not in result.stdout
    configure(project, {**BLOCK, "gates.fileSize.mode": "warn"})
    result = run(project)
    assert result.returncode == 0
    assert "fileSize: warning, 1 over the limit" in result.stdout


def test_a_single_file_can_have_its_own_limit(project: Path) -> None:
    write(project, "src/legacy.py", 15)
    write(project, "src/other.py", 15)
    reasons = {"files.perPath": REASON}
    configure(project, {**BLOCK, "files.perPath": {"src/legacy.py": 15}}, reasons=reasons)
    assert found(project) == ["src/other.py"]
    write(project, "src/legacy.py", 16)
    assert found(project) == ["src/legacy.py", "src/other.py"]
    assert "Loosened by this project: files.perPath" in run(project).stdout


def test_excluded_generated_vendored_and_ignored_files_are_skipped(project: Path) -> None:
    for name in ("keep.py", "skip/deep/a.py", "vendor/a.py", "api_pb2.py", "ignored.py", "data.json"):
        write(project, name, 20)
    write(project, "made.py", 20, "# @generated")
    (project / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (project / "link.py").symlink_to("keep.py")
    configure(project, {**BLOCK, "files.exclude": ["skip/*"]}, reasons={"files.exclude": REASON})
    assert found(project) == ["keep.py"]


def test_line_length_counts_characters_and_spares_what_cannot_wrap(project: Path) -> None:
    configure(project, {"lines.maxLength": 20, "gates.lineLength.mode": "block"})
    (project / "a.py").write_text(
        "zażółć gęślą jaźń ab\n"                    # 20 characters, more bytes
        "a = 1 + 2 + 3 + 4 + 5\n"                   # 21 characters
        "# https://example.com/a/long/address\n", encoding="utf-8")
    result = run(project)
    assert result.returncode == 1
    assert "a.py:2: 21 characters, limit 20" in result.stdout
    assert "1 over the limit" in result.stdout


def test_changed_covers_edited_staged_and_new_files_only(project: Path) -> None:
    configure(project, BLOCK)
    for name in ("old.py", "edited.py"):
        write(project, name, 20)
    git(project, "add", "-A")
    git(project, "commit", "-qm", "start")
    write(project, "edited.py", 21)
    write(project, "staged.py", 20)
    git(project, "add", "staged.py")
    write(project, "new.py", 20)
    assert found(project, "--changed") == ["edited.py", "new.py", "staged.py"]


def test_changed_works_before_the_first_commit(project: Path) -> None:
    configure(project, BLOCK)
    write(project, "a.py", 20)
    git(project, "add", "a.py")
    assert found(project, "--changed") == ["a.py"]


def test_files_from_stdin_ignores_files_outside_the_project(project: Path) -> None:
    configure(project, BLOCK)
    write(project, "a.py", 20)
    write(project, "b.py", 20)
    write(project.parent, "outside.py", 20)
    names = f"{project / 'a.py'}\n{project.parent / 'outside.py'}\n{project / 'gone.py'}\n\n"
    assert found(project, "--files-from", "-", stdin=names) == ["a.py"]


def test_files_named_through_a_linked_folder_are_found(project: Path) -> None:
    configure(project, BLOCK)
    write(project, "a.py", 20)
    linked = project.parent / "linked"
    linked.symlink_to(project)
    assert found(project, "--files-from", "-", stdin=f"{linked / 'a.py'}\n") == ["a.py"]


def test_a_project_without_git_is_walked(tmp_path: Path) -> None:
    configure(tmp_path, BLOCK)
    write(tmp_path, "src/a.py", 20)
    write(tmp_path, "node_modules/b.js", 20)
    assert found(tmp_path) == ["src/a.py"]
    assert run(tmp_path, "--changed").returncode == 2


def test_run_from_a_subfolder_checks_the_whole_project(project: Path) -> None:
    configure(project, BLOCK)
    write(project, "a.py", 20)
    write(project, "src/b.py", 1)
    assert found(project / "src") == ["a.py"]


def test_unusable_settings_exit_2(project: Path) -> None:
    configure(project, {**BLOCK, "files.maxLines": 0})
    assert run(project).returncode == 2
    configure(project, BLOCK, toolkit="0.0.1")
    result = run(project)
    assert result.returncode == 2 and "pins ai-toolkit 0.0.1" in result.stderr


def test_files_from_the_stop_hook_are_checked_under_another_version(project: Path) -> None:
    write(project, "a.py", 20)
    names = f"{project / 'a.py'}\n"
    configure(project, BLOCK, toolkit="0.0.1")
    result = run(project, "--files-from", "-", stdin=names)
    assert result.returncode == 1 and "a.py: 20 lines" in result.stdout
    configure(project, {**BLOCK, "nope": 1}, toolkit="0.0.1")
    result = run(project, "--files-from", "-", stdin=names)
    assert result.returncode == 2 and "unknown setting" in result.stderr


def test_the_result_says_how_many_files_were_checked_and_skipped(project: Path) -> None:
    for name in ("a.py", "empty.py", "skip/b.py", "vendor/c.py", "api_pb2.py", "notes.txt"):
        write(project, name, 0 if name == "empty.py" else 5)
    write(project, "made.py", 5, "# @generated")
    configure(project, {**BLOCK, "files.exclude": ["skip/*"]}, reasons={"files.exclude": REASON})
    assert "2 source files checked, 4 skipped" in run(project).stdout
    result = json.loads(run(project, "--json").stdout)[0]
    assert (result["checked"], result["skipped"]) == (2, 4)


def test_an_unknown_gate_is_a_usage_error(project: Path) -> None:
    result = run(project, "fileSiz")
    assert result.returncode == 2 and "unknown gate" in result.stderr


def test_only_the_named_gate_runs(project: Path) -> None:
    configure(project, {**BLOCK, "lines.maxLength": 20, "gates.lineLength.mode": "block"})
    write(project, "a.py", 20, "a = 1 + 2 + 3 + 4 + 5")
    assert [item["name"] for item in json.loads(run(project, "lineLength", "--json").stdout)] == ["lineLength"]


def test_file_selection_equals_the_refactor_scan() -> None:
    path = ROOT / "app" / "skills" / "refactor" / "scripts" / "refactor-scan.py"
    spec = importlib.util.spec_from_file_location("refactor_scan", path)
    assert spec and spec.loader
    scan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scan)
    assert project_gate.SOURCE_EXTS == scan.OVERSIZED_EXTS
    assert project_gate.IGNORE_DIRS == scan.OVERSIZED_IGNORE_DIRS
    assert project_gate.GENERATED_NAME.pattern == scan.GENERATED_NAME.pattern
    assert project_gate.GENERATED_HEADER.pattern == scan.GENERATED_HEADER.pattern
    assert project_gate.GENERATED_HEADER_LINES == scan.GENERATED_HEADER_LINES
