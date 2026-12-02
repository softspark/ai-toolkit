# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Durable ownership record for Claude Code's required minimum version."""
from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

MARKER_NAME = ".required-minimum-version-owned"
SCHEMA_VERSION = 1
TOOLKIT_MINIMUM_VERSION = "2.1.332"

_DIRECTORY_FLAGS = (
    os.O_RDONLY
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_DIRECTORY", 0)
    | getattr(os, "O_NOFOLLOW", 0)
)
_READ_FLAGS = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
_WRITE_FLAGS = (
    os.O_WRONLY
    | os.O_CREAT
    | os.O_EXCL
    | getattr(os, "O_CLOEXEC", 0)
    | getattr(os, "O_NOFOLLOW", 0)
)


@dataclass(frozen=True)
class PreviousMinimum:
    had_value: bool
    value: object = None


def requires_floor_update(previous: PreviousMinimum) -> bool:
    """Return whether injection changes the previous scalar."""
    if not previous.had_value:
        return True
    previous_parts = _version_parts(previous.value)
    floor_parts = _version_parts(TOOLKIT_MINIMUM_VERSION)
    return previous_parts is None or floor_parts is None or previous_parts < floor_parts


def read_marker(data_dir: Path) -> PreviousMinimum | None:
    """Read the marker through a pinned parent descriptor without following it."""
    directory_fd = _open_data_dir(data_dir, missing_ok=True)
    if directory_fd is None:
        return None
    descriptor = -1
    try:
        try:
            descriptor = os.open(MARKER_NAME, _READ_FLAGS, dir_fd=directory_fd)
        except FileNotFoundError:
            return None
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise RuntimeError("Minimum-version ownership marker is not a regular file")
        with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
            descriptor = -1
            payload = json.load(handle)
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Cannot safely read minimum-version ownership marker: {error}") from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(directory_fd)
    return _parse_payload(payload)


def write_marker(data_dir: Path, previous: PreviousMinimum) -> None:
    """Create the marker atomically through a pinned parent descriptor."""
    payload: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "had_value": previous.had_value,
    }
    if previous.had_value:
        payload["value"] = previous.value
    content = (json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n").encode()

    directory_fd = _open_data_dir(data_dir)
    assert directory_fd is not None
    descriptor = -1
    try:
        descriptor = os.open(MARKER_NAME, _WRITE_FLAGS, 0o600, dir_fd=directory_fd)
        os.write(descriptor, content)
        os.fsync(descriptor)
        os.fsync(directory_fd)
    except OSError as error:
        raise RuntimeError(f"Cannot safely write minimum-version ownership marker: {error}") from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
        os.close(directory_fd)


def _open_data_dir(data_dir: Path, *, missing_ok: bool = False) -> int | None:
    try:
        return os.open(data_dir, _DIRECTORY_FLAGS)
    except FileNotFoundError:
        if missing_ok:
            return None
        raise RuntimeError(f"Toolkit data directory does not exist: {data_dir}")
    except OSError as error:
        raise RuntimeError(f"Cannot safely open toolkit data directory: {data_dir}: {error}") from error


def _parse_payload(payload: object) -> PreviousMinimum:
    if not isinstance(payload, dict) or payload.get("schema_version") != SCHEMA_VERSION:
        raise RuntimeError("Invalid minimum-version ownership marker schema")
    had_value = payload.get("had_value")
    if not isinstance(had_value, bool):
        raise RuntimeError("Invalid minimum-version ownership marker state")
    if had_value and "value" not in payload:
        raise RuntimeError("Minimum-version ownership marker is missing the previous value")
    if not had_value and "value" in payload:
        raise RuntimeError("Minimum-version ownership marker has an unexpected value")
    return PreviousMinimum(had_value, payload.get("value"))


def _version_parts(value: object) -> tuple[int, ...] | None:
    if not isinstance(value, str) or not value:
        return None
    parts = value.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)
