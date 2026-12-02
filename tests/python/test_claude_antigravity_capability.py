# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Claude SessionStart detects only a trusted local Antigravity bridge candidate."""
from __future__ import annotations

import os
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from claude_antigravity_capability import AVAILABLE_HINT, capability_hint  # noqa: E402


@pytest.fixture
def candidate(tmp_path: Path) -> tuple[dict[str, object], dict[str, str], Path]:
    home = tmp_path / "home"
    project = tmp_path / "project"
    runtime = home / ".softspark/ai-toolkit/scripts"
    binary_dir = home / ".local/bin"
    project.mkdir(parents=True)
    runtime.mkdir(parents=True)
    binary_dir.mkdir(parents=True)
    (runtime / "antigravity_harness.py").write_text("# trusted wrapper\n", encoding="utf-8")
    binary = binary_dir / "agy"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)
    payload: dict[str, object] = {"hook_event_name": "SessionStart", "cwd": str(project)}
    env = {
        "HOME": str(home),
        "CLAUDE_PROJECT_DIR": str(project),
        "PATH": str(binary_dir),
    }
    return payload, env, runtime


def test_trusted_binary_and_adjacent_wrapper_emit_fixed_non_authorizing_hint(candidate) -> None:
    payload, env, runtime = candidate
    hint = capability_hint(payload, env, runtime_dir=runtime)
    assert hint == AVAILABLE_HINT
    assert "candidate" in hint
    assert "does not prove authentication, model, agent or quota availability" in hint
    assert "model-routing-patterns" in hint


@pytest.mark.parametrize("missing", ["binary", "wrapper"])
def test_missing_candidate_component_emits_no_hint(candidate, missing: str) -> None:
    payload, env, runtime = candidate
    if missing == "binary":
        (Path(env["PATH"]) / "agy").unlink()
    else:
        (runtime / "antigravity_harness.py").unlink()
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


def test_project_binary_is_never_trusted(candidate) -> None:
    payload, env, runtime = candidate
    project = Path(env["CLAUDE_PROJECT_DIR"])
    binary = project / "agy"
    binary.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    binary.chmod(0o755)
    env["PATH"] = str(project)
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


def test_group_writable_binary_is_never_trusted(candidate) -> None:
    payload, env, runtime = candidate
    (Path(env["PATH"]) / "agy").chmod(0o775)
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


def test_world_writable_binary_directory_is_never_trusted(candidate) -> None:
    payload, env, runtime = candidate
    Path(env["PATH"]).chmod(0o777)
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


def test_symlinked_wrapper_is_never_trusted(candidate) -> None:
    payload, env, runtime = candidate
    wrapper = runtime / "antigravity_harness.py"
    outside = runtime.parent / "outside.py"
    wrapper.rename(outside)
    wrapper.symlink_to(outside)
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


@pytest.mark.parametrize(
    "overrides",
    [
        {"CLAUDE_PROJECT_DIR": ""},
        {"CODEX_THREAD_ID": "codex"},
        {"AI_TOOLKIT_HOOK_FORMAT": "json"},
        {"AI_TOOLKIT_HOOK_QUIET": "1"},
        {"TOOLKIT_HOOK_PROFILE": "minimal"},
    ],
)
def test_non_claude_and_opt_out_contexts_emit_no_hint(candidate, overrides) -> None:
    payload, env, runtime = candidate
    assert capability_hint(payload, {**env, **overrides}, runtime_dir=runtime) == ""


@pytest.mark.parametrize("payload", [{}, {"event": "session.created"}, {"hook_event_name": "SubagentStart"}])
def test_non_session_start_payload_emits_no_hint(candidate, payload) -> None:
    _, env, runtime = candidate
    assert capability_hint(payload, env, runtime_dir=runtime) == ""


def test_detection_never_reads_antigravity_credentials(candidate, monkeypatch) -> None:
    payload, env, runtime = candidate
    credential_root = Path(env["HOME"]) / ".gemini"
    credential_root.mkdir()
    secret = credential_root / "antigravity-oauth-token"
    secret.write_text("do-not-read", encoding="utf-8")
    original_open = Path.open

    def guarded_open(path: Path, *args, **kwargs):
        if credential_root in (path, *path.parents):
            raise AssertionError(f"credential read attempted: {path}")
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", guarded_open)
    assert capability_hint(payload, env, runtime_dir=runtime) == AVAILABLE_HINT
    with open(secret, encoding="utf-8") as handle:
        assert handle.read() == "do-not-read"


def test_hint_contains_no_paths_or_environment_values(candidate) -> None:
    payload, env, runtime = candidate
    env["PRIVATE_TOKEN"] = "secret-value"
    hint = capability_hint(payload, env, runtime_dir=runtime)
    assert str(runtime) not in hint
    assert str(env["HOME"]) not in hint
    assert "secret-value" not in hint


def test_invalid_absolute_paths_fail_closed(candidate) -> None:
    payload, env, runtime = candidate
    assert capability_hint({**payload, "cwd": "relative"}, env, runtime_dir=runtime) == ""
    assert capability_hint(payload, {**env, "HOME": "relative"}, runtime_dir=runtime) == ""
