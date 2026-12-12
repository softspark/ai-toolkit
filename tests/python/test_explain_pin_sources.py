# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""The explainer's source pinning runs against a throwaway Git repository."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "app/skills/explain/scripts/pin_sources.py"


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.email", "test@example.invalid")
    git(tmp_path, "config", "user.name", "Test")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/app.py").write_text("import os\n\n\ndef main():\n    return os.getcwd()\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "init")
    git(tmp_path, "remote", "add", "origin", "git@github.com:owner/project.git")
    return tmp_path


def pin(repo: Path, *refs: str, env: dict[str, str] | None = None) -> tuple[int, dict]:
    done = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(repo), *refs],
                          capture_output=True, text=True, env=env)
    return done.returncode, json.loads(done.stdout)


def test_a_committed_range_is_pinned_to_the_head_commit(repo: Path) -> None:
    code, result = pin(repo, "src/app.py:4-5")

    sha = git(repo, "rev-parse", "HEAD")
    assert code == 0
    assert result["commit"] == sha
    assert result["sources"] == [{
        "ref": "src/app.py:4-5", "path": "src/app.py", "start": 4, "end": 5, "status": "OK",
        "firstLine": "def main():",
        "url": f"https://github.com/owner/project/blob/{sha}/src/app.py#L4-L5",
    }]


def test_a_single_line_gets_a_single_line_anchor(repo: Path) -> None:
    _, result = pin(repo, "src/app.py:1")

    assert result["sources"][0]["url"].endswith("/src/app.py#L1")
    assert result["sources"][0]["firstLine"] == "import os"


def test_a_gitlab_remote_gets_a_gitlab_permalink(repo: Path) -> None:
    git(repo, "remote", "set-url", "origin", "https://gitlab.example.com/group/project.git")

    _, result = pin(repo, "src/app.py:4-5")

    sha = git(repo, "rev-parse", "HEAD")
    assert result["sources"][0]["url"] == f"https://gitlab.example.com/group/project/-/blob/{sha}/src/app.py#L4-5"


def test_an_ssh_alias_is_resolved_to_its_host(repo: Path, tmp_path_factory: pytest.TempPathFactory) -> None:
    bin_dir = tmp_path_factory.mktemp("bin")
    fake_ssh = bin_dir / "ssh"
    fake_ssh.write_text('#!/bin/sh\n[ "$1" = "-G" ] && [ "$2" = "work" ] && echo "hostname github.com"\n')
    fake_ssh.chmod(0o755)
    git(repo, "remote", "set-url", "origin", "work:owner/project.git")

    _, result = pin(repo, "src/app.py:1", env={**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"})

    sha = git(repo, "rev-parse", "HEAD")
    assert result["sources"][0]["url"] == f"https://github.com/owner/project/blob/{sha}/src/app.py#L1"


def test_an_unknown_host_pins_without_a_link(repo: Path) -> None:
    git(repo, "remote", "set-url", "origin", "ssh://git.example.com/project.git")

    code, result = pin(repo, "src/app.py:1")

    assert code == 0
    assert result["sources"][0]["url"] is None


@pytest.mark.parametrize(("ref", "status"), [
    ("src/app.py:9", "OUT_OF_RANGE"),
    ("src/app.py:5-4", "BAD_REF"),
    ("src/app.py", "BAD_REF"),
    ("../outside.py:1", "BAD_REF"),
    ("src/missing.py:1", "NOT_IN_COMMIT"),
])
def test_a_ref_the_commit_cannot_back_fails(repo: Path, ref: str, status: str) -> None:
    code, result = pin(repo, ref)

    assert code == 1
    assert result["sources"][0]["status"] == status
    assert result["sources"][0]["url"] is None


def test_a_file_changed_since_the_commit_is_flagged(repo: Path) -> None:
    (repo / "src/app.py").write_text("# moved\nimport os\n\n\ndef main():\n    return os.getcwd()\n")

    code, result = pin(repo, "src/app.py:4-5", "src/app.py:1")

    assert code == 1
    assert [s["status"] for s in result["sources"]] == ["CHANGED_SINCE_COMMIT", "CHANGED_SINCE_COMMIT"]
