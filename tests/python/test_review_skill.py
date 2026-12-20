# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""The /review skill, the code-reviewer agent behind it and the diff analyzer."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "app/skills/review/SKILL.md"
AGENT = ROOT / "app/agents/code-reviewer.md"
ANALYZER = ROOT / "app/skills/review/scripts/diff-analyzer.py"

sys.path.insert(0, str(ROOT / "scripts"))

from frontmatter import frontmatter_field  # noqa: E402


def secrets_in(tmp_path: Path, before: str, after: str) -> list[tuple[str, int]]:
    """Stage a change to a file in a repository without `main` and scan it."""
    def git(*args: str) -> None:
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.com")
        subprocess.run(["git", *identity, *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "work", ".")
    (tmp_path / "notes.txt").write_text(before, encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "base")
    (tmp_path / "notes.txt").write_text(after, encoding="utf-8")
    git("add", ".")
    result = subprocess.run(
        [sys.executable, str(ANALYZER)], cwd=tmp_path, check=True, capture_output=True, text=True
    )
    return [(hit["file"], hit["line"]) for hit in json.loads(result.stdout)["secrets_scan"]]


def test_secret_scan_reads_added_lines_that_start_with_plus_signs(tmp_path: Path) -> None:
    secret = 'token = "' + "a1b2c3d4" * 2 + '"'
    # "++ x" becomes "+++ x" in the diff, which looks like a file header.
    after = f"first\n++{secret}\n++ {secret}\n{secret}\n"

    assert secrets_in(tmp_path, "first\n", after) == [
        ("notes.txt", 2), ("notes.txt", 3), ("notes.txt", 4),
    ]


def test_secret_scan_line_number_survives_a_missing_final_newline(tmp_path: Path) -> None:
    secret = 'token = "' + "a1b2c3d4" * 2 + '"'

    assert secrets_in(tmp_path, "first", f"first\n{secret}\n") == [("notes.txt", 2)]
