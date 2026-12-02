#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Merge ai-toolkit hooks into a settings.json file (or strip them).

Usage:
    merge-hooks.py inject <toolkit-hooks.json> <target-settings.json>
    merge-hooks.py strip  <target-settings.json>

inject: Reads toolkit hooks (tagged with "_source": "ai-toolkit"),
        removes any previous toolkit entries from target's "hooks" key,
        appends current toolkit entries, and writes the result.
        Preserves all other keys in the target settings file.
        Creates target with just {"hooks": ...} if missing.

strip:  Removes all entries with "_source": "ai-toolkit" from target's
        "hooks" key, handlers running a script from the toolkit hooks
        directory, and the toolkit statusLine. Removes the "hooks" key if
        empty. Never deletes the target file (it may contain other
        settings).

Exit codes:
    0  success
    1  usage error
    2  JSON parse error
"""
from __future__ import annotations

import json
import os
import sys

SOURCE_TAG = "ai-toolkit"
LEGACY_TOOLKIT_HOOKS = {
    "Notification": [
        {
            "matcher": "",
            "hooks": [
                {
                    "type": "command",
                    "command": (
                        "osascript -e 'display notification "
                        '"Claude Code needs your attention" with title "Claude Code"'
                        "'"
                    ),
                }
            ],
        },
        {
            "matcher": "",
            "hooks": [
                {
                    "type": "command",
                    "command": "bash ~/.softspark/ai-toolkit/hooks/notify-waiting.sh",
                }
            ],
        },
    ],
    "TeammateIdle": [
        {
            "matcher": "",
            "hooks": [{"type": "command", "command": command}],
        }
        for command in (
            "echo 'Teammate going idle. Verify: (1) All assigned files modified, "
            "(2) Tests written for changes, (3) Documentation updated if needed.'",
            "echo 'Teammate going idle. Verify: (1) All assigned files modified, "
            "(2) Tests written for changes, (3) Documentation updated if needed. "
            "Coordinator: once you have the last message you need from this agent "
            "(final report, any truncated tail), stop it (TaskStop) unless more work "
            "will be sent to it (constitution Article V.3).'",
        )
    ],
    # quality-check.sh left Claude Code's Stop event because quality-gate.sh
    # runs the same checker there. The script still ships (pre-commit and other
    # editors' Stop hooks), so RETIRED_HOOK_SCRIPTS cannot reclaim the entry.
    "Stop": [
        {
            "matcher": "",
            "hooks": [
                {
                    "type": "command",
                    "command": "\"$HOME/.softspark/ai-toolkit/hooks/quality-check.sh\"",
                }
            ],
        },
    ],
}

# Hook scripts older releases installed and current releases no longer ship.
# Claude Code rewrites settings.json without the "_source" tag, so a retired
# entry cannot be reclaimed by tag, and it cannot be reclaimed by signature
# either because the matching entry is gone from the toolkit hooks.json. The
# script path under the toolkit-owned hooks directory is the durable marker.
RETIRED_HOOK_SCRIPTS = (
    "ai-toolkit/hooks/filter-tool-output.sh",
)


def _version_parts(value: object) -> tuple[int, ...] | None:
    """Return numeric dotted version parts, or ``None`` for an invalid value."""
    if not isinstance(value, str) or not value:
        return None
    parts = value.split(".")
    if not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def _merge_minimum_version(toolkit_value: object, target_value: object) -> str | None:
    """Keep the higher valid minimum while guaranteeing the toolkit floor."""
    toolkit_parts = _version_parts(toolkit_value)
    if toolkit_parts is None:
        return target_value if isinstance(target_value, str) else None
    target_parts = _version_parts(target_value)
    if target_parts is not None and target_parts >= toolkit_parts:
        return str(target_value)
    return str(toolkit_value)


def load_json(path: str) -> dict:
    """Load and parse a JSON file.

    Args:
        path: Filesystem path to the JSON file.

    Returns:
        Parsed JSON content as a dictionary.
    """
    with open(path) as f:
        return json.load(f)


def save_json(path: str, data: dict) -> None:
    """Write a dictionary to a JSON file with 4-space indent and trailing newline.

    Args:
        path: Filesystem path for the output JSON file.
        data: Dictionary to serialize.
    """
    with open(path, "w") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.write("\n")


def _is_toolkit_entry(entry: dict) -> bool:
    """Check if a hook entry (at any nesting level) is from ai-toolkit."""
    if entry.get("_source") == SOURCE_TAG:
        return True
    # Check nested hooks array for _source tag
    for hook in entry.get("hooks", []):
        if isinstance(hook, dict) and hook.get("_source") == SOURCE_TAG:
            return True
    return False


def _is_retired_toolkit_entry(entry: dict) -> bool:
    """Check if every handler in an entry runs a retired toolkit hook script.

    Requiring *all* handlers to match keeps a user entry that merely shares an
    event with a retired hook, and keeps entries that chain their own command
    after the toolkit one.
    """
    handlers = entry.get("hooks", [])
    if not handlers:
        return False
    for hook in handlers:
        if not isinstance(hook, dict):
            return False
        command = hook.get("command", "")
        if not any(script in command for script in RETIRED_HOOK_SCRIPTS):
            return False
    return True


def _is_untagged_entry(entry: dict) -> bool:
    """Legacy identity must never reclaim an explicitly owned foreign entry."""
    return "_source" not in entry and not any(
        isinstance(hook, dict) and "_source" in hook
        for hook in entry.get("hooks", [])
    )


# Handler fields that change scheduling or failure policy, not the command it
# runs. A legacy untagged entry that differs only in these is the same hook;
# otherwise adding `async`, `timeout` or `onFailure` would leave every
# existing install running the old copy and the new copy side by side.
_EXECUTION_POLICY_FIELDS = frozenset({
    "async", "asyncRewake", "timeout", "statusMessage", "shell", "once", "if",
    "onFailure",
})


def _entry_signature(entry: dict) -> tuple:
    """Return the behavior-defining parts of a hook entry.

    Older ai-toolkit installs wrote hook entries without ``_source``. Matching
    on the event, matcher, and handler payload (minus execution-policy fields) lets
    current installs remove those legacy duplicates while preserving unrelated
    user hooks.
    """
    handlers = []
    for hook in entry.get("hooks", []):
        if not isinstance(hook, dict):
            handlers.append(hook)
            continue
        handlers.append(tuple(sorted(
            (key, value)
            for key, value in hook.items()
            if key != "_source" and key not in _EXECUTION_POLICY_FIELDS
        )))
    return (entry.get("matcher", ""), tuple(handlers))


def strip_toolkit(hooks: dict, toolkit_hooks: dict | None = None) -> dict:
    """Remove ai-toolkit entries: tagged, legacy-signature, or retired script."""
    legacy_signatures: dict[str, set[tuple]] = {}
    if toolkit_hooks:
        for event, entries in toolkit_hooks.items():
            legacy_signatures[event] = {
                _entry_signature(entry)
                for entry in entries
                if isinstance(entry, dict)
            }
    for event, entries in LEGACY_TOOLKIT_HOOKS.items():
        legacy_signatures.setdefault(event, set()).update(
            _entry_signature(entry)
            for entry in entries
            if isinstance(entry, dict)
        )

    result = {}
    for event, entries in hooks.items():
        signatures = legacy_signatures.get(event, set())
        filtered = [
            e
            for e in entries
            if not _is_toolkit_entry(e)
            and not (
                isinstance(e, dict)
                and (
                    (_is_untagged_entry(e) and _entry_signature(e) in signatures)
                    or _is_retired_toolkit_entry(e)
                )
            )
        ]
        if filtered:
            result[event] = filtered
    return result


def merge(toolkit_hooks: dict, target_hooks: dict) -> dict:
    """Strip old toolkit entries, then append current toolkit entries.

    Args:
        toolkit_hooks: Hook entries from the toolkit source file.
        target_hooks: Existing hook entries in the target settings.

    Returns:
        Merged hooks dictionary with old toolkit entries replaced by new ones.
    """
    merged = strip_toolkit(target_hooks, toolkit_hooks)
    for event, entries in toolkit_hooks.items():
        if event not in merged:
            merged[event] = []
        merged[event].extend(entries)
    return merged


def cmd_inject(toolkit_path: str, target_path: str) -> None:
    """Inject toolkit hooks into a target settings file.

    Reads toolkit hooks, strips previous toolkit entries from the target,
    appends the current toolkit entries, and writes the result. Creates
    the target file if it does not exist.

    Args:
        toolkit_path: Path to the toolkit hooks JSON file.
        target_path: Path to the target settings JSON file.
    """
    try:
        toolkit_data = load_json(toolkit_path)
    except (json.JSONDecodeError, OSError) as e:
        print(f"Error reading toolkit hooks: {e}", file=sys.stderr)
        sys.exit(2)

    toolkit_hooks = toolkit_data.get("hooks", {})
    toolkit_statusline = toolkit_data.get("statusLine")
    toolkit_minimum_version = toolkit_data.get("requiredMinimumVersion")

    # Load existing target settings (preserving all non-hooks keys)
    target_settings: dict = {}
    if os.path.islink(target_path):
        # Old-style symlink — remove it, start fresh
        os.remove(target_path)
    elif os.path.isfile(target_path):
        try:
            target_settings = load_json(target_path)
        except json.JSONDecodeError as e:
            print(f"Error parsing target settings: {e}", file=sys.stderr)
            sys.exit(2)

    target_hooks = target_settings.get("hooks", {})
    result = merge(toolkit_hooks, target_hooks)

    target_settings["hooks"] = result

    minimum_version = _merge_minimum_version(
        toolkit_minimum_version, target_settings.get("requiredMinimumVersion")
    )
    if minimum_version is not None:
        target_settings["requiredMinimumVersion"] = minimum_version

    # statusLine: only set if absent OR previously installed by ai-toolkit.
    # User-customized statusLine (no _source tag) is preserved.
    if toolkit_statusline is not None:
        existing_sl = target_settings.get("statusLine")
        if existing_sl is None or (
            isinstance(existing_sl, dict) and existing_sl.get("_source") == SOURCE_TAG
        ):
            target_settings["statusLine"] = toolkit_statusline
        # else: user has a custom statusLine, leave it alone

    save_json(target_path, target_settings)


# Uninstall deletes the toolkit hooks directory, so any handler that runs a
# script from it is both toolkit-owned and dead afterwards. Claude Code drops
# the "_source" tag when it rewrites settings.json; the path survives.
TOOLKIT_HOOKS_PATH = ".softspark/ai-toolkit/hooks/"


def _runs_toolkit_script(handler: object) -> bool:
    return isinstance(handler, dict) and TOOLKIT_HOOKS_PATH in str(
        handler.get("command", "")
    )


def _without_toolkit_handlers(hooks: dict) -> dict:
    """Drop handlers that run toolkit hook scripts; keep the rest of an entry."""
    result: dict = {}
    for event, entries in hooks.items():
        if not isinstance(entries, list):
            result[event] = entries
            continue
        kept = []
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
                kept.append(entry)
                continue
            handlers = [h for h in entry["hooks"] if not _runs_toolkit_script(h)]
            if handlers:
                kept.append({**entry, "hooks": handlers})
        if kept:
            result[event] = kept
    return result


def cmd_strip(target_path: str) -> None:
    """Remove all ai-toolkit hook entries from a target settings file.

    Removes entries tagged with the ai-toolkit source marker and handlers
    that run a script from the toolkit hooks directory. If no hooks remain,
    the ``hooks`` key is removed from the settings. Handles legacy symlink
    targets by deleting the symlink.

    Args:
        target_path: Path to the target settings JSON file.
    """
    if os.path.islink(target_path):
        os.remove(target_path)
        return

    if not os.path.isfile(target_path):
        return

    try:
        target_settings = load_json(target_path)
    except json.JSONDecodeError as e:
        print(f"Error parsing target settings: {e}", file=sys.stderr)
        sys.exit(2)

    result = _without_toolkit_handlers(strip_toolkit(target_settings.get("hooks", {})))
    if result:
        target_settings["hooks"] = result
    else:
        target_settings.pop("hooks", None)

    # Strip toolkit-installed statusLine (user-customized one is preserved).
    sl = target_settings.get("statusLine")
    if isinstance(sl, dict) and (
        sl.get("_source") == SOURCE_TAG or _runs_toolkit_script(sl)
    ):
        target_settings.pop("statusLine", None)

    save_json(target_path, target_settings)


def main() -> None:
    """Parse CLI arguments and dispatch to inject or strip sub-commands."""
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    cmd = sys.argv[1]

    if cmd == "inject":
        if len(sys.argv) != 4:
            print("Usage: merge-hooks.py inject <toolkit-hooks> <target-settings>", file=sys.stderr)
            sys.exit(1)
        cmd_inject(sys.argv[2], sys.argv[3])

    elif cmd == "strip":
        if len(sys.argv) != 3:
            print("Usage: merge-hooks.py strip <target-settings>", file=sys.stderr)
            sys.exit(1)
        cmd_strip(sys.argv[2])

    else:
        print(f"Unknown command: {cmd}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
