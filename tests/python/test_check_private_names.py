# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""scripts/check_private_names.py and the pre-commit hook that runs it.

Every name here is invented. Run: npm run test:py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/check_private_names.py"
ENVIRONMENT = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


def execute(cwd: Path, *command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, cwd=cwd, env=ENVIRONMENT, capture_output=True, text=True, check=False)


def git(cwd: Path, *arguments: str) -> None:
    result = execute(cwd, "git", *arguments)
    assert result.returncode == 0, result.stderr


def check(cwd: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return execute(cwd, sys.executable, str(SCRIPT), *arguments)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    (root / ".gitignore").write_text("/.private-names\n", encoding="utf-8")
    (root / "notes.md").write_text("first line\nsecond line\n", encoding="utf-8")
    git(root, "add", ".")
    git(root, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "seed")
    return root


def write_list(repo: Path, text: str = "# our clients\n\nZebra Harbor\n") -> None:
    (repo / ".private-names").write_text(text, encoding="utf-8")


@pytest.mark.parametrize("arguments", [(), ("--staged",)])
def test_a_name_fails_with_file_and_line_and_is_not_printed(repo: Path, arguments: tuple[str, ...]) -> None:
    write_list(repo)
    (repo / "notes.md").write_text("first line\nfor zebra-harbor\n", encoding="utf-8")
    git(repo, "add", "notes.md")
    result = check(repo, *arguments)
    assert result.returncode == 1
    assert "notes.md:2: matches .private-names line 3" in result.stderr
    assert "zebra" not in (result.stdout + result.stderr).lower()


@pytest.mark.parametrize("arguments", [(), ("--staged",)])
def test_a_clean_repository_passes(repo: Path, arguments: tuple[str, ...]) -> None:
    write_list(repo)
    result = check(repo, *arguments)
    assert result.returncode == 0, result.stderr
    assert "OK, 2 files, 1 names" in result.stdout


@pytest.mark.parametrize("arguments", [(), ("--staged",)])
def test_a_missing_list_passes_and_says_so(repo: Path, arguments: tuple[str, ...]) -> None:
    result = check(repo, *arguments)
    assert result.returncode == 0
    assert "nothing to check, there is no .private-names file" in result.stdout


def test_a_list_without_names_passes_and_says_so(repo: Path) -> None:
    write_list(repo, "# nothing yet\n\n")
    result = check(repo)
    assert result.returncode == 0
    assert "nothing to check" in result.stdout


@pytest.mark.parametrize("text", [
    "zebra-harbor", "zebra_harbor", "ZebraHarbor", "ZEBRAHARBOR", "Zebra Harbor", "zebra.harbor",
    "root@zebra-harbor-prod.example.net", "myZebraHarborClient", "a zebra\nharbor",
])
def test_spellings_of_one_name(repo: Path, text: str) -> None:
    write_list(repo)
    (repo / "new.txt").write_text(text, encoding="utf-8")
    result = check(repo)
    assert result.returncode == 1
    assert "new.txt:1:" in result.stderr


@pytest.mark.parametrize("text", ["zebra", "harbor zebra", "zebra and harbor"])
def test_other_text_is_not_a_name(repo: Path, text: str) -> None:
    write_list(repo)
    (repo / "new.txt").write_text(text, encoding="utf-8")
    assert check(repo).returncode == 0


def test_a_name_in_a_path_is_found_and_masked(repo: Path) -> None:
    write_list(repo)
    (repo / "zebra-harbor.json").write_text("{}\n", encoding="utf-8")
    result = check(repo)
    assert result.returncode == 1
    assert "[private name].json: the path matches" in result.stderr
    assert "zebra" not in result.stderr.lower()


def test_staged_reads_the_index_not_the_working_tree(repo: Path) -> None:
    write_list(repo)
    (repo / "notes.md").write_text("zebra harbor\n", encoding="utf-8")
    assert check(repo, "--staged").returncode == 0
    git(repo, "add", "notes.md")
    (repo / "notes.md").write_text("clean again\n", encoding="utf-8")
    assert check(repo, "--staged").returncode == 1
    assert check(repo).returncode == 0


def test_a_list_added_by_force_is_refused(repo: Path) -> None:
    write_list(repo)
    git(repo, "add", "-f", ".private-names")
    assert check(repo, "--staged").returncode == 1


def test_a_linked_worktree_uses_the_list_of_the_main_checkout(repo: Path) -> None:
    write_list(repo)
    worktree = repo.parent / "linked"
    git(repo, "worktree", "add", "-q", str(worktree))
    (worktree / "notes.md").write_text("zebra harbor\n", encoding="utf-8")
    result = check(worktree)
    assert result.returncode == 1
    assert "notes.md:1:" in result.stderr


@pytest.mark.parametrize("content", [b"--\n", b"ab\n", b"\xff\xfe\n"])
def test_an_unusable_list_is_an_error_not_a_pass(repo: Path, content: bytes) -> None:
    (repo / ".private-names").write_bytes(content)
    result = check(repo)
    assert result.returncode == 2
    assert "could not run" in result.stderr


def test_this_repository_ignores_the_list_and_ships_the_example() -> None:
    patterns = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/.private-names" in patterns
    assert (ROOT / ".private-names.example").is_file()
    assert '"!scripts/check_private_names.py"' in (ROOT / "package.json").read_text(encoding="utf-8")


def commit_with_hook(repo: Path, home: Path) -> subprocess.CompletedProcess[str]:
    home.mkdir()
    (repo / "scripts").mkdir()
    shutil.copy(SCRIPT, repo / "scripts")
    shutil.copy(ROOT / ".private-names.example", repo)
    installed = execute(repo, sys.executable, str(ROOT / "scripts/install_git_hooks.py"), str(repo))
    assert installed.returncode == 0, installed.stderr
    git(repo, "add", ".")
    return execute(repo, "env", f"HOME={home}", "git", "-c", f"core.hooksPath={repo}/.git/hooks", "commit", "-qm", "add")


def test_the_pre_commit_hook_refuses_a_name(repo: Path) -> None:
    write_list(repo)
    (repo / "notes.md").write_text("for ZebraHarbor\n", encoding="utf-8")
    result = commit_with_hook(repo, repo.parent / "home")
    assert result.returncode != 0
    assert "notes.md:1: matches" in result.stdout + result.stderr


def test_the_pre_commit_hook_passes_without_a_list(repo: Path) -> None:
    result = commit_with_hook(repo, repo.parent / "home")
    assert result.returncode == 0, result.stderr
    assert "nothing to check" in result.stdout + result.stderr
