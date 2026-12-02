# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Minimum-version ownership records preserve user settings without following links."""
from __future__ import annotations

import os
from pathlib import Path
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import minimum_version_ownership as ownership  # noqa: E402


def test_missing_data_directory_has_no_ownership_marker(tmp_path: Path) -> None:
    assert ownership.read_marker(tmp_path / "missing") is None


@pytest.mark.parametrize(
    ("previous", "requires_update"),
    [
        (ownership.PreviousMinimum(False), True),
        (ownership.PreviousMinimum(True, "2.1.100"), True),
        (ownership.PreviousMinimum(True, "invalid"), True),
        (ownership.PreviousMinimum(True, "2.1.332"), False),
        (ownership.PreviousMinimum(True, "2.1.400"), False),
    ],
)
def test_marker_round_trip_records_only_values_changed_by_the_floor(
    tmp_path: Path,
    previous: ownership.PreviousMinimum,
    requires_update: bool,
) -> None:
    assert ownership.requires_floor_update(previous) is requires_update
    ownership.write_marker(tmp_path, previous)
    assert ownership.read_marker(tmp_path) == previous


def test_marker_read_refuses_a_symlink_swapped_after_parent_pin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    previous = ownership.PreviousMinimum(True, "2.1.100")
    ownership.write_marker(tmp_path, previous)
    marker = tmp_path / ownership.MARKER_NAME
    outside = tmp_path / "outside.json"
    outside.write_text('{"secret":"keep"}\n', encoding="utf-8")
    real_open = ownership.os.open
    swapped = False

    def swap_before_marker_open(
        path: str | os.PathLike[str],
        flags: int,
        mode: int = 0o777,
        *,
        dir_fd: int | None = None,
    ) -> int:
        nonlocal swapped
        if path == ownership.MARKER_NAME and dir_fd is not None and not swapped:
            marker.unlink()
            marker.symlink_to(outside)
            swapped = True
        return real_open(path, flags, mode, dir_fd=dir_fd)

    monkeypatch.setattr(ownership.os, "open", swap_before_marker_open)
    with pytest.raises(RuntimeError, match="Cannot safely read"):
        ownership.read_marker(tmp_path)
    assert outside.read_text(encoding="utf-8") == '{"secret":"keep"}\n'
