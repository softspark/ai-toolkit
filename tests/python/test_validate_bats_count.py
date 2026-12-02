# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Regression tests for metadata counting in the toolkit validator."""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import validate  # noqa: E402


def test_count_bats_tests_ignores_matching_directories(tmp_path: Path) -> None:
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "runner-cache.bats").mkdir()
    (tests_dir / "example.bats").write_text('@test "one" {\n  true\n}\n', encoding="utf-8")

    assert validate._count_bats_tests(tmp_path) == "1"
