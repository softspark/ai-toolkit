# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Project settings in .ai-toolkit/config.json: validation, precedence, version pin.

Run: npm run test:py (pytest, config in pytest.ini).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import project_settings as ps  # noqa: E402

REASON = "Generated form classes stay in one file."


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for setting in ps.SETTINGS.values():
        if setting.env:
            monkeypatch.delenv(setting.env, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


def write_config(root: Path, data: object) -> Path:
    path = root / ps.CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def load(root: Path, settings: dict[str, Any] | None = None, **top: Any) -> ps.ProjectSettings:
    write_config(root, {"version": 1, "settings": settings or {}, **top})
    return ps.load_project_settings(root)


def test_without_a_file_every_value_is_the_default(tmp_path: Path) -> None:
    project = ps.load_project_settings(tmp_path)
    assert project.path is None and not project.errors and not project.pin_error()
    assert project.project_value("files.maxLines") == 1000
    for key, setting in ps.SETTINGS.items():
        found = project.effective(key, {})
        assert (found.value, found.source, found.is_looser) == (setting.default, "default", False)


@pytest.mark.parametrize("key", ps.SETTINGS)
def test_every_default_passes_its_own_validation(key: str) -> None:
    assert ps._value_errors(key, ps.SETTINGS[key].default) == []


def test_project_beats_default_and_environment_beats_project(tmp_path: Path) -> None:
    project = load(tmp_path, {"loopGuard.window": 8})
    assert project.effective("loopGuard.window", {}).source == "project"
    found = project.effective("loopGuard.window", {"AI_TOOLKIT_LOOP_WINDOW": "9"})
    assert (found.value, found.source) == (9, "environment")


def test_invalid_environment_value_is_ignored(tmp_path: Path) -> None:
    found = load(tmp_path).effective("loopGuard.window", {"AI_TOOLKIT_LOOP_WINDOW": "many"})
    assert (found.value, found.source) == (6, "default")


@pytest.mark.parametrize(("settings", "expected"), [
    ({"files.maxLine": 10}, "did you mean 'files.maxLines'"),
    ({"files.maxLines": 0}, "whole number from 1"),
    ({"files.maxLines": True}, "whole number"),
    ({"files.maxLines": "700"}, "whole number"),
    ({"gates.ruff.mode": "none"}, "must be one of: off, warn, block"),
    ({"gates.ruff.mode": ["off"]}, "must be one of"),
    ({"phpstan.memory": "2G; id"}, "memory limit"),
    ({"files.exclude": ["../other/*"]}, "relative to the project"),
    ({"files.exclude": "src/*"}, "list of patterns"),
    ({"files.perPath": {"/etc/a.py": 10}}, "relative to the project"),
    ({"files.perPath": {"a.py": -1}}, "number of lines"),
    ({"loopGuard.window": 2}, "must not exceed"),
])
def test_invalid_settings_are_named_and_change_nothing(
        tmp_path: Path, settings: dict[str, Any], expected: str) -> None:
    project = load(tmp_path, settings)
    assert any(expected in error for error in project.errors), project.errors
    assert project.values == {}


@pytest.mark.parametrize("key", [
    "guards.enabled", "guard-path", "constitution", "security.audit", "gates.security.mode",
    "gates.secretColumns.mode", "gates.testCohesion.mode", "toolkit",
])
def test_protected_areas_cannot_be_overridden(tmp_path: Path, key: str) -> None:
    assert load(tmp_path, {key: "off"}).errors == [f"'{key}' cannot be overridden by a project"]


def test_the_registry_holds_no_protected_area() -> None:
    assert not [key for key in ps.SETTINGS if key.removeprefix("gates.").startswith(ps.PROTECTED_AREAS)]


@pytest.mark.parametrize(("key", "value"), [
    ("files.maxLines", 1001), ("lines.maxLength", 121), ("gates.ruff.mode", "warn"), ("gates.mypy.mode", "off"),
    ("gates.phpstan.mode", "off"), ("files.exclude", ["legacy/*"]), ("files.perPath", {"a.py": 1001}),
    ("loopGuard.threshold", 4), ("loopGuard.window", 5),
])
def test_loosening_needs_a_written_reason(tmp_path: Path, key: str, value: object) -> None:
    assert "loosens the toolkit default" in load(tmp_path, {key: value}).errors[0]
    assert "loosens the toolkit default" in load(tmp_path, {key: value}, reasons={key: "because"}).errors[0]
    project = load(tmp_path, {key: value}, reasons={key: REASON})
    assert project.errors == []
    found = project.effective(key, {})
    assert (found.is_looser, found.reason) == (True, REASON)


@pytest.mark.parametrize(("key", "value"), [
    ("files.maxLines", 300), ("files.maxLines", 501), ("files.maxLines", 999), ("files.maxLines", 1000),
    ("files.perPath", {"a.py": 400}), ("files.perPath", {"a.py": 501}),
    ("files.perPath", {"a.py": 999}), ("files.perPath", {"a.py": 1000}),
    ("gates.fileSize.mode", "block"), ("gates.mypy.mode", "block"), ("phpstan.memory", "-1"),
])
def test_equal_or_stricter_settings_need_no_reason(tmp_path: Path, key: str, value: object) -> None:
    project = load(tmp_path, {key: value})
    assert project.errors == []
    assert not project.effective(key, {}).is_looser


def test_a_reason_for_nothing_is_an_error(tmp_path: Path) -> None:
    assert "does not override" in load(tmp_path, reasons={"files.maxLines": REASON}).errors[0]


@pytest.mark.parametrize(("content", "expected"), [
    ("{", "cannot be read"),
    ("[]", "JSON object"),
    ('{"version": 1, "version": 1}', "appears twice"),
    ('{"version": 2}', "'version' must be 1"),
    ('{"version": true}', "'version' must be 1"),
    ('{"version": 1, "extra": 1}', "unknown key 'extra'"),
    ('{"version": 1, "settings": []}', "'settings' must be an object"),
    ('{"version": 1, "reasons": []}', "'reasons' must be an object"),
])
def test_malformed_files(tmp_path: Path, content: str, expected: str) -> None:
    write_config(tmp_path, content)
    assert expected in ps.load_project_settings(tmp_path).errors[0]


@pytest.mark.parametrize("pin", ["^6.0.0", ">=6.0.0", "6.0", "latest", "", 6])
def test_the_pin_must_be_exact(tmp_path: Path, pin: object) -> None:
    assert "one exact version" in load(tmp_path, toolkit=pin).errors[0]


def test_pin_matches_only_the_same_version(tmp_path: Path) -> None:
    project = load(tmp_path, toolkit="6.11.0")
    assert project.pin_error("6.11.0") == ""
    for other in ("6.11.1", "6.11.0-rc.1", ""):
        assert "pins ai-toolkit 6.11.0" in project.pin_error(other)


def test_the_pin_is_reported_when_another_version_wrote_the_file(tmp_path: Path) -> None:
    project = load(tmp_path, {"files.fromTheFuture": 1}, toolkit="99.0.0")
    assert project.errors and "pins ai-toolkit 99.0.0" in project.pin_error()


def test_running_version_comes_from_the_package() -> None:
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert ps.toolkit_version() == package["version"]


def test_search_goes_up_to_the_git_root_and_no_further(tmp_path: Path) -> None:
    outer = write_config(tmp_path, {"version": 1})
    repo = tmp_path / "repo"
    (repo / "src" / "deep").mkdir(parents=True)
    assert ps.find_config(repo / "src" / "deep") == outer
    (repo / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")  # a linked worktree
    assert ps.find_config(repo / "src" / "deep") is None
    inner = write_config(repo, {"version": 1})
    assert ps.find_config(repo / "src" / "deep") == inner


def test_a_config_in_the_home_directory_is_not_a_project(tmp_path: Path) -> None:
    home = tmp_path / "home"
    write_config(home, {"version": 1})
    (home / "work").mkdir()
    assert ps.find_config(home / "work") is None


def test_hook_lines_carry_scalars_and_one_line_per_problem(tmp_path: Path) -> None:
    project = load(tmp_path, {"files.maxLines": 300, "files.perPath": {"a.py": 200}})
    assert ps.hook_lines(project) == ["files.maxLines=300"]
    lines = ps.hook_lines(load(tmp_path, {"a\nfiles.maxLines=1": 1}, toolkit="99.0.0"))
    assert len(lines) == 2 and all(line.startswith(("?", "!")) and "\n" not in line for line in lines)


@pytest.mark.parametrize(("pin", "hint"), [
    ("v6.11.0", True), (" 6.11.0", False), ("6.11.0 ", False), (None, False),
])
def test_a_pin_with_extra_characters_is_refused(tmp_path: Path, pin: object, hint: bool) -> None:
    project = load(tmp_path, toolkit=pin)
    assert "one exact version" in project.errors[0] and project.pin == ""
    assert ("without the 'v'" in project.errors[0]) is hint


@pytest.mark.parametrize(("reason", "is_enough"), [
    ("Forms stay together", False),                 # 19 characters
    ("Forms stay together.", True),                 # 20 characters
    ("x" * 40, False),
    (". . . . . . . . . . . . . .", False),
    ("Becauseitisneededhere now", False),           # two words
    ("Forms    stay  \n\n   put", False),           # 15 characters once collapsed
    ("Forms stay put" + "\u200b" * 20, False),
    ("Forms stay put" + "\u3164" * 20, False),
])
def test_a_reason_has_twenty_visible_characters_in_three_words(
        tmp_path: Path, reason: str, is_enough: bool) -> None:
    project = load(tmp_path, {"files.maxLines": 1200}, reasons={"files.maxLines": reason})
    assert (project.errors == []) is is_enough, project.errors


def test_a_reason_is_shown_on_one_line_without_control_characters(tmp_path: Path) -> None:
    project = load(tmp_path, {"files.maxLines": 1200},
                   reasons={"files.maxLines": "Forms stay\n together\x1b[2J for now."})
    assert project.effective("files.maxLines", {}).reason == "Forms stay together[2J for now."


def test_a_deeply_nested_file_is_an_error_and_not_a_crash(tmp_path: Path) -> None:
    write_config(tmp_path, '{"version": 1, "settings": ' + "[" * 100_000 + "]" * 100_000 + "}")
    assert "nested too deeply" in ps.load_project_settings(tmp_path).errors[0]


def test_a_large_or_non_utf8_file_is_an_error(tmp_path: Path) -> None:
    path = write_config(tmp_path, '{"version": 1}' + " " * ps.MAX_CONFIG_BYTES)
    assert "larger than" in ps.load_project_settings(tmp_path).errors[0]
    path.write_bytes('{"version": 1, "reasons": {"zażółć": ""}}'.encode("iso-8859-2"))
    assert "cannot be read" in ps.load_project_settings(tmp_path).errors[0]


def test_hook_lines_tell_a_wrong_version_from_an_invalid_file(tmp_path: Path) -> None:
    lines = ps.hook_lines(load(tmp_path, {"nope": 1}, toolkit="99.0.0"))
    assert [line[0] for line in lines] == ["?", "!"]
    assert "pins ai-toolkit" in lines[0] and "is invalid" in lines[1]


def invalid_line(project: ps.ProjectSettings) -> str:
    return next(line for line in ps.hook_lines(project) if line.startswith("!"))


def test_a_shown_key_is_cleaned_and_cut(tmp_path: Path) -> None:
    errors = load(tmp_path, {"a\x1b[2J\nb": 1, "k" * 500: 1, "files.maxLines\u200b": 1}).errors
    assert errors[0].startswith("unknown setting 'a[2J b'")
    assert errors[1] == f"unknown setting '{'k' * 77}...'"
    # Without the note the key would look correct.
    assert "'files.maxLines' (with hidden characters)" in errors[2]


@pytest.mark.parametrize("content", [
    '{"version": 1, "%s": 1}',
    '{"version": 1, "%s": 1, "%s": 2}',
    '{"version": 1, "reasons": {"%s": ""}}',
    '{"version": 1, "settings": {"guard%s": 1}}',
])
def test_every_message_cleans_the_key(tmp_path: Path, content: str) -> None:
    write_config(tmp_path, content.replace("%s", "\\u001b" + "k" * 500))
    error = ps.load_project_settings(tmp_path).errors[0]
    assert "\x1b" not in error and "k" * 81 not in error and "kkk..." in error


@pytest.mark.parametrize(("count", "more"), [(10, ""), (12, "; and 2 more.")])
def test_the_hook_message_names_ten_problems(tmp_path: Path, count: int, more: str) -> None:
    project = load(tmp_path, {f"zz{number}": 1 for number in range(count)})
    line = invalid_line(project)
    assert len(project.errors) == count
    assert line.count("unknown setting 'zz") == 10
    assert more in line and ("more." in line) is bool(more)


def test_an_unreadable_file_is_reported_without_its_path(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = write_config(tmp_path, {"version": 1})

    def refuse(_: Path) -> object:
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(ps, "_read_json", refuse)
    project = ps.load_project_settings(tmp_path)
    assert project.errors == ["cannot be read: Permission denied"]
    assert str(tmp_path) not in invalid_line(project)


def test_the_last_advice_depends_on_the_pin(tmp_path: Path) -> None:
    newer = "An unknown setting may come from a newer toolkit version."
    pinned = "First install the pinned version 99.0.0; do not remove settings."
    assert invalid_line(load(tmp_path, {"nope": 1})).endswith(newer)
    assert invalid_line(load(tmp_path, {"nope": 1}, toolkit=ps.toolkit_version())).endswith(newer)
    assert invalid_line(load(tmp_path, {"nope": 1}, toolkit="99.0.0")).endswith(pinned)
    known = invalid_line(load(tmp_path, {"files.maxLines": 0}))
    assert newer not in known and known.endswith("propose the corrected content.")


def test_a_message_reaches_the_hook_in_any_output_encoding(tmp_path: Path) -> None:
    load(tmp_path, {"zażółć": 1})
    done = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "project_settings.py"), "hook-values"],
        cwd=tmp_path, env={**os.environ, "PYTHONIOENCODING": "ascii"}, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert "unknown setting 'za\\u017c" in done.stdout
