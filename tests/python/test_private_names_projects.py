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
        ssh = self.bin / "ssh"
        ssh.write_text("""#!/bin/sh
echo "$*" >> "$0-log"
case "$2" in
    work-alias) echo 'host work-alias'; echo 'hostname github.com' ;;
    secure-alias) echo 'hostname ssh.github.com'; echo 'port 443' ;;
    elsewhere) echo 'hostname elsewhere.invalid' ;;
    *) exit 1 ;;
esac
""", encoding="utf-8")
        ssh.chmod(0o755)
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


def test_names_that_only_full_case_folding_makes_equal_are_both_checked(box: Sandbox) -> None:
    box.shared_list("Zebra Strasse\n")
    box.write(".private-names", "Zebra Straße\n")
    box.write("notes.md", "zebra straße\n")
    assert "notes.md:1: matches .private-names line 1" in box.check().stderr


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

@pytest.mark.parametrize("address", [
    "git@work-alias:", "work-alias:", "ssh://git@work-alias:2222/", "git@secure-alias:",
])
def test_private_ssh_alias_skips_the_scan(box: Sandbox, address: str) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write("notes.md", "zebra harbor\n")
    box.git("remote", "set-url", "origin", address + "acme/acme-app.git")
    box.gh("echo true")

    result = box.check()

    assert result.returncode == 3
    host = address.split("@")[-1].split(":")[0]
    assert (box.bin / "ssh-log").read_text().strip() == f"-G {host}"
    assert "repos/acme/acme-app " in (box.bin / "calls").read_text()


@pytest.mark.parametrize("address,ssh_called,gh_calls", [
    ("git@-option:", False, 0),
    ("https://work-alias/", False, 0),
    ("elsewhere:", True, 0),
    ("unresolved:", True, 0),
    ("work-alias:", True, 1),
])
def test_unknown_alias_or_unreadable_repository_is_public(
    box: Sandbox, address: str, ssh_called: bool, gh_calls: int,
) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write("notes.md", "zebra harbor\n")
    box.git("remote", "set-url", "origin", address + "acme/acme-app.git")
    box.gh("echo true; exit 1")

    result = box.check()

    assert result.returncode == 1
    assert "visibility unknown" in result.stderr and "treated as public" in result.stderr
    assert (box.bin / "ssh-log").exists() == ssh_called
    assert box.gh_calls() == gh_calls


def test_source_map_skips_only_the_mapping_string(box: Sandbox) -> None:
    box.shared_list("Qxz\n")
    box.write("bundle.js.map", '''{
        "version": 3,
        "mappings": "AAAA,QxzA",
        "sourcesContent": ["let Qxz = 1"],
        "sources": ["Qxz.js"],
        "names": ["Qxz"],
        "extra": {"mappings":"Qxz"}
    }''')

    result = box.check()

    assert result.returncode == 1
    assert "bundle.js.map:3:" not in result.stderr
    for line in (4, 5, 6, 7):
        assert f"bundle.js.map:{line}:" in result.stderr


@pytest.mark.parametrize("members,expected_lines", [
    (['"file":"Qxz"', '"file":"bundle"', '"mappings":"Qxz"'], [3]),
    (['"mappings":"Qxz"', '"names":["Qxz"]', '"mappings":"Qxz"'], [3, 4]),
    (['"mappings":"Qxz"', '"mappings":["Qxz"]', '"sources":["Qxz"]'], [3, 4, 5]),
])
def test_source_map_skips_only_the_final_mappings_if_text(
    box: Sandbox, members: list[str], expected_lines: list[int],
) -> None:
    box.shared_list("Qxz\n")
    box.write("bundle.map", '{\n"version":3,\n' + ",\n".join(members) + "\n}")

    result = box.check()

    assert result.returncode == 1
    hits = [line for line in result.stderr.splitlines() if line.startswith("bundle.map:")]
    assert [int(hit.split(":")[1]) for hit in hits] == expected_lines


@pytest.mark.parametrize("path,content,expected", [
    ("bundle.map", '{"version":3,"mappings":"Qxz"}', 0),
    ("bundle.map", '{"mappings":"Qxz","version":3}', 0),
    ("bundle.map", '{"mappings":"Qxz"}', 1),
    ("bundle.map", '{"version":3,"mappings":"Qxz",}', 1),
    ("bundle.map", '{"version":3,"mappings":["Qxz"]}', 1),
    ("bundle.json", '{"version":3,"mappings":"Qxz"}', 1),
])
def test_only_versioned_json_maps_skip_encoded_mappings(
    box: Sandbox, path: str, content: str, expected: int,
) -> None:
    box.shared_list("Qxz\n")
    box.write(path, content)
    box.git("add", path)
    result = box.check("--staged")
    assert result.returncode == expected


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


def test_a_declared_private_remote_counts_only_for_that_address(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.git("remote", "set-url", "origin", "https://git.example.com/acme/acme-app")
    box.unchecked_commit("zebra harbor\n")
    assert box.check("--outgoing", "origin").returncode == 1
    box.git("config", "--add", "ai-toolkit.privateRemote", "https://git.example.com/acme/acme-app")
    assert box.check("--outgoing", "origin").returncode == 3
    assert box.check().returncode == 3
    # A remote added later on another host is unknown, so it is public.
    box.git("remote", "add", "mirror", "https://code.example.org/acme/acme-app")
    refused = box.check("--outgoing", "mirror")
    assert refused.returncode == 1
    assert "treated as public" in refused.stderr
    assert box.check().returncode == 1


def test_github_overrules_a_declared_private_remote(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    on_github(box)
    box.git("config", "ai-toolkit.privateRemote", "git@github.com:acme/acme-app.git")
    box.write("notes.md", "zebra harbor\n")
    assert box.check().returncode == 3  # gh does not answer
    box.gh("echo false")
    assert box.check().returncode == 1


def test_the_visibility_setting_can_only_say_public(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.write("notes.md", "zebra harbor\n")
    on_github(box)
    box.git("config", "ai-toolkit.visibility", "public")
    assert box.check().returncode == 1
    assert box.gh_calls() == 0
    box.git("config", "ai-toolkit.visibility", "private")
    result = box.check()
    assert result.returncode == 2
    assert "ai-toolkit.privateRemote" in result.stderr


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


def without_the_check(box: Sandbox) -> None:
    """Install the hooks, then take away both copies of the check."""
    assert box.install().returncode == 0
    shutil.rmtree(box.data / "scripts")
    shutil.rmtree(box.repo / ".git/ai-toolkit")


@pytest.mark.parametrize("text", [None, "", "# none\n\n  # nor here\n"])
def test_without_the_check_and_without_names_the_hooks_say_not_checked(box: Sandbox, text: str | None) -> None:
    without_the_check(box)
    if text is not None:
        box.shared_list(text)
        box.write(".private-names", text)
    for result in (box.commit("zebra harbor\n"), box.push()):
        assert result.returncode == 0, result.stderr
        assert "NOT CHECKED" in result.stderr


@pytest.mark.parametrize("place", ["shared", "moved", "project"])
def test_without_the_check_a_list_of_names_blocks(box: Sandbox, place: str) -> None:
    without_the_check(box)
    if place == "project":
        box.write(".private-names", "# ours\n  Zebra Harbor\n")
    else:
        box.shared_list("# ours\nZebra Harbor\n")
    if place == "moved":
        box.data.parent.rename(box.home / "moved")
        box.environment["SOFTSPARK_HOME"] = str(box.home / "moved")
    before = box.git("rev-parse", "HEAD")
    refused = box.commit("clean\n")
    assert refused.returncode != 0
    assert "ai-toolkit private-names install" in refused.stderr and "NOT CHECKED" not in refused.stderr
    assert box.git("rev-parse", "HEAD") == before
    box.unchecked_commit("clean again\n")
    assert box.push().returncode != 0
    assert box.git("ls-remote", "origin", "refs/heads/main").split()[0] == before


def test_without_the_check_a_linked_worktree_uses_the_list_of_the_main_checkout(box: Sandbox) -> None:
    without_the_check(box)
    box.write(".private-names", "Zebra Harbor\n")
    linked = box.repo.parent / "linked"
    box.git("worktree", "add", "-q", str(linked))
    command = ("git", "-C", str(linked), "commit", "-q", "--allow-empty", "-m", "change")
    assert box.execute(*command).returncode != 0
    (linked / ".private-names").write_text("# none here\n", encoding="utf-8")  # replaces the other one
    assert box.execute(*command).returncode == 0


@pytest.mark.parametrize("names", [None, "Zebra Harbor\n"])
def test_without_python_only_a_contributor_without_a_list_can_commit(box: Sandbox, names: str | None) -> None:
    assert box.install().returncode == 0
    if names:
        box.shared_list(names)
    tools = box.home / "tools"
    tools.mkdir()
    for tool in ("git", "sh", "cat", "grep", "dirname"):
        path = shutil.which(tool)
        assert path
        (tools / tool).symlink_to(path)
    box.environment["PATH"] = str(tools)
    committed = box.commit("clean\n")
    assert (committed.returncode == 0) is (names is None), committed.stderr
    assert ("NOT CHECKED" in committed.stderr) is (names is None)


def test_a_check_that_cannot_run_blocks(box: Sandbox) -> None:
    assert box.install().returncode == 0
    box.shared_list("ab\n")
    assert box.commit("clean\n").returncode != 0


def test_the_hooks_never_run_a_check_from_the_working_tree(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    planted = box.repo / "scripts/check_private_names.py"
    planted.parent.mkdir()
    planted.write_text(f"open({str(box.home / 'ran')!r}, 'w')\n", encoding="utf-8")
    box.write(".private-names.example", "")
    box.git("add", ".")
    for directory in (box.data / "scripts", box.repo / ".git/ai-toolkit"):
        assert box.commit("clean\n").returncode == 0
        assert box.push().returncode == 0
        shutil.rmtree(directory)
        box.write("notes.md", "seed again\n")
        box.git("-c", "core.hooksPath=/dev/null", "commit", "-qam", "seed again")
    assert box.commit("last\n").returncode != 0  # there is a list, and nothing that can check it
    assert not (box.home / "ran").exists()


def test_install_provides_the_check_without_a_global_toolkit(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    shutil.rmtree(box.data / "scripts")
    assert box.install().returncode == 0
    assert "matches shared private-names" in box.commit("zebra harbor\n").stderr


def test_install_changes_no_hook_when_the_check_cannot_run(box: Sandbox) -> None:
    stub = box.bin / "python3"
    stub.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    stub.chmod(0o755)
    result = box.install()
    assert result.returncode == 1
    assert "the check does not run" in result.stderr
    assert not box.hook("pre-commit").exists() and not box.hook("pre-push").exists()
    assert box.execute("git", "config", "ai-toolkit.privateNames").returncode == 1


def snapshot(directory: Path) -> dict[str, bytes]:
    return {str(path.relative_to(directory)): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


@pytest.mark.parametrize("names", ["ai-toolkit", "ai-toolkit/check_private_names.py", "ai-toolkit/paths.py"])
def test_install_and_remove_never_follow_a_link_of_the_check_copy(box: Sandbox, names: str) -> None:
    """A link into the working tree would let any checked out branch replace the check."""
    assert box.install().returncode == 0
    copy, planted = box.repo / ".git" / names, box.repo / "tracked"
    copy.rename(planted)
    copy.symlink_to(planted)
    hooks = snapshot(box.repo / ".git/hooks")
    before = snapshot(planted) if planted.is_dir() else planted.read_bytes()
    result = box.install()
    assert result.returncode == 1
    assert "link" in result.stderr and "Traceback" not in result.stderr
    assert snapshot(box.repo / ".git/hooks") == hooks
    assert box.install("--remove-private-names").returncode == 0
    assert (snapshot(planted) if planted.is_dir() else planted.read_bytes()) == before
    assert copy.is_symlink()


def test_uninstall_does_not_follow_a_link_of_the_check_copy(box: Sandbox) -> None:
    assert box.install().returncode == 0
    planted = box.repo / "tracked"
    (box.repo / ".git/ai-toolkit").rename(planted)
    (box.repo / ".git/ai-toolkit").symlink_to(planted)
    before = snapshot(planted)
    result = uninstall(box, "--local", "--target", str(box.repo))
    assert "Traceback" not in result.stderr
    assert snapshot(planted) == before


@pytest.mark.parametrize("name", ["check_private_names.py", "paths.py"])
def test_a_foreign_file_in_the_place_of_the_check_copy_is_kept(box: Sandbox, name: str) -> None:
    foreign = box.repo / ".git/ai-toolkit" / name
    foreign.parent.mkdir()
    foreign.write_text("mine = True\n", encoding="utf-8")
    result = box.install()
    assert result.returncode == 1
    assert name in result.stderr
    assert box.install("--remove-private-names").returncode == 0
    assert snapshot(foreign.parent) == {name: b"mine = True\n"}


def test_install_replaces_an_older_copy_without_writing_through_a_hard_link(box: Sandbox) -> None:
    assert box.install().returncode == 0
    copy, tracked = box.repo / ".git/ai-toolkit/check_private_names.py", box.repo / "tracked.py"
    older = copy.read_text(encoding="utf-8") + "# older\n"
    copy.write_text(older, encoding="utf-8")
    os.link(copy, tracked)
    assert box.install().returncode == 0
    assert copy.read_bytes() == (SCRIPTS / "check_private_names.py").read_bytes()
    assert tracked.read_text(encoding="utf-8") == older


@pytest.mark.parametrize("state", ["broken", "incomplete", "old"])
def test_install_tries_the_check_the_hooks_will_run(box: Sandbox, state: str) -> None:
    installed = box.data / "scripts/check_private_names.py"
    if state == "broken":
        installed.write_text("raise SystemExit(1)\n", encoding="utf-8")
    elif state == "incomplete":
        (box.data / "scripts/paths.py").unlink()
    else:
        installed.write_text("print('usage: check_private_names.py [--staged | --pre-push REMOTE]')\n", encoding="utf-8")
    result = box.install()
    assert result.returncode == 1
    assert str(installed) in result.stderr and "ai-toolkit update" in result.stderr
    assert not box.hook("pre-commit").exists() and not box.hook("pre-push").exists()
    shutil.copy(SCRIPTS / "check_private_names.py", installed)
    shutil.copy(SCRIPTS / "paths.py", installed.parent)
    assert box.install().returncode == 0


def test_a_push_to_a_rewritten_address_is_judged_by_where_it_goes(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    private, public = "https://git.example.com/acme/acme-app", str(box.repo.parent / "remote.git")
    box.git("config", "ai-toolkit.privateRemote", private)
    box.git("config", f"url.{public}.insteadOf", private)
    box.unchecked_commit("zebra harbor\n")
    refused = box.execute("git", "push", private, "HEAD:refs/heads/new")
    assert refused.returncode != 0
    assert "notes.md:1: matches" in refused.stderr
    box.git("config", "ai-toolkit.privateRemote", public)
    allowed = box.execute("git", "push", private, "HEAD:refs/heads/new")
    assert allowed.returncode == 0, allowed.stderr
    assert "NOT CHECKED" in allowed.stderr


def test_a_public_push_address_after_a_private_one_is_checked(box: Sandbox) -> None:
    """The first push updates the tracking branch, so the second one would find nothing new."""
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    private, public = str(box.repo.parent / "remote.git"), str(box.repo.parent / "public.git")
    box.git("init", "-q", "--bare", public)
    box.git("remote", "set-url", "--add", "--push", "origin", private)
    box.git("remote", "set-url", "--add", "--push", "origin", public)
    box.git("config", "ai-toolkit.privateRemote", private)
    box.unchecked_commit("zebra harbor\n")
    assert box.push().returncode != 0
    assert box.git("ls-remote", public) == ""


# What pushed() reads: every ref of the push, not HEAD.

def test_a_push_of_a_new_branch_is_checked(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    box.unchecked_commit("zebra harbor\n")
    refused = box.execute("git", "push", "origin", "HEAD:refs/heads/new")
    assert refused.returncode != 0 and "notes.md:1: matches" in refused.stderr


def test_a_push_of_a_branch_that_is_not_checked_out_is_checked(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    box.git("branch", "clean")
    box.unchecked_commit("zebra harbor\n")
    box.git("branch", "other")
    box.git("checkout", "-q", "clean")
    assert box.check("--outgoing", "origin").returncode == 0
    refused = box.execute("git", "push", "origin", "other")
    assert refused.returncode != 0 and "notes.md:1: matches" in refused.stderr


def test_a_push_of_many_refs_checks_each_of_them(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    assert box.install().returncode == 0
    for name, text in (("one", "clean one\n"), ("two", "zebra harbor\n"), ("three", "clean three\n")):
        box.git("checkout", "-qb", name, "origin/main")
        box.unchecked_commit(text)
    refused = box.execute("git", "push", "origin", "one", "two", "three")
    assert refused.returncode != 0
    assert refused.stderr.count("notes.md:1: matches") == 1
    allowed = box.execute("git", "push", "origin", "one", "three")
    assert allowed.returncode == 0, allowed.stderr


def test_a_push_that_only_deletes_checks_nothing(box: Sandbox) -> None:
    box.shared_list("Zebra Harbor\n")
    box.git("push", "-q", "origin", "HEAD:refs/heads/old")
    assert box.install().returncode == 0
    box.unchecked_commit("zebra harbor\n")
    deleted = box.execute("git", "push", "origin", ":refs/heads/old")
    assert deleted.returncode == 0, deleted.stderr
    assert "OK, 0 files" in deleted.stdout + deleted.stderr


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


LEGACY = (ROOT / "tests/fixtures/pre-commit-fallback-6.10.0.txt").read_text(encoding="utf-8")


def test_an_unchanged_fallback_of_an_older_version_is_replaced_and_removed(box: Sandbox) -> None:
    hook = box.write_hook("pre-commit", LEGACY)
    assert box.install(str(box.repo)).returncode == 0
    assert hook.read_text(encoding="utf-8") != LEGACY
    assert "Running pre-commit quality gate" in box.commit("clean\n").stderr
    hook = box.write_hook("pre-commit", LEGACY)
    assert uninstall(box, "--local", "--target", str(box.repo)).returncode == 0
    assert not hook.exists()


# What the fallback of main had between 6.10.0 and the installed check.
TREE_CALL = """# 2. In a repository that carries the private-names check (ai-toolkit itself),
# refuse a commit that contains a name from the git-ignored .private-names list.
if [ -f scripts/check_private_names.py ] && [ -f .private-names.example ]; then
    if ! python3 scripts/check_private_names.py --staged; then
        echo "ERROR: The private-names check failed (see above)."
        exit 1
    fi
fi

# 3. Run the global"""
LEGACY_WITH_CALL = LEGACY.replace("# 2. Run the global", TREE_CALL)


def plant_a_check(box: Sandbox) -> None:
    (box.repo / "scripts").mkdir()
    box.write("scripts/check_private_names.py", f"open({str(box.home / 'ran')!r}, 'w')\nraise SystemExit(1)\n")
    box.write(".private-names.example", "")
    box.git("add", ".")


@pytest.mark.parametrize("shared", [False, True])
def test_the_names_check_replaces_a_fallback_that_runs_the_working_tree(box: Sandbox, shared: bool) -> None:
    directory = box.global_hooks() if shared else None
    hook = box.write_hook("pre-commit", LEGACY_WITH_CALL, directory)
    plant_a_check(box)
    result = box.install()
    assert result.returncode == 0, result.stderr
    assert "scripts/check_private_names.py --staged" not in hook.read_text(encoding="utf-8")
    committed = box.commit("clean\n")
    assert committed.returncode == 0, committed.stderr  # a contributor without a list
    assert "Running pre-commit quality gate" in committed.stderr
    assert not (box.home / "ran").exists()


@pytest.mark.parametrize("text", [LEGACY_WITH_CALL + "echo mine\n",
                                  "#!/bin/sh\necho mine\npython3 scripts/check_private_names.py --staged\n"])
def test_a_changed_hook_that_runs_the_working_tree_is_refused(box: Sandbox, text: str) -> None:
    hook = box.write_hook("pre-commit", text)
    result = box.install()
    assert result.returncode == 1
    assert "REFUSED: .git/hooks/pre-commit" in result.stderr and "working tree" in result.stderr
    assert hook.read_text(encoding="utf-8") == text


@pytest.mark.parametrize("own", ["prefix", "suffix"])
def test_commands_added_to_an_older_fallback_are_kept(box: Sandbox, own: str) -> None:
    lines = LEGACY.splitlines(keepends=True)
    lines.insert(4 if own == "prefix" else len(lines), "echo mine\n")
    hook = box.write_hook("pre-commit", text := "".join(lines))
    result = box.install(str(box.repo))
    assert result.returncode == 1
    assert "REFUSED" in result.stderr
    assert hook.read_text(encoding="utf-8") == text
    assert uninstall(box, "--local", "--target", str(box.repo)).returncode == 0
    assert hook.read_text(encoding="utf-8") == text


def test_commands_added_to_a_generated_hook_survive_reinstall_and_uninstall(box: Sandbox) -> None:
    assert box.install(str(box.repo)).returncode == 0
    hook = box.hook("pre-commit")
    hook.write_text(hook.read_text(encoding="utf-8") + "echo mine\n", encoding="utf-8")
    assert box.install(str(box.repo)).returncode == 0
    assert box.install().returncode == 0
    assert "mine" in box.commit("clean\n").stderr
    assert box.install("--remove-private-names").returncode == 0
    assert uninstall(box, "--local", "--target", str(box.repo)).returncode == 0
    assert hook.read_text(encoding="utf-8").splitlines()[-1] == "echo mine"
    assert "ai-toolkit" not in hook.read_text(encoding="utf-8").replace("Created by ai-toolkit", "")


@pytest.mark.parametrize("name", ["pre-commit", "pre-push"])
def test_a_foreign_hook_with_only_a_shebang_is_never_deleted(box: Sandbox, name: str) -> None:
    hook = box.write_hook(name, "#!/bin/sh\n")
    assert box.install("--remove-private-names").returncode == 0  # nothing was installed
    assert hook.exists()
    assert box.install().returncode == 0
    assert box.install("--remove-private-names").returncode == 0
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\n"
    assert uninstall(box, "--local", "--target", str(box.repo)).returncode == 0
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\n"


def test_remove_keeps_the_settings_of_the_user(box: Sandbox) -> None:
    box.git("config", "ai-toolkit.visibility", "public")
    assert box.install().returncode == 0
    assert box.install("--remove-private-names").returncode == 0
    assert box.git("config", "ai-toolkit.visibility") == "public"
    assert not (box.repo / ".git/ai-toolkit").exists()


def test_remove_reports_a_setting_it_could_not_change(box: Sandbox) -> None:
    box.global_hooks()
    assert box.install().returncode == 0
    (box.repo / ".git/config.lock").touch()  # git refuses to write its configuration
    result = box.install("--remove-private-names")
    assert result.returncode == 1
    assert "still on" in result.stderr
    assert "Turned off" not in result.stdout


def test_install_reports_a_setting_it_could_not_change(box: Sandbox) -> None:
    (box.repo / ".git/config.lock").touch()
    result = box.install()
    assert result.returncode == 1
    assert "ERROR" in result.stderr and "Traceback" not in result.stderr


def test_the_fallback_does_not_write_through_a_linked_hooks_directory(box: Sandbox, tmp_path: Path) -> None:
    shared = tmp_path / "shared-hooks"
    shared.mkdir()
    hooks = box.repo / ".git/hooks"
    shutil.rmtree(hooks)
    hooks.symlink_to(shared)
    result = box.install(str(box.repo))
    assert result.returncode == 1
    assert "REFUSED" in result.stderr
    assert list(shared.iterdir()) == []
    assert box.install().returncode == 0  # the names block acts only in this repository
    removed = uninstall(box, "--local", "--target", str(box.repo))
    assert removed.returncode == 0, removed.stdout + removed.stderr
    assert box.execute("git", "config", "ai-toolkit.privateNames").returncode == 1


def test_local_uninstall_in_a_linked_worktree_turns_the_check_off(box: Sandbox) -> None:
    linked = box.repo.parent / "linked"
    box.git("worktree", "add", "-q", str(linked))
    assert box.install("--private-names", str(linked)).returncode == 0
    result = uninstall(box, "--local", "--target", str(linked))
    assert result.returncode == 0, result.stdout + result.stderr
    assert "every worktree" in result.stdout
    assert box.execute("git", "config", "ai-toolkit.privateNames").returncode == 1


def test_uninstall_in_a_plain_folder_leaves_the_repository_around_it_alone(box: Sandbox) -> None:
    assert box.install().returncode == 0
    (box.repo / "folder").mkdir()
    assert uninstall(box, "--local", "--target", str(box.repo / "folder")).returncode == 0
    assert box.git("config", "ai-toolkit.privateNames") == "true"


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


def release_checkout(box: Sandbox) -> None:
    """The release script with the files its first gate wants, and stubs for its tools."""
    (box.repo / "scripts").mkdir()
    for name in ("release.sh", "check_private_names.py", "paths.py"):
        shutil.copy(SCRIPTS / name, box.repo / "scripts")
    required = re.search(r"for f in (LICENSE.*?); do", (SCRIPTS / "release.sh").read_text(encoding="utf-8"), re.S)
    assert required
    for name in required[1].replace("\\", " ").split():
        path = box.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    for tool in ("npm", "bats", "parallel", "shellcheck", "docker"):
        stub = box.bin / tool
        stub.write_text(f"#!/bin/sh\necho \"{tool} $*\" >> '{box.bin}/tools'\n[ {tool} != npm ]\n", encoding="utf-8")
        stub.chmod(0o755)
    if shutil.which("node") is None:
        (box.bin / "node").symlink_to("/bin/true")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("options", [(), ("--dry-run",)])
def test_a_real_release_stops_before_any_other_gate_and_tags_nothing(box: Sandbox, options: tuple[str, ...]) -> None:
    release_checkout(box)
    versions = '{"version": "1.2.3", "packages": {"": {"version": "1.2.3"}}}\n'
    (box.repo / "app/.claude-plugin").mkdir(parents=True)
    for name in ("package.json", "manifest.json", "package-lock.json", "app/.claude-plugin/plugin.json"):
        box.write(name, versions)
    box.write("CHANGELOG.md", "## v1.2.3\n")
    box.write("README.md", "## What's New in v1.2.3\n")
    box.gh("exit 0")
    box.git("add", ".")
    box.git("commit", "-qm", "chore: release v1.2.3")
    box.git("branch", "-M", "main")
    box.git("remote", "set-url", "--push", "origin", "/nonexistent/disabled")
    box.environment["TMPDIR"] = str(box.home)
    before = box.git("ls-remote", "origin")
    result = box.execute("bash", "scripts/release.sh", "1.2.3", *options)
    assert result.returncode == 3, result.stdout + result.stderr
    assert "== 2. Version and notes" in result.stdout  # the steps only a real release runs
    assert "NOT CHECKED" in result.stderr
    assert "generate-all" not in result.stdout and "== 6" not in result.stdout
    assert box.git("tag") == ""
    assert box.git("ls-remote", "origin") == before
    assert "docker run" not in (box.bin / "tools").read_text(encoding="utf-8")


@pytest.mark.parametrize(("names", "code"), [(None, 3), ("# none\n", 3), ("ab\n", 1), ("Zebra Harbor\n", 1)])
def test_the_release_stops_without_a_list(box: Sandbox, names: str | None, code: int) -> None:
    """With a usable list the run reaches the next gate, which fails here on purpose."""
    release_checkout(box)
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


def test_the_effort_counts_in_the_model_reference_match_the_skills() -> None:
    skills = [path.read_text(encoding="utf-8").split("\n---", 1)[0]
              for path in (ROOT / "app/skills").glob("*/SKILL.md")]
    text = " ".join((ROOT / "kb/reference/model-compatibility.md").read_text(encoding="utf-8").split())
    count = {level: sum(f"\neffort: {level}" in skill for skill in skills) for level in ("low", "medium", "high")}
    assert f"Of {len(skills)} skills" in text
    assert f"comprise {count['low']} `low`, {count['medium']} `medium`, {count['high']} `high`" in text
