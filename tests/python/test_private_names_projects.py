# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""The private-names check outside this repository: the shared list, the hooks of any
project, repository visibility, and the release gate.

Every name here is invented. Run: npm run test:py
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
BEGIN = "# >>> ai-toolkit private-names >>>"
FOREIGN = """#!/bin/sh
echo "foreign {name} args=$*"
[ ! -f refuse ] || exit 7
"""


class Sandbox:
    """A home directory and a repository that has neither the toolkit nor a list."""

    def __init__(self, base: Path) -> None:
        self.home = base / "home"
        self.repo = base / "repo"
        self.bin = base / "bin"
        self.data = self.home / ".softspark/ai-toolkit"
        for directory in (self.data / "scripts", self.repo, self.bin):
            directory.mkdir(parents=True)
        for name in ("check_private_names.py", "paths.py"):
            shutil.copy(SCRIPTS / name, self.data / "scripts")
        self.environment = {key: value for key, value in os.environ.items()
                            if not key.startswith(("GIT_", "AI_TOOLKIT", "SOFTSPARK", "XDG_"))}
        self.environment |= {"HOME": str(self.home), "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}
        self.gh("echo 'no such repository' >&2; exit 1")
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "Test")
        self.write("notes.md", "first line\n")
        self.git("add", ".")
        self.git("commit", "-qm", "seed")
        self.git("init", "-q", "--bare", str(base / "remote.git"))
        self.git("remote", "add", "origin", str(base / "remote.git"))
        self.git("push", "-q", "origin", "HEAD:refs/heads/main")

    def execute(self, *command: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run(command, cwd=self.repo, env=self.environment, input=stdin,
                              capture_output=True, text=True, check=False)

    def git(self, *arguments: str) -> str:
        result = self.execute("git", *arguments)
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    def gh(self, body: str) -> None:
        """A stand-in for the GitHub CLI. It also counts its calls."""
        stub = self.bin / "gh"
        stub.write_text(f"#!/bin/sh\necho \"$*\" >> '{self.bin}/calls'\n{body}\n", encoding="utf-8")
        stub.chmod(0o755)

    def gh_calls(self) -> int:
        calls = self.bin / "calls"
        return len(calls.read_text(encoding="utf-8").splitlines()) if calls.exists() else 0

    def write(self, path: str, text: str) -> None:
        (self.repo / path).write_text(text, encoding="utf-8")

    def shared_list(self, text: str) -> None:
        (self.data / "private-names").write_text(text, encoding="utf-8")

    def check(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self.execute(sys.executable, str(SCRIPTS / "check_private_names.py"), *arguments)

    def install(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return self.execute(sys.executable, str(SCRIPTS / "install_git_hooks.py"), *(arguments or ("--private-names",)))

    def commit(self, text: str) -> subprocess.CompletedProcess[str]:
        self.write("notes.md", text)
        return self.execute("git", "commit", "-qam", "change")

    def unchecked_commit(self, text: str) -> None:
        self.write("notes.md", text)
        self.git("-c", "core.hooksPath=/dev/null", "commit", "-qam", "change")

    def push(self) -> subprocess.CompletedProcess[str]:
        return self.execute("git", "push", "origin", "HEAD:refs/heads/main")

    def hook(self, name: str, directory: Path | None = None) -> Path:
        return (directory or self.repo / ".git/hooks") / name

    def write_hook(self, name: str, text: str, directory: Path | None = None) -> Path:
        hook = self.hook(name, directory)
        hook.write_text(text, encoding="utf-8")
        hook.chmod(0o750)
        return hook

    def global_hooks(self) -> Path:
        directory = self.home / "my-hooks"
        directory.mkdir()
        self.git("config", "--global", "core.hooksPath", "~/my-hooks")
        return directory


@pytest.fixture
def box(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path)


# ── Lists ────────────────────────────────────────────────────────────────────

def test_the_shared_list_is_used_without_a_project_list(box: Sandbox) -> None:
    box.shared_list("# ours\nZebra Harbor\n")
    box.write("notes.md", "for zebra-harbor\n")
    result = box.check()
    assert result.returncode == 1
    assert "notes.md:1: matches shared private-names line 2" in result.stderr
    assert "zebra" not in (result.stdout + result.stderr).lower()


def test_the_project_list_adds_to_the_shared_list(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write(".private-names", "zebra-harbor\nLantern Quay\n")
    box.write("notes.md", "zebra harbor\nlantern quay\n")
    box.git("config", "core.excludesFile", str(box.home / "ignore"))
    (box.home / "ignore").write_text(".private-names\n", encoding="utf-8")
    result = box.check()
    assert result.returncode == 1
    assert result.stderr.count("notes.md:1:") == 1  # the name both lists have is reported once
    assert "notes.md:1: matches shared private-names line 1" in result.stderr
    assert "notes.md:2: matches .private-names line 2" in result.stderr


def test_an_empty_project_list_does_not_switch_the_shared_list_off(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write(".private-names", "# none\n")
    box.write("notes.md", "zebra harbor\n")
    assert box.check().returncode == 1


def test_two_empty_lists_are_not_checked(box: Sandbox) -> None:
    box.shared_list("# none\n")
    result = box.check()
    assert result.returncode == 3
    assert "NOT CHECKED" in result.stderr


def test_an_unusable_shared_list_is_an_error(box: Sandbox) -> None:
    box.shared_list("ab\n")
    result = box.check()
    assert result.returncode == 2
    assert "shared private-names line 1" in result.stderr


def test_outgoing_checks_the_commits_a_push_would_send(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.unchecked_commit("zebra harbor\n")
    box.unchecked_commit("clean\n")
    assert box.check().returncode == 0
    result = box.check("--outgoing", "origin")
    assert result.returncode == 1
    assert "commit " in result.stderr
    assert box.check("--outgoing", "nowhere").returncode == 2


# ── Visibility ───────────────────────────────────────────────────────────────

def on_github(box: Sandbox) -> None:
    box.git("remote", "set-url", "origin", "git@github.com:acme/acme-app.git")


def test_an_unknown_visibility_counts_as_public_and_says_so(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    clean = box.check()
    assert clean.returncode == 0
    assert "visibility unknown" in clean.stdout and "treated as public" in clean.stdout
    box.write("notes.md", "zebra harbor\n")
    refused = box.check()
    assert refused.returncode == 1
    assert "treated as public" in refused.stderr


def test_a_failing_gh_leaves_the_visibility_unknown(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    on_github(box)
    box.write("notes.md", "zebra harbor\n")
    result = box.check()
    assert result.returncode == 1
    assert "treated as public" in result.stderr
    assert "acme/" not in result.stderr


@pytest.mark.parametrize("url", [
    "git@github.com:acme/acme-app.git", "https://github.com/acme/acme-app", "https://user@github.com/acme/acme-app.git",
    "ssh://git@github.com/acme/acme-app.git", "ssh://git@ssh.github.com:443/acme/acme-app.git",
])
def test_a_private_repository_is_not_checked(box: Sandbox, url: str) -> None:
    box.shared_list("Zebra Harbor\n")
    box.git("remote", "set-url", "origin", url)
    box.gh("echo true")
    box.write("notes.md", "zebra harbor\n")
    result = box.check()
    assert result.returncode == 3
    assert "NOT CHECKED" in result.stderr and "private" in result.stderr
    assert "repos/acme/acme-app " in (box.bin / "calls").read_text(encoding="utf-8")


def test_one_public_remote_makes_the_repository_public(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    on_github(box)
    box.git("remote", "add", "mirror", "https://github.com/acme/public-app")
    box.gh('case "$*" in *public-app*) echo false ;; *) echo true ;; esac')
    box.write("notes.md", "zebra harbor\n")
    assert box.check().returncode == 1


def test_a_push_looks_at_the_remote_it_goes_to(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    on_github(box)
    box.git("remote", "add", "mirror", "https://github.com/acme/public-app")
    box.gh('case "$*" in *public-app*) echo false ;; *) echo true ;; esac')
    box.unchecked_commit("zebra harbor\n")
    assert box.check("--outgoing", "origin").returncode == 3
    assert box.check("--outgoing", "mirror").returncode == 1


def test_the_setting_decides_only_when_the_host_does_not_answer(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write("notes.md", "zebra harbor\n")
    box.git("config", "ai-toolkit.visibility", "private")
    assert box.check().returncode == 3
    on_github(box)
    box.gh("echo false")
    assert box.check().returncode == 1  # GitHub says public
    box.git("config", "ai-toolkit.visibility", "public")
    before = box.gh_calls()
    assert box.check().returncode == 1
    assert box.gh_calls() == before
    box.git("config", "ai-toolkit.visibility", "secret")
    assert box.check().returncode == 2


# ── Hooks in any repository ──────────────────────────────────────────────────

def test_install_protects_commits_and_pushes(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    result = box.install()
    assert result.returncode == 0, result.stderr
    refused = box.commit("zebra harbor\n")
    assert refused.returncode != 0
    assert "notes.md:1: matches shared private-names line 1" in refused.stderr
    assert box.commit("clean\n").returncode == 0
    box.unchecked_commit("zebra harbor\n")
    box.unchecked_commit("clean again\n")
    assert box.push().returncode != 0
    assert "/.private-names" in (box.repo / ".git/info/exclude").read_text(encoding="utf-8").splitlines()


def test_a_contributor_without_a_list_can_commit_and_push(box: Sandbox) -> None:
    assert box.install().returncode == 0
    for result in (box.commit("zebra harbor\n"), box.push()):
        assert result.returncode == 0, result.stderr
        assert "NOT CHECKED" in result.stderr


def test_without_the_installed_check_the_hooks_say_not_checked(box: Sandbox) -> None:
    assert box.install().returncode == 0
    shutil.rmtree(box.data / "scripts")
    for result in (box.commit("clean\n"), box.push()):
        assert result.returncode == 0, result.stderr
        assert "NOT CHECKED" in result.stderr


def test_a_check_that_cannot_run_blocks(box: Sandbox) -> None:
    assert box.install().returncode == 0
    box.shared_list("ab\n")
    assert box.commit("clean\n").returncode != 0


def test_install_works_from_a_linked_worktree(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    linked = box.repo.parent / "linked"
    box.git("worktree", "add", "-q", str(linked))
    assert box.install("--private-names", str(linked)).returncode == 0
    assert box.commit("zebra harbor\n").returncode != 0


def test_install_outside_a_repository_is_an_error(box: Sandbox) -> None:
    result = box.install("--private-names", str(box.home))
    assert result.returncode == 1
    assert "not a git repository" in result.stderr


@pytest.mark.parametrize("name", ["pre-commit", "pre-push"])
def test_a_foreign_hook_still_runs_after_the_check(box: Sandbox, name: str) -> None:
    box.shared_list("Zebra Harbor\n")
    hook = box.write_hook(name, FOREIGN.format(name=name))
    assert box.install().returncode == 0
    assert hook.read_text(encoding="utf-8").endswith(FOREIGN.format(name=name).partition("\n")[2])
    assert stat.S_IMODE(hook.stat().st_mode) == 0o750
    committed = box.commit("clean\n")
    pushed = box.push()
    output = committed.stderr + committed.stdout + pushed.stderr + pushed.stdout
    assert f"foreign {name}" in output
    box.write("refuse", "")
    refused = box.commit("other\n") if name == "pre-commit" else (box.unchecked_commit("other\n"), box.push())[1]
    assert refused.returncode != 0


def test_a_global_hooks_path_keeps_its_hooks_and_other_repositories(box: Sandbox, tmp_path: Path) -> None:
    box.shared_list("Zebra Harbor\n")
    shared = box.global_hooks()
    for name in ("pre-commit", "pre-push", "commit-msg"):
        box.write_hook(name, FOREIGN.format(name=name), shared)
    result = box.install()
    assert result.returncode == 0, result.stderr
    assert "core.hooksPath" in result.stdout
    assert not box.hook("pre-push").exists()
    assert box.git("config", "--global", "core.hooksPath") == "~/my-hooks"
    assert box.execute("git", "config", "--local", "core.hooksPath").returncode == 1
    assert box.hook("commit-msg", shared).read_text(encoding="utf-8") == FOREIGN.format(name="commit-msg")

    assert box.commit("zebra harbor\n").returncode != 0
    allowed = box.commit("clean\n")
    assert allowed.returncode == 0
    assert "foreign pre-commit" in allowed.stderr and "foreign commit-msg" in allowed.stderr
    pushed = box.push()
    assert "foreign pre-push args=origin" in pushed.stdout + pushed.stderr

    other = tmp_path / "other"
    box.git("init", "-q", str(other))
    (other / "a.txt").write_text("zebra harbor\n", encoding="utf-8")
    box.git("-C", str(other), "add", ".")
    committed = box.execute("git", "-C", str(other), "-c", "user.name=T", "-c", "user.email=t@example.com",
                            "commit", "-qm", "other")
    assert committed.returncode == 0, committed.stderr
    assert "foreign pre-commit" in committed.stderr and "private-names" not in committed.stderr


def test_the_default_installer_leaves_a_shared_hooks_directory_alone(box: Sandbox) -> None:
    shared = box.global_hooks()
    hook = box.write_hook("pre-push", FOREIGN.format(name="pre-push"), shared)
    (box.repo / "scripts").mkdir()
    shutil.copy(SCRIPTS / "check_private_names.py", box.repo / "scripts")
    shutil.copy(ROOT / ".private-names.example", box.repo)
    result = box.install(str(box.repo))
    assert result.returncode == 0
    assert "ai-toolkit private-names install" in result.stdout
    assert hook.read_text(encoding="utf-8") == FOREIGN.format(name="pre-push")
    assert [path.name for path in shared.iterdir()] == ["pre-push"]


def test_a_pre_push_hook_rewritten_by_another_tool_is_noticed_and_repaired(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    assert "pre-push" not in box.commit("one\n").stderr
    box.write_hook("pre-push", FOREIGN.format(name="pre-push"))
    noticed = box.commit("two\n")
    assert noticed.returncode == 0
    assert "pre-push hook" in noticed.stderr and "ai-toolkit private-names install" in noticed.stderr
    assert box.install().returncode == 0
    box.unchecked_commit("zebra harbor\n")
    assert box.push().returncode != 0


def test_a_hook_in_another_language_is_refused_and_kept(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    text = "#!/usr/bin/env python3\nprint('foreign')\n"
    hook = box.write_hook("pre-commit", text)
    result = box.install()
    assert result.returncode == 1
    assert "REFUSED: .git/hooks/pre-commit was not changed" in result.stderr
    assert hook.read_text(encoding="utf-8") == text
    box.unchecked_commit("zebra harbor\n")
    assert box.push().returncode != 0  # the other hook is installed


def test_install_records_a_public_repository_but_not_a_private_one(box: Sandbox) -> None:
    on_github(box)
    box.gh("echo true")
    private = box.install()
    assert private.returncode == 0
    assert "private" in private.stdout
    assert box.execute("git", "config", "ai-toolkit.visibility").returncode == 1
    box.gh("echo false")
    assert box.install().returncode == 0
    assert box.git("config", "ai-toolkit.visibility") == "public"


def test_installing_twice_changes_nothing(box: Sandbox) -> None:
    box.write_hook("pre-push", FOREIGN.format(name="pre-push"))
    assert box.install().returncode == 0
    files = [box.hook("pre-commit"), box.hook("pre-push"), box.repo / ".git/info/exclude"]
    before = [path.read_bytes() for path in files]
    assert box.install().returncode == 0
    assert [path.read_bytes() for path in files] == before


@pytest.mark.parametrize("shared", [False, True])
def test_remove_takes_the_check_out(box: Sandbox, shared: bool) -> None:
    box.shared_list("Zebra Harbor\n")
    directory = box.global_hooks() if shared else None
    hook = box.write_hook("pre-push", FOREIGN.format(name="pre-push"), directory)
    assert box.install().returncode == 0
    result = box.install("--remove-private-names")
    assert result.returncode == 0, result.stderr
    assert box.commit("zebra harbor\n").returncode == 0
    # Another repository may use the block in a shared directory; it does nothing here.
    assert (BEGIN in hook.read_text(encoding="utf-8")) is shared
    assert box.hook("pre-commit", directory).exists() is shared


# ── The fallback pre-commit hook next to other hooks ─────────────────────────

def test_the_fallback_keeps_a_foreign_pre_commit_hook_running(box: Sandbox) -> None:
    hook = box.write_hook("pre-commit", FOREIGN.format(name="pre-commit"))
    assert box.install(str(box.repo)).returncode == 0
    assert not hook.with_name("pre-commit.backup").exists()
    committed = box.commit("clean\n")
    assert committed.returncode == 0, committed.stderr
    assert "foreign pre-commit" in committed.stderr
    assert "[ai-toolkit] Running pre-commit quality gate" in committed.stderr
    assert box.commit("<<<<<<< a\n").returncode != 0
    before = hook.read_bytes()
    assert box.install(str(box.repo)).returncode == 0
    assert hook.read_bytes() == before


def test_the_fallback_keeps_the_private_names_block(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    assert box.install(str(box.repo)).returncode == 0
    refused = box.commit("zebra harbor\n")
    assert refused.returncode != 0 and "matches shared private-names" in refused.stderr
    assert "Running pre-commit quality gate" in box.commit("clean\n").stderr


def test_the_fallback_does_not_touch_an_older_backup(box: Sandbox) -> None:
    assert box.install(str(box.repo)).returncode == 0
    backup = box.write_hook("pre-commit.backup", FOREIGN.format(name="old"))
    result = box.install(str(box.repo))
    assert result.returncode == 0
    assert "pre-commit.backup" in result.stdout
    assert backup.read_text(encoding="utf-8") == FOREIGN.format(name="old")


def uninstall(box: Sandbox, *arguments: str) -> subprocess.CompletedProcess[str]:
    return box.execute(sys.executable, str(SCRIPTS / "uninstall.py"), "--yes", *arguments)


def test_uninstall_leaves_a_foreign_pre_commit_hook_as_it_was(box: Sandbox) -> None:
    text = FOREIGN.format(name="pre-commit")
    hook = box.write_hook("pre-commit", text)
    assert box.install().returncode == 0
    assert box.install(str(box.repo)).returncode == 0
    result = uninstall(box, "--local", "--target", str(box.repo))
    assert result.returncode == 0, result.stdout + result.stderr
    assert hook.read_text(encoding="utf-8") == text
    assert not box.hook("pre-push").exists()
    assert box.execute("git", "config", "ai-toolkit.privateNames").returncode == 1


def test_global_uninstall_cleans_the_shared_hooks_directory(box: Sandbox) -> None:
    shared = box.global_hooks()
    text = FOREIGN.format(name="pre-push")
    hook = box.write_hook("pre-push", text, shared)
    assert box.install().returncode == 0
    result = uninstall(box, "--global")
    assert result.returncode == 0, result.stdout + result.stderr
    assert hook.read_text(encoding="utf-8") == text
    assert not box.hook("pre-commit", shared).exists()


# ── Command line and release gate ────────────────────────────────────────────

@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_the_toolkit_command_installs_and_checks(box: Sandbox) -> None:
    def toolkit(*arguments: str) -> subprocess.CompletedProcess[str]:
        return box.execute("node", str(ROOT / "bin/ai-toolkit.js"), "private-names", *arguments)

    assert toolkit().returncode == 3
    box.shared_list("Zebra Harbor\n")
    assert toolkit("check").returncode == 0
    assert toolkit("install").returncode == 0
    assert BEGIN in box.hook("pre-push").read_text(encoding="utf-8")
    box.write("notes.md", "zebra harbor\n")
    assert toolkit("check").returncode == 1
    assert toolkit("remove").returncode == 0
    assert not box.hook("pre-push").exists()


@pytest.mark.parametrize(("names", "code"), [(None, 3), ("# none\n", 3), ("ab\n", 1), ("Zebra Harbor\n", 1)])
def test_the_release_stops_without_a_list(box: Sandbox, names: str | None, code: int) -> None:
    """With a usable list the run reaches the next gate, which fails here on purpose."""
    (box.repo / "scripts").mkdir()
    for name in ("release.sh", "check_private_names.py", "paths.py"):
        shutil.copy(SCRIPTS / name, box.repo / "scripts")
    required = re.search(r"for f in (LICENSE.*?); do", (SCRIPTS / "release.sh").read_text(encoding="utf-8"), re.S)
    assert required
    for name in required[1].replace("\\", " ").split():
        path = box.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    for tool in ("node", "npm", "bats", "parallel", "shellcheck", "docker"):
        stub = box.bin / tool
        stub.write_text(f"#!/bin/sh\n[ {tool} != npm ]\n", encoding="utf-8")
        stub.chmod(0o755)
    if names is not None:
        box.shared_list(names)
    box.environment["TMPDIR"] = str(box.home)
    result = box.execute("bash", "scripts/release.sh", "1.2.3", "--gates-only")
    assert result.returncode == code, result.stdout + result.stderr
    if code == 3:
        assert "NOT CHECKED" in result.stderr
        assert "release: private names were not checked" in result.stderr
        assert "generate-all" not in result.stdout
    if names == "Zebra Harbor\n":
        assert "gate 'generate-all' failed" in result.stderr
