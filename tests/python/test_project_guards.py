# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project rule files (.claude/guards.json) through the two guards that read them.

Every decision test runs the real hook script with a Claude Code payload. The
rules are the example for an invented project,
tests/fixtures/guards/acme-app.json.
Run: npm run test:py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / "app/hooks"
EXAMPLE = ROOT / "tests/fixtures/guards/acme-app.json"
PROD = "root@acme-app-prod.example.net"
INTERACTIVE = {"CLAUDE_CODE_ENTRYPOINT": "cli", "CLAUDE_CODE_SESSION_ATTENDED": "1"}
HEADLESS = {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"}
# What a session started by SoftSpark Dispatch has: headless, with an owner who answers cards.
DISPATCH = {**HEADLESS, "CLAUDE_CODE_SESSION_ATTENDED": "0", "DISPATCH_SESSION_ID": "148"}


@dataclass(frozen=True)
class Places:
    home: Path
    main: Path
    worktree: Path
    other: Path


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(cwd), *args],
        check=True, capture_output=True,
    )


@pytest.fixture(scope="module")
def places(tmp_path_factory: pytest.TempPathFactory) -> Places:
    """A main checkout on `main`, a worktree on `feat/x`, and an unrelated repository."""
    base = tmp_path_factory.mktemp("guards")
    home, main, worktree, other = (base / name for name in ("home", "main", "wt", "other"))
    for directory in (home, main / "ops/stations", main / ".claude", other):
        directory.mkdir(parents=True)
    shutil.copy(EXAMPLE, main / ".claude/guards.json")
    (main / "ops/rollout.py").write_text("", encoding="utf-8")
    (main / "ops/stations/north.token").write_text("", encoding="utf-8")
    (main / "fix.sql").write_text("UPDATE users SET active = true;\n", encoding="utf-8")
    (main / "report.sql").write_text("SELECT 1;\n", encoding="utf-8")
    for repository in (main, other):
        git(repository, "init", "-q", "-b", "main")
        git(repository, "add", "-A")
        git(repository, "commit", "-q", "--allow-empty", "-m", "init")
    git(main, "branch", "feat/y")
    git(main, "worktree", "add", "-q", "-b", "feat/x", str(worktree))
    return Places(home, main, worktree, other)


def run_hook(hook: str, payload: dict[str, object], places: Places,
             session: dict[str, str]) -> subprocess.CompletedProcess[str]:
    env = {"HOME": str(places.home), "PATH": os.environ["PATH"], **session}
    return subprocess.run(["bash", str(HOOKS / hook)], input=json.dumps(payload), cwd=places.home,
                          env=env, capture_output=True, text=True, timeout=60, check=False)


def decision(result: subprocess.CompletedProcess[str]) -> str:
    if result.returncode == 2:
        assert result.stdout == "", result.stdout
        return "deny"
    assert result.returncode == 0, result.stderr
    if not result.stdout:
        return "allow"
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecisionReason"]
    return str(output["permissionDecision"])


def bash(command: str, cwd: Path, places: Places, session: dict[str, str] | None = None,
         **payload: object) -> subprocess.CompletedProcess[str]:
    fields: dict[str, object] = {"hook_event_name": "PreToolUse", "permission_mode": "default",
                                 "tool_name": "Bash", "cwd": str(cwd), "tool_input": {"command": command}}
    return run_hook("guard-destructive.sh", {**fields, **payload}, places, session or INTERACTIVE)


def file_tool(tool: str, tool_input: dict[str, object], cwd: Path, places: Places,
              session: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    payload: dict[str, object] = {"hook_event_name": "PreToolUse", "permission_mode": "default",
                                  "tool_name": tool, "cwd": str(cwd), "tool_input": tool_input}
    return run_hook("guard-path.sh", payload, places, session or INTERACTIVE)


# -- commands in the main checkout, which is on branch main --------------------

ASK_IN_MAIN = [
    # git push / git commit
    "git push", "git push origin", "git push origin main", "git push origin HEAD", "git push -u origin main",
    "git push origin HEAD:main", "git push origin feat/y:refs/heads/main", "git push origin +main",
    "git push origin :main", "git push --delete origin main", "git push --all origin", "git push --mirror",
    "git push origin feat/y main", "git push --repo origin main", "git -c color.ui=never push origin main",
    "git commit -m 'feat: x'", "git commit --amend --no-edit", "git add -A && git commit -m x",
    "git switch feat/y && git switch main && git commit -m x",
    "git commit -F - <<'EOF'\nfeat: don't stop (yet\nEOF",
    # owner's go
    "make ci-full", "make browser-tests", "make browser-tests-login", "make load-tests USERS=50",
    "make deploy", "make release VERSION=1.2.3", "make release-docs VERSION=1.0.0",
    "python3 ops/rollout.py prod", "./ops/rollout.py prod", "python3 -u ops/rollout.py prod",
    "cd ops && python3 rollout.py prod", "cd ops && ./rollout.py", "uv run python ops/rollout.py",
    # the same commands, hidden
    "cd /tmp && make -C {main} ci-full", "make -C . ci-full", "make -j4 build ci-full", "make build; make ci-full",
    "make build;make ci-full", "true || make ci-full", "(make ci-full)", "{ make ci-full; }", "make ci-full &",
    "make build\nmake ci-full", "make \\\n  ci-full", "YES=1 make deploy", "env YES=1 make deploy",
    "sudo -u ci make deploy", "nohup make ci-full > out.log 2>&1 &", "timeout 600 make ci-full",
    "time -p make ci-full", "bash -c 'make ci-full'", "bash -lc \"cd . && make ci-full\"",
    "sh -c 'sh -c \"make ci-full\"'", "bash -c 'make $1' _ ci-full", "eval 'make ci-full'",
    "eval \"make\" ci-full", "echo $(make ci-full)", "echo \"`make ci-full`\"", "echo \"$(make ci-full)\"",
    "bash <<'EOF'\nmake ci-full\nEOF", "bash <<< 'make ci-full'", "echo 'make ci-full' | bash",
    "cat <<EOF\n$(make ci-full)\nEOF", "T=ci-full; make $T", "T=ci-full && make \"${T}\"", "make $(echo ci-full)",
    "CMD=(make ci-full); \"${CMD[@]}\"", "C='make ci-full'; $C", "for t in lint ci-full; do make $t; done",
    "if true; then make ci-full; fi", "run() { make ci-full; }; run", "'make' \"ci-full\"", "ma\\ke ci-full",
    "make ci-'full'", "/usr/bin/make ci-full", "echo ci-full | xargs make", "find . -name x -exec make ci-full \\;",
    "diff <(make ci-full) /dev/null", "gmake ci-full", "! make ci-full", "docker compose exec -T app make ci-full",
    "docker run --rm -v .:/app image sh -c 'make ci-full'", "env -S 'make ci-full'", "make $'ci-full'",
    "GIT_DIR={main}/.git git commit -m x", "cd / && git -C {main} commit -m x",
    "git --git-dir={main}/.git commit -m x", "export T=ci-full; make $T", "make ${T:-ci-full}",
    "$(which make) ci-full", "trap 'make ci-full' EXIT", "git -c alias.x=push x origin main",
    "git -c alias.x='!make ci-full' x", "xargs -I{} make {} <<< ci-full",
    "cat <<A <<B\nx\nA\ny\nB\nmake ci-full", "echo \"$(cat <<'EOF'\nit's\nEOF\n)\"; make ci-full",
]

ALLOWED_IN_MAIN = [
    "git status", "git push origin feat/y", "git push origin HEAD:feat/y", "git push origin feat/main-menu",
    "git push origin main:staging", "git push origin refs/tags/v1", "git fetch origin main", "git log main",
    "git log --grep commit", "git switch -c feat/z && git commit -m x", "git checkout feat/y && git commit -m x",
    "make", "make ci", "make docs-ci", "make load-tests-report", "make deploy-dry", "make -C deploy build",
    "make -f deploy build", "cat ops/rollout.py", "ruff check ops/rollout.py", "command -v make deploy",
    # the same words as data
    "echo make ci-full", "echo 'make ci-full' > notes.txt", "grep -rn 'make ci-full' kb", "grep 'a; make deploy' Makefile",
    "rg 'git push origin main'", "git log --grep 'make deploy'", "cat <<'EOF' > notes.md\nmake ci-full\nEOF",
    "cat <<'EOF'\n$(make ci-full)\nEOF", "ls # make ci-full", "printf '%s\\n' \"git commit on main\"",
    "git switch feat/y && git commit -m 'docs: make ci-full; git push origin main'",
    "git switch feat/y && git commit -m \"$(cat <<'EOF'\nfeat: x\n\nDon't run (make deploy\nEOF\n)\"",
    "gh pr create --body 'run `make deploy` && git push origin main'", "echo $((1 + 2)) ${X:-y}",
    f"grep 'ssh {PROD} psql UPDATE' notes.md",
]


@pytest.mark.parametrize("command", ASK_IN_MAIN)
def test_asks_in_main_checkout(command: str, places: Places) -> None:
    assert decision(bash(command.replace("{main}", str(places.main)), places.main, places)) == "ask"


@pytest.mark.parametrize("command", ALLOWED_IN_MAIN)
def test_allows_in_main_checkout(command: str, places: Places) -> None:
    result = bash(command, places.main, places)
    assert decision(result) == "allow", result.stdout


# -- commands in a worktree, which is on branch feat/x -------------------------

@pytest.mark.parametrize("command", [
    "make deploy", "make release VERSION=1.0.0", "make release-beta", "python3 ops/rollout.py prod",
    "ops/rollout.py prod", "cd ops && python3 rollout.py", "bash -c 'YES=1 make deploy'",
    "make -C {worktree} deploy", "cd /tmp && make -C {worktree} deploy", "python3 {main}/ops/rollout.py prod",
    "make lint && make deploy",
])
def test_denies_deploy_and_release_from_a_worktree(command: str, places: Places) -> None:
    command = command.replace("{main}", str(places.main)).replace("{worktree}", str(places.worktree))
    assert decision(bash(command, places.worktree, places)) == "deny"


@pytest.mark.parametrize(("command", "expected"), [
    ("git commit -m x", "allow"),
    ("git push", "allow"),
    ("git push -u origin feat/x", "allow"),
    ("git push origin feat/x:main", "ask"),
    ("git push origin HEAD:main", "ask"),
    ("make ci-full", "ask"),
    ("cd {main} && git commit -m x", "ask"),
    ("git -C {main} commit -m x", "ask"),
    ("cd {main} && make deploy", "ask"),
    ("cd \"$UNKNOWN\" && make deploy", "deny"),
    # A subshell's directory does not leak into the next command.
    ("(cd {main}) && make deploy", "deny"),
])
def test_directory_decides_in_a_worktree(command: str, expected: str, places: Places) -> None:
    command = command.replace("{main}", str(places.main))
    assert decision(bash(command, places.worktree, places)) == expected


def test_branch_rules_leave_other_repositories_alone(places: Places) -> None:
    result = bash(f"cd {places.other} && git commit -m x && git push origin main", places.main, places)
    assert decision(result) == "allow"


def test_rules_apply_when_the_command_enters_the_project(places: Places) -> None:
    assert decision(bash(f"cd {places.main} && make ci-full", places.other, places)) == "ask"
    assert decision(bash(f"make -C {places.main} ci-full", places.other, places)) == "ask"


def test_rules_apply_below_the_project_root(places: Places) -> None:
    assert decision(bash("make -C .. ci-full", places.main / "ops", places)) == "ask"


# -- SQL on production ---------------------------------------------------------

@pytest.mark.parametrize("command", [
    *(f"ssh {PROD} psql -c '\"{sql}\"'" for sql in (
        "UPDATE t SET a = 1", "INSERT INTO t VALUES (1)", "ALTER TABLE t ADD b int", "DROP VIEW v",
        "delete from t where id = 5")),
    f"ssh -o StrictHostKeyChecking=accept-new {PROD} 'docker exec -i db psql -U u -d d' <<'SQL'\nUPDATE t SET a = 1;\nSQL",
    f"ssh {PROD} \"bash -lc 'docker exec db psql -c \\\"UPDATE t SET a = 1\\\"'\"",
    f"ssh {PROD} docker compose exec -T db psql < fix.sql",
    f"cat fix.sql | ssh {PROD} psql",
    f"sed s/a/b/ fix.sql | ssh {PROD} 'docker exec -i db psql'",
    f"echo 'UPDATE t SET a = 1' | ssh {PROD} psql",
    f"{{ echo 'BEGIN;'; echo 'UPDATE t SET a = 1'; }} | ssh {PROD} psql",
    f"ssh {PROD} <<'EOF'\npsql -c 'UPDATE t SET a = 1'\nEOF",
    f"H={PROD}; ssh \"$H\" 'psql -c \"UPDATE t SET a = 1\"'",
    f"ssh {PROD} \"psql -c \\\"$(cat fix.sql)\\\"\"",
    f"ssh {PROD} sudo -u postgres psql -c '\"UPDATE t SET a = 1\"'",
    f"ssh {PROD} \"su postgres -c 'psql -c \\\"UPDATE t SET a = 1\\\"'\"",
])
def test_asks_before_changing_production_data(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "ask"


@pytest.mark.parametrize("command", [
    f"ssh {PROD} \"psql -c 'SELECT updated_at FROM update_log'\"",
    f"ssh {PROD} \"psql -c \\\"SELECT 1 FROM audit WHERE action = 'DELETE'\\\"\"",
    f"ssh {PROD} psql < report.sql",
    f"ssh {PROD} \"grep -c 'psql UPDATE' /var/log/x\"",
    "ssh root@acme-app-staging.example.net \"psql -c 'UPDATE t SET a = 1'\"",
    "psql -c 'UPDATE t SET a = 1'",
])
def test_allows_reading_production_and_writing_elsewhere(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "allow"


def test_remote_commands_fail_closed_on_unknown_state(places: Places) -> None:
    assert decision(bash("ssh box 'cd app && make deploy'", places.main, places)) == "deny"
    assert decision(bash("ssh box 'git commit -m x'", places.main, places)) == "ask"
    assert decision(bash("ssh box 'git push origin feat/y'", places.main, places)) == "allow"


# -- protected files -----------------------------------------------------------

@pytest.mark.parametrize(("tool", "key", "path", "expected"), [
    ("Write", "file_path", "{main}/ops/.env.vault", "deny"),
    ("Edit", "file_path", "{main}/ops/.env.vault", "deny"),
    ("MultiEdit", "file_path", "{main}/ops/stations/north.token", "deny"),
    ("NotebookEdit", "notebook_path", "{main}/ops/.env.vault", "deny"),
    ("mcp__filesystem__write_file", "path", "{main}/ops/.env.vault", "deny"),
    ("mcp__filesystem__move_file", "destination", "{main}/ops/.env.vault", "deny"),
    ("Write", "file_path", "ops/.env.vault", "deny"),
    ("Write", "file_path", "{main}/kb/../ops/.env.vault", "deny"),
    ("Write", "file_path", "{main}/ops/.ENV.vault", "deny"),
    ("Write", "file_path", "{worktree}/ops/.env.vault", "deny"),
    ("Read", "file_path", "{main}/ops/.env.vault", "allow"),
    ("Grep", "path", "{main}/ops/.env.vault", "allow"),
    ("mcp__filesystem__read_text_file", "path", "{main}/ops/.env.vault", "allow"),
    ("Write", "file_path", "{main}/ops/.env.vault.example", "allow"),
    ("Write", "file_path", "{main}/ops/stations/north.env", "allow"),
    ("Write", "file_path", "{main}/ops/stations/old/north.token", "allow"),
])
def test_file_tools_on_protected_files(tool: str, key: str, path: str, expected: str, places: Places) -> None:
    target = path.replace("{main}", str(places.main)).replace("{worktree}", str(places.worktree))
    assert decision(file_tool(tool, {key: target}, places.main, places)) == expected


def test_protected_files_are_checked_from_outside_the_project(places: Places) -> None:
    target = str(places.main / "ops/.env.vault")
    assert decision(file_tool("Write", {"file_path": target}, places.other, places)) == "deny"


def test_protected_file_behind_a_symlink_is_denied(places: Places, tmp_path: Path) -> None:
    link = tmp_path / "stations"
    link.symlink_to(places.main / "ops/stations")
    result = file_tool("Write", {"file_path": str(link / "north.token")}, places.main, places)
    assert decision(result) == "deny"


@pytest.mark.parametrize("command", [
    "echo A=1 > ops/.env.vault", "echo A=1 >> ops/.env.vault", "echo A=1 >| ops/.env.vault",
    "echo A=1 >ops/.env.vault", "> ops/.env.vault", "echo A=1 | tee -a ops/.env.vault",
    "cd ops && echo A=1 > .env.vault", "cp /tmp/x ops/.env.vault", "mv ops/.env.vault /tmp/x",
    "cp /tmp/north.token ops/stations/", "cp -t ops/stations /tmp/north.token",
    "sed -i s/a/b/ ops/stations/north.token", "sed -i s/a/b/ ops/stations/*.token",
    "sed -i s/a/b/ ops/stations/no*", "perl -pi -e s/a/b/ ops/.env.vault", "rm ops/.env.vault",
    "bash -c 'echo A > ops/.env.vault'", "F=ops/.env.vault; echo A > $F",
    "curl -fsSLo ops/.env.vault https://example.com", "git checkout -- ops/.env.vault",
    "(echo A) > ops/.env.vault", "cat <<'EOF' > ops/.env.vault\nA=1\nEOF",
])
def test_shell_writes_to_protected_files_are_denied(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "deny"


@pytest.mark.parametrize("command", [
    "cat ops/.env.vault", "grep KEY ops/.env.vault", "cp ops/.env.vault /tmp/x",
    "sed -n 1p ops/.env.vault", "echo 'x > ops/.env.vault'", "ls ops/stations/*.token 2>/dev/null",
])
def test_shell_reads_of_protected_files_are_allowed(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "allow"


# -- ask without a person ------------------------------------------------------

@pytest.mark.parametrize(("session", "payload"), [
    (HEADLESS, {}),
    ({"CLAUDE_CODE_ENTRYPOINT": "sdk-ts"}, {}),
    ({"CLAUDE_CODE_ENTRYPOINT": "sdk-py"}, {}),
    ({"CLAUDE_CODE_ENTRYPOINT": "something-new"}, {}),
    ({"PATH_IS_ENOUGH": "1"}, {}),
    ({**INTERACTIVE, "CLAUDE_CODE_SESSION_ATTENDED": "0"}, {}),
    ({**HEADLESS, "DISPATCH_SESSION_ID": ""}, {}),
    ({"DISPATCH_SESSION_ID": "1"}, {}),
    ({**DISPATCH, "CI": "true"}, {}),
    ({**DISPATCH, "AI_TOOLKIT_HOOK_QUIET": "1"}, {}),
    (DISPATCH, {"permission_mode": "dontAsk"}),
    ({**INTERACTIVE, "CI": "true"}, {}),
    ({**INTERACTIVE, "AI_TOOLKIT_HOOK_FORMAT": "json"}, {}),
    ({**INTERACTIVE, "AI_TOOLKIT_HOOK_QUIET": "1"}, {}),
    (INTERACTIVE, {"permission_mode": "dontAsk"}),
    (INTERACTIVE, {"hook_event_name": "PreSkillShellCommand"}),
])
def test_ask_becomes_deny_when_nobody_can_answer(session: dict[str, str], payload: dict[str, object],
                                                 places: Places) -> None:
    result = bash("make ci-full", places.main, places, session, **payload)
    assert decision(result) == "deny"
    assert "Pełne testy trwają długo" in result.stderr
    assert "nobody can answer" in result.stderr


def test_ask_reaches_the_owner_of_a_dispatch_session(places: Places) -> None:
    result = bash("make ci-full", places.main, places, DISPATCH, permission_mode="bypassPermissions")
    assert decision(result) == "ask"
    reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert reason.endswith("(project rule 'ci-full')")
    assert decision(bash("make deploy", places.worktree, places, DISPATCH)) == "deny"


def test_ask_prompts_even_when_permissions_are_bypassed(places: Places) -> None:
    result = bash("make ci-full", places.main, places, permission_mode="bypassPermissions")
    assert decision(result) == "ask"


def test_ask_shows_the_rule_message(places: Places) -> None:
    result = bash("git commit -m x && git push origin main && make ci-full", places.main, places)
    reason = json.loads(result.stdout)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "Gałąź main zmieniamy dopiero po potwierdzeniu" in reason
    assert "ci-full" in reason


def test_deny_wins_over_ask(places: Places) -> None:
    result = bash("make ci-full && make deploy", places.worktree, places)
    assert decision(result) == "deny"
    assert "git worktree" in result.stderr


def test_built_in_destructive_check_still_wins(places: Places) -> None:
    result = bash("make ci-full && git reset --hard", places.main, places)
    assert decision(result) == "deny"
    assert "destructive" in result.stderr


# -- rule file -----------------------------------------------------------------

@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / ".claude").mkdir()
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


def write_rules(project: Path, text: str) -> Path:
    target = project / ".claude/guards.json"
    target.write_text(text, encoding="utf-8")
    return target


def rule(**fields: object) -> str:
    return json.dumps({"version": 1, "rules": [{"id": "r", "decision": "deny", "message": "m", **fields}]})


def test_missing_rule_file_changes_nothing(project: Path, places: Places) -> None:
    for command in ("make deploy", "git commit -m x", "cd / && ls", "git push origin main"):
        result = bash(command, project, places, HEADLESS)
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    result = file_tool("Write", {"file_path": str(project / "a")}, project, places, HEADLESS)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


INVALID = {
    "not valid JSON": "{",
    "top level": "[]",
    "'version' must be 1": '{"version": 2, "rules": []}',
    "'rules' must be a list": '{"version": 1}',
    "unknown top-level key": '{"version": 1, "rules": [], "rule": []}',
    "unknown key 'decison'": rule(command="x", decison="ask"),
    "'decision' must be one of": rule(command="x", decision="allow"),
    "'message' must be": rule(command="x", message=""),
    "exactly one of": rule(command="x", path="y"),
    "works only with 'command'": rule(path="x", branch="main"),
    "'checkout' must be one of": rule(command="x", checkout="any"),
    "'path' must be relative": rule(path="/etc/passwd"),
    "or start with '$HOME/'": rule(path="~/.ssh/*"),
    "'access' must be one of": rule(path="x", access="read"),
    "'access' works only with 'path'": rule(command="x", access="any"),
    "regular expression": rule(command="x", contains="("),
    "'command' must be": rule(command=["make"]),
    "'host' must be a non-empty string or a list": rule(command="x", host=[]),
    "'container' must be a non-empty string or a list": rule(command="x", container=["a", 1]),
    "'sql' must be 'write'": rule(command="psql", sql="read"),
    "only with the command 'psql'": rule(command="mysql", sql="write"),
    "must be an object": '{"version": 1, "rules": ["x"]}',
    "duplicate id": json.dumps({"version": 1, "rules": json.loads(rule(command="x"))["rules"] * 2}),
}


@pytest.mark.parametrize(("problem", "text"), INVALID.items())
def test_invalid_rule_file_blocks_and_names_the_problem(problem: str, text: str, project: Path,
                                                        places: Places) -> None:
    target = write_rules(project, text)
    result = bash("ls", project, places)
    assert decision(result) == "deny"
    assert problem in result.stderr
    check = subprocess.run([sys.executable, str(HOOKS / "_project-guards.py"), "--check", str(target)],
                           capture_output=True, text=True, check=False)
    assert check.returncode == 1
    assert problem in check.stderr


def test_invalid_rule_file_can_be_read_and_repaired(project: Path, places: Places) -> None:
    target = write_rules(project, "{")
    assert decision(file_tool("Read", {"file_path": str(target)}, project, places)) == "allow"
    assert decision(file_tool("Edit", {"file_path": str(target)}, project, places)) == "ask"
    assert decision(file_tool("Read", {"file_path": str(project / "a")}, project, places)) == "allow"
    assert decision(file_tool("Write", {"file_path": str(project / "a")}, project, places)) == "deny"


def test_a_project_can_forbid_changes_to_its_rule_file(project: Path, places: Places) -> None:
    target = write_rules(project, rule(path=".claude/guards.json"))
    assert decision(file_tool("Edit", {"file_path": str(target)}, project, places)) == "deny"
    assert decision(bash("rm .claude/guards.json", project, places)) == "deny"


def test_double_star_crosses_directories(project: Path, places: Places) -> None:
    write_rules(project, rule(path="**/*.pem"))
    for name, expected in (("a.pem", "deny"), ("x/y/a.pem", "deny"), ("x/a.pub", "allow")):
        assert decision(file_tool("Write", {"file_path": str(project / name)}, project, places)) == expected


def test_rules_in_the_home_directory_are_not_a_project(places: Places) -> None:
    (places.home / ".claude").mkdir(exist_ok=True)
    write_rules(places.home, rule(command="ls"))
    try:
        assert decision(bash("cd / && ls", places.home, places)) == "allow"
    finally:
        (places.home / ".claude/guards.json").unlink()


def test_unreadably_deep_command_is_denied(project: Path, places: Places) -> None:
    write_rules(project, rule(command="make deploy"))
    result = bash("$(" * 200 + "ls" + ")" * 200, project, places)
    assert decision(result) == "deny"
    assert "could not be checked" in result.stderr


def test_missing_python_blocks_only_projects_with_rules(project: Path, places: Places, tmp_path: Path) -> None:
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("bash", "cat", "head", "jq", "grep", "sed", "tr", "dirname", "basename"):
        source = shutil.which(name)
        assert source
        (tools / name).symlink_to(source)
    session = {**INTERACTIVE, "PATH": str(tools)}
    assert decision(bash("ls", project, places, session)) == "allow"
    write_rules(project, rule(command="make deploy"))
    result = bash("ls", project, places, session)
    assert decision(result) == "deny"
    assert "python3" in result.stderr


def test_shell_syntax_errors_do_not_crash_the_check(project: Path, places: Places) -> None:
    write_rules(project, rule(command="make deploy"))
    for command in ("| | x", "echo 'open", "echo \"$(", "a <<", "${", ")", "cat <<EOF", "&& ||", "x &>(y"):
        assert decision(bash(command, project, places)) == "allow", command


def test_example_is_valid() -> None:
    check = subprocess.run([sys.executable, str(HOOKS / "_project-guards.py"), "--check", str(EXAMPLE)],
                           capture_output=True, text=True, check=False)
    assert (check.returncode, check.stderr) == (0, "")


def test_codex_assets_carry_the_rule_engine() -> None:
    sys.path.insert(0, str(ROOT / "scripts"))
    from generate_codex_hooks import HELPER_ASSETS

    assert {path.name for path in HOOKS.glob("_*guard*") if path.is_file()} <= HELPER_ASSETS | {"config-desync-guard.sh"}
