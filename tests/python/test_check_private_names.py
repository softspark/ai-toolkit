# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""scripts/check_private_names.py and the git hooks that run it.

Every name here is invented. Run: npm run test:py
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/check_private_names.py"
INSTALLER = ROOT / "scripts/install_git_hooks.py"
UNINSTALLER = ROOT / "scripts/uninstall.py"
ENVIRONMENT = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}


@pytest.fixture(autouse=True)
def isolated_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the shared list and the git configuration of the machine out of the tests."""
    home = tmp_path / "user-home"
    home.mkdir()
    monkeypatch.setitem(ENVIRONMENT, "HOME", str(home))
    for name in ("AI_TOOLKIT_HOME", "SOFTSPARK_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delitem(ENVIRONMENT, name, raising=False)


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
def test_a_missing_list_is_not_checked_and_not_a_pass(repo: Path, arguments: tuple[str, ...]) -> None:
    result = check(repo, *arguments)
    assert result.returncode == 3
    assert "NOT CHECKED" in result.stderr
    assert "OK" not in result.stdout + result.stderr


def test_a_list_without_names_is_not_checked(repo: Path) -> None:
    write_list(repo, "# nothing yet\n\n")
    result = check(repo)
    assert result.returncode == 3
    assert "NOT CHECKED" in result.stderr


@pytest.mark.parametrize("text", [
    "zebra-harbor", "zebra_harbor", "ZebraHarbor", "ZEBRAHARBOR", "Zebra Harbor", "zebra.harbor",
    "root@zebra-harbor-prod.example.net", "myZebraHarborClient", "a zebra\nharbor",
    "zebra\n    harbor", "> zebra\n> harbor", "# zebra\n# harbor", "zebra\r\nharbor", "zebra  harbor",
    "Zebra - Harbor",
])
def test_spellings_of_one_name(repo: Path, text: str) -> None:
    write_list(repo)
    (repo / "new.txt").write_bytes(text.encode("utf-8"))
    result = check(repo)
    assert result.returncode == 1
    assert "new.txt:1:" in result.stderr


@pytest.mark.parametrize("text", ["zebra", "harbor zebra", "zebra and harbor", "zebra" + 9 * " " + "harbor"])
def test_other_text_is_not_a_name(repo: Path, text: str) -> None:
    write_list(repo)
    (repo / "new.txt").write_text(text, encoding="utf-8")
    assert check(repo).returncode == 0


@pytest.mark.parametrize("entry", ["ZebraHarbor", "zebraHarbor", "ZEBRAHarbor", "zebra-Harbor"])
def test_a_camel_case_entry_finds_the_other_spellings(repo: Path, entry: str) -> None:
    write_list(repo, f"{entry}\n")
    (repo / "new.txt").write_text("zebra-harbor\nZebra Harbor\nzebraharbor\n", encoding="utf-8")
    result = check(repo)
    assert result.returncode == 1
    assert [f"new.txt:{line}: matches" in result.stderr for line in (1, 2, 3)] == [True] * 3


def test_a_comment_after_a_name_is_refused_without_showing_it(repo: Path) -> None:
    write_list(repo, "# ours\nZebra Harbor  # until May\n")
    result = check(repo)
    assert result.returncode == 2
    assert ".private-names line 2: a comment needs its own line" in result.stderr
    assert "zebra" not in (result.stdout + result.stderr).lower()


def test_a_list_with_a_byte_order_mark_is_read(repo: Path) -> None:
    write_list(repo, "\ufeff# ours\nZebra Harbor\n")
    (repo / "notes.md").write_text("zebra harbor\n", encoding="utf-8")
    result = check(repo)
    assert result.returncode == 1
    assert "notes.md:1: matches .private-names line 2" in result.stderr
    (repo / "notes.md").write_text("ours\n", encoding="utf-8")
    assert check(repo).returncode == 0


@pytest.mark.parametrize(("entry", "text"), [("Żebra Łódź", "z\u0307ebra ło\u0301dz\u0301"),
                                             ("Z\u0307ebra Ło\u0301dz\u0301", "żebra łódź")])
def test_composed_and_decomposed_letters_are_the_same(repo: Path, entry: str, text: str) -> None:
    write_list(repo, f"{entry}\n")
    (repo / "new.txt").write_text(text, encoding="utf-8")
    assert check(repo).returncode == 1


def test_names_that_overlap_in_a_path_are_masked_together(repo: Path) -> None:
    write_list(repo, "Zebra Harbor\nHarbor Lantern\n")
    (repo / "zebra-harbor-lantern.txt").write_text("", encoding="utf-8")
    result = check(repo)
    assert result.returncode == 1
    assert "\n[private name].txt: the path matches .private-names line 2" in result.stderr
    assert not any(word in result.stderr.lower() for word in ("zebra", "harbor", "lantern"))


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


def test_a_missing_git_is_an_error_not_a_finding(repo: Path) -> None:
    result = subprocess.run([sys.executable, str(SCRIPT)], cwd=repo, env={"PATH": str(repo)},
                            capture_output=True, text=True, check=False)
    assert result.returncode == 2
    assert "cannot run git" in result.stderr


def test_a_missing_git_object_is_an_error_not_a_finding(repo: Path) -> None:
    write_list(repo)
    git(repo, "update-index", "--add", "--info-only", "--cacheinfo", f"100644,{'1' * 40},gone.txt")
    result = check(repo, "--staged")
    assert result.returncode == 2
    assert "is missing" in result.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file")
def test_an_unreadable_file_is_an_error_and_its_name_is_masked(repo: Path) -> None:
    write_list(repo)
    secret = repo / "zebra-harbor.txt"
    secret.write_text("", encoding="utf-8")
    secret.chmod(0)
    result = check(repo)
    assert result.returncode == 2
    assert "cannot read [private name].txt" in result.stderr


def test_a_list_that_is_a_broken_link_is_an_error(repo: Path) -> None:
    (repo / ".private-names").symlink_to("nowhere")
    assert check(repo).returncode == 2


def test_this_repository_ignores_the_list_and_ships_the_example() -> None:
    patterns = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert patterns.index("/.private-names*") < patterns.index("!/.private-names.example")
    assert (ROOT / ".private-names.example").is_file()
    assert "check_private_names.py" not in (ROOT / "package.json").read_text(encoding="utf-8")


def copy_check(target: Path) -> None:
    for name in ("check_private_names.py", "paths.py"):
        shutil.copy(ROOT / "scripts" / name, target)


def commit_with_hook(repo: Path, home: Path) -> subprocess.CompletedProcess[str]:
    home.mkdir()
    (repo / "scripts").mkdir()
    copy_check(repo / "scripts")
    shutil.copy(ROOT / ".private-names.example", repo)
    installed = execute(repo, sys.executable, str(INSTALLER), str(repo))
    assert installed.returncode == 0, installed.stderr
    git(repo, "add", ".")
    return execute(repo, "env", f"HOME={home}", "git", "-c", f"core.hooksPath={repo}/.git/hooks", "commit", "-qm", "add")


def test_the_pre_commit_hook_refuses_a_name(repo: Path) -> None:
    write_list(repo)
    (repo / "notes.md").write_text("for ZebraHarbor\n", encoding="utf-8")
    result = commit_with_hook(repo, repo.parent / "home")
    assert result.returncode != 0
    assert "notes.md:1: matches" in result.stdout + result.stderr


def test_the_pre_commit_hook_without_a_list_lets_the_commit_through_as_not_checked(repo: Path) -> None:
    result = commit_with_hook(repo, repo.parent / "home")
    assert result.returncode == 0, result.stderr
    assert "NOT CHECKED" in result.stdout + result.stderr


def test_the_pre_commit_hook_checks_a_linked_worktree(repo: Path) -> None:
    assert commit_with_hook(repo, repo.parent / "home").returncode == 0
    write_list(repo)
    worktree = repo.parent / "linked"
    git(repo, "worktree", "add", "-q", str(worktree))
    (worktree / "notes.md").write_text("zebra harbor\n", encoding="utf-8")
    result = execute(worktree, "env", f"HOME={repo.parent / 'home'}", "git", "-c",
                     f"core.hooksPath={repo}/.git/hooks", "commit", "-qam", "change")
    assert result.returncode != 0
    assert "notes.md:1: matches" in result.stdout + result.stderr


FOREIGN_HOOK = """#!/bin/sh
# someone else's hook
echo "foreign remote=$1 url=$2"
while read -r local_ref local_id remote_ref remote_id; do
    echo "foreign ref=$local_ref to=$remote_ref"
done
[ ! -f refuse-push ] || exit 7
exit 0
"""


@pytest.fixture
def pushable(repo: Path) -> Path:
    """A repository with the check, a list and a bare remote that has its first commit."""
    (repo / "scripts").mkdir()
    copy_check(repo / "scripts")
    shutil.copy(ROOT / ".private-names.example", repo)
    git(repo, "add", ".")
    git(repo, "-c", "core.hooksPath=/dev/null", "commit", "-qm", "check")
    git(repo, "init", "-q", "--bare", str(repo.parent / "remote.git"))
    git(repo, "remote", "add", "origin", str(repo.parent / "remote.git"))
    git(repo, "config", "core.hooksPath", str(repo / ".git/hooks"))
    git(repo, "push", "-q", "origin", "HEAD:refs/heads/main")
    write_list(repo)
    return repo


def pre_push(repo: Path) -> Path:
    return repo / ".git/hooks/pre-push"


def write_hook(repo: Path, content: bytes, mode: int = 0o755) -> None:
    pre_push(repo).write_bytes(content)
    pre_push(repo).chmod(mode)


def install(repo: Path) -> subprocess.CompletedProcess[str]:
    return execute(repo, sys.executable, str(INSTALLER), str(repo))


def commit(repo: Path, text: str) -> None:
    (repo / "notes.md").write_text(text, encoding="utf-8")
    git(repo, "-c", "core.hooksPath=/dev/null", "commit", "-qam", "change")


def push(repo: Path, *refs: str) -> subprocess.CompletedProcess[str]:
    return execute(repo, "git", "push", "origin", *(refs or ("HEAD:refs/heads/main",)))


def test_pre_push_without_a_hook_creates_one_that_checks(pushable: Path) -> None:
    assert install(pushable).returncode == 0
    commit(pushable, "clean\n")
    allowed = push(pushable)
    assert allowed.returncode == 0, allowed.stderr
    commit(pushable, "for zebra-harbor\n")
    refused = push(pushable)
    assert refused.returncode != 0
    assert "notes.md:1: matches .private-names line 3" in refused.stderr
    assert "zebra" not in refused.stderr.lower()


def test_pre_push_without_a_list_lets_the_push_through_as_not_checked(pushable: Path) -> None:
    assert install(pushable).returncode == 0
    (pushable / ".private-names").unlink()
    commit(pushable, "clean\n")
    result = push(pushable)
    assert result.returncode == 0, result.stderr
    assert "NOT CHECKED" in result.stderr


def test_pre_push_checks_every_outgoing_commit_not_only_the_last(pushable: Path) -> None:
    assert install(pushable).returncode == 0
    commit(pushable, "for zebra-harbor\n")
    commit(pushable, "clean again\n")
    for refs in ((), ("HEAD:refs/heads/new",)):
        refused = push(pushable, *refs)
        assert refused.returncode != 0
        assert "commit " in refused.stderr and "notes.md:1: matches" in refused.stderr


def test_pre_push_skips_what_the_remote_has_and_a_deleted_branch(pushable: Path) -> None:
    commit(pushable, "for zebra-harbor\n")
    assert push(pushable, "HEAD:refs/heads/main", "HEAD:refs/heads/old").returncode == 0  # before the hook
    assert install(pushable).returncode == 0
    commit(pushable, "clean\n")
    result = push(pushable, "HEAD:refs/heads/main", ":refs/heads/old")
    assert result.returncode == 0, result.stderr


def test_pre_push_from_a_linked_worktree_without_the_script(pushable: Path) -> None:
    assert install(pushable).returncode == 0
    worktree = pushable.parent / "linked"
    git(pushable, "worktree", "add", "-q", str(worktree), "HEAD~1")
    commit(worktree, "zebra harbor\n")
    refused = push(worktree, "HEAD:refs/heads/new")
    assert refused.returncode != 0
    assert "notes.md:1: matches" in refused.stderr


def test_pre_push_with_a_remote_commit_that_was_not_fetched(pushable: Path) -> None:
    head = execute(pushable, "git", "rev-parse", "HEAD").stdout.strip()
    line = f"refs/heads/main {head} refs/heads/main {'1' * 40}\n"
    result = subprocess.run([sys.executable, str(SCRIPT), "--pre-push", "origin"], cwd=pushable, env=ENVIRONMENT,
                            input=line, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_a_hook_from_before_the_url_argument_still_checks_pushes(pushable: Path) -> None:
    """Such hooks run the check of the checkout, so they meet a newer one as soon as it is pulled."""
    old_block = f"""#!/bin/sh
AITK_REFS=$(cat)
printf '%s\\n' "$AITK_REFS" | python3 '{SCRIPT}' --pre-push="$1" || exit 1
"""
    write_hook(pushable, old_block.encode())
    commit(pushable, "clean\n")
    allowed = push(pushable)
    assert allowed.returncode == 0, allowed.stderr
    commit(pushable, "zebra harbor\n")
    refused = push(pushable)
    assert refused.returncode != 0
    assert "notes.md:1: matches" in refused.stderr


def test_unexpected_pre_push_input_is_an_error(pushable: Path) -> None:
    result = subprocess.run([sys.executable, str(SCRIPT), "--pre-push", "origin"], cwd=pushable, env=ENVIRONMENT,
                            input="nonsense\n", capture_output=True, text=True, check=False)
    assert result.returncode == 2


def test_a_foreign_pre_push_hook_keeps_its_input_arguments_and_exit_code(pushable: Path) -> None:
    write_hook(pushable, FOREIGN_HOOK.encode(), 0o750)
    assert install(pushable).returncode == 0
    hook = pre_push(pushable)
    assert stat.S_IMODE(hook.stat().st_mode) == 0o750
    assert hook.read_text(encoding="utf-8").endswith(FOREIGN_HOOK.partition("\n")[2])

    commit(pushable, "clean\n")
    result = push(pushable, "HEAD:refs/heads/main", "HEAD:refs/heads/second")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert f"foreign remote=origin url={pushable.parent / 'remote.git'}" in output
    assert output.count("foreign ref=") == 2

    (pushable / "refuse-push").touch()
    direct = subprocess.run([str(hook), "origin", "url"], cwd=pushable, env=ENVIRONMENT, input="",
                            capture_output=True, text=True, check=False)
    assert direct.returncode == 7
    assert "foreign ref=" not in direct.stdout

    commit(pushable, "zebra harbor\n")
    refused = push(pushable)
    assert refused.returncode != 0
    assert "foreign remote=" not in refused.stdout + refused.stderr


@pytest.mark.parametrize("foreign", [None, FOREIGN_HOOK])
def test_installing_again_changes_nothing_and_refreshes_an_old_block(pushable: Path, foreign: str | None) -> None:
    if foreign:
        write_hook(pushable, foreign.encode())
    assert install(pushable).returncode == 0
    first = pre_push(pushable).read_bytes()
    again = install(pushable)
    assert again.returncode == 0
    assert "Unchanged: .git/hooks/pre-push" in again.stdout
    assert pre_push(pushable).read_bytes() == first
    write_hook(pushable, first.replace(b"AITK_REFS=$(cat)\n", b"AITK_REFS=\n"))
    assert install(pushable).returncode == 0
    assert pre_push(pushable).read_bytes() == first


@pytest.mark.parametrize(("content", "mode", "reason"), [
    (b"#!/usr/bin/env python3\nprint('hi')\n", 0o755, "does not name a shell"),
    (b"echo no shebang\n", 0o755, "does not name a shell"),
    (b"#!/bin/sh\r\nexit 0\r\n", 0o755, "Windows line endings"),
    (b"\x7fELF\xff\xfe", 0o755, "not a text file"),
    (b"#!/bin/sh\nexit 0\n", 0o644, "not executable"),
    (b"#!/bin/sh\n# >>> ai-toolkit private-names >>>\nexit 0\n", 0o755, "markers are damaged"),
])
def test_a_hook_that_cannot_be_extended_is_refused_and_kept(
    pushable: Path, content: bytes, mode: int, reason: str,
) -> None:
    write_hook(pushable, content, mode)
    result = install(pushable)
    assert result.returncode == 1
    assert "REFUSED: .git/hooks/pre-push was not changed" in result.stderr
    assert reason in result.stderr
    assert pre_push(pushable).read_bytes() == content
    assert stat.S_IMODE(pre_push(pushable).stat().st_mode) == mode


def test_a_symlinked_hook_is_refused_and_kept(pushable: Path) -> None:
    shared = pushable.parent / "shared-hook"
    shared.write_text(FOREIGN_HOOK, encoding="utf-8")
    shared.chmod(0o755)
    pre_push(pushable).symlink_to(shared)
    result = install(pushable)
    assert result.returncode == 1
    assert "symlink" in result.stderr
    assert pre_push(pushable).is_symlink()
    assert shared.read_text(encoding="utf-8") == FOREIGN_HOOK


def test_a_project_without_the_check_gets_no_pre_push_hook(repo: Path) -> None:
    write_hook(repo, FOREIGN_HOOK.encode())
    assert install(repo).returncode == 0
    assert pre_push(repo).read_text(encoding="utf-8") == FOREIGN_HOOK


@pytest.mark.parametrize("foreign", [None, FOREIGN_HOOK])
def test_uninstall_takes_the_block_out_of_the_pre_push_hook(pushable: Path, foreign: str | None) -> None:
    if foreign:
        write_hook(pushable, foreign.encode())
    assert install(pushable).returncode == 0
    home = pushable.parent / "home"
    home.mkdir()
    result = execute(pushable, "env", f"HOME={home}", sys.executable, str(UNINSTALLER), "--local", "--yes",
                     "--target", str(pushable))
    assert result.returncode == 0, result.stdout + result.stderr
    assert ".git/hooks/pre-push" in result.stdout
    if foreign:
        assert pre_push(pushable).read_text(encoding="utf-8") == foreign
        assert stat.S_IMODE(pre_push(pushable).stat().st_mode) == 0o755
    else:
        assert not pre_push(pushable).exists()
