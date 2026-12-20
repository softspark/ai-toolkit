# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Tests for app/skills/refactor: the smell scan."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SKILL = Path(__file__).resolve().parents[2] / "app" / "skills" / "refactor"
SCRIPT = SKILL / "scripts" / "refactor-scan.py"


def run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True, text=True, check=False, timeout=30,
    )


def scan(*args: object) -> dict[str, Any]:
    result = run(*args)
    assert result.returncode == 0, result.stderr
    data: dict[str, Any] = json.loads(result.stdout)
    return data


def write(root: Path, name: str, lines: int, first: str = "x") -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([first, *["x"] * (lines - 1)]) + "\n", encoding="utf-8")


def names(entries: list[dict[str, Any]]) -> list[str]:
    return [entry["file"] for entry in entries]


def test_paths_start_at_the_root_of_a_git_worktree(tmp_path: Path) -> None:
    (tmp_path / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    write(tmp_path, "src/a.py", 700)
    assert names(scan(tmp_path / "src")["smells"]) == ["src/a.py"]


def test_smell_scan_keeps_its_output(tmp_path: Path) -> None:
    write(tmp_path, "a.py", 700)
    data = scan(tmp_path)
    assert set(data) == {"target", "smells", "files_scanned", "total_smells", "recommendation"}
    assert [smell["type"] for smell in data["smells"]] == ["large_file"]


def test_missing_target_answers_in_json(tmp_path: Path) -> None:
    for args in ([], [tmp_path / "absent"]):
        result = run(*args)
        assert result.returncode == 1
        assert "error" in json.loads(result.stdout)
