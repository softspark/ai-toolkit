# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: reads that an `"access": "any"` rule must see whatever the options look like.

A search without a path, a short form of a long option, `rsync` and `tar` with options between or
behind their paths, and a link to a directory. Every decision runs the real hook script. What the
programs themselves read is checked by tests/fixtures/guard_read_cases.py, which test_hooks.bats runs.
Run: npm run test:py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_project_guards import HEADLESS, Places, bash, decision, places, rule, write_rules  # noqa: F401
from test_project_guards_filters import SECRET, root  # noqa: F401

SEARCH_WITHOUT_A_PATH = [
    "grep -r -e foo", "grep -rne foo", "grep -rn -A 3 foo", "grep -rn --include '*.py' foo", "grep -rn --max-count 1 foo",
    "grep -d recurse foo", "grep -drecurse foo", "grep --directories=recurse foo", "grep --dir=recurse foo",
    "grep --directories recurse foo", "grep --rec foo", "grep --deref foo", "egrep -r -e foo", "zgrep -r -e foo",
    "zgrep foo kb -drecurse",
    "rg -t py foo", "rg -e foo", "rg -g '*.py' foo", "rg --type py foo", "rg -n -e foo", "rg --max-depth 3 foo",
    "ugrep foo", "ugrep -n foo", "ugrep -e foo", "ug foo", "ag -f foo", "ag -G py foo", "ack -i foo", "ack --type py foo",
    "cd kb; grep -r -e foo ..", "true && grep -rn -A 3 foo", "cat one.py | xargs grep -r -e",
]
SHORT_FORMS = [
    f"grep -r --reg=foo {SECRET} kb", f"grep --reg=foo {SECRET}", f"grep --rege=foo {SECRET}", f"grep -n --regex=foo {SECRET}",
    f"ack --match=foo {SECRET}",
]
RSYNC = [
    "rsync -a -i deploy /tmp/x", "rsync -r -t deploy /tmp/x", "rsync -t deploy/ /tmp/x", "rsync -i -r deploy /tmp/x",
    "rsync -a deploy /tmp/x --exclude deploy", "rsync -a deploy /tmp/x -e deploy", "rsync -a deploy deploy", "rsync -a . .",
]
TAR = [
    "tar -v -cf /tmp/x.tar deploy", "tar -v -c -f /tmp/x.tar .", "tar -C . -cf /tmp/x.tar deploy",
    "tar --verbose --create --file /tmp/x.tar deploy", "tar --cre --file /tmp/x.tar deploy", "tar -f /tmp/x.tar -c deploy",
    "tar -v -rf /tmp/x.tar deploy", "tar -f /tmp/x.tar --append deploy", "tar -v --update -f /tmp/x.tar .",
    "tar -f /tmp/x.tar deploy", "bsdtar -cf /tmp/x.tar deploy", "gtar -cf /tmp/x.tar .", "tar -z -cf /tmp/x.tgz deploy",
]
LINKS = [
    "ln -s ../deploy kb/x", "ln -s deploy x", f"ln -s ../{SECRET} kb/x", "ln -sf ../deploy kb/x", "ln -s ../deploy kb",
    "ln -s ../../deploy kb/sub/x", "ln --symbolic ../deploy kb/x", "ln -s -t kb ../deploy", "cd kb && ln -s ../deploy x",
    "ln -s .. kb/up", "ln -s ../deploy kb/x && cat kb/x/.env.secrets", "ln -s deploy",
]


@pytest.mark.parametrize("command", SEARCH_WITHOUT_A_PATH + SHORT_FORMS + RSYNC + TAR + LINKS)
def test_a_read_is_denied(command: str, root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(command, root, places)) == "deny"


EVERYDAY = [
    "grep -rn foo kb", "grep -rn -A 3 foo kb", "grep -r -e foo kb", "grep -rne foo kb scripts", "grep -rn --color=auto foo kb",
    "grep -rn --color foo kb", "grep -rniE 'a|b' kb --include='*.md'", "grep -rn --include '*.py' foo scripts",
    "grep -rnP 'fo+' kb", "grep -rl foo -- kb", "grep -rn --max-count 1 foo kb", "grep -rn -m1 foo kb", "grep -rn -C2 foo kb",
    "grep -rn -e foo -e bar kb scripts", "grep -n foo one.py", "grep -c foo Makefile", "cat one.py | grep -n foo",
    "cat one.py | grep -e foo", "grep --regexp=foo one.py", "grep -d skip foo one.py",
    "rg foo kb", "rg -n foo kb scripts", "rg -t py foo scripts", "rg -i --hidden foo kb", "rg -l foo kb", "rg -g '*.md' foo kb",
    "rg --files kb", "rg -e foo kb", "rg --type py -n foo scripts", "rg -C 2 foo kb", "rg --no-heading -n foo kb",
    "git grep -n foo", "git grep foo -- kb", "ag foo kb", "ack foo kb", "ugrep foo kb",
    "rsync -a kb/ /tmp/x", "rsync -av --delete kb/ /tmp/x/", "rsync -a kb scripts /tmp/x", "rsync -a -i kb /tmp/x",
    "rsync -r -t kb /tmp/x", "rsync -a kb/ /tmp/x --delete", "rsync -a kb/ /tmp/x --exclude sub", "rsync -a kb/ host:/srv/x",
    "rsync -a /tmp/x/ kb/", "rsync -a kb/ scripts/",
    "tar -czf /tmp/x.tgz kb", "tar -v -cf /tmp/x.tar kb", "tar -xzf /tmp/x.tgz -C /tmp", "tar -tf /tmp/x.tar",
    "tar xf /tmp/x.tar", "tar -xf /tmp/x.tar", "tar -xf /tmp/x.tar -C .", "tar -C kb -cf /tmp/x.tar sub",
    "tar --extract --file /tmp/x.tar", "tar -x -v -f /tmp/x.tar", "tar -cf /tmp/x.tar kb scripts Makefile",
    "ln -s kb/a.md x", "ln -s ../one.py kb/one.py", "ln -sf a.md kb/b", "ln -s sub kb/s", "ln kb/a.md x", "ln -s ../scripts kb/s",
    "ln -s /usr/bin/python3 scripts/python",
]


@pytest.mark.parametrize("command", EVERYDAY)
def test_everyday_commands_stay_allowed(command: str, root: Path, places: Places) -> None:  # noqa: F811
    result = bash(command, root, places)
    assert decision(result) == "allow", result.stderr


# Stricter than the program is: each of these reads no protected file, and the guard cannot tell.
OVERCAUTIOUS = [
    "ag -i foo kb", "ack -i foo kb", "ugrep -rn foo kb", "rg --multiline-dotall foo kb",
    "tar -xfarchive.tar -C .", "ln -s . kb/here", f"ug {SECRET} one.py", f"grep -r --reg=foo kb --include={SECRET}",
]


@pytest.mark.parametrize("command", OVERCAUTIOUS)
def test_known_limits_stay_denied(command: str, root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(command, root, places)) == "deny"


@pytest.mark.parametrize("command", SEARCH_WITHOUT_A_PATH + SHORT_FORMS + RSYNC + TAR)
def test_a_rule_for_writing_does_not_see_reads(command: str, root: Path, places: Places) -> None:  # noqa: F811
    write_rules(root, rule(path=SECRET, decision="deny"))
    result = bash(command, root, places)
    assert decision(result) == "allow", result.stderr


@pytest.mark.parametrize("command", SEARCH_WITHOUT_A_PATH + SHORT_FORMS + RSYNC + TAR + LINKS)
def test_a_project_without_rules_is_not_affected(command: str, root: Path, places: Places) -> None:  # noqa: F811
    (root / ".claude/guards.json").unlink()
    result = bash(command, root, places, HEADLESS)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


def test_a_link_to_a_protected_file_under_a_rule_for_writing(root: Path, places: Places) -> None:  # noqa: F811
    # The link is not a write to the file; reading through it stays allowed under such a rule.
    write_rules(root, rule(path=SECRET, decision="deny"))
    for command in ("ln -s ../deploy kb/x", "ln -s deploy x", "ln -s .. kb/up"):
        assert decision(bash(command, root, places)) == "allow", command
