# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: a command with assignments in front of it, wherever the shell accepts one.

The matrix reads each line with the resolver itself, the other tests run the
real hook script like test_project_guards.py.
Run: npm run test:py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_project_guards import HOOKS, Places, bash, decision, git, places, rule, write_rules  # noqa: F401

sys.path.insert(0, str(HOOKS))
from _guard_commands import CommandResolver  # noqa: E402

POSITIONS = [
    "%s", "if %s; then :; fi", "if :; then :; elif %s; then :; fi", "while %s; do :; done", "until %s; do :; done",
    "if :; then %s; fi", "if :; then\n%s\nfi", "if :; then :; else %s; fi", "for i in 1; do %s; done",
    "for ((i=0;i<1;i++)); do %s; done", "while :; do %s; done", "! %s", "if ! %s; then :; fi", "time %s", "time -p %s",
    "! time %s", "{ %s; }", "{ { %s; }; }", "( %s )", ": && %s", ": || %s", ": | %s", ": ; %s", ": & %s", ":\n%s",
    "[[ -n x ]] && %s", "case x in x) %s ;; esac", "case x in (x) %s ;; esac", "case x in\n  x)\n    %s\n    ;;\nesac",
    "coproc %s", "coproc { %s; }", "f() { %s; }; f", "f()\n{\n  %s\n}", "f() ( %s )", "function f() { %s; }; f",
    "echo $(%s)", "echo \"$(%s)\"", "echo `%s`", "echo $(if %s; then :; fi)", "echo `! %s`", "cat <(%s)",
    "time ! %s", "time { %s; }", "time -p { %s; }", "time if %s; then :; fi", "time while %s; do :; done", "time ( %s )",
    "function f { %s; }; f", "function f {\n  %s\n}\nf", "function f\n{ %s; }; f", "function f ( %s ); f",
    "f() if %s; then :; fi; f", "coproc NAME { %s; }", "coproc NAME if %s; then :; fi", "coproc NAME ( %s )", "coproc time { %s; }",
    "! { %s; }", "if ( %s ); then :; fi", "case x in y) :;; x) %s;; esac", "case x in y|z) :;; (x) %s;; esac",
    "case x in y) : ;& x) %s;; esac", "echo $(case x in x) %s;; esac)", "echo `case x in x) %s;; esac`",
    "echo $(function f { %s; }; f)",
    ">out %s", "if >out %s; then :; fi", "bash -c 'if %s; then :; fi'", "eval '! %s'", "ssh box 'if %s; then :; fi'",
]
PREFIXES = [
    "X=1 ", "X=1 Y=2 ", "X= ", "X=\"a b\" ", "X=$Q ", "X=$(date) ", "X+=1 ", "a[0]=1 ", "a[$Q]=1 ",
    "a[1 + 2]=1 ", "a[b[0]]=1 ", "a[\"x y\"]=1 ", "a[0]+=1 ", "X=(1) ", "X=(1) Y=2 ",
    "env ", "env X=1 ", "env -i X=1 ", "env a.b=1 ", "env X+=1 ", "X=1 env ", "X=1 env Y=2 ", "command ", "X=1 command ",
    "exec ", "X=1 exec ", "exec env X=1 ", "nohup ", "X=1 nohup ", "nohup env X=1 ", "X=1 sudo Y=2 ",
]
COMMANDS = ["make release", "git push origin main", "ship prod"]


def started(line: str) -> list[tuple[str, ...]]:
    resolver = CommandResolver("/")
    resolver.read(f"Q='a b'; {line}")
    return [segment.argv for segment in resolver.segments]


@pytest.mark.parametrize("position", POSITIONS)
@pytest.mark.parametrize("command", COMMANDS)
def test_prefix_does_not_hide_a_command(command: str, position: str) -> None:
    argv = tuple(command.split())
    assert argv in started(position % command)
    assert [prefix for prefix in PREFIXES if argv not in started(position % (prefix + command))] == []


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("prefix")
    (root / ".claude").mkdir()
    (root / "api").mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "commit", "-q", "--allow-empty", "-m", "init")
    rules = [rule(command="make release", unless={"DRY_RUN": "1"}), rule(command="git push", branch="main"),
             rule(command="deploy/ship.sh"), rule(path="*.secrets"), rule(command="psql", sql="write")]
    found = [{**json.loads(text)["rules"][0], "id": f"r{number}"} for number, text in enumerate(rules)]
    write_rules(root, json.dumps({"version": 1, "rules": found}))
    return root


@pytest.mark.parametrize("command", [
    "if X=1 make release; then :; fi", "! X=1 make release", "if :; then X=1 env Y=2 make release; fi",
    "if X=1 git push origin main; then :; fi", "{ GIT_TRACE=1 git push; }", "while ! X=1 deploy/ship.sh; do sleep 1; done",
    "for i in 1 2; do X=$i ./deploy/ship.sh && break; done", "if X=1 python3 deploy/ship.sh; then :; fi",
    "! X=1 rm prod.secrets", "if X=1 tee prod.secrets < /dev/null; then :; fi",
    "if PGHOST=db psql -c 'DELETE FROM t'; then :; fi", "if X=1 bash -c 'make release'; then :; fi",
    "if X=1 cd api; then make -C .. release; fi", "a[0]=1 make release", "a[$(make release)]=1", "env a.b=1 make release",
])
def test_rules_hold_behind_a_keyword_and_an_assignment(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == "deny"


@pytest.mark.parametrize(("command", "expected"), [
    ("GIT_DIR={root}/.git git commit -m x", "deny"), ("! GIT_DIR={root}/.git git commit -m x", "deny"),
    ("GIT_DIR={root}/.git env -S 'git commit -m x'", "deny"), ("GIT_DIR={root}/.git bash -c 'git commit -m x'", "deny"),
    ("git commit -m x", "allow"),
])
def test_git_dir_names_the_repository_from_outside(command: str, expected: str, tmp_path: Path, places: Places) -> None:
    root = tmp_path / "repository"
    (root / ".claude").mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    write_rules(root, rule(command="git commit", branch="main"))
    assert decision(bash(command.replace("{root}", str(root)), tmp_path, places)) == expected


@pytest.mark.parametrize("command", [
    "if X=1 make build; then :; fi", "! X=1 git push origin feat/y", "if X=1 echo make release; then :; fi",
    "echo if X=1 make release", "git commit -m 'if X=1 make release'", "{ PGHOST=db psql -c 'SELECT 1'; }",
    "echo time X=1 make release", "if X='make release' true; then :; fi", "echo a[0]=1 make release",
])
def test_other_commands_and_data_stay_free(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == "allow"


# -- values and directories that depend on what ran ---------------------------------

@pytest.mark.parametrize(("command", "expected"), [
    # an assignment that certainly ran counts, and only that one
    ("T=build; if :; then T=release; make \"$T\"; fi", "deny"),
    ("T=release; if :; then T=build; make $T; fi", "allow"),
    ("{ T=release; make $T; }", "deny"),
    ("T=release; T=build; make $T", "allow"),
    ("T=release && T=build; make $T", "allow"),
    ("test -f x && T=build && make $T", "allow"),
    ("if :; then T=release; else make build $T; fi", "allow"),
    ("if :; then C=(make release); \"${C[@]}\"; fi", "deny"),
    ("if :; then C=(make release); fi", "allow"),
    # one that may have run leaves both values possible
    ("T=build; if test -f x; then T=release; fi; make $T", "deny"),
    ("T=release; if test -f x; then T=build; fi; make $T", "deny"),
    ("T=release; if test -f x; then :; T=build; fi; make $T", "deny"),
    ("if test -f x; then T=release; else T=build; fi; make $T", "deny"),
    ("if test -f x; then T=build; else T=release; fi; make $T", "deny"),
    ("if test -f x; then T=build; elif test -f y; then T=release; else T=clean; fi; make $T", "deny"),
    ("T=release; if test -f x; then T=build; else T=clean; fi; make $T", "allow"),
    ("T=release; case $x in a) T=build;; esac; make $T", "deny"),
    ("case $x in a) T=release;; *) T=build;; esac; make $T", "deny"),
    ("T=release; while test -f x; do T=build; done; make $T", "deny"),
    ("T=build; while test -f x; do make $T; T=release; done", "deny"),
    ("T=release; test -f x && T=build; make $T", "deny"),
    ("T=release; test -f x || T=build && make $T", "deny"),
    ("T=release; f() { T=build; }; make $T", "deny"),
    ("A=x; if test -f a; then A=make; fi; B=y; if test -f b; then B=release; fi; $A $B", "deny"),
    # an unknown branch name is any branch
    ("git push origin $B", "deny"),
    ("if test -f x; then B=feat; fi; git push origin $B", "deny"),
    ("B=main; if test -f x; then B=feat; fi; git push origin $B", "deny"),
    ("if test -f x; then B=feat; else B=fix; fi; git push origin $B", "allow"),
    # a process of its own does not change the shell
    ("T=release; T=build & make $T", "deny"),
    ("T=release; coproc T=build; make $T", "deny"),
    ("T=release; T=build | true; make $T", "deny"),
    ("T=release; true | T=build; make $T", "deny"),
    ("T=release; (T=build); make $T", "deny"),
    ("T=release; if (T=build); then make $T; fi", "deny"),
    ("T=release; echo $(T=build); make $T", "deny"),
    # parts of an array, and appended text
    ("C=(make build); C[1]=release; \"${C[@]}\"", "deny"),
    ("C=(make release); C[$i]=build; \"${C[@]}\"", "deny"),
    ("C=(make); C+=(release); \"${C[@]}\"", "deny"),
    ("T=rel; T+=ease; make $T", "deny"),
])
def test_a_value_counts_wherever_it_may_reach_the_command(command: str, expected: str, project: Path,
                                                          places: Places) -> None:
    assert decision(bash(command, project, places)) == expected


@pytest.mark.parametrize("command", [
    "coproc X=1 cd .. && make release DRY_RUN=1", "coproc cd .. && make release DRY_RUN=1",
    "coproc { cd ..; } && make release DRY_RUN=1", "coproc NAME { X=1 cd ..; } && make release DRY_RUN=1",
    "cd .. & make release DRY_RUN=1", "X=1 cd .. & make release DRY_RUN=1", "true && cd .. & make release DRY_RUN=1",
    "cd .. | make release DRY_RUN=1", "true | cd .. && make release DRY_RUN=1", "true | X=1 cd .. && make release DRY_RUN=1",
    "{ cd ..; } | true && make release DRY_RUN=1", "(cd ..) && make release DRY_RUN=1", "(X=1 cd ..); make release DRY_RUN=1",
    "if (cd ..) && make release DRY_RUN=1; then :; fi", "echo $(cd ..) && make release DRY_RUN=1",
    "echo `X=1 cd ..` && make release DRY_RUN=1", "cat <(cd ..) && make release DRY_RUN=1",
    "time cd .. && make release DRY_RUN=1", "! { cd ..; } && make release DRY_RUN=1",
    "true || cd .. && make release DRY_RUN=1", "f() { cd ..; } && make release DRY_RUN=1",
])
def test_unless_needs_a_cd_in_the_same_shell(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project / "api", places)) == "deny"


@pytest.mark.parametrize("command", [
    "coproc cd {other}; git commit -m x", "cd {other} & git commit -m x", "cd {other} | true; git commit -m x",
    "true | cd {other}; git commit -m x", "if (cd {other}); then git commit -m x; fi", "env cd {other}; git commit -m x",
    "f() { cd {other}; }; git commit -m x", "if test -f x; then cd {other}; fi; git commit -m x",
])
def test_branch_is_the_one_of_the_shell_that_runs_the_command(command: str, places: Places) -> None:
    assert decision(bash(command.replace("{other}", str(places.other)), places.main, places)) == "ask"


def test_a_line_with_very_many_open_branches_is_still_read() -> None:
    line = "; ".join(f"if test -f {name}; then {name}={name}x; fi" for name in map("v{}".format, range(20)))
    assert ("make", "release") in started(f"T=build; {line}; if test -f x; then T=release; fi; make $T")


def test_a_line_with_more_open_branches_than_can_be_checked_is_denied(project: Path, places: Places) -> None:
    line = "; ".join(f"if test -f {name}; then {name}={name}x; fi" for name in map("v{}".format, range(80)))
    result = bash(line, project, places)
    assert decision(result) == "deny"
    assert "too many branches" in result.stderr


# -- `unless` in these positions --------------------------------------------------

@pytest.mark.parametrize(("command", "expected"), [
    # A keyword takes nothing away from a value make certainly gets.
    ("if make release DRY_RUN=1; then :; fi", "allow"),
    ("! make release DRY_RUN=1", "allow"),
    ("if :; then make release DRY_RUN=1; fi", "allow"),
    ("if X=1 make release DRY_RUN=1; then :; fi", "allow"),
    ("if DRY_RUN=1 make release DRY_RUN=1; then :; fi", "allow"),
    # only in the environment, or against it
    ("if DRY_RUN=1 make release; then :; fi", "deny"),
    ("! DRY_RUN=1 make release", "deny"),
    ("if DRY_RUN=0 make release DRY_RUN=1; then :; fi", "deny"),
    ("if DRY_RUN=1 DRY_RUN=0 make release DRY_RUN=1; then :; fi", "deny"),
    ("! env DRY_RUN=0 make release DRY_RUN=1", "deny"),
    ("if make release DRY_RUN=0; then :; fi", "deny"),
    ("if make release DRY_RUN=1; then make release; fi", "deny"),
    ("if make release DRY_RUN=1; then X=1 make release; fi", "deny"),
    # an uncertain value, or options from the environment
    ("if X=$Y make release DRY_RUN=1; then :; fi", "deny"),
    ("if X+=1 make release DRY_RUN=1; then :; fi", "deny"),
    ("if a[0]=1 make release DRY_RUN=1; then :; fi", "deny"),
    ("if MAKEFLAGS=-e make release DRY_RUN=1; then :; fi", "deny"),
    ("if GIT_DIR=. make release DRY_RUN=1; then :; fi", "deny"),
    # an uncertain directory
    ("if cd api; then make -C .. release DRY_RUN=1; fi", "deny"),
    ("if X=1 cd api; then make -C .. release DRY_RUN=1; fi", "deny"),
    ("if :; then cd api; fi; make release DRY_RUN=1", "deny"),
    ("GIT_DIR=. cd api && make release DRY_RUN=1", "deny"),
    ("time GIT_DIR=. cd api; make release DRY_RUN=1", "deny"),
    # groups and functions stay uncertain
    ("{ X=1 make release DRY_RUN=1; }", "deny"),
    ("f() { X=1 make release DRY_RUN=1; }; f", "deny"),
    ("if :; then :; fi; (X=1 make release DRY_RUN=1)", "deny"),
    # an assignment that may not have run does not replace the earlier value
    ("DRY_RUN=0; if test -f x; then DRY_RUN=1; fi; make release DRY_RUN=1", "deny"),
    ("T=release; if test -f x; then T=build; fi; make $T", "deny"),
    ("C=(make release); C[2]=-s; \"${C[@]}\"", "deny"),
])
def test_unless_behind_a_keyword(command: str, expected: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == expected


@pytest.mark.parametrize("command", [
    "! cd .. && make release DRY_RUN=1", "! X=1 cd .. && make release DRY_RUN=1", "env cd .. && make release DRY_RUN=1",
    "env a.b=1 cd .. && make release DRY_RUN=1", "X=1 nohup cd .. && make release DRY_RUN=1",
])
def test_make_after_a_cd_that_does_not_move_the_shell_is_not_in_the_project_root(command: str, project: Path,
                                                                                 places: Places) -> None:
    assert decision(bash(command, project / "api", places)) == "deny"


def test_make_after_a_cd_behind_a_keyword_is_in_the_project_root(project: Path, places: Places) -> None:
    assert decision(bash("if X=1 cd .. && make release DRY_RUN=1; then :; fi", project / "api", places)) == "allow"


@pytest.mark.parametrize("form", [
    "if X=1 echo RAN; then :; fi", "! X=1 echo RAN", "{ X=1 echo RAN; }", "time X+=1 echo RAN", "a[0]=1 echo RAN",
    "env a.b=1 echo RAN", "env X+=1 echo RAN", "f() { X=1 echo RAN; }; f", "for i in 1; do X=1 echo RAN; done",
    "a[1 + 2]=1 echo RAN", "b=(0); a[b[0]]=1 echo RAN", "function f { X=1 echo RAN; }; f", "time { X=1 echo RAN; }",
    "time ! X=1 echo RAN", "echo $(if X=(1) echo RAN; then :; fi)", "coproc NAME { X=1 echo RAN >&2; }; wait",
])
def test_bash_runs_the_command_behind_the_prefix(form: str) -> None:
    result = subprocess.run(["bash", "-c", form], capture_output=True, text=True, timeout=60, check=False)
    assert "RAN" in result.stdout + result.stderr
