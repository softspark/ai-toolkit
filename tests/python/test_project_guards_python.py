# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project guard rules for `python -m module`: a value behind a script is no option of python.

Every test runs the real hook script like test_project_guards.py.
Run: npm run test:py
"""
from __future__ import annotations

from pathlib import Path

import pytest

from test_project_guards import Places, bash, decision, git, places, rule, write_rules  # noqa: F401


@pytest.fixture(scope="module")
def project(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("python")
    (root / ".claude").mkdir()
    git(root, "init", "-q")
    write_rules(root, rule(command="python* -m snapshots load"))
    return root


@pytest.mark.parametrize("command", [
    # a script, code or stdin comes first, so the values are its arguments
    "python3 tool.py $FILE", "python3 tool.py $A $B", "python3 ./tool.py $(cat names)", "python3.13 tool.py $FILE",
    "python3 -I -S tool.py $FILE", "python3 -W ignore tool.py $FILE", "python3 -Wignore -X dev tool.py $FILE",
    "python3 -c 'print(1)' $FILE", "python3 -Ic 'print(1)' $FILE", "python3 - $DIR $BASE <<'E'\nprint(1)\nE",
    "for f in $LIST; do python3 tool.py $f; done", "ls | xargs python3 tool.py", "docker exec app python3 /x.py $PWD/a",
    "for i in 1 2 3 4 5 6; do T=${T}x; python3 tool.py $T; done",
    # the script lies in a directory that is a value
    "python3 $TMPDIR/tool.py", "python3 ${TMPDIR}/tool.py $FILE", "python3 \"$DIR/tool.py\" $FILE",
    "python3 $(git rev-parse --show-toplevel)/tool.py $FILE", "python3 tools/$NAME.py $FILE",
    # another module
    "python3 -m snapshots list", "python3 -Im pytest tests",
])
def test_value_behind_a_script_is_no_module(command: str, project: Path, places: Places) -> None:  # noqa: F811
    result = bash(command, project, places)
    assert decision(result) == "allow", result.stderr


@pytest.mark.parametrize("command", [
    "python3 -m snapshots load", "python -m snapshots load x", "python3.13 -u -m snapshots load",
    "python3 -W ignore -m snapshots load", "python3 -X dev -I -m snapshots load --yes",
    "docker exec app python3 -m snapshots load", "docker exec $(docker ps -q) python3 -m snapshots load x",
    "ssh prod.example.net 'docker exec app python3 -m snapshots load x'", "cd /srv && python3 -m snapshots load",
    # the module written together with its option or behind other letters
    "python3 -msnapshots load", "python3 -Im snapshots load", "python3 -Bumsnapshots load",
    # a value where the module, its action or an option of python may stand
    "python3 $ARGS", "python3 $ARGS load", "python3 -m $MODULE load", "python3 -m snapshots $ACTION",
    "python3 -m snapshots \"$ACTION\"", "python3 $(cat arguments)", "python3 -u $ARGS tool.py", "python3 -W $ARGS tool.py",
    "python3 {-m,snapshots,load}", "echo snapshots load | xargs python3 -m", "cat words | xargs python3",
    "ARGS='-m snapshots load'; python3 $ARGS", "D='-m snapshots load x'; python3 $D/tool.py",
    "for i in 1 2 3 4 5 6; do T=${T}x; python3 $T tool.py; done",
    # a wrapper may pass the module on, and an option this list does not know may take the next word
    "python3 wrapper.py -m snapshots load", "python3 wrapper.py -m snapshots $ACTION", "python3 --new x -m snapshots load",
    "python3 -Z x.py $ARGS",
])
def test_module_that_a_rule_names_stays_denied(command: str, project: Path, places: Places) -> None:  # noqa: F811
    assert decision(bash(command, project, places)) == "deny"
