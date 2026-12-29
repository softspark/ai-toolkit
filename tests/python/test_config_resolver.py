# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""npm cache of the config resolver: order of versions and parallel records.

Run: npm run test:py (pytest, config in pytest.ini).
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import config_resolver as resolver  # noqa: E402

# The example of https://semver.org/#spec-item-11 and what surrounds it.
ASCENDING = [
    "0.9.0", "1.0.0-0", "1.0.0-2", "1.0.0-10", "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta",
    "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.9", "1.0.0-beta.10", "1.0.0-beta.11", "1.0.0-rc.1",
    "1.0.0", "1.0.1+build-7", "1.0.2-rc-1", "1.0.2", "1.0.10", "1.10.0", "10.0.0",
]


def test_versions_are_ordered_as_semver_says() -> None:
    found = sorted((Path(name) for name in reversed(ASCENDING)), key=resolver._version_order)
    assert [path.name for path in found] == ASCENDING


def test_two_parallel_records_are_both_kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    both_have_read = threading.Barrier(2)
    read = resolver._recorded_versions

    def read_and_wait(cache_dir: Path) -> dict[str, str]:
        found = read(cache_dir)
        try:  # Under a lock the other writer cannot get here, so the wait ends by itself.
            both_have_read.wait(timeout=0.5)
        except threading.BrokenBarrierError:
            pass
        return found

    monkeypatch.setattr(resolver, "_recorded_versions", read_and_wait)
    records = {"^1.0.0": "1.4.0", "^2.0.0": "2.1.0"}
    writers = [threading.Thread(target=resolver._record_version, args=(tmp_path, *item)) for item in records.items()]
    for writer in writers:
        writer.start()
    for writer in writers:
        writer.join(timeout=10)
    assert read(tmp_path) == records
