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
import time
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


@pytest.mark.parametrize("choices", [5, 6, 7, 12])
def test_no_combination_of_branches_goes_unchecked(choices: int, project: Path, places: Places) -> None:
    line = "; ".join(f"if test -f {name}; then {name}=1; fi" for name in map("v{}".format, range(choices)))
    command = f"A=x; if a; then A=make; fi; {line}; B=y; if b; then B=release; elif c; then B=z; fi; $A $B"
    result = bash(command, project, places)
    assert decision(result) == "deny"
    # Two options and three more come on top of the ones counted by `choices`.
    assert ("too many ways" in result.stderr) == (2 * 3 * 2 ** choices > 256)


@pytest.mark.parametrize(("choices", "is_checked"), [(8, True), (9, False)])
def test_a_line_may_run_in_256_ways_and_not_in_more(choices: int, is_checked: bool, project: Path,
                                                    places: Places) -> None:
    line = "; ".join(f"if test -f x; then v{number}=1; fi" for number in range(choices))
    result = bash(f"{line}; make build", project, places)
    assert decision(result) == ("allow" if is_checked else "deny")
    assert ("too many ways" in result.stderr) != is_checked


def test_the_last_of_256_ways_is_checked(project: Path, places: Places) -> None:
    line = "; ".join(f"if test -f x; then v{number}={letter}; fi" for number, letter in enumerate("reelease"))
    target = "".join(f"${{v{number}}}" for number in (0, 1, 3, 4, 5, 6, 7))
    result = bash(f"{line}; make {target}", project, places)
    assert decision(result) == "deny"
    assert "too many ways" not in result.stderr


@pytest.mark.parametrize(("line", "reason", "seconds"), [
    # 256 ways through a long script: the time budget of 3 seconds ends it
    ("\n".join([*(f"if a; then v{number}=1; fi" for number in range(8)), *["echo $v1 | grep x"] * 3000]),
     "took longer than", 6),
    # a long script as such: the shell part of the hook must not eat the time either
    ("\n".join(["echo $v1 | grep x"] * 100000 + ["make release"]), "", 8),
    # the number of ways is known before they are built
    ("for d in " + " ".join(f"d{number}" for number in range(20000)) + "; do cd $d; done", "too many ways", 3),
])
def test_a_costly_line_is_denied_in_time(line: str, reason: str, seconds: float, project: Path,
                                         places: Places) -> None:
    start = time.monotonic()
    result = bash(line, project, places)
    assert time.monotonic() - start < seconds
    assert decision(result) == "deny"
    assert reason in result.stderr


@pytest.mark.parametrize(("command", "expected"), [
    ("make release" + "\n" * 300_000, "deny"),
    ("make build" + "\n" * 300_000, "allow"),
    ("make build" + "\n" * 2_000_000, "deny"),
    ("make build # " + "x" * 1_000_000, "deny"),
])
def test_a_long_command_is_decided_in_time(command: str, expected: str, project: Path, places: Places) -> None:
    start = time.monotonic()
    result = bash(command, project, places)
    assert time.monotonic() - start < 6
    assert decision(result) == expected
    assert ("too long to check" in result.stderr) == (len(command) > 1_000_000)


def test_the_time_limit_needs_no_signals(project: Path) -> None:
    line = "\n".join([*(f"if a; then v{number}=1; fi" for number in range(8)), *["echo $v1 | grep x"] * 3000])
    payload = json.dumps({"cwd": str(project), "tool_name": "Bash", "tool_input": {"command": line}})
    script = (f"import runpy, signal, sys; signal.__dict__.pop('setitimer', None); sys.argv = ['guards', 'command']; "
              f"runpy.run_path({str(HOOKS / '_project-guards.py')!r}, run_name='__main__')")
    result = subprocess.run([sys.executable, "-c", script], input=payload, capture_output=True, text=True, timeout=20)
    assert result.returncode == 2
    assert "took longer than" in result.stderr


def test_a_large_array_with_an_unknown_index_is_not_copied(project: Path, places: Places) -> None:
    start = time.monotonic()
    result = bash("C=(" + "x " * 20000 + "); C[$i]=y; make build", project, places)
    assert decision(result) == "allow"
    assert time.monotonic() - start < 3


@pytest.mark.parametrize(("command", "expected"), [
    # nothing depends on the value
    ("T=a; for i in 1; do T=${T}x; done; make build", "allow"),
    ("T=re; for i in 1 2 3 4 5 6 7 8 9; do T=${T}x; done; make build", "allow"),
    ("T=re; for i in 1 2 3 4 5 6 7 8 9; do T=${T}x; done; echo $T", "allow"),
    ("T=a; U=build; for i in 1 2 3 4 5 6 7; do T=${T}x; done; make $U", "allow"),
    # the target or the program is the value
    ("T=re; for i in 1 2 3 4 5 6 7 8 9; do T=${T}x; done; make $T", "deny"),
    ("T=re; for i in 1 2 3 4 5 6 7 8 9; do T=${T}x; done; $T release", "deny"),
])
def test_a_value_built_in_a_loop_counts_only_where_it_is_used(command: str, expected: str, project: Path,
                                                              places: Places) -> None:
    assert decision(bash(command, project, places)) == expected


@pytest.mark.parametrize("command", [
    "C=(make); C[3]=release; C[1]=build; \"${C[@]}\"", "C=(make); C[4]=release; C[2]=build; \"${C[@]}\"",
    "C=([3]=release [1]=make); \"${C[@]}\"", "C=(make build); declare C[1]=release; \"${C[@]}\"",
    "C=(make x release); unset 'C[1]'; \"${C[@]}\"", "declare -a C=(-s release); make \"${C[@]}\"",
    "C=(build release); make ${C[1]}", "C=(build release); make ${C[2]}", "C=(build release); make ${C[-1]}",
    "i=1; C=(build release); make ${C[$i]}", "T=build; unset T; make ${T:-release}",
    "T=release; T=build unset T; make $T",
    "T=$X; make ${T:-release}", "T=$X; ${T:-make} release",
    "C[1]=release; T=${C[1]}; make $T", "C[1]=xrelease; T=${C[1]#x}; make $T",
    "C[1]=DRY_RUN=0; make release DRY_RUN=1 ${C[1]}", "C[1]=prod.secrets; tee ${C[1]}", "C[1]=x; eval \"${C[1]}\"",
    "C[1]=x; bash -c \"echo ${C[1]}\"", "C[1]=x; cd ${C[1]}; make build", "C[1]=main; git push origin ${C[1]}",
    "C[1]=push; git ${C[1]} origin main", "C[1]='DELETE FROM t'; psql -c \"${C[1]}\"",
])
def test_an_unknown_array_element_may_be_what_a_rule_names(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == "deny"


@pytest.mark.parametrize("command", [
    # unquoted, one such word may become several: part of an option, or an option's value and more
    "C[1]='s release'; make -${C[1]}", "C[1]='Makefile release'; make -f ${C[1]}", "C[1]='4 release'; make -j ${C[1]}",
    "C[1]='x origin main'; git push -o ${C[1]}", "C[1]='a.b=c push'; git -c ${C[1]} origin main",
    "C[1]='f prod.secrets'; rm -${C[1]}", "C[1]='x prod.secrets'; sort -o ${C[1]}",
    # the same in front of the program another one starts
    "C[1]='1 make release'; env X=${C[1]}", "C[1]='root make release'; sudo -u ${C[1]}",
    "C[1]='5 make release'; timeout ${C[1]}", "C[1]='make release'; nohup ${C[1]}",
    "C[1]='1 make release'; echo x | xargs -n ${C[1]}", "C[1]='. -exec make release {} +'; find ${C[1]}",
    "C[1]='box make release'; ssh ${C[1]}", "C[1]='app make release'; docker exec ${C[1]}",
    "C[1]='-x deploy/ship.sh'; bash ${C[1]}", "C[1]='x make release'; uv run --with ${C[1]}",
    "C[1]='make release'; \"${C[1]}\"",
    # a name that is an array stays one
    "C[1]=release; C=build; make ${C[1]}", "C=(x release); C=build; make ${C[1]}", "C=(make); C+=release; \"${C[@]}\"",
    "C=(x release); for C in build; do make ${C[1]}; done", "C=(x release); export C=build; make ${C[1]}",
    # octal in bash
    "C=(a b c d e f g h release build clean); make ${C[010]}",
    "C[1]='T=release'; T=build; export ${C[1]}; make $T",
])
def test_an_unknown_word_may_stand_for_several(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == "deny"


@pytest.mark.parametrize("command", [
    "C=(make build); \"${C[@]}\"", "C[1]=release; echo ${C[1]}", "C[1]=release; make build",
    "C[1]=x; git commit -m \"${C[1]}\"", "C=(build release); make ${C[0]}", "C[1]=x; git fetch ${C[1]}",
    "typeset -A C; C[t]=release; ls ${C[t]}", "C[1]=x; sudo -u root ls ${C[1]}", "C[1]=x; git log ${C[1]}",
    "C[1]=x; docker build -t ${C[1]} .", "C=(a b); C=(make build); \"${C[@]}\"", "T=release; T=build; make ${T}",
])
def test_an_unknown_array_element_elsewhere_stays_free(command: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == "allow"


@pytest.mark.parametrize(("command", "expected"), [
    # every state a chain may stop in
    ("T=build; true && T=release && false && T=build; make $T", "deny"),
    ("T=build; true && T=release && test -f x || make $T", "deny"),
    ("T=release; test -f x && T=build || T=clean; make $T", "allow"),
    ("T=release; test -f x && T=build || make $T", "deny"),
    ("T=release; T=$(false) || make release", "deny"),
    # zsh puts only the last part of a chain in the background
    ("T=build; T=release && true & make $T", "deny"),
    ("T=build; false || T=release && true & make $T", "deny"),
    ("T=build; true && T=release & make $T", "allow"),
    # a target handed on in later passes of a loop
    ("T=a; for i in 1 2 3 4 5 6; do make $T; case $T in a) T=b;; b) T=c;; c) T=d;; d) T=e;; e) T=release;; esac; done",
     "deny"),
    # `*` always matches, other patterns may not
    ("T=release; case x in *) T=build;; esac; make $T", "allow"),
    ("T=release; case $x in a) T=clean;; (b|*) T=build;; esac; make $T", "allow"),
    ("T=release; case $x in a*) T=build;; esac; make $T", "deny"),
    ("T=release; case $x in '*') T=build;; esac; make $T", "deny"),
    ("T=release; case x in \"a * b\") T=build;; esac; make $T", "deny"),
    ("T=release; case x in a\\ *) T=build;; esac; make $T", "deny"),
    ("T=release; case x in b(a|*)) T=build;; esac; make $T", "deny"),
    ("T=release; case x in a | * ) T=build;; esac; make $T", "allow"),
    ("T=build; case $x in a) T=release;; *) T=clean;; esac; make $T", "deny"),
    # an array element, in bash (from 0) and in zsh (from 1), and with an index only the shell knows
    ("C=(make rel); C[1]+=ease; \"${C[@]}\"", "deny"),
    ("C=(make rel); C[2]+=ease; \"${C[@]}\"", "deny"),
    ("i=1; C=(make build); C[$i]=release; \"${C[@]}\"", "deny"),
    ("C=(make build); C[-1]=release; \"${C[@]}\"", "deny"),
    ("typeset -A C; C[t]=release; make \"${C[@]}\"", "deny"),
    ("C=(make build); C[1]=clean; \"${C[@]}\"", "deny"),
    ("T=release; T=build <missing; make $T", "deny"),
    ("T=release; { T=build; } <missing; make $T", "deny"),
    ("T=release; { T=build; }; ls <missing; make $T", "allow"),
    # sh reads commands where bash and zsh read an index
    ("sh -c 'foo[; make release; echo ]=x'", "deny"),
    ("foo[; make release; echo ]=x", "deny"),
    ("foo[1&make release]=x", "deny"),
    ("foo[1 + 2]=x make build", "allow"),
    # the `)` of a word does not end the substitution around it
    ("echo $(env C=(make build); if a; then b; fi; make release)", "deny"),
    ("coproc env C=(make build); T=release; make $T", "deny"),
    ("T=release; T=build declare -a C=(x); make $T", "deny"),
    # commands, not arithmetic, because of the `)` inside
    ("echo $((make release; echo $(case x in x) echo;; esac) ))", "deny"),
    ("echo $((make release | cat `echo \")\"`))", "deny"),
    ("echo $(( $(wc -l < x) + (1 + 2) * $(( 3 - 1 )) )); make build", "allow"),
    ("for ((i=0; i<$(wc -l < x); i++)); do make build; done", "allow"),
])
def test_every_outcome_is_checked(command: str, expected: str, project: Path, places: Places) -> None:
    assert decision(bash(command, project, places)) == expected


@pytest.mark.parametrize(("command", "expected"), [
    ("false && cd {other}; git commit -m x", "ask"),
    ("test -d x && cd {other}\ngit commit -m x", "ask"),
    ("! cd {other} && git commit -m x", "ask"),
    ("cd {other} || git commit -m x", "ask"),
    ("cd {other} || true; git commit -m x", "ask"),
    # the loop leaves too many directories open to follow
    ("for d in {other} {main}; do cd $d; git commit -m x; done", "deny"),
    ("for d in {other} {main}; do (cd $d; git commit -m x); done", "ask"),
    ("cd {other}; cd {main} && true & git commit -m x", "ask"),
    # runs only in the other one, but what `!` leaves behind is not followed through `if`
    ("if ! cd {other}; then exit 1; fi; git commit -m x", "ask"),
    # these run git only in the other repository
    ("test -d x && cd {other} && git commit -m x", "allow"),
    ("cd {other} || exit 1; git commit -m x", "allow"),
    ("cd {other} || { echo no; exit 1; }; git commit -m x", "allow"),
    ("cd {other} && ls; git commit -m x", "allow"),
    ("cd {other}\ngit add .\ngit commit -m x", "allow"),
    ("ls; cd {other} && git commit -m x", "allow"),
    ("ls; cd {other} || exit 1; git commit -m x", "allow"),
    ("cd {other} <missing && git commit -m x", "allow"),
    # a redirection that fails keeps the command or block in front of it from running
    ("cd {other} <missing; git commit -m x", "ask"),
    ("cd {other} >&9; git commit -m x", "ask"),
    ("eval 'cd {other}' <missing; git commit -m x", "ask"),
    ("{ cd {other}; } <missing; git commit -m x", "ask"),
    ("if true; then cd {other}; else cd {other}; fi <missing; git commit -m x", "ask"),
    # a `cd` that may fail leaves both directories open, whatever follows it
    ("cd {other} && true || git commit -m x", "ask"),
    ("cd {other} && true || true; ls; git commit -m x", "ask"),
    ("cd {other} . && ls; git commit -m x", "ask"),
    ("cd {other} .; git commit -m x", "ask"),
    ("cd -x {other}; git commit -m x", "ask"),
    ("rmdir {other}; cd {other} && ls; git commit -m x", "ask"),
    ("ls; cd {other}; git commit -m x", "ask"),
    ("ls; if cd {other} && ls; then ls; fi; git commit -m x", "ask"),
    # `exit` leaves only its own shell
    ("true && cd {other} || (exit 1); git commit -m x", "ask"),
    ("true && cd {other} || exit 1 | cat; git commit -m x", "ask"),
])
def test_both_directories_count_when_a_cd_may_not_have_run(command: str, expected: str, places: Places) -> None:
    command = command.replace("{other}", str(places.other)).replace("{main}", str(places.main))
    assert decision(bash(command, places.main, places)) == expected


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
