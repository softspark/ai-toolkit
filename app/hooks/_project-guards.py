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
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from _guard_commands import CommandResolver, Segment  # noqa: E402
from _guard_rules import (  # noqa: E402
    RULE_FILE, Rule, RuleFile, command_matches, find_rule_files, load_rule_file, path_matches,
)

# Claude Code entry points with a person who can answer a permission prompt.
# Anything else (sdk-cli for `claude -p`, sdk-ts, sdk-py, unset) gets a denial.
INTERACTIVE_ENTRYPOINTS = frozenset({"cli", "claude-vscode", "claude-desktop"})
READ_ONLY_TOOLS = ("read", "glob", "grep", "find", "ls", "view", "list", "get", "search", "directory_tree")
PATH_KEYS = ("file_path", "path", "notebook_path", "source", "destination")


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


def is_interactive(payload: dict[str, Any]) -> bool:
    """True only when an `ask` is sure to reach a person."""
    env = os.environ
    return (
        payload.get("hook_event_name") == "PreToolUse"
        and payload.get("permission_mode") != "dontAsk"
        and env.get("CLAUDE_CODE_ENTRYPOINT") in INTERACTIVE_ENTRYPOINTS
        and env.get("CLAUDE_CODE_SESSION_ATTENDED") == "1"
        # Adapters for other editors set these; they read exit codes only.
        and not any(env.get(name) for name in
                    ("DISPATCH_SESSION_ID", "CI", "AI_TOOLKIT_HOOK_FORMAT", "AI_TOOLKIT_HOOK_QUIET"))
    )


def invalid_message(item: RuleFile) -> str:
    problems = "\n".join(f"  - {error}" for error in item.errors)
    return (f"BLOCKED: {item.file} is invalid, so its rules cannot be checked.\n{problems}\n"
            f"Fix it with the file editing tool; edits to that file stay allowed.")


def decide(hits: list[Rule], broken: list[RuleFile], payload: dict[str, Any]) -> int:
    if broken:
        print("\n".join(invalid_message(item) for item in broken), file=sys.stderr)
        return 2
    if not hits:
        return 0
    denied = [rule for rule in hits if rule.decision == "deny"]
    if not denied and is_interactive(payload):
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


def check_paths(targets: list[str], project: Project) -> tuple[list[Rule], list[RuleFile]]:
    hits: list[Rule] = []
    broken: list[RuleFile] = []
    for target in targets:
        found, invalid = path_hits(target, project)
        hits += [rule for rule in found if rule not in hits]
        broken += [item for item in invalid if item not in broken]
    return hits, broken


def places(segment: Segment) -> list[str]:
    """Where a command runs and, when it names a script by path, where that is."""
    script = segment.argv[0]
    return [segment.cwd, *([os.path.dirname(os.path.join(segment.cwd, script))] if "/" in script else [])]


def check_command(command: str, cwd: str, project: Project) -> tuple[list[Rule], list[RuleFile]]:
    resolver = CommandResolver(cwd)
    resolver.read(command)
    hits, broken = check_paths(resolver.writes, project)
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


def written_paths(payload: dict[str, Any], cwd: str) -> list[str]:
    name = str(payload.get("tool_name") or "").rpartition("__")[2].lower()
    if name.startswith(READ_ONLY_TOOLS):
        return []
    fields = tool_input(payload)
    values = [fields.get(key) for key in PATH_KEYS]
    for change in payload.get("file_changes") or []:
        values.append(change.get("path") if isinstance(change, dict) else None)
    return [os.path.join(cwd, os.path.expanduser(value)) for value in values
            if isinstance(value, str) and value]


def run_hook(mode: str) -> int:
    payload = json.load(sys.stdin)
    if not isinstance(payload, dict):
        raise ValueError("hook payload is not an object")
    cwd = str(payload.get("cwd") or os.getcwd())
    project = Project([cwd, os.environ.get("CLAUDE_PROJECT_DIR") or cwd])
    if mode == "path":
        hits, broken = check_paths(written_paths(payload, cwd), project)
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
        return run_hook(argv[0])
    except Exception as error:  # A rule that cannot be checked must not be skipped.
        print(f"BLOCKED: the project's {RULE_FILE} rules could not be checked: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
