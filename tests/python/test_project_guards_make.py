# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: `unless`, which lifts a make rule for certain variable values.

Like test_project_guards.py, every decision runs the real hook script.
Run: npm run test:py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from test_project_guards import (  # noqa: F401
    INTERACTIVE, Places, bash, decision, git, places, rule, write_rules,
)

DRY = rule(command="make release", unless={"DRY_RUN": "1"})


@pytest.fixture(scope="module")
def repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("make")
    (root / ".claude").mkdir()
    (root / "api").mkdir()
    git(root, "init", "-q", "-b", "main")
    write_rules(root, DRY)
    return root


LIFTED = [
    # after and before the goal, with other variables
    "make release DRY_RUN=1", "make DRY_RUN=1 release", "make release VERSION=1.2.3 DRY_RUN=1",
    "make release 'DRY_RUN=1'", "make release DRY_RUN=\"1\"", "gmake release DRY_RUN=1", "/usr/bin/make release DRY_RUN=1",
    # the environment agrees or is about something else
    "DRY_RUN=1 make release DRY_RUN=1", "env DRY_RUN=1 make release DRY_RUN=1", "VERSION=1.2.3 make release DRY_RUN=1",
    # next to options
    "make -j4 release DRY_RUN=1", "make -j 4 release DRY_RUN=1", "make -j DRY_RUN=1 release",
    "make -sj4 --no-print-directory release DRY_RUN=1",
    # in the directory of the rule file, however it is written
    "make -C . release DRY_RUN=1", "make -C {root} release DRY_RUN=1", "make -Capi -C.. release DRY_RUN=1",
    "make --directory=api/.. DRY_RUN=1 release", "cd {root} && make release DRY_RUN=1",
    "cd api && make -C .. release DRY_RUN=1", "cd /tmp && cd {root} && make release DRY_RUN=1",
    "set -e\ncd {root}\nmake release DRY_RUN=1",
    # an assignment on the command line holds for every goal of the call
    "make DRY_RUN=1 clean release", "make clean release DRY_RUN=1", "make clean; make release DRY_RUN=1",
    # in an ordinary command line
    "make release DRY_RUN=1 2>&1 | tee out.log", "timeout 600 make release DRY_RUN=1",
    "nohup make release DRY_RUN=1 > out.log &", "make release \\\n  DRY_RUN=1", "make release DRY_RUN=1 # DRY_RUN=0",
    # another variable, whatever its value says
    "make release DRY_RUN=1 RELEASE_DRY_RUN=0", "make release VERSION='1.2.3 DRY_RUN=0' DRY_RUN=1",
]

IN_FORCE = [
    # only in the environment, where a plain assignment in the makefile wins
    "DRY_RUN=1 make release", "env DRY_RUN=1 make release", "VERSION=1.2.3 DRY_RUN=1 make release",
    "DRY_RUN=1 make -C . -j4 release", "env DRY_RUN=1 make -j4 release",
    # another makefile
    "make -f override.mk release DRY_RUN=1", "make -foverride.mk release DRY_RUN=1", "make -f Makefile release DRY_RUN=1",
    "make --file=override.mk release DRY_RUN=1", "make --makefile override.mk release DRY_RUN=1",
    "make -I api release DRY_RUN=1", "make -Iapi release DRY_RUN=1", "make --include-dir=api release DRY_RUN=1",
    "export MAKEFILES=x.mk; make release DRY_RUN=1",
    # a makefile in another directory, or in one that is not certain
    "make -C api release DRY_RUN=1", "make -Capi release DRY_RUN=1", "make --directory=api release DRY_RUN=1",
    "make --directory api release DRY_RUN=1", "make -C . -C api release DRY_RUN=1", "cd api && make release DRY_RUN=1",
    "cd api; make release DRY_RUN=1", "cd api; cd ..; make release DRY_RUN=1", "true || cd {root} && make release DRY_RUN=1",
    "cd \"$DIR\" && make release DRY_RUN=1", "D=api; test -d x && D=.; cd $D && make release DRY_RUN=1",
    "cd made-by-a-script && make release DRY_RUN=1", "cd - && make release DRY_RUN=1", "popd && make release DRY_RUN=1",
    "cd $DIR && cd . && make release DRY_RUN=1", "eval 'cd {root}'; make release DRY_RUN=1",
    "GIT_DIR=. make release DRY_RUN=1",
    # subshells and groups
    "(make release DRY_RUN=1)", "( cd . && make release DRY_RUN=1 )", "{ make release DRY_RUN=1; }",
    "{ :; make release DRY_RUN=1; }", "{ :; { :; }; make release DRY_RUN=1; }", "run() { :; make release DRY_RUN=1; }; run",
    # a second call has no part in the first one's value
    "make release DRY_RUN=1 | make release", "make release | make release DRY_RUN=1", "make release DRY_RUN=1 || make release",
    "make release DRY_RUN=1 & make release", "make release DRY_RUN=1\nmake release", "make DRY_RUN=1 clean; make release",
    "(make release DRY_RUN=1); make release", "{ make release DRY_RUN=1; }; make release",
    # not set, or set to something else
    "make release", "make release DRY_RUN=0", "make release DRY_RUN=", "make release DRY_RUN=11", "make release DRY_RUN='1 '",
    "make release DRY_RUN=true", "DRY_RUN=0 make release", "env DRY_RUN=0 make release", "DRY_RUN= make release",
    "make release && make release DRY_RUN=1", "make release DRY_RUN=1; make release",
    # another variable
    "make release dry_run=1", "make release RELEASE_DRY_RUN=1", "make release DRY_RUN_X=1",
    "make release VERSION='1.2.3 DRY_RUN=1'", "VERSION='1 DRY_RUN=1' make release", "make release # DRY_RUN=1",
    # not a variable but the value of an option
    "make -C DRY_RUN=1 release", "make -f DRY_RUN=1 release", "make -W DRY_RUN=1 release", "make -o DRY_RUN=1 release",
    # given twice, or differently in the environment
    "make release DRY_RUN=1 DRY_RUN=0", "make release DRY_RUN=0 DRY_RUN=1", "make DRY_RUN=0 release DRY_RUN=1",
    "DRY_RUN=0 make release DRY_RUN=1", "DRY_RUN=1 make release DRY_RUN=0", "env DRY_RUN=0 make release DRY_RUN=1",
    "DRY_RUN=0 env DRY_RUN=1 make release", "DRY_RUN=0 DRY_RUN=1 make release",
    "export DRY_RUN=0; make release DRY_RUN=1", "DRY_RUN=0; make release DRY_RUN=1",
    # set earlier, so it may not reach make
    "DRY_RUN=1; make release", "export DRY_RUN=1; make release", "DRY_RUN=1 true; make release",
    # known only when the command runs, also when the guard could work it out
    "make release DRY_RUN=$(echo 1)", "make release DRY_RUN=`echo 1`", "make release DRY_RUN=$DRY",
    "D=1; make release DRY_RUN=$D", "D=0; test -f x && D=1; make release DRY_RUN=\"${D}\"", "DRY_RUN=$D make release",
    "make release DRY_RUN=$((1))", "make release DRY_RUN=1 $EXTRA", "make release DRY_RUN=1 VERSION=$(cat version)",
    "make release DRY_RUN=1 'V=$(shell id)'", "make release DRY_RUN=1 {DRY_RUN=0,}", "make release DRY_RUN=1 *",
    "make release DRY_RUN=1 D?Y*", "A='make release DRY_RUN=1'; $A",
    # other kinds of assignment
    "make release DRY_RUN:=1", "make release DRY_RUN::=1", "make release DRY_RUN:::=1", "make release 'DRY_RUN?=1'",
    "make release DRY_RUN+=1", "make release 'DRY_RUN!=echo 1'", "make release 'DRY_RUN = 1'",
    "make release DRY_RUN=1 DRY_RUN:=0", "make release DRY_RUN=1 DRY_RUN+=0", "make release DRY_RUN=1 'DRY_RUN!=echo 0'",
    "make release DRY_RUN=1 ' DRY_RUN = 0'", "make release DRY_RUN=1 'override DRY_RUN=0'",
    "DRY_RUN+=1 make release", "DRY_RUN=(1) make release",
    # options and assignments that reach make another way
    "MAKEFLAGS=-e make release DRY_RUN=1", "MAKEFLAGS=DRY_RUN=1 make release", "MAKEFLAGS=-e; make release DRY_RUN=1",
    "export MAKEFLAGS+=' -e'; make release DRY_RUN=1", "MAKEOVERRIDES=DRY_RUN=0 make release DRY_RUN=1",
    "make release DRY_RUN=1 MAKEFLAGS=-e", "GNUMAKEFLAGS=-e make release DRY_RUN=1", "MAKEFILES=x.mk make release DRY_RUN=1",
    "env 'MAKE''FLAGS=-e' make release DRY_RUN=1", "read MAKEFLAGS < flags; make release DRY_RUN=1",
    "make -e release DRY_RUN=1", "make --environment-overrides release DRY_RUN=1", "make -se release DRY_RUN=1",
    "make release DRY_RUN=1 --eval='override DRY_RUN=0'", "make release DRY_RUN=1 -E 'override DRY_RUN=0'",
    "make -f - release DRY_RUN=1 < x.mk", "make -f /dev/stdin release DRY_RUN=1", "make release DRY_RUN=1 --unknown",
    "make release -- DRY_RUN=1",
    # started by another program or a nested shell
    "echo DRY_RUN=1 | xargs make release", "xargs make release DRY_RUN=1 < args", "xargs -a args make release DRY_RUN=1",
    "DRY_RUN=1 xargs make release < args",
    "eval 'make release DRY_RUN=1'", "eval make release DRY_RUN=1", "sh -c 'make release DRY_RUN=1'",
    "DRY_RUN=1 sh -c 'make release'", "bash <<< 'make release DRY_RUN=1'", "echo $(make release DRY_RUN=1)",
    "env -S 'make release DRY_RUN=1'", "env -i make release DRY_RUN=1", "env -u X DRY_RUN=1 make release",
    "DRY_RUN=1 env -u DRY_RUN make release", "sudo make release DRY_RUN=1", "DRY_RUN=1 sudo make release",
    "find . -name x -exec make release DRY_RUN=1 {} +", "find . -name x -exec make release DRY_RUN=1 \\;",
    "docker compose exec app make release DRY_RUN=1",
    "ssh box make release DRY_RUN=1", "trap 'make release DRY_RUN=1' EXIT", "uv run make release DRY_RUN=1",
    "nohup DRY_RUN=1 make release DRY_RUN=0",
    # make is not make, and a value with a carriage return
    "make() { command make \"$1\"; }; make release DRY_RUN=1", "alias make='make -e'; make release DRY_RUN=1",
    "make release DRY_RUN=1\r",
]


@pytest.mark.parametrize("command", LIFTED)
def test_certain_value_lifts_the_rule(command: str, repository: Path, places: Places) -> None:
    assert decision(bash(command.replace("{root}", str(repository)), repository, places)) == "allow"


@pytest.mark.parametrize("command", IN_FORCE)
def test_rule_stays_in_force(command: str, repository: Path, places: Places) -> None:
    assert decision(bash(command.replace("{root}", str(repository)), repository, places)) == "deny"


@pytest.mark.parametrize(("command", "expected"), [
    ("make -C .. release DRY_RUN=1", "allow"),
    ("cd .. && make release DRY_RUN=1", "allow"),
    ("make release DRY_RUN=1", "deny"),
    ("false && cd ..; make release DRY_RUN=1", "deny"),
    ("GIT_DIR=.. make release DRY_RUN=1", "deny"),
])
def test_from_a_directory_below_the_rule_file(command: str, expected: str, repository: Path, places: Places) -> None:
    assert decision(bash(command, repository / "api", places)) == expected


@pytest.mark.parametrize("extra", [{"DRY_RUN": "0"}, {"MAKEFLAGS": "-e"}, {"MAKEFILES": "x.mk"}])
def test_the_session_environment_can_only_contradict(extra: dict[str, str], repository: Path, places: Places) -> None:
    assert decision(bash("make release DRY_RUN=1", repository, places, {**INTERACTIVE, **extra})) == "deny"


def test_a_value_from_the_session_environment_does_not_lift(repository: Path, places: Places) -> None:
    session = {**INTERACTIVE, "DRY_RUN": "1"}
    assert decision(bash("make release", repository, places, session)) == "deny"
    assert decision(bash("make release DRY_RUN=1", repository, places, session)) == "allow"


def test_every_variable_must_have_its_value(tmp_path: Path, places: Places) -> None:
    (tmp_path / ".claude").mkdir()
    write_rules(tmp_path, rule(command="make release", unless={"DRY_RUN": "1", "ENV": "test"}))
    assert decision(bash("make release DRY_RUN=1 ENV=test", tmp_path, places)) == "allow"
    for command in ("make release DRY_RUN=1", "make release ENV=test", "make release DRY_RUN=1 ENV=prod"):
        assert decision(bash(command, tmp_path, places)) == "deny", command


def test_unless_lifts_only_its_own_rule(tmp_path: Path, places: Places) -> None:
    (tmp_path / ".claude").mkdir()
    rules = [json.loads(text)["rules"][0] for text in (DRY, rule(command="make deploy"))]
    write_rules(tmp_path, json.dumps({"version": 1, "rules": [rules[0], {**rules[1], "id": "deploy"}]}))
    assert decision(bash("make release DRY_RUN=1", tmp_path, places)) == "allow"
    for command in ("make release deploy DRY_RUN=1", "make DRY_RUN=1 deploy release"):
        assert decision(bash(command, tmp_path, places)) == "deny", command


# -- rules without `unless` decide as before ------------------------------------

@pytest.fixture(scope="module")
def older_rules(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """One project per kind of rule that already existed."""
    found = {}
    for name, fields in {"plain": {}, "contains": {"contains": "DRY_RUN|prod"},
                         "lookahead": {"contains": r"\A(?!.*DRY_RUN=1)"}}.items():
        root = tmp_path_factory.mktemp(name)
        (root / ".claude").mkdir()
        write_rules(root, rule(command="make release", **fields))
        found[name] = root
    return found


@pytest.mark.parametrize("command", [*LIFTED, *IN_FORCE])
def test_plain_rule_still_matches_every_form(command: str, older_rules: dict[str, Path], places: Places) -> None:
    root = older_rules["plain"]
    assert decision(bash(command.replace("{root}", str(root)), root, places)) == "deny"


@pytest.fixture(scope="module")
def branches(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Checkouts of `main` and `feat/x`, each with and without `unless` in a rule for `main`."""
    found = {}
    for branch in ("main", "feat/x"):
        for name, fields in {"plain": {}, "unless": {"unless": {"DRY_RUN": "1"}}}.items():
            root = tmp_path_factory.mktemp("branch")
            (root / ".claude").mkdir()
            git(root, "init", "-q", "-b", branch)
            git(root, "commit", "-q", "--allow-empty", "-m", "init")
            write_rules(root, rule(command="make release", branch="main", **fields))
            found[f"{branch} {name}"] = root
    return found


@pytest.mark.parametrize(("command", "place", "expected"), [
    ("make release", "main plain", "deny"),
    ("make release DRY_RUN=1", "main plain", "deny"),
    ("DRY_RUN=1 make release", "main plain", "deny"),
    ("make release", "feat/x plain", "allow"),
    ("make release DRY_RUN=1", "feat/x plain", "allow"),
    ("git switch -c y && make release", "main plain", "allow"),
    ("git switch -c y; make release DRY_RUN=1", "main plain", "deny"),
    ("make release", "main unless", "deny"),
    ("make release DRY_RUN=0", "main unless", "deny"),
    ("DRY_RUN=1 make release", "main unless", "deny"),
    ("make release DRY_RUN=1", "main unless", "allow"),
    ("git switch -c y; make release", "main unless", "deny"),
    ("git switch -c y; make release DRY_RUN=1", "main unless", "allow"),
    ("make release", "feat/x unless", "allow"),
    ("make release DRY_RUN=0", "feat/x unless", "allow"),
])
def test_branch_rule_with_and_without_unless(command: str, place: str, expected: str, branches: dict[str, Path],
                                             places: Places) -> None:
    assert decision(bash(command, branches[place], places)) == expected


@pytest.mark.parametrize("command", ["make release DRY_RUN=1", "make DRY_RUN=1 release ENV=prod", "DRY_RUN=1 make release"])
def test_contains_still_does_not_see_make_variables(command: str, older_rules: dict[str, Path], places: Places) -> None:
    assert decision(bash(command, older_rules["contains"], places)) == "allow"
    assert decision(bash(command, older_rules["lookahead"], places)) == "deny"


# -- validation -------------------------------------------------------------------

@pytest.mark.parametrize(("problem", "fields"), [
    ("only with the command 'make'", {"command": "git push", "unless": {"DRY_RUN": "1"}}),
    ("only with the command 'make'", {"path": "x", "unless": {"DRY_RUN": "1"}}),
    *[("'unless' must be an object", {"command": "make release", "unless": value}) for value in (
        "DRY_RUN=1", {}, [], None, {"DRY_RUN": 1}, {"DRY_RUN": ""}, {"DRY_RUN": ["1"]}, {"DRY RUN": "1"},
        {"DRY_RUN": "$X"}, {"DRY_RUN": "1 2"}, {"DRY_RUN:": "1"}, {"DRY_RUN": "1\n"})],
])
def test_bad_unless_makes_the_file_invalid(problem: str, fields: dict[str, object], tmp_path: Path,
                                           places: Places) -> None:
    (tmp_path / ".claude").mkdir()
    write_rules(tmp_path, rule(**fields))
    result = bash("ls", tmp_path, places)
    assert decision(result) == "deny"
    assert problem in result.stderr


# -- what the SOP says about make itself -------------------------------------------

@pytest.mark.skipif(shutil.which("make") is None, reason="needs make")
@pytest.mark.parametrize(("command", "value"), [
    ("DRY_RUN=0 make release DRY_RUN=1", "1"),
    ("DRY_RUN=0 make -e release DRY_RUN=1", "1"),
    ("make DRY_RUN=1 release DRY_RUN=0", "0"),
    ("DRY_RUN=1 make release", "1"),
    ("DRY_RUN=1 make release -f assigned.mk", "0"),
    ("make -f assigned.mk release DRY_RUN=1", "1"),
    ("make -f override.mk release DRY_RUN=1", "0"),
    ("make release dry_run=1", "unset"),
    ("make DRY_RUN=1 clean release", "1\n1"),
    ("make -C sub release DRY_RUN=1 --no-print-directory", "0"),
])
def test_which_value_make_uses(command: str, value: str, tmp_path: Path) -> None:
    recipe = "release clean:\n\t@echo $(or $(DRY_RUN),unset)\n"
    for name, head in (("Makefile", ""), ("assigned.mk", "DRY_RUN = 0\n"), ("override.mk", "override DRY_RUN = 0\n")):
        (tmp_path / name).write_text(head + recipe, encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub/Makefile").write_text("override DRY_RUN = 0\n" + recipe, encoding="utf-8")
    result = subprocess.run(["bash", "-c", command], cwd=tmp_path, env={"PATH": os.environ["PATH"]},
                            capture_output=True, text=True, timeout=60, check=True)
    assert result.stdout.strip() == value
