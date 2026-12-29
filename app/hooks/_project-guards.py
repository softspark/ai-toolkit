#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Apply a project's .claude/guards.json to one tool call.

Hook use (through _project-guards.sh), payload on stdin:
    _project-guards.py command|path
Exit 0 without output allows, exit 0 with JSON asks the user, exit 2 denies.

Validation:
    _project-guards.py --check [FILE]
Exit 0 when the file is valid, 1 otherwise.
"""

from __future__ import annotations

import json
import os
import sys
import threading
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _guard_args import searched_entries  # noqa: E402
from _guard_commands import CommandResolver, Segment  # noqa: E402
from _guard_rules import (  # noqa: E402
    RULE_FILE, SELF_RULE, Rule, RuleFile, command_matches, find_rule_files, is_guard_file, load_rule_file,
    path_matches, read_matches, real_path,
)

# Claude Code entry points with a person who can answer a permission prompt.
# Anything else (sdk-cli for `claude -p`, sdk-ts, sdk-py, unset) gets a denial,
# except under Dispatch, which puts the question to its owner.
INTERACTIVE_ENTRYPOINTS = frozenset({"cli", "claude-vscode", "claude-desktop"})
NAME_TOOLS = ("glob", "find", "ls", "list", "get", "search", "directory_tree")
CONTENT_TOOLS = ("read", "grep", "view")
REMOVING_TOOLS = ("move", "rename", "delete", "remove")
PATH_KEYS = ("file_path", "path", "notebook_path", "source", "destination")
# Claude Code settings can switch the guards off: user hooks run from the user's
# file, and `disableAllHooks` in any settings file stops them.
SETTINGS_RULE = Rule("guard-settings", "ask", "This changes the hooks in Claude Code's settings, which run the "
                                              "guards. Only the owner decides that.")
# The project's own gates and toolkit version. guard-config.sh refuses file tools here.
TOOLKIT_SETTINGS_RULE = Rule("guard-toolkit-settings", "ask", "This changes .ai-toolkit/config.json, which sets the "
                                                              "project's gates. Only the owner decides that.")
TOOLKIT_SETTINGS = (".ai-toolkit", "config.json")
SETTINGS_NAMES = ("settings.json", "settings.local.json")
# Editors stop a hook that takes too long, and some then run the command.
TIME_BUDGET_SECONDS = 3.0


def _out_of_time() -> None:
    os.write(2, f"BLOCKED: the project's {RULE_FILE} rules could not be checked: this took longer than "
                f"{TIME_BUDGET_SECONDS:g} seconds\n".encode())
    # From a thread there is no other way to end the check; signals do not exist on every platform.
    os._exit(2)


class Project:
    """Rule files that apply to a tool call, loaded once each."""

    def __init__(self, starts: list[str]) -> None:
        self._files: dict[str, RuleFile] = {}
        self.session = self.at(*starts)

    def at(self, *starts: str) -> list[RuleFile]:
        files: list[RuleFile] = []
        for path in dict.fromkeys(path for start in starts for path in find_rule_files(start)):
            if path not in self._files:
                self._files[path] = load_rule_file(path)
            files.append(self._files[path])
        return files

    def covering(self, *directories: str) -> list[RuleFile]:
        local = self.at(*directories)
        return local + [item for item in self.session if item not in local]


def reaches_a_person(payload: dict[str, Any]) -> bool:
    """True only when an `ask` is sure to wait for a person's answer."""
    env = os.environ
    if payload.get("hook_event_name") != "PreToolUse" or payload.get("permission_mode") == "dontAsk":
        return False
    # Adapters for other editors set the last two; they read exit codes only.
    if any(env.get(name) for name in ("CI", "AI_TOOLKIT_HOOK_FORMAT", "AI_TOOLKIT_HOOK_QUIET")):
        return False
    entrypoint = env.get("CLAUDE_CODE_ENTRYPOINT")
    if env.get("DISPATCH_SESSION_ID"):
        # Dispatch shows a question card. Without one Claude Code itself denies.
        return bool(entrypoint)
    return entrypoint in INTERACTIVE_ENTRYPOINTS and env.get("CLAUDE_CODE_SESSION_ATTENDED") == "1"


def invalid_message(item: RuleFile) -> str:
    problems = "\n".join(f"  - {error}" for error in item.errors)
    return (f"BLOCKED: {item.file} is invalid, so its rules cannot be checked.\n{problems}\n"
            f"Fix it with the file editing tool; that edit asks the user first.")


def decide(hits: list[Rule], broken: list[RuleFile], payload: dict[str, Any]) -> int:
    if broken:
        print("\n".join(invalid_message(item) for item in broken), file=sys.stderr)
        return 2
    if not hits:
        return 0
    denied = [rule for rule in hits if rule.decision == "deny"]
    if not denied and reaches_a_person(payload):
        reason = "\n".join(f"{rule.message} (project rule '{rule.id}')" for rule in hits)
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
        return 0
    for rule in denied or hits:
        print(f"BLOCKED by project rule '{rule.id}': {rule.message}", file=sys.stderr)
    if not denied:
        print("The rule asks the user first, and nobody can answer a prompt in this session, so it is denied.",
              file=sys.stderr)
    print("Do not work around it. Report it and let the user run it or decide.", file=sys.stderr)
    return 2


def path_hits(target: str, project: Project) -> tuple[list[Rule], list[RuleFile]]:
    files = project.covering(os.path.dirname(target))
    broken = [item for item in files
              if item.errors and os.path.realpath(item.file) != os.path.realpath(target)]
    hits = [rule for item in files for rule in item.rules
            if rule.path and path_matches(rule, item.root, target)]
    return hits, broken


def check_paths(targets: list[str], project: Project, removed: list[str]) -> tuple[list[Rule], list[RuleFile]]:
    """Rules for written files; `removed` are the ones taken away."""
    hits: list[Rule] = []
    broken: list[RuleFile] = []
    for target in targets:
        found, invalid = path_hits(target, project)
        hits += [rule for rule in found if rule not in hits]
        broken += [item for item in invalid if item not in broken]
    if any(is_guard_file(path, False) for path in targets) or any(is_guard_file(path, True) for path in removed):
        hits.append(SELF_RULE)
    return hits, broken


def check_reads(targets: list[tuple[str, bool]], project: Project) -> list[Rule]:
    hits: list[Rule] = []
    for target, walks in dict.fromkeys(targets):
        for item in project.covering(target if os.path.isdir(target) else os.path.dirname(target)):
            hits += [rule for rule in item.rules if rule.path and rule not in hits
                     and read_matches(rule, item.root, target, walks)]
    return hits


def command_reads(resolver: CommandResolver, cwd: str, project: Project) -> list[Rule]:
    """Rules for the files a command line reads.

    The words of a search with a name filter count as paths, the filter too. A rule they match is
    dropped only when no file below the searched paths is protected.
    """
    if resolver.search and check_reads(resolver.search_reads, project):
        entries = searched_entries(resolver.search, cwd)
        if entries is not None and not check_reads([(entry, True) for entry in entries], project):
            return check_reads(resolver.reads, project)
    return check_reads([*resolver.search_reads, *resolver.reads], project)


def settings_keys(target: str) -> tuple[str, ...]:
    """Keys of a Claude Code settings file that can switch the guards off; () for any other file."""
    user = os.path.join(os.path.expanduser("~"), ".claude").lower()
    for path in (os.path.normpath(target), real_path(target)):
        folder, name = os.path.split(path.lower())
        if name in SETTINGS_NAMES and os.path.basename(folder) == ".claude":
            user_file = folder in (user, os.path.realpath(user))
            return ("hooks", "disableAllHooks") if user_file else ("disableAllHooks",)
    return ()


def is_toolkit_settings(target: str, removed: bool) -> bool:
    """True for a project's .ai-toolkit/config.json; `removed` also covers its directory."""
    folder_name, file_name = TOOLKIT_SETTINGS
    for path in (os.path.normpath(target), real_path(target)):
        folder, name = os.path.split(path)
        if name.lower() == file_name and os.path.basename(folder).lower() == folder_name:
            return True
        if removed and name.lower() == folder_name and os.path.lexists(os.path.join(path, file_name)):
            return True
    return False


def settings_object(text: str) -> dict[str, Any] | None:
    if not text.strip():
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def edited_text(old: str, fields: dict[str, Any]) -> str | None:
    """The file after a Write or an Edit, MultiEdit or MCP edit; None when that cannot be known."""
    if isinstance(fields.get("content"), str):
        return str(fields["content"])
    edits = fields["edits"] if isinstance(fields.get("edits"), list) else [fields]
    text = old
    for edit in edits:
        if not isinstance(edit, dict):
            return None
        before, after = edit.get("old_string", edit.get("oldText")), edit.get("new_string", edit.get("newText"))
        if not isinstance(before, str) or not isinstance(after, str) or before not in text:
            return None
        text = text.replace(before, after) if edit.get("replace_all") else text.replace(before, after, 1)
    return text


def changes_settings(path: str, keys: tuple[str, ...], fields: dict[str, Any]) -> bool:
    """True when a file tool changes one of `keys`, or when that cannot be told."""
    try:
        with open(path, encoding="utf-8") as handle:
            old = handle.read()
    except FileNotFoundError:
        old = ""
    except (OSError, UnicodeDecodeError):
        return True
    new = edited_text(old, fields)
    before, after = settings_object(old) or {}, settings_object(new) if new is not None else None
    return after is None or any(before.get(key) != after.get(key) for key in keys)


def places(segment: Segment) -> list[str]:
    """Where a command runs and, when it names a script by path, where that is."""
    script = segment.argv[0]
    return [segment.cwd, *([os.path.dirname(os.path.join(segment.cwd, script))] if "/" in script else [])]


def check_command(command: str, cwd: str, project: Project) -> tuple[list[Rule], list[RuleFile]]:
    resolver = CommandResolver(cwd)
    resolver.read(command)
    hits, broken = check_paths(resolver.writes, project, resolver.removed)
    hits += [rule for rule in command_reads(resolver, cwd, project) if rule not in hits]
    # What a command writes into a settings file cannot be read off the line.
    if any(settings_keys(path) for path in [*resolver.writes, *resolver.removed]):
        hits.append(SETTINGS_RULE)
    if (any(is_toolkit_settings(path, False) for path in resolver.writes)
            or any(is_toolkit_settings(path, True) for path in resolver.removed)):
        hits.append(TOOLKIT_SETTINGS_RULE)
    broken += [item for item in project.session if item.errors and item not in broken]
    for segment in resolver.segments:
        for item in project.covering(*places(segment)) if segment.host is None else project.session:
            if item.errors and item not in broken:
                broken.append(item)
            hits += [rule for rule in item.rules if rule.command and rule not in hits
                     and command_matches(rule, item.root, segment)]
    return hits, broken


def tool_input(payload: dict[str, Any]) -> dict[str, Any]:
    for key in ("tool_input", "tool_info"):
        if isinstance(payload.get(key), dict):
            found: dict[str, Any] = payload[key]
            return found
    return payload


def named_paths(payload: dict[str, Any], cwd: str) -> list[str]:
    fields = tool_input(payload)
    values = [fields.get(key) for key in PATH_KEYS]
    if isinstance(fields.get("paths"), list):
        values += fields["paths"]
    for change in payload.get("file_changes") or []:
        values.append(change.get("path") if isinstance(change, dict) else None)
    return [os.path.join(cwd, os.path.expanduser(value)) for value in values
            if isinstance(value, str) and value]


def check_file_tool(payload: dict[str, Any], cwd: str, project: Project) -> tuple[list[Rule], list[RuleFile]]:
    name = str(payload.get("tool_name") or "").rpartition("__")[2].lower()
    if name.startswith(NAME_TOOLS):
        return [], []
    paths = named_paths(payload, cwd)
    if name.startswith(CONTENT_TOOLS):
        walks = name.startswith("grep")
        return check_reads([(path, walks) for path in paths or [cwd]], project), []
    removing = name.startswith(REMOVING_TOOLS)
    hits, broken = check_paths(paths, project, paths if removing else [])
    fields = tool_input(payload)
    if any(settings_keys(path) and (removing or changes_settings(path, settings_keys(path), fields))
           for path in paths):
        hits.append(SETTINGS_RULE)
    # A copy or a move shows the content at its new place.
    source = fields.get("source")
    if isinstance(source, str) and source:
        hits += check_reads([(os.path.join(cwd, os.path.expanduser(source)), True)], project)
    return hits, broken


def run_hook(mode: str) -> int:
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        raise ValueError("hook payload is not an object")
    cwd = str(payload.get("cwd") or os.getcwd())
    project = Project([cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd])
    if mode == "path":
        hits, broken = check_file_tool(payload, cwd, project)
    else:
        fields = tool_input(payload)
        command = fields.get("command") or fields.get("command_line") or os.environ.get("CLAUDE_TOOL_INPUT")
        hits, broken = check_command(str(command or ""), cwd, project)
    return decide(hits, broken, payload)


def check_file(path: str) -> int:
    item = load_rule_file(path)
    if item.errors:
        print(f"{path}: invalid", file=sys.stderr)
        for error in item.errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(f"{path}: valid, {len(item.rules)} rule(s)")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--check"] and len(argv) <= 2:
        return check_file(argv[1] if len(argv) == 2 else RULE_FILE)
    if argv not in (["command"], ["path"]):
        print(__doc__, file=sys.stderr)
        return 1
    try:
        limit = threading.Timer(TIME_BUDGET_SECONDS, _out_of_time)
        limit.daemon = True
        limit.start()
        return run_hook(argv[0])
    except Exception as error:  # A rule that cannot be checked must not be skipped.
        print(f"BLOCKED: the project's {RULE_FILE} rules could not be checked: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
