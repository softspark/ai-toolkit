# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: where `rsync`, `cp`, `install` and `ln` write when options stand behind the paths.

The target is the last operand, not the last word: a word behind an option may be its value. Every
decision runs the real hook script. What the programs themselves write is checked by
tests/fixtures/guard_write_cases.py, which test_hooks.bats runs.
Run: npm run test:py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_project_guards import HEADLESS, INTERACTIVE, Places, bash, decision, places, rule, write_rules  # noqa: F401
from test_project_guards_filters import SECRET, root  # noqa: F401

RULES = {"write": rule(path=SECRET, decision="deny"), "any": rule(path=SECRET, access="any", decision="deny")}
RSYNC = [
    f"rsync -a /tmp/x {SECRET} -e ssh", f"rsync -a /tmp/x {SECRET} --exclude y", f"rsync -t /tmp/x {SECRET}",
    f"rsync -tv /tmp/x {SECRET}", "rsync -tr /tmp/d/.env.secrets deploy/", "rsync -t /tmp/d/.env.secrets deploy",
    f"rsync -a /tmp/x {SECRET} --timeout 5", f"rsync /tmp/x {SECRET} --rsh ssh", f"rsync /tmp/x {SECRET} -ve ssh",
    f"rsync /tmp/x {SECRET} --bwlimit 100 --timeout 5 -e ssh", f"rsync -a /tmp/x {SECRET} -e 'ssh -p 22'",
    "rsync -a /tmp/d/.env.secrets deploy --exclude y", "rsync -a /tmp/d/.env.secrets deploy/ -e ssh",
    f"rsync -a /tmp/x {SECRET} -e ssh --", f"rsync -a /tmp/x -- {SECRET}", f"rsync -a /tmp/x ./kb/../{SECRET} -e ssh",
    "cd deploy && rsync -a /tmp/x .env.secrets -e ssh", f"sudo rsync -a /tmp/x {SECRET} -e ssh",
    f"env A=1 rsync -t /tmp/x {SECRET}", "rsync -a /tmp/x deploy/.env.sec* -e ssh",
]
OTHER_COPIERS = [
    f"cp /tmp/x {SECRET} -S .bak", f"cp /tmp/x {SECRET} --no-preserve mode", f"cp /tmp/x {SECRET} --sparse always",
    f"install /tmp/x {SECRET} -m 600", f"install /tmp/x {SECRET} --mode 600", f"ln -sfb /tmp/x {SECRET} -S .bak",
    f"mv /tmp/x {SECRET} -S .bak", f"cp /tmp/x {SECRET} -S -tmp",
]
TARGET_OPTION = [
    "cp -at deploy /tmp/d/.env.secrets", "cp --target deploy /tmp/d/.env.secrets", "cp --t=deploy /tmp/d/.env.secrets",
    "mv -vt deploy /tmp/d/.env.secrets", "mv --target deploy /tmp/d/.env.secrets", "install -Dt deploy /tmp/d/.env.secrets",
    "ln -sft deploy /tmp/d/.env.secrets", "cp -atdeploy /tmp/d/.env.secrets",
]
# The shell may turn the last word into options, into several words or into none.
SHELL_MADE = [
    f"rsync -a /tmp/x {SECRET} $OPTS", f"rsync -a /tmp/x {SECRET} \"${{OPTS[@]}}\"", f"rsync -a /tmp/x {SECRET} {{-e,ssh}}",
    f"rsync -a /tmp/x {SECRET} ${{OPTS:-}}", f"rsync -a /tmp/x {SECRET} $(cat opts)", f"cp /tmp/x {SECRET} $OPTS",
    f"T={SECRET}; rsync -a /tmp/x $T -e ssh", f"O='-e ssh'; rsync -a /tmp/x {SECRET} $O",
    f"rsync -a /tmp/x {SECRET} ${{OPTS[@]+\"${{OPTS[@]}}\"}}", f"rsync -a /tmp/x {SECRET} {{-e,${{SSH}}}}",
]


@pytest.mark.parametrize("access", sorted(RULES))
@pytest.mark.parametrize("command", RSYNC + OTHER_COPIERS + TARGET_OPTION + SHELL_MADE)
def test_a_write_behind_or_in_front_of_options_is_denied(command: str, access: str, root: Path,  # noqa: F811
                                                         places: Places) -> None:  # noqa: F811
    write_rules(root, RULES[access])
    assert decision(bash(command, root, places)) == "deny"


# Under a rule for writing, the protected file may still be copied away.
EVERYDAY = [
    f"rsync -a {SECRET} /tmp/x", f"rsync -av {SECRET} /tmp/x -e ssh", f"rsync -a {SECRET} /tmp/x --exclude y",
    f"rsync -a -e ssh {SECRET} host:/srv/x", "rsync -a deploy/ /tmp/x --delete", f"rsync -a --exclude sub {SECRET} /tmp/x",
    "rsync -a kb/ /tmp/x --exclude sub", "rsync -a /tmp/x/ kb/ -e ssh", "rsync -a /tmp/x kb --exclude deploy",
    "rsync -a deploy /tmp/x --exclude deploy", "rsync -avz -e ssh kb/ host:/srv/x --delete",
    f"cp {SECRET} /tmp/x", f"cp -p {SECRET} /tmp/x -v", f"cp {SECRET} /tmp/x -S .bak", f"cp -t /tmp/x {SECRET}",
    f"cp -a {SECRET} kb/a.md /tmp/x", "cp /tmp/x kb/a.md -S .bak", "cp -at kb /tmp/x",
    f"install -m 600 {SECRET} /tmp/x", f"install -m 600 {SECRET} -t /tmp/x", f"install {SECRET} /tmp/x -m 600",
    f"scp -P 22 {SECRET} host:/srv/x", f"scp -i key {SECRET} host:", f"ln -s ../{SECRET} kb/link",
    "mv kb/a.md kb/b.md -v", "cp /tmp/x \"$TARGET\"", f"cp {SECRET} /tmp/$NAME", f"cp {SECRET} \"$BACKUP/\"",
    f"rsync -a {SECRET} $BACKUP/copy -e ssh", f"scp {SECRET} $BOX:/srv/x", f"scp {SECRET} $BOX:",
    f"cp -a -t kb {SECRET}",
]


@pytest.mark.parametrize("command", EVERYDAY)
def test_everyday_copies_stay_allowed_under_a_rule_for_writing(command: str, root: Path,  # noqa: F811
                                                               places: Places) -> None:  # noqa: F811
    write_rules(root, RULES["write"])
    result = bash(command, root, places)
    assert decision(result) == "allow", result.stderr


# Stricter than the program is: each of these only reads the protected file, and the guard cannot tell.
OVERCAUTIOUS = [
    f"cp {SECRET} -v /tmp/x", f"rsync {SECRET} --progress /tmp/x", f"rsync -av {SECRET} --delete host:/srv/x",
    f"cp {SECRET} $BACKUP", f"cp {SECRET} $NAME.bak", f"cp -a -tkb {SECRET}",f"rsync -a {SECRET} \"$BACKUP\"", f"rsync -a {SECRET} $(pwd)", f"rsync -t {SECRET} /tmp/x",
    "rsync -a /tmp/d/.env.secrets /tmp/x --exclude deploy", f"cp -at /tmp/x {SECRET}", f"scp /tmp/x {SECRET} -P 22",
]


@pytest.mark.parametrize("command", OVERCAUTIOUS)
def test_known_limits_are_denied_under_a_rule_for_writing(command: str, root: Path, places: Places) -> None:  # noqa: F811
    write_rules(root, RULES["write"])
    assert decision(bash(command, root, places)) == "deny"


def test_a_word_with_a_variable_still_counts_as_a_target(root: Path, places: Places) -> None:  # noqa: F811
    # The shell may turn `$NAME.secrets` into anything, and as written it matches the pattern of the rule.
    write_rules(root, rule(path="deploy/*.secrets", decision="deny"))
    for command in ("cd deploy && cp /tmp/x $NAME.secrets -S .bak", "cd deploy && rsync -a /tmp/x $NAME.secrets -e ssh",
                    "cd deploy && cp /tmp/x $NAME.secrets"):
        assert decision(bash(command, root, places)) == "deny", command


def test_a_long_word_with_an_open_brace_is_decided_in_time(root: Path, places: Places) -> None:  # noqa: F811
    # The hook ends after 60 seconds here; a pattern that tries every comma again would take far longer.
    write_rules(root, RULES["write"])
    assert decision(bash("cp one.py two.py '{" + "," * 300_000 + "'", root, places)) == "allow"


def test_more_options_behind_the_paths_than_the_guard_follows(root: Path, places: Places) -> None:  # noqa: F811
    write_rules(root, RULES["write"])
    few, many = (" ".join(f"--exclude e{number}" for number in range(count)) for count in (20, 40))
    assert decision(bash(f"rsync -a kb/ /tmp/x {many}", root, places)) == "deny"
    assert decision(bash(f"rsync -a {many} kb/ /tmp/x", root, places)) == "allow"
    assert decision(bash(f"rsync -a kb/ /tmp/x {few}", root, places)) == "allow"


def past_the_limit(program: str) -> list[str]:
    """Copies onto the protected file with more options behind the paths than the guard follows."""
    valued, plain_option = ("--exclude", "--progress") if program == "rsync" else ("-S", "-v")
    many = " ".join(f"{valued} e{number}" for number in range(40))
    return [f"{program} one.py {many} {plain_option} {SECRET}", f"{program} /tmp/d/.env.secrets {many} {plain_option} deploy",
            f"{program} one.py {SECRET} {many}"]


PAST_THE_LIMIT = [command for program in ("rsync", "cp", "mv", "install", "ln") for command in past_the_limit(program)]
SESSIONS = {"interactive": INTERACTIVE, "headless": HEADLESS}


@pytest.mark.parametrize("session", sorted(SESSIONS))
@pytest.mark.parametrize("command", PAST_THE_LIMIT)
def test_past_the_limit_a_rule_below_the_root_still_denies(command: str, session: str, root: Path,  # noqa: F811
                                                           places: Places) -> None:  # noqa: F811
    # Only the directory of the target leads to this rule file: the session starts above it.
    (root / ".claude/guards.json").unlink()
    (root / "deploy/.claude").mkdir()
    write_rules(root / "deploy", rule(path=".env.secrets", decision="deny"))
    assert decision(bash(command, root, places, SESSIONS[session])) == "deny"


@pytest.mark.parametrize("session", sorted(SESSIONS))
@pytest.mark.parametrize("command", PAST_THE_LIMIT)
def test_past_the_limit_a_rule_in_the_root_still_denies(command: str, session: str, root: Path,  # noqa: F811
                                                        places: Places) -> None:  # noqa: F811
    write_rules(root, RULES["write"])
    assert decision(bash(command, root, places, SESSIONS[session])) == "deny"
    # From a session that starts in another repository, the rule file is found from the command alone.
    assert decision(bash(f"cd {root} && {command}", places.other, places, SESSIONS[session])) == "deny"


def test_past_the_limit_a_project_without_path_rules_is_asked(root: Path, places: Places) -> None:  # noqa: F811
    write_rules(root, rule(command="make deploy", decision="deny"))
    command = PAST_THE_LIMIT[0]
    assert decision(bash(command, root, places)) == "ask"
    assert decision(bash(command, root, places, HEADLESS)) == "deny"


@pytest.mark.parametrize("command", RSYNC + OTHER_COPIERS + TARGET_OPTION + SHELL_MADE + OVERCAUTIOUS)
def test_a_project_without_rules_is_not_affected(command: str, root: Path, places: Places) -> None:  # noqa: F811
    (root / ".claude/guards.json").unlink()
    result = bash(command, root, places)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
