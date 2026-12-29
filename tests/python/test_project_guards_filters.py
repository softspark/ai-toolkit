# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: the name filter of a plain `grep` is not a path the command reads.

Like test_project_guards.py, every decision runs the real hook script. What `grep` itself reads is
checked by tests/fixtures/guard_grep_cases.py, which test_hooks.bats runs.
Run: npm run test:py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_project_guards import INTERACTIVE, Places, bash, decision, git, places, rule, write_rules  # noqa: F401

SECRET = "deploy/.env.secrets"


@pytest.fixture
def root(places: Places, tmp_path: Path) -> Path:  # noqa: F811
    """A repository with one protected file, next to directories anybody may read."""
    for directory in ("deploy", "kb/sub", "scripts", ".claude"):
        (tmp_path / directory).mkdir(parents=True)
    for file in (SECRET, "Makefile", "kb/a.md", "kb/sub/b.md", "scripts/a.py", "one.py", "two.py", "pats"):
        (tmp_path / file).write_text("foo\n", encoding="utf-8")
    write_rules(tmp_path, rule(path=SECRET, access="any", decision="deny"))
    git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


ALLOWED = [
    "grep -rn foo Makefile kb scripts --include=* -l", "grep -rn foo Makefile kb scripts --include='*' -l",
    "grep -rn foo kb --include '*'", 'grep -rn foo kb --include "*"', "grep -rn --include '*' foo kb",
    "grep -rn foo kb --exclude=*", "grep -rn foo kb --exclude '*'", "grep -rn foo kb --exclude-dir=* --include='*.md'",
    "grep -rn foo kb --exclude-dir=deploy", "grep -Rn foo ./kb/ --include='*'", "grep -r -i -l foo kb/sub --include='d*'",
    r"grep -rnE 'foo|b\|r $x' kb --include='*' 2>/dev/null | head -5", "grep -rn foo kb --include='*'; ls",
    "egrep -rn foo kb --include='*'", "fgrep -rn foo kb --include='*'",
]


@pytest.mark.parametrize("command", ALLOWED)
def test_a_name_filter_is_not_a_path(command: str, root: Path, places: Places) -> None:  # noqa: F811
    result = bash(command, root, places)
    assert decision(result) == "allow", result.stderr


READS = [
    "grep -rn foo . --include='*'", "grep -rn foo --include='*'", "grep -rn foo --include '*'", "grep -rn foo deploy --include='*'",
    "grep -rn --include '*' foo kb deploy", f"grep foo {SECRET} --include='*'", "grep -rn foo kb/../deploy --include='*'",
    "rg foo --glob='*'", "rg foo -g '*' deploy",
    # The shell writes file names in the place of the value; all but the first are paths.
    "grep -rn foo kb --include *", "rg foo kb -g *", "grep -rn foo kb --include='*' *",
    # The filter is not the only word that matches.
    f"grep -rn foo kb {SECRET} --include='*'", f"grep -rn foo kb {SECRET} --include='*.md'",
    f"grep -rn foo kb --include='*' < {SECRET}", f"grep -rn foo --include='*' kb 2>/dev/null < {SECRET}",
    f"X=$(cat {SECRET}) grep -rn foo kb --include='*'", "X=1 grep -rn foo kb --include='*'",
    f"grep -rn foo kb --include='*' > {SECRET}", f"grep -rn foo kb --include='*' | tee {SECRET}",
    # What follows the search is read as before.
    f"grep -rn foo kb --include='*' && cat {SECRET}", f"grep -rn foo kb --include='*' || cat {SECRET}",
    f"grep -rn foo kb --include='*' | cat - {SECRET}", f"grep -rn foo kb --include='*'\ncat {SECRET}",
    f"grep -rn foo kb --include='*'; cat {SECRET}", "grep -rn foo kb --include='*' | grep -rn foo .",
    "grep -rn foo kb --include='*'; cd deploy; grep -rn foo kb --include='*'",
    # The option gives the pattern or takes the next word, so another word is a path.
    f"grep -r --reg=foo {SECRET} kb --include='*'", f"grep -r --include='*' -C foo {SECRET} Makefile",
    "grep -r -e foo --include='*'", "grep -rn -A 3 foo --include='*'", "grep -rf pats --include='*'",
    "grep -r foo -e --include deploy", "grep -r -- --include deploy",
    "rg --glob 'dep*' -ng$X -inefoo foo", "ag . -f kb --ignore {a,deploy} foo",
    "rsync -a --include='*' -i deploy /tmp/x", "rsync -r --include='*' -t deploy /tmp/x", "rsync -a deploy kb deploy --include='*'",
    f"rsync -a --include='*' -f 'merge {SECRET}' kb/ /tmp/x",
    "tar -cf /tmp/x.tar --exclude='d*' -C kb -C ../deploy .env.secrets",
]


@pytest.mark.parametrize("command", READS)
def test_reads_are_still_denied(command: str, root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(command, root, places)) == "deny"


LIMITS = [
    "grep -rn -A 3 foo kb --include='*'", "grep -rn foo kb --inc='*'", "grep --recursive foo kb --include='*'",
    "grep -rn foo --include='*' -- kb", "grep -rn foo $DIR --include='*'", "grep -rn \"$X\" kb --include='*'",
    "grep -rn foo kb --include='*' &", "sudo grep -rn foo kb --include='*'", "true && grep -rn foo kb --include='*'",
    "grep -rn foo kb --include \\*", "grep -rn foo kb --exclude-dir deploy", "rg -t py foo kb --glob='*'",
    "ag foo kb --ignore '*'", "ack --ignore-dir='*' foo kb", "ugrep -rn --include='*' foo kb", "tar -cf /tmp/x.tar --exclude='*' kb",
    "rsync -a --exclude='*' kb/ /tmp/x",
    # rg also reads ignore files above the searched directory and the file in RIPGREP_CONFIG_PATH.
    "rg foo kb --glob='*'", "rg -n foo kb --glob=*", "rg foo -g '*' kb",
]


@pytest.mark.parametrize("command", LIMITS)
def test_known_limits_stay_denied(command: str, root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(command, root, places)) == "deny"


SEARCH = "grep -rn foo kb --include='*'"


@pytest.mark.parametrize("link, target", [("kb/link", "../deploy"), ("kb/sub/link", f"../../{SECRET}")])
def test_a_symlink_below_the_searched_path(link: str, target: str, root: Path, places: Places) -> None:  # noqa: F811
    # `grep -R` follows it, and so does `grep -r` in some versions.
    (root / link).symlink_to(target)
    assert decision(bash(SEARCH, root, places)) == "deny"


def test_a_searched_path_that_is_a_symlink(root: Path, places: Places) -> None:  # noqa: F811
    (root / "link").symlink_to("kb")
    for path in ("link", "link/sub"):
        assert decision(bash(f"grep -rn foo {path} --include='*'", root, places)) == "deny"


def test_a_protected_file_below_the_searched_path(root: Path, places: Places) -> None:  # noqa: F811
    write_rules(root, rule(path="**/*.pem", access="any", decision="deny"))
    command = "grep -rn foo kb --include='*.pem'"
    assert decision(bash(command, root, places)) == "allow"
    (root / "kb/sub/b.pem").write_text("foo\n", encoding="utf-8")
    assert decision(bash(command, root, places)) == "deny"


def test_a_filter_that_names_an_existing_path(root: Path, places: Places) -> None:  # noqa: F811
    # With POSIXLY_CORRECT set, grep reads it.
    assert decision(bash("grep -rn foo kb --include 'deploy'", root, places)) == "deny"
    assert decision(bash("grep -rn foo kb --include 'd*'", root, places)) == "allow"


def test_grep_that_takes_options_for_paths(root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(SEARCH, root, places)) == "allow"
    for line in (f"POSIXLY_CORRECT=1 {SEARCH}", f"export POSIXLY_CORRECT=1; {SEARCH}", f"{SEARCH}; POSIXLY_CORRECT=1 {SEARCH}"):
        assert decision(bash(line, root, places)) == "deny", line
    for value in ("", "1"):
        assert decision(bash(SEARCH, root, places, {**INTERACTIVE, "POSIXLY_CORRECT": value})) == "deny"


@pytest.mark.parametrize("name", ["--include=*", "-rn"])
def test_a_file_named_like_an_option(name: str, root: Path, places: Places) -> None:  # noqa: F811
    (root / name).symlink_to(SECRET)
    assert decision(bash(SEARCH, root, places)) == "deny"


def test_a_missing_or_very_large_directory(root: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash("grep -rn foo gone --include='*'", root, places)) == "deny"
    # More than MAX_SEARCH_ENTRIES in _guard_args.py.
    for number in range(5001):
        (root / "kb/sub" / str(number)).touch()
    assert decision(bash(SEARCH, root, places)) == "deny"
