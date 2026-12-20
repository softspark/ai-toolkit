# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: unknown state, rule discovery and shell forms.

The rules must not be skipped because git failed, a directory is missing or a
branch switch may not have run. Like test_project_guards.py, every decision
runs the real hook script.
Run: npm run test:py
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from test_project_guards import (  # noqa: F401
    INTERACTIVE, PROD, Places, bash, decision, file_tool, git, places, project, rule, write_rules,
)

# -- unknown never means allowed -----------------------------------------------


@pytest.fixture
def broken_git(tmp_path: Path) -> dict[str, str]:
    """A session whose git fails, as it does on a timeout or a foreign owner."""
    tools = tmp_path / "broken"
    tools.mkdir()
    (tools / "git").write_text("#!/bin/sh\nexit 128\n", encoding="utf-8")
    (tools / "git").chmod(0o755)
    return {**INTERACTIVE, "PATH": f"{tools}:{os.environ['PATH']}"}


@pytest.mark.parametrize("command", ["git push origin main", "git commit -m x", "git push origin HEAD"])
def test_branch_rule_holds_when_git_fails(command: str, places: Places, broken_git: dict[str, str]) -> None:
    assert decision(bash(command, places.main, places, broken_git)) == "ask"


def test_checkout_rule_holds_when_git_fails(places: Places, broken_git: dict[str, str]) -> None:
    assert decision(bash("make deploy", places.worktree, places, broken_git)) == "deny"


def test_failing_git_outside_any_repository_is_not_the_project(places: Places, tmp_path: Path,
                                                               broken_git: dict[str, str]) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert decision(bash(f"cd {plain} && git commit -m x", places.main, places, broken_git)) == "allow"


def test_detached_head_is_not_on_main(places: Places, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(places.main), str(clone))
    git(clone, "checkout", "-q", "--detach")
    assert decision(bash("git commit -m x", clone, places)) == "allow"


@pytest.mark.parametrize("attended", [{}, {"CLAUDE_CODE_SESSION_ATTENDED": ""}, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}])
def test_session_must_say_that_a_person_attends(attended: dict[str, str], places: Places) -> None:
    session = {"CLAUDE_CODE_ENTRYPOINT": "cli", **attended}
    assert decision(bash("make qa-all", places.main, places, session)) == "deny"


@pytest.mark.parametrize("contains", ["a{99999999999999999999}", "(" * 5000 + ")" * 5000])
def test_regex_the_engine_cannot_compile_is_a_rule_error(contains: str, project: Path, places: Places) -> None:
    target = write_rules(project, rule(command="x", contains=contains))
    result = bash("ls", project, places)
    assert decision(result) == "deny"
    assert "regular expression" in result.stderr
    assert decision(file_tool("Edit", {"file_path": str(target)}, project, places)) == "allow"


@pytest.mark.parametrize(("text", "key"), [
    ('{"version": 1, "rules": [{"id": "a", "command": "ls", "decision": "deny", "message": "m"}], "rules": []}', "rules"),
    ('{"version": 1, "rules": [{"id": "a", "command": "ls", "decision": "deny", "decision": "ask", "message": "m"}]}',
     "decision"),
])
def test_duplicate_json_key_is_an_error(text: str, key: str, project: Path, places: Places) -> None:
    write_rules(project, text)
    result = bash("ls", project, places)
    assert decision(result) == "deny"
    assert f"duplicate key '{key}'" in result.stderr


# -- rules are found from outside the project ------------------------------------

@pytest.mark.parametrize("command", [
    "echo x > {main}/hetzner/.env.secrets", "echo x >{main}/hetzner/.env.secrets",
    "echo x > ../main/hetzner/.env.secrets", "echo x > '{main}/hetzner/.env.secrets'",
    "cp club.secrets {main}/hetzner/devices", "tee {main}/hetzner/.env.secrets",
    "dd if=/dev/null of={main}/hetzner/.env.secrets", "python3 {main}/hetzner/deploy.py prod",
])
def test_commands_outside_the_project_find_its_rules(command: str, places: Places) -> None:
    result = bash(command.replace("{main}", str(places.main)), places.other, places)
    assert decision(result) in ("deny", "ask")


def test_paths_with_spaces_and_bare_directories_find_the_rules(tmp_path: Path, places: Places) -> None:
    guarded = tmp_path / "my project"
    (guarded / ".claude").mkdir(parents=True)
    git(guarded, "init", "-q")
    write_rules(guarded, rule(path=".env"))
    assert decision(bash("echo x > 'my project/.env'", tmp_path, places)) == "deny"
    assert decision(bash("echo x > my\\ project/.env", tmp_path, places)) == "deny"
    assert decision(bash(f'echo x > "{guarded}/.env"', tmp_path, places)) == "deny"
    (tmp_path / "plain").symlink_to(guarded)
    assert decision(bash("cp /tmp/.env plain", tmp_path, places)) == "deny"


def test_relative_edit_target_finds_the_rules(places: Places) -> None:
    result = file_tool("Write", {"file_path": "main/hetzner/.env.secrets"}, places.main.parent, places)
    assert decision(result) == "deny"


def test_unguarded_paths_outside_the_project_start_no_check(places: Places, tmp_path: Path) -> None:
    result = bash(f"echo x > {tmp_path}/a/b; ls /usr/bin", places.other, places)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


# -- directory of a command ----------------------------------------------------

@pytest.mark.parametrize(("command", "expected"), [
    ("cd /nonexistent; git push origin main", "ask"),
    ("cd missing; git commit -m x", "ask"),
    ("cd fix.sql; git commit -m x", "ask"),
    ("cd /tmp; cd -; git commit -m x", "ask"),
    ("pushd /tmp; popd; git commit -m x", "ask"),
    # A directory the same line creates is not the project.
    ("mkdir -p {new} && cd {new} && git init && git commit -m x", "allow"),
    ("git clone https://example.com/a.git {new} && cd {new} && git commit -m x", "allow"),
    ("mkdir sub && cd sub && git commit -m x", "ask"),
])
def test_directory_changes_that_may_fail(command: str, expected: str, places: Places, tmp_path: Path) -> None:
    command = command.replace("{new}", str(tmp_path / "new"))
    assert decision(bash(command, places.main, places)) == expected


# -- branch at the time of a command ---------------------------------------------

@pytest.mark.parametrize("command", [
    "false && git switch feat/y; git commit -m x", "true || git switch feat/y && git commit -m x",
    "git switch feat/y; git commit -m x", "git switch feat/y || git commit -m x",
    "git switch feat/y\ngit commit -m x", "git switch feat/y | cat; git commit -m x",
    "git switch feat/y && git switch main && git commit -m x", "git switch \"$B\" && git commit -m x",
    "git push origin \"$(git branch --show-current)\"", "B=main; git push origin \"$B\"",
    "(git switch feat/y; true) && git commit -m x", "(false && git switch feat/y; true) && git commit -m x",
    "if git switch feat/y; then :; fi; git commit -m x", "set -e\ngit switch feat/y || true\ngit commit -m x",
    "set -e; if false; then git switch feat/y; fi; git commit -m x", "git checkout fix.sql && git commit -m x",
    "git checkout HEAD && git commit -m x", "git checkout gone.txt && git commit -m x",
    "git switch feat/y && git switch - && git commit -m x",
])
def test_switch_that_may_not_have_run_keeps_main(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "ask"


@pytest.mark.parametrize("command", [
    "git switch feat/y && git commit -m x", "git switch feat/y &&\n git commit -m x",
    "git switch -c new && git add -A && git commit -m \"$(cat <<'EOF'\nfeat: x\n\nbody; more\nEOF\n)\"",
    "(git switch feat/y) && git commit -m x", "bash -c 'git switch feat/y' && git commit -m x",
    "set -e\ngit switch feat/y\ngit commit -m x", "set -euo pipefail; git checkout -b new; git commit -m x",
    "git checkout -b new -- && git commit -m x", "git switch feat/y && (git commit -m x)",
    "git switch feat/y && (ls; ls) && git commit -m x", "git checkout HEAD~0 && git commit -m x",
    "git switch --detach && git commit -m x", "git fetch -q; git switch new && git commit -m x",
])
def test_switch_that_must_have_run_leaves_main(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "allow"


@pytest.mark.parametrize(("command", "expected"), [
    ("git checkout main -- && git push", "ask"),
    ("git checkout main -- fix.sql && git push origin HEAD", "allow"),
])
def test_checkout_with_a_double_dash(command: str, expected: str, places: Places, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(places.main), str(clone))
    git(clone, "switch", "-q", "-c", "topic")
    assert decision(bash(command, clone, places)) == expected


def test_branch_condition_works_for_any_command(project: Path, places: Places) -> None:
    write_rules(project, rule(command="make deploy", branch="main"))
    assert decision(bash("make deploy", project, places)) == "deny"
    assert decision(bash("git switch -c x && make deploy", project, places)) == "allow"
    git(project, "symbolic-ref", "HEAD", "refs/heads/topic")
    assert decision(bash("make deploy", project, places)) == "allow"


@pytest.mark.parametrize(("command", "expected"), [
    ("git push -u origin \"$(git branch --show-current)\"", "allow"),
    ("git push origin \"feat/$TICKET\"", "allow"),
    ("git push origin \"$BRANCH\"", "ask"),
    ("git push origin HEAD:$BRANCH", "ask"),
])
def test_push_to_a_name_the_shell_fills_in(command: str, expected: str, places: Places) -> None:
    assert decision(bash(command, places.worktree, places)) == expected


def test_directories_inside_a_container_are_not_looked_up_here(places: Places) -> None:
    command = "docker exec app sh -c 'cd /srv/none/hetzner && python3 deploy.py prod'"
    assert decision(bash(command, places.main, places)) == "ask"


# -- push destinations taken from configuration ------------------------------------

@pytest.mark.parametrize(("config", "command", "expected"), [
    ({}, "git push", "allow"),
    ({}, "git push -u origin topic", "allow"),
    ({"remote.origin.push": "refs/heads/topic:refs/heads/main"}, "git push", "deny"),
    ({"remote.origin.push": "refs/heads/topic:refs/heads/main"}, "git push origin", "deny"),
    ({"remote.origin.push": "refs/heads/topic:refs/heads/main"}, "git push origin topic", "deny"),
    ({"remote.origin.push": "refs/heads/topic:refs/heads/main"}, "git push origin topic:topic", "allow"),
    ({"remote.origin.push": "refs/heads/*:refs/heads/*"}, "git push", "deny"),
    ({"remote.origin.push": "HEAD:refs/heads/main"}, "git push", "deny"),
    ({"remote.backup.push": "topic:main"}, "git push", "allow"),
    ({"remote.backup.push": "topic:main"}, "git push backup", "deny"),
    ({"remote.backup.push": "topic:main", "branch.topic.pushRemote": "backup"}, "git push", "deny"),
    ({"remote.origin.mirror": "true"}, "git push", "deny"),
    ({"push.default": "matching"}, "git push", "deny"),
    ({"push.default": "upstream", "branch.topic.merge": "refs/heads/main"}, "git push", "deny"),
    ({"push.default": "current", "branch.topic.merge": "refs/heads/main"}, "git push", "allow"),
])
def test_configured_push_destinations(config: dict[str, str], command: str, expected: str,
                                      project: Path, places: Places) -> None:
    git(project, "symbolic-ref", "HEAD", "refs/heads/topic")
    for key, value in config.items():
        git(project, "config", key, value)
    write_rules(project, rule(command="git push", branch="main"))
    assert decision(bash(command, project, places)) == expected


# -- aliases -------------------------------------------------------------------

@pytest.mark.parametrize(("aliases", "command", "expected"), [
    ({"p": "push", "pm": "p origin main"}, "git pm", "deny"),
    ({"pq": "push origin 'main'"}, "git pq", "deny"),
    ({"pq": "-c color.ui=never push origin main"}, "git pq", "deny"),
    ({"ps": "!git push origin main"}, "git ps", "deny"),
    ({"a": "b", "b": "a"}, "git a", "deny"),
    # git ignores an alias that hides its own command
    ({"rebase": "rebase --autostash"}, "git rebase", "allow"),
    ({"st": "status"}, "git st", "allow"),
])
def test_git_aliases(aliases: dict[str, str], command: str, expected: str, project: Path, places: Places) -> None:
    for name, value in aliases.items():
        git(project, "config", f"alias.{name}", value)
    write_rules(project, rule(command="git push", branch="main"))
    assert decision(bash(command, project, places)) == expected


# -- attached options ------------------------------------------------------------

@pytest.mark.parametrize("command", [
    "curl -ohetzner/.env.secrets https://example.com/a", "curl -fsSLohetzner/.env.secrets https://example.com/a",
    "wget -Ohetzner/.env.secrets https://example.com/a", "wget -qO hetzner/.env.secrets https://example.com/a",
    "curl --output=hetzner/.env.secrets https://example.com/a", "sort -ohetzner/.env.secrets fix.sql",
    "curl --output hetzner/.env.secrets https://example.com/a", "cd hetzner && curl -fO https://example.com/.env.secrets",
    "cd hetzner && wget -q https://example.com/.env.secrets",
])
def test_attached_output_options_are_writes(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "deny"


@pytest.mark.parametrize("command", [
    "env --split-string='git push origin main'", "env -S'git push origin main'", "env -iS 'git push origin main'",
    "env --split-string 'git push' origin main",
])
def test_env_split_string_forms(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "ask"


# -- shell reader ----------------------------------------------------------------

@pytest.mark.parametrize("command", [
    "ls # don't stop\nmake qa-all", "ls -la # it's \"fine\nmake qa-all", "x=1 # don't\nmake qa-all",
    "cat <<$EOF\nbody\n$EOF\nmake qa-all", "EOF=x; cat <<$EOF\nbody\n$EOF\nmake qa-all",
    "cat <<'E F'\nbody\nE F\nmake qa-all", "cat <<E\\OF\nit's\nEOF\nmake qa-all",
    "echo $(( $(make qa-all) + 1 ))", "echo \"$(( 1 + `make qa-all` ))\"", "echo $(( (1 + 2) * 3 )); make qa-all",
    "echo $((make qa-all) | cat)",
    "ref=refs/heads/main; git push origin \"${ref#refs/heads/}\"", "f=qa-all.txt; make ${f%.txt}",
    "f=a/b/qa-all; make ${f##*/}", "f=qa-all.tar.gz; make ${f%%.*}", "T=; make ${T:-qa-all}",
    "T=x; make ${T:+qa-all}", "A=(lint qa-all); make ${A[1]}",
    "echo 'make qa-all' | cat - | sh", "echo 'make qa-all' | cat | sh", "cat - <<< 'make qa-all' | bash",
    "printf '%s%s' 'make ' 'qa-all' | sh", "printf 'make %s\\n' lint qa-all | sh", "printf 'make qa-all\\n' | sh",
    "echo -e 'ls\\nmake qa-all' | sh", "make qa-all#x; make qa-all",
])
def test_plain_scripts_are_read_like_the_shell_reads_them(command: str, places: Places) -> None:
    assert decision(bash(command, places.main, places)) == "ask"


@pytest.mark.parametrize("command", [
    "ls # make qa-all; make deploy", "make lint # then make qa-all", "cmd='make qa-all'; echo ${cmd#make }",
    "T=qa-all; make ${T#qa-}", "T=qa-all.txt; make $T", "make qa-all#x", "echo $((2 * (3 + 4)))",
    "printf '%s\\n' 'make qa-all'", "cat <<$EOF\nmake qa-all\n$EOF",
])
def test_comments_and_changed_values_are_not_commands(command: str, places: Places) -> None:
    result = bash(command, places.main, places)
    assert decision(result) == "allow", result.stdout


# -- production SQL pattern --------------------------------------------------------

@pytest.mark.parametrize(("sql", "expected"), [
    ("SELECT 1 FROM a WHERE kind = 'UPDATE'", "allow"),
    ("SELECT 1 FROM a WHERE kind = 'DROP' AND x = 'INSERT'", "allow"),
    ("SELECT updated, deleted_at, \"delete\" FROM update_log", "allow"),
    ("SELECT 1; DELETE FROM a", "ask"),
    ("SELECT 'DELETE'; INSERT INTO a VALUES (1)", "ask"),
    # guard-destructive.sh itself denies this one, before any project rule
    ("SELECT 'DELETE'; TRUNCATE a", "deny"),
    ("WITH d AS (DELETE FROM a RETURNING *) SELECT * FROM d", "ask"),
    ("update a set b = 'x'", "ask"),
    ("ALTER\nTABLE a ADD b int", "ask"),
])
def test_example_sql_pattern(sql: str, expected: str, places: Places) -> None:
    assert decision(bash(f"ssh {PROD} psql <<'SQL'\n{sql}\nSQL", places.main, places)) == expected


def test_reader_survives_unfinished_input(project: Path, places: Places) -> None:
    write_rules(project, rule(command="make deploy"))
    for command in ("echo $((", "echo $(( (1", "cat <<", "printf", "printf '%", "printf '%d' x | sh", "${a#", "a=b; ${a#",
                    "curl -o", "env -S", "git -c", "cd", "popd", "# only a comment"):
        assert decision(bash(command, project, places)) == "allow", command
