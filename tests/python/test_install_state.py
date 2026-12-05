# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Unit tests for the stable state read in scripts/install_steps/install_state.py.

Run: npm run test:py (pytest, config in pytest.ini).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

from install_steps import install_state  # noqa: E402


def _metadata(ctime_ns: int) -> SimpleNamespace:
    return SimpleNamespace(st_dev=1, st_ino=2, st_mode=0o100644, st_size=3,
                           st_mtime_ns=4, st_ctime_ns=ctime_ns)


def test_windows_signature_ignores_a_tunneled_creation_time(monkeypatch: pytest.MonkeyPatch) -> None:
    # NTFS reports one creation time for the directory entry and another for
    # the open handle after a rename-over write; the state file is unchanged.
    monkeypatch.setattr(install_state.os, "name", "nt")

    by_name = install_state._state_file_signature(_metadata(5))
    by_handle = install_state._state_file_signature(_metadata(6))

    assert by_name == by_handle


def test_posix_signature_still_detects_an_inode_change(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install_state.os, "name", "posix")

    before = install_state._state_file_signature(_metadata(5))
    after = install_state._state_file_signature(_metadata(6))

    assert before != after


def test_state_with_crlf_line_endings_reads_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # The text-mode writer emits CRLF on Windows; the read must return every
    # byte st_size declares instead of reporting the state as changed.
    state_file = tmp_path / ".softspark" / "ai-toolkit" / "state.json"
    state_file.parent.mkdir(parents=True)
    state_file.write_bytes(b'{\r\n  "installed_version": "5.4.1"\r\n}\r\n')
    monkeypatch.setattr(install_state, "STATE_FILE", state_file)

    assert install_state._load_state_strict() == {"installed_version": "5.4.1"}


def _use_state_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    state_file = tmp_path / ".softspark" / "ai-toolkit" / "state.json"
    monkeypatch.setattr(install_state, "STATE_FILE", state_file)
    return state_file


def test_state_write_survives_an_inode_renumbered_by_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Docker Desktop's macOS bind mounts report a new inode for some files
    # after a rename; the lock written by this writer must still be released.
    state_file = _use_state_file(tmp_path, monkeypatch)
    real_stat = install_state.os.stat

    def renumbering_stat(path, *args, **kwargs):  # type: ignore[no-untyped-def]
        result = real_stat(path, *args, **kwargs)
        if Path(path).name.startswith((".state-lock-release-", ".state.lock")):
            fields = list(result)
            fields[1] += 1_000_000
            return install_state.os.stat_result(fields)
        return result

    monkeypatch.setattr(install_state.os, "stat", renumbering_stat)

    install_state.save_state({"installed_version": "6.3.5"})

    assert install_state._load_state_strict()["installed_version"] == "6.3.5"
    assert sorted(p.name for p in state_file.parent.iterdir()) == ["state.json"]


def test_a_replaced_state_lock_is_still_refused_and_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state_file = _use_state_file(tmp_path, monkeypatch)

    with pytest.raises(OSError, match="lock identity changed"):
        with install_state._state_writer_lock():
            lock = state_file.parent / ".state.lock"
            # Keep the original alive elsewhere: an unlinked inode number can be
            # reused at once on Linux, which would make the replacement look like ours.
            held = tmp_path / "original-lock"
            lock.rename(held)
            lock.write_bytes(b"ai-toolkit state writer another-writer\n")

    preserved = [p for p in state_file.parent.iterdir() if p.name != "state.json"]
    assert [p.read_bytes() for p in preserved] == [b"ai-toolkit state writer another-writer\n"]
    assert held.exists()


def test_state_revision_compare_ignores_a_renumbered_inode() -> None:
    # The swapped-out state can come back with a new inode on a Docker Desktop
    # bind mount; a concurrent writer is still caught by the digest.
    expected = (True, 1, 2, "a" * 64)

    assert install_state._same_state_revision((True, 1, 99, "a" * 64), expected)
    assert not install_state._same_state_revision((True, 1, 2, "b" * 64), expected)
    assert not install_state._same_state_revision((False, 0, 0, ""), expected)


def test_private_file_ownership_falls_back_to_content(tmp_path: Path) -> None:
    own = tmp_path / "own"
    own.write_bytes(b"payload\n")
    digest = install_state.hashlib.sha256(b"payload\n").hexdigest()
    metadata = own.stat()
    renumbered = (metadata.st_dev, metadata.st_ino + 1)

    assert install_state._owns_private_file(
        own, metadata, (metadata.st_dev, metadata.st_ino), "unused", parent_descriptor=None
    )
    assert install_state._owns_private_file(own, metadata, renumbered, digest, parent_descriptor=None)
    assert not install_state._owns_private_file(
        own, metadata, renumbered, "0" * 64, parent_descriptor=None
    )
    link = tmp_path / "link"
    link.symlink_to(own)
    assert not install_state._owns_private_file(
        link, link.lstat(), renumbered, digest, parent_descriptor=None
    )
