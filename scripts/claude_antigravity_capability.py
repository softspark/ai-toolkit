#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Read-only Claude SessionStart hint for the audited Antigravity bridge.

The detector inspects executable and wrapper metadata only. It never launches
Antigravity and never reads its settings, tokens, credentials or account state.
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from collections.abc import Mapping
from pathlib import Path

MAX_INPUT_BYTES = 1024 * 1024
WRAPPER_NAME = "antigravity_harness.py"
AVAILABLE_HINT = (
    "AI Toolkit: trusted local Antigravity bridge candidate detected. Apply the "
    "model-routing-patterns skill before choosing an executor. Use only the audited "
    "task-level wrapper with the unmodified Antigravity harness; never export "
    "credentials or use it as a raw model proxy. This local hint does not prove "
    "authentication, model, agent or quota availability. Preserve explicit user "
    "choices and verify the external harness result, diff and tests in the supervisor."
)


def _absolute_path(value: object) -> Path:
    if not isinstance(value, str) or not value:
        raise ValueError("An absolute path is required")
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("An absolute path is required")
    return path


def _is_inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def _trusted_regular_file(path: Path, project: Path, *, executable: bool) -> bool:
    try:
        metadata = path.lstat()
        resolved = path.resolve(strict=True)
        resolved_metadata = resolved.stat()
    except OSError:
        return False
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(resolved_metadata.st_mode):
        return False
    if _is_inside(resolved, project.resolve()):
        return False
    if resolved_metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False
    if executable and not resolved_metadata.st_mode & stat.S_IXUSR:
        return False
    if hasattr(os, "getuid") and resolved_metadata.st_uid not in {0, os.getuid()}:
        return False
    return _trusted_ancestors(resolved)


def _trusted_ancestors(path: Path) -> bool:
    for parent in path.parents:
        try:
            metadata = parent.lstat()
        except OSError:
            return False
        if stat.S_ISLNK(metadata.st_mode) or not _trusted_directory_metadata(metadata):
            return False
    return True


def _trusted_directory_metadata(metadata: os.stat_result) -> bool:
    if not stat.S_ISDIR(metadata.st_mode):
        return False
    writable = bool(metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
    root_owned_sticky = bool(metadata.st_mode & stat.S_ISVTX) and metadata.st_uid == 0
    if writable and not root_owned_sticky:
        return False
    return not hasattr(os, "getuid") or metadata.st_uid in {0, os.getuid()}


def _suppressed(payload: Mapping[str, object], env: Mapping[str, str]) -> bool:
    return bool(
        not env.get("CLAUDE_PROJECT_DIR")
        or env.get("CODEX_THREAD_ID")
        or env.get("AI_TOOLKIT_HOOK_FORMAT") == "json"
        or env.get("AI_TOOLKIT_HOOK_QUIET") == "1"
        or env.get("TOOLKIT_HOOK_PROFILE") == "minimal"
        or payload.get("hook_event_name") != "SessionStart"
    )


def capability_hint(
    payload: Mapping[str, object],
    env: Mapping[str, str],
    *,
    runtime_dir: Path | None = None,
) -> str:
    """Return fixed guidance only when local bridge prerequisites look trusted."""
    if os.name != "posix" or _suppressed(payload, env):
        return ""
    try:
        home = _absolute_path(env.get("HOME"))
        project = _absolute_path(payload.get("cwd") or env["CLAUDE_PROJECT_DIR"])
        if not home.is_dir() or not project.is_dir():
            return ""
        wrapper_dir = runtime_dir or Path(__file__).resolve().parent
        if not wrapper_dir.is_absolute():
            return ""
        wrapper = wrapper_dir / WRAPPER_NAME
        executable_text = shutil.which("agy", path=env.get("PATH", ""))
        if executable_text is None:
            return ""
        executable = Path(executable_text)
        if not executable.is_absolute():
            return ""
        if not _trusted_regular_file(wrapper, project, executable=False):
            return ""
        if not _trusted_regular_file(executable, project, executable=True):
            return ""
        return AVAILABLE_HINT
    except (OSError, RuntimeError, ValueError):
        return ""


def main() -> int:
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            return 0
        payload: object = json.loads(raw)
        if isinstance(payload, dict) and (hint := capability_hint(payload, os.environ)):
            print(hint)
    except (OSError, UnicodeError, ValueError, RecursionError):
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
