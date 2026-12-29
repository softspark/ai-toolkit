# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules: an argument the guard cannot resolve may be the one a rule names.

Every decision test runs the real hook script like test_project_guards.py.
Run: npm run test:py
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_project_guards import HOOKS, Places, bash, decision, git, places, rule, write_rules  # noqa: F401

sys.path.insert(0, str(HOOKS))
import _guard_shell  # noqa: E402
from _guard_args import xargs_words  # noqa: E402


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A repository on branch `feat`, so a branch rule matches only when the command names `main`."""
    root = tmp_path_factory.mktemp("unresolved")
    (root / ".claude").mkdir()
    (root / "api").mkdir()
    git(root, "init", "-q", "-b", "feat")
    git(root, "commit", "-q", "--allow-empty", "-m", "init")
    rules = [rule(command="make release", unless={"DRY_RUN": "1"}), rule(command="make image-*"),
             rule(command="git push", branch="main"), rule(command="git stash drop"),
             rule(command="docker compose down"), rule(command="deploy/ship.sh prod"),
             rule(command="psql", sql="write"), rule(command="tool", contains="--force"), rule(path="api/*.secrets")]
    found = [{**json.loads(text)["rules"][0], "id": f"r{number}"} for number, text in enumerate(rules)]
    write_rules(root, json.dumps({"version": 1, "rules": found}))
    return root


def decided(command: str, project: Path, places: Places) -> str:  # noqa: F811
    return decision(bash(command, project, places))


@pytest.mark.parametrize("command", [
    # function parameters
    "f() { make $1; }; f release", "f() { make \"$1\"; }; f release", "f() { make \"$@\"; }; f release",
    "f() { make $*; }; f release", "f() { make ${1:-build}; }; f release", "function f { make $1; }; f release",
    "f() { git push \"$@\"; }; f origin main", "set -- release; make $1",
    # variables: never set here, set after the function, changed by a form that is not followed
    "make $TARGET", "make \"$TARGET\"", "make ${TARGET}", "make ${TARGET:-build}", "make \"${TARGETS[@]}\"",
    "f() { make $T; }; T=release; f", "read T <<< release; make $T", "T=xelease; make ${T/x/r}",
    "T=xrelease; make ${T:1}", "N=release; T=N; make ${!T}", "T=$OTHER; make $T", "T=$OTHER; make ${T#x}",
    "export T=$OTHER; make \"$T\"", "for t in $LIST; do make $t; done", "T=release; make $=T",
    # command substitutions
    "make $(cat target.txt)", "make \"$(cat target.txt)\"", "make `cat target.txt`", "make \"`cat target.txt`\"",
    "make $(git describe)", "make $(<target.txt)", "T=$(next-target); make $T",
    # brace lists
    "make {build,release}", "make {release,}", "make re{lease,build}", "make {a,{b,release}}", "make {\"build\",release}",
    "for t in {build,release}; do make $t; done", "make rel{e..e}ase", "git push origin {feat,main}",
    # inside a word, and as a value that may be several words
    "make re\"$REST\"", "make ${A}lease", "make -j$JOBS build", "make VERSION=$V build", "make -C $DIR build",
    # behind wrappers and in nested shells
    "sudo make $T", "env X=1 make $T", "bash -c \"make $T\"", "bash -c 'make $T'", "eval \"make $T\"",
    "echo $T | xargs make", "ssh box \"make $T\"", "docker compose exec app make $T", "if make $T; then :; fi",
    "bash -c \"make ${T:-build}\"", "cat <<EOF | bash\nmake $T\nEOF",
    # the subcommand itself, other programs, conditions
    "git stash $ACTION", "git $COMMAND", "docker compose $ACTION", "docker $COMMAND", "deploy/ship.sh $TARGET",
    "make \"image-$NAME\"", "make \"$NAME\"", "git push $ARGS", "git push origin ${B/x/m}", "psql $ARGS",
    "tool \"$OPTION\"", "tool --mode=$MODE",
])
def test_an_unresolved_argument_may_be_what_a_rule_names(command: str, project: Path,
                                                         places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "deny"


@pytest.mark.parametrize(("command", "expected"), [
    ("git $COMMAND", "deny"), ("f() { git \"$@\"; }; f push origin main", "deny"), ("git \"$COMMAND\" origin", "deny"),
    ("git push -q \"$REMOTE\"", "allow"), ("git push", "allow"), ("git log \"$REF\"", "allow"),
])
def test_an_unresolved_subcommand_may_push_any_branch(command: str, expected: str, tmp_path: Path,
                                                      places: Places) -> None:  # noqa: F811
    (tmp_path / ".claude").mkdir()
    git(tmp_path, "init", "-q", "-b", "feat")
    write_rules(tmp_path, rule(command="git push", branch="main"))
    assert decided(command, tmp_path, places) == expected


@pytest.mark.parametrize("command", [
    # quotes that keep the shell from expanding
    "make '$T'", "make '$(cat target.txt)'", "make '`cat target.txt`'", "make '{build,release}'",
    "make \"{build,release}\"", "make \\$T", "make \\{build,release\\}", "f() { make '$1'; }; f release",
    "git stash '$ACTION'", "tool '$OPTION'",
    # braces that are no list, and ranges, which give numbers or letters only
    "make {}", "make {build}", "make {build,release", "make a}b,c{", "make {1..3}", "for i in {1..3}; do make $i; done", "make {a..c}", "make x{1..3}",
    # numbers only
    "make $?", "make $#", "make ${#T}", "make $$", "make $((1 + N))",
])
def test_text_the_shell_does_not_expand_stays_free(command: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "allow"


@pytest.mark.parametrize(("command", "expected"), [
    ("T=build; make $T", "allow"), ("T=release; make $T", "deny"), ("T=build; make \"$T\" -j4", "allow"),
    ("T=build && make ${T}", "allow"), ("export T=build; make $T", "allow"), ("T=build; make ${T:-release}", "allow"),
    ("T=; make ${T:-build}", "allow"), ("T=; make ${T:-release}", "deny"), ("T=build.txt; make ${T%.txt}", "allow"),
    ("A=(lint build); make \"${A[@]}\"", "allow"), ("A=(lint release); make \"${A[@]}\"", "deny"),
    ("for t in lint build; do make $t; done", "allow"), ("for t in lint release; do make $t; done", "deny"),
    ("make $(echo build)", "allow"), ("make `echo build`", "allow"), ("make $(echo release)", "deny"),
    ("bash -c 'make $1' _ build", "allow"), ("bash -c 'make $1' _ release", "deny"),
    ("make -C $PWD build", "allow"), ("T=$OTHER; T=build; make $T", "allow"),
])
def test_a_value_set_earlier_in_the_line_is_still_resolved(command: str, expected: str, project: Path,
                                                           places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == expected


@pytest.mark.parametrize("command", [
    # other programs and other subcommands
    "echo $T", "ls {a,b}", "npm run $T", "git log $REF", "git add {a,b}", "git commit -m \"$MESSAGE\"",
    "docker compose exec app $COMMAND", "docker run $IMAGE", "docker build {a,b}", "deploy/other.sh $T", "cd $D && make build",
    # a quoted value is one word, and this one cannot be the word of the rule
    "make VERSION=\"$V\" build", "make build VERSION=\"$(git describe)\"", "make -C \"$DIR\" build", "make -j\"$(nproc)\" build",
    "make \"qa-$NAME\"", "git push origin \"feat/$TICKET\"", "git push \"$REMOTE\" feat",
    "git push origin \"$(git branch --show-current)\"", "deploy/ship.sh \"test-$N\"",
    # the default of an unset name is still what other checks see
    "cat ${F:-notes.txt}", "psql \"$DATABASE\" -c 'SELECT 1'",
])
def test_an_unresolved_value_elsewhere_stays_free(command: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "allow"


@pytest.mark.parametrize(("command", "expected"), [
    ("make release DRY_RUN=1", "allow"), ("make build DRY_RUN=1", "allow"), ("make release", "deny"),
    ("make release DRY_RUN=1 VERSION=\"$V\"", "deny"), ("make release DRY_RUN=$D", "deny"), ("make $T DRY_RUN=1", "deny"),
    ("make build DRY_RUN=1 VERSION=\"$V\"", "allow"), ("make release DRY_RUN=1; make $T", "deny"),
    ("D=$X; make release DRY_RUN=1", "allow"), ("echo $X {a,b} && make release DRY_RUN=1", "allow"),
])
def test_unless_needs_every_word_written_out(command: str, expected: str, project: Path,
                                             places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == expected


@pytest.mark.parametrize("command", [
    "cat > ${F:-api/a.secrets}", "cd ${D:-api} && touch a.secrets", "touch \"api/$NAME.secrets\"", "${M:-make} release",
    "bash -c \"${C:-make release}\"", "bash -c \"${C:-X=1 make release}\"", "git ${G:-stash} drop",
    "echo ${C:-make release} | sh", "tee < x ${F:-api/a.secrets}",
])
def test_a_default_value_is_still_checked(command: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "deny"


# -- values that depend on what the name held before --------------------------------

@pytest.mark.parametrize(("command", "expected"), [
    # adding to a name this line did not set
    ("T+=lease; make \"$T\"", "deny"), ("export T+=lease; make \"$T\"", "deny"), ("C+=(build); make \"${C[@]}\"", "deny"),
    ("T=re; T+=lease; make $T", "deny"), ("T=re; export T+=lease; make $T", "deny"), ("T=bu; T+=ild; make $T", "allow"),
    ("T=bu; export T+=ild; make $T", "allow"), ("T=; T+=build; make $T", "allow"), ("C=(lint); C+=(build); make \"${C[@]}\"", "allow"),
    # a condition on one: any of both results
    ("make \"re${T:+build}lease\"", "deny"), ("make \"re${T+build}lease\"", "deny"), ("make \"${T:-build}\"", "deny"),
    ("make \"${T-build}\"", "deny"), ("make \"${T:=build}\"", "deny"), ("make \"${T=build}\"", "deny"), ("make \"${T:?no}\"", "deny"),
    ("make \"${T?no}\"", "deny"), ("T=$U; make \"re${T:+build}lease\"", "deny"), ("T=$U; make \"${T:-build}\"", "deny"),
    # on a known one the result is known
    ("T=x; make \"re${T:+build}lease\"", "allow"), ("T=; make \"re${T:+build}lease\"", "deny"), ("T=; make \"${T:-build}\"", "allow"),
    ("T=; make \"x${T+build}\"", "allow"), ("T=$U; make \"re${T+x}lease\"", "allow"), ("T=build; make \"${T:?no}\"", "allow"),
    ("T=; : ${T:=release}; make $T", "deny"), ("T=; : ${T:=build}; make $T", "allow"), ("T=build; : ${T:=release}; make $T", "allow"),
])
def test_what_a_name_held_before_counts(command: str, expected: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == expected


# -- a name that is set but empty ------------------------------------------------------

# What make gets for the words behind it, in every shell that says so.
EMPTY_NAME = [
    ("T=; make \"${T+release}\"", "deny"), ("T=; make \"${T-release}\"", "allow"), ("T=; make \"${T?no}\"", "allow"),
    ("T=; make \"${T=release}\"", "allow"), ("T=; make \"${T:+release}\"", "allow"), ("T=; make \"${T:-release}\"", "deny"),
    ("T=; make \"${T:=release}\"", "deny"), ("export T=; make \"${T+release}\"", "deny"),
    ("T=; : ${T=release}; make $T", "allow"), ("T=; : ${T:=release}; make $T", "deny"),
    ("T=; : ${T=1}; make release DRY_RUN=\"$T\"", "deny"), ("T=; : ${T=1}; make release DRY_RUN=${T}", "deny"),
    ("T=; make release DRY_RUN=\"${T=1}\"", "deny"), ("T=; make release DRY_RUN=\"${T-1}\"", "deny"),
    ("bash -c 'make \"${1+release}\"' _ ''", "deny"), ("bash -c 'make \"${1-release}\"' _ ''", "allow"),
    # an array without elements is not set in bash and set in zsh
    ("C=(); make \"${C+release}\"", "deny"), ("C=(); make \"${C-release}\"", "deny"), ("C=(); make \"${C=release}\"", "deny"),
    ("C=(); make \"${C+x}release\"", "deny"), ("C=(); : ${C=release}; make \"$C\"", "deny"), ("C=(); make \"${C-build}\"", "allow"),
    ("C=(''); make \"${C-release}\"", "allow"),
]


@pytest.mark.parametrize(("command", "expected"), EMPTY_NAME)
def test_a_name_set_to_nothing_is_still_set(command: str, expected: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == expected


@pytest.mark.parametrize(("command", "expected"), EMPTY_NAME)
def test_the_shells_agree_on_a_name_set_to_nothing(command: str, expected: str, tmp_path: Path) -> None:
    make = tmp_path / "make"
    make.write_text("#!/bin/sh\nfor word; do [ \"$word\" = release ] && echo broken; done; exit 0\n")
    make.chmod(0o755)
    ran = "".join(subprocess.run([shell, "-c", command], capture_output=True, text=True, check=True, timeout=10,
                                 env={"PATH": f"{tmp_path}:/usr/bin:/bin"}).stdout
                  for shell in ("bash", "zsh") if shutil.which(shell))
    if "C=()" not in command or shutil.which("zsh"):
        assert ("deny" if "broken" in ran else "allow") == expected


# -- quotes around a value hold only until the text is read again --------------------

@pytest.mark.parametrize("command", [
    "eval \"make VERSION=\\\"$V\\\" build\"", "eval \"make VERSION='$V' build\"", "sh -c \"make VERSION='$V' build\"",
    "bash -c \"make VERSION=\\\"$V\\\" build\"", "ssh box \"make VERSION='$V' build\"", "trap \"make V='$V' build\" EXIT",
    "env -S \"make V='$V' build\"", "su -c \"make V='$V' build\"", "echo \"make V='$V' build\" | bash",
    "bash <<< \"make V='$V' build\"", "bash <<EOF\nmake V=\"$V\" build\nEOF", "echo \"V=$V\" | xargs make build",
    "bash -c \"bash -c \\\"make V='$V' build\\\"\"",
])
def test_quotes_do_not_hold_in_text_a_shell_reads_again(command: str, project: Path,
                                                        places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "deny"


@pytest.mark.parametrize("command", [
    "bash -c 'make VERSION=\"$V\" build'", "bash -c 'make VERSION=\"$1\" build' _ \"$V\"", "eval 'make VERSION=\"$V\" build'",
    "bash <<'EOF'\nmake V=\"$V\" build\nEOF", "V=1.2; eval \"make VERSION='$V' build\"", "bash -c \"cd '$DIR' && ls\"",
])
def test_a_value_that_only_the_inner_shell_fills_in_stays_one_word(command: str, project: Path,
                                                                   places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == "allow"


# -- xargs reads quotes of its own and gets text from anywhere --------------------------

@pytest.mark.parametrize(("command", "expected"), [
    # quotes and backslashes that xargs removes
    ("echo \"'release'\" | xargs make", "deny"), ("echo '\"release\"' | xargs make", "deny"), ("echo \"re'lea'se\" | xargs make", "deny"),
    ("echo 're\\lease' | xargs make", "deny"), ("xargs make <<< \"'release'\"", "deny"), ("echo \"it's\" | xargs make", "deny"),
    ("echo \"'build' lint\" | xargs make", "allow"), ("echo \"'x release'\" | xargs make", "allow"),
    ("echo build | xargs make", "allow"), ("echo release | xargs make", "deny"),
    # separators other than blanks
    ("printf 'lint,release' | xargs -d, make", "deny"), ("printf 'lint\\0release' | xargs -0 make", "deny"),
    ("xargs -a targets make", "deny"), ("xargs --arg-file=targets make", "deny"),
    # text the guard does not know
    ("printenv T | xargs make", "deny"), ("cat targets | xargs make", "deny"), ("xargs make < targets", "deny"),
    ("cat targets | xargs -n1 make -j4", "deny"), ("git diff --name-only | xargs git stash", "deny"),
    ("cat names | xargs git push origin", "deny"), ("cat args | xargs -r tool", "deny"),
    ("cat names | xargs git log", "allow"), ("git ls-files | xargs grep release", "allow"), ("cat names | xargs docker inspect", "allow"),
    ("f() { xargs make; }; echo release | f", "deny"), ("echo release | if :; then xargs make; fi", "deny"),
    # a place for each line
    ("echo release | xargs -I{} make {}", "deny"), ("echo build | xargs -I{} make {}", "allow"), ("echo lease | xargs -I% make re%", "deny"),
    ("printf 'build\\nrelease' | xargs -I{} make {}", "deny"), ("echo build | xargs -0I {} make {}", "deny"),
    ("echo release | xargs -i make {}", "deny"), ("echo release | xargs --replace make {}", "deny"), ("echo release | xargs -J % make %", "deny"),
    ("echo release | xargs -I{} sh -c 'make {}'", "deny"), ("echo build | xargs -I{} sh -c 'make {}'", "allow"),
    ("cat targets | xargs -I{} make {}", "deny"), ("cat targets | xargs -I{} sh -c 'make {}'", "deny"),
    ("cat targets | xargs -I{} sh -c 'make \"$1\"' _ {}", "deny"), ("cat targets | xargs sh -c 'make \"$@\"' _", "deny"),
    ("cat names | xargs -I{} make \"qa-{}\"", "allow"), ("cat names | xargs -I{} git log {}", "allow"),
    ("cat names | xargs -I{} git push origin {}", "deny"), ("cat names | xargs -I{} git push origin feat/{}", "allow"),
    ("echo release | xargs --max-chars 99 make", "deny"),
])
def test_what_xargs_adds_may_be_what_a_rule_names(command: str, expected: str, project: Path,
                                                  places: Places) -> None:  # noqa: F811
    assert decided(command, project, places) == expected


@pytest.mark.parametrize("text", ["'release'", "\"release\"", "re'lea'se", "'a b' \"c\" d", "V='1 x'y", " a\tb\n\nc ", "'' a", "it's", "'a\nb'"])
def test_words_are_split_like_xargs_does(text: str) -> None:
    result = subprocess.run(["xargs", "sh", "-c", "printf '<%s>' \"$@\"", "_"], input=text, capture_output=True, text=True,
                            check=False, timeout=10)
    words = xargs_words(text)
    assert (words is None) if result.returncode else ("".join(f"<{word}>" for word in words or []) == result.stdout)


# -- ranges ----------------------------------------------------------------------------

@pytest.mark.parametrize("line", [
    "{a..c}", "{c..a}", "x{1..3}y", "{3..1}", "{08..11}", "{1..010}", "{A..C}", "V={1..2}", "{5..5}",
])
@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_a_small_range_is_written_out_like_the_shell_does(shell: str, line: str) -> None:
    if shutil.which(shell) is None:
        pytest.skip(f"{shell} is not installed")
    result = subprocess.run([shell, "-c", f"echo {line}"], capture_output=True, text=True, check=True, timeout=10)
    assert _guard_shell.range_words(line) == result.stdout.split()


@pytest.mark.parametrize(("command", "expected"), [
    ("make {a..c}", "deny"), ("make {c..a}", "deny"), ("for t in {a..c}; do make $t; done", "deny"), ("make {d..f}", "allow"),
    ("make {1..100}", "allow"), ("make {1..101}", "deny"), ("make {a..e..2}", "deny"), ("make {1..$N}", "deny"),
    ("make {A..z}", "deny"), ("make \"{a..c}\"", "allow"),
])
def test_a_range_may_name_a_target(command: str, expected: str, tmp_path: Path, places: Places) -> None:  # noqa: F811
    (tmp_path / ".claude").mkdir()
    write_rules(tmp_path, rule(command="make b"))
    assert decided(command, tmp_path, places) == expected


# -- GIT_DIR names the repository, not the directory -------------------------------------

@pytest.mark.parametrize(("command", "expected"), [
    ("cd {root} && GIT_DIR=/tmp make release", "deny"), ("cd {root} && GIT_DIR=/tmp bash -c 'make release'", "deny"),
    ("cd {root} && GIT_DIR=/tmp make build", "allow"), ("cd {root} && GIT_DIR=/tmp tee api/a.secrets", "deny"),
    ("cd {root}/api && GIT_DIR=.. make release DRY_RUN=1", "deny"), ("cd {root} && git --git-dir=.git rm api/a.secrets", "deny"),
    ("cd {root} && GIT_DIR=.git git rm api/a.secrets", "deny"), ("cd {root} && GIT_DIR=.git git push origin main", "deny"),
    ("GIT_DIR={root}/.git git push origin main", "deny"), ("GIT_DIR={root}/.git git push origin feat", "allow"),
    ("GIT_DIR={root}/.git git -C /tmp push origin main", "deny"), ("env GIT_DIR={root}/.git git push origin main", "deny"),
])
def test_git_dir_moves_only_git(command: str, expected: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decided(command.replace("{root}", str(project)), places.home, places) == expected


@pytest.mark.parametrize(("command", "expected"), [
    ("GIT_DIR=.git git -C {root} push origin main", "deny"), ("git --git-dir=.git -C {root} push origin main", "deny"),
    ("git -C {root} --git-dir .git push origin main", "deny"), ("env GIT_DIR=.git git -C {root} push origin main", "deny"),
    ("GIT_DIR=../.git git -C {root}/api push origin main", "deny"), ("GIT_DIR=.git bash -c 'git -C {root} push origin main'", "deny"),
    ("GIT_DIR=.git bash -c 'cd {root} && git push origin main'", "deny"), ("GIT_DIR=.git git -C {root} -c alias.p=push p origin main", "deny"),
    ("GIT_DIR=.git git -C {root} -c alias.p='!git push' p origin main", "deny"),
    ("GIT_DIR=.git git -C {root} push origin feat", "allow"), ("GIT_DIR={other}/.git git -C {root} push origin main", "allow"),
    ("cd {root} && GIT_DIR=.git git -C {other} push origin main", "allow"), ("GIT_DIR=$G git -C {root} push origin main", "deny"),
])
def test_a_relative_git_dir_starts_where_git_was_sent(command: str, expected: str, project: Path, places: Places,  # noqa: F811
                                                      tmp_path: Path) -> None:
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q", "-b", "main")
    line = command.replace("{root}", str(project)).replace("{other}", str(other))
    assert decided(line, other, places) == expected


def test_git_takes_a_relative_git_dir_from_the_directory_of_c(tmp_path: Path) -> None:
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
        git(tmp_path / name, "init", "-q", "-b", name)
    for line in ("GIT_DIR=.git git -C ../two", "git --git-dir=.git -C ../two"):
        result = subprocess.run(["bash", "-c", f"{line} symbolic-ref --short HEAD"], cwd=tmp_path / "one", capture_output=True,
                                text=True, check=True, timeout=10)
        assert result.stdout.strip() == "two"


def test_many_commands_behind_an_open_branch_are_checked_in_time(project: Path, places: Places) -> None:  # noqa: F811
    """A check that takes longer than the limit is a refusal."""
    lines = "\n".join(f"echo {number}" for number in range(20_000))
    assert decided(f"if test -f x; then T=1; fi\n{lines}", project, places) == "allow"


@pytest.mark.parametrize(("line", "expected"), [
    ("f() { echo $1; }; f release", "release"), ("echo {build,release}", "build release"),
    ("echo '{build,release}' '$1'", "{build,release} $1"), ("echo {build} {1..3}", "{build} 1 2 3"),
    ("V='1 release'; echo x$V", "x1 release"), ("V='1 release'; printf '[%s]' x\"$V\"", "[x1 release]"),
    ("echo {\"build\",release} \"{a,b}\"", "build release {a,b}"),
])
def test_bash_expands_what_the_guard_calls_unresolved(line: str, expected: str) -> None:
    result = subprocess.run(["bash", "-c", line], capture_output=True, text=True, check=True, timeout=10)
    assert result.stdout.strip() == expected
