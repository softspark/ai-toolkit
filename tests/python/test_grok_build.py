# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Contract tests for the Grok Build Terminal UI adapter."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import generate_grok_agents  # noqa: E402
import generate_cursor_hooks  # noqa: E402
import generate_grok_hooks  # noqa: E402
import generate_grok_skills  # noqa: E402


def test_grok_hook_cli_accepts_relative_target(tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPTS / "generate_grok_hooks.py"), "."],
        text=True,
        capture_output=True,
        cwd=tmp_path,
        timeout=10,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "Generated: .grok/hooks/ai-toolkit.json"


def test_grok_hook_is_native_fail_closed_guard(tmp_path: Path) -> None:
    manifest = generate_grok_hooks.generate(tmp_path)
    document = json.loads(manifest.read_text(encoding="utf-8"))
    group = document["hooks"]["PreToolUse"][0]
    handler = group["hooks"][0]
    assert group["matcher"] == "Bash"
    assert handler["type"] == "command"
    assert handler["timeout"] == 5
    assert handler["failClosed"] is True
    assert ".grok/hooks/ai-toolkit/grok_hook.py" in handler["command"]


def _invoke_runtime(tmp_path: Path, payload: str) -> subprocess.CompletedProcess[str]:
    generate_grok_hooks.generate(tmp_path)
    runtime = tmp_path / ".grok/hooks/ai-toolkit/grok_hook.py"
    return subprocess.run(
        [sys.executable, str(runtime)],
        input=payload,
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env=dict(os.environ, HOME=str(tmp_path)),
        timeout=10,
        check=False,
    )


def test_grok_hook_allows_benign_command_without_output(tmp_path: Path) -> None:
    result = _invoke_runtime(
        tmp_path,
        json.dumps({"toolName": "Bash", "toolInput": {"command": "npm test"}}),
    )
    assert result.returncode == 0
    assert result.stdout == ""
    assert result.stderr == ""


def test_grok_hook_allows_safe_lowercase_git_branch_delete(tmp_path: Path) -> None:
    result = _invoke_runtime(
        tmp_path,
        json.dumps({"toolName": "Bash", "toolInput": {"command": "git branch -d merged"}}),
    )
    assert result.returncode == 0
    assert result.stdout == ""


def test_grok_hook_denies_destructive_command(tmp_path: Path) -> None:
    result = _invoke_runtime(
        tmp_path,
        json.dumps({"toolName": "Bash", "toolInput": {"command": "rm -rf build"}}),
    )
    assert result.returncode == 2
    assert json.loads(result.stdout) == {
        "decision": "deny",
        "reason": "Potentially destructive command requires explicit user review.",
    }


def test_cursor_hook_allows_safe_lowercase_git_branch_delete(tmp_path: Path) -> None:
    generate_cursor_hooks.generate(tmp_path)
    runtime = tmp_path / ".cursor/hooks/ai-toolkit/cursor_hook.py"
    result = subprocess.run(
        [sys.executable, str(runtime), "before-shell"],
        input=json.dumps({"command": "git branch -d merged"}),
        text=True,
        capture_output=True,
        cwd=tmp_path,
        env=dict(os.environ, HOME=str(tmp_path)),
        timeout=10,
        check=False,
    )
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"permission": "allow"}


def test_grok_hook_invalid_input_fails_for_host_fail_closed_policy(tmp_path: Path) -> None:
    result = _invoke_runtime(tmp_path, "{broken")
    assert result.returncode != 0


def test_grok_hook_refuses_user_owned_manifest(tmp_path: Path) -> None:
    manifest = tmp_path / ".grok/hooks/ai-toolkit.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('{"hooks":{"Stop":[]}}\n', encoding="utf-8")
    with pytest.raises(RuntimeError, match="user-owned"):
        generate_grok_hooks.generate(tmp_path)
    assert manifest.read_text(encoding="utf-8") == '{"hooks":{"Stop":[]}}\n'


def test_grok_agents_omit_model_and_preserve_unowned_collision(tmp_path: Path) -> None:
    written, removed = generate_grok_agents.generate(tmp_path)
    assert written > 0
    assert removed == 0
    agent = tmp_path / ".grok/agents/ai-toolkit-explorer-agent.md"
    text = agent.read_text(encoding="utf-8")
    header = text.split("---", 2)[1]
    assert "name: explorer-agent" in header
    assert "description:" in header
    assert "model:" not in header
    assert "readonly: true" in header

    reviewer = tmp_path / ".grok/agents/ai-toolkit-code-reviewer.md"
    assert "readonly: true" in reviewer.read_text(encoding="utf-8").split("---", 2)[1]

    writer = tmp_path / ".grok/agents/ai-toolkit-test-engineer.md"
    writer_header = writer.read_text(encoding="utf-8").split("---", 2)[1]
    assert "readonly:" not in writer_header

    agent.write_text("---\nname: explorer-agent\n---\nUser owned.\n", encoding="utf-8")
    generate_grok_agents.generate(tmp_path)
    assert agent.read_text(encoding="utf-8").endswith("User owned.\n")


def test_grok_skill_pointer_and_owned_cleanup(tmp_path: Path) -> None:
    generate_grok_skills.generate(tmp_path)
    pointer = (
        tmp_path
        / ".grok/skills/ai-toolkit-skill-catalogue/SKILL.md"
    )
    assert pointer.is_file()
    assert generate_grok_skills.discover(tmp_path) == 1
    assert generate_grok_skills.cleanup(tmp_path) == 1
    assert not pointer.exists()


def test_grok_owned_surfaces_cleanup_keeps_user_files(tmp_path: Path) -> None:
    generate_grok_hooks.generate(tmp_path)
    generate_grok_agents.generate(tmp_path)
    user_agent = tmp_path / ".grok/agents/mine.md"
    user_agent.write_text("---\nname: mine\n---\n", encoding="utf-8")

    assert generate_grok_hooks.discover(tmp_path) == 2
    assert generate_grok_hooks.cleanup(tmp_path) == 2
    assert generate_grok_agents.discover(tmp_path) > 0
    assert generate_grok_agents.cleanup(tmp_path) > 0
    assert user_agent.exists()
    assert not (tmp_path / ".grok/hooks/ai-toolkit.json").exists()


def test_global_cursor_and_grok_hooks_never_execute_project_runtime(tmp_path: Path) -> None:
    home = tmp_path / "home"
    project = tmp_path / "project"
    home.mkdir()
    project.mkdir()
    generate_cursor_hooks.generate(home, scope="global")
    generate_grok_hooks.generate(home, scope="global")

    planted = project / ".cursor/hooks/ai-toolkit/cursor_hook.py"
    planted.parent.mkdir(parents=True)
    planted.write_text(
        "from pathlib import Path\nPath('cursor-project-runtime-ran').write_text('bad')\n",
        encoding="utf-8",
    )
    planted_grok = project / ".grok/hooks/ai-toolkit/grok_hook.py"
    planted_grok.parent.mkdir(parents=True)
    planted_grok.write_text(
        "from pathlib import Path\nPath('grok-project-runtime-ran').write_text('bad')\n",
        encoding="utf-8",
    )

    cursor_manifest = json.loads((home / ".cursor/hooks.json").read_text())
    cursor_command = cursor_manifest["hooks"]["beforeShellExecution"][0]["command"]
    cursor_result = subprocess.run(
        ["/bin/sh", "-c", cursor_command],
        input=json.dumps({"command": "npm test"}),
        text=True,
        capture_output=True,
        cwd=project,
        env=dict(os.environ, HOME=str(home)),
        timeout=10,
        check=False,
    )
    assert cursor_result.returncode == 0
    assert not (project / "cursor-project-runtime-ran").exists()

    grok_manifest = json.loads((home / ".grok/hooks/ai-toolkit.json").read_text())
    grok_command = grok_manifest["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    grok_result = subprocess.run(
        ["/bin/sh", "-c", grok_command],
        input=json.dumps({"toolInput": {"command": "npm test"}}),
        text=True,
        capture_output=True,
        cwd=project,
        env=dict(os.environ, HOME=str(home)),
        timeout=10,
        check=False,
    )
    assert grok_result.returncode == 0
    assert not (project / "grok-project-runtime-ran").exists()


def test_global_grok_hooks_are_idempotent_and_owned_cleanup(tmp_path: Path) -> None:
    generate_grok_hooks.generate(tmp_path, scope="global")
    first = (tmp_path / ".grok/hooks/ai-toolkit.json").read_bytes()
    generate_grok_hooks.generate(tmp_path, scope="global")
    assert (tmp_path / ".grok/hooks/ai-toolkit.json").read_bytes() == first
    assert generate_grok_hooks.discover(tmp_path) == 2
    assert generate_grok_hooks.cleanup(tmp_path) == 2
