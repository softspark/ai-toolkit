#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Generate native Google Antigravity hooks and their portable adapter.

Project installs use ``.agents/hooks.json``; global installs use
``~/.gemini/config/hooks.json``. Both get the runtime adjacent under
``hooks/``. Antigravity runs every handler through ``sh -c`` (``cmd /c`` on
Windows) with the working directory set to the directory that contains
``hooks.json``, for every event type, so the command names the runtime
relative to that directory (agy 1.3.1 hook reference; reproduced in
``kb/reference/hooks-catalog.md``). Only the events whose adapter output does
something are registered, and ``PreToolUse`` matches only ``run_command``, the
one tool the adapter inspects: a broken hook must never block file reads or
writes it does not check. Only the top-level ``ai-toolkit`` namespace is owned
by this generator.
"""

from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from secure_fs import (
    SecureDestination,
    SecureTransaction,
    lexical_absolute,
    nearest_existing_root,
    run_secure_transaction,
)


MANAGED_NAMESPACE = "ai-toolkit"
HOOK_EVENTS = (
    "PreToolUse",
    "PreInvocation",
    "Stop",
)
TOOL_EVENTS = frozenset({"PreToolUse"})
HOOK_TIMEOUT_SECONDS = 5
RUNTIME_NAME = "ai-toolkit-antigravity-hook.py"
RUNTIME_MARKER = "# ai-toolkit-managed: antigravity-hook-runtime"
TOOL_MATCHER = "run_command"
# Relative to the directory holding hooks.json, which is the handler's cwd.
COMMAND_PREFIX = f"python3 hooks/{RUNTIME_NAME}"


RUNTIME_SOURCE = '''#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# ai-toolkit-managed: antigravity-hook-runtime
"""Translate Antigravity hook input to bounded ai-toolkit safety decisions."""

from __future__ import annotations

import json
import re
import signal
import sys
from typing import Any

MAX_INPUT_BYTES = 1024 * 1024
MAX_RUNTIME_SECONDS = 4
EVENTS = {"PreToolUse", "PreInvocation", "Stop"}
DESTRUCTIVE = (
    re.compile(r"(?:^|[;&|]\\s*)rm\\s+(?:-[^\\s]*r[^\\s]*f|-[^\\s]*f[^\\s]*r)\\b"),
    re.compile(r"\\bgit\\s+reset\\s+--hard\\b"),
    re.compile(r"\\bgit\\s+clean\\s+-[^\\s]*f"),
    re.compile(r"\\b(?:mkfs|format)\\b", re.IGNORECASE),
    re.compile(r"\\bDROP\\s+(?:DATABASE|SCHEMA|TABLE)\\b", re.IGNORECASE),
)


def _timeout(_signum: int, _frame: object) -> None:
    raise TimeoutError("Antigravity hook runtime exceeded its deadline")


def _read_payload() -> dict[str, Any]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ValueError("Antigravity hook payload exceeds 1 MiB")
    if not raw.strip():
        return {}
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Antigravity hook payload must be an object")
    return value


def _tool(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    tool_call = payload.get("toolCall", {})
    if not isinstance(tool_call, dict):
        return "", {}
    name = tool_call.get("name", "")
    args = tool_call.get("args", {})
    return (
        name if isinstance(name, str) else "",
        args if isinstance(args, dict) else {},
    )


def _pre_tool(payload: dict[str, Any]) -> dict[str, str]:
    name, args = _tool(payload)
    if name != "run_command":
        return {"decision": "allow"}
    command = args.get("CommandLine", "")
    if not isinstance(command, str):
        return {"decision": "ask"}
    if any(pattern.search(command) for pattern in DESTRUCTIVE):
        return {"decision": "deny"}
    return {"decision": "allow"}


def respond(event: str, payload: dict[str, Any]) -> dict[str, Any]:
    if event == "PreToolUse":
        return _pre_tool(payload)
    if event == "PreInvocation":
        return {
            "injectSteps": [
                {
                    "ephemeralMessage": (
                        "Follow repository instructions and verify before "
                        "claiming completion."
                    )
                }
            ]
        }
    if event == "Stop":
        execution_num = payload.get("executionNum")
        is_first_execution = (
            isinstance(execution_num, int)
            and not isinstance(execution_num, bool)
            and 0 <= execution_num <= 1
        )
        if payload.get("fullyIdle") is False and is_first_execution:
            return {
                "decision": "continue",
                "reason": "The invocation is not fully idle; finish pending work.",
            }
        return {"decision": "stop"}
    raise ValueError(f"unsupported Antigravity hook event: {event}")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in EVENTS:
        print("usage: ai-toolkit-antigravity-hook.py <event>", file=sys.stderr)
        return 2
    signal.signal(signal.SIGALRM, _timeout)
    signal.alarm(MAX_RUNTIME_SECONDS)
    try:
        result = respond(sys.argv[1], _read_payload())
        print(json.dumps(result, separators=(",", ":"), sort_keys=True))
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        if sys.argv[1] != "PreToolUse":
            return 1
        # agy 1.5.25 and later run the command when this hook exits non-zero.
        reason = "ai-toolkit could not check this command, so it is blocked."
        print(json.dumps({"decision": "deny", "reason": reason}))
        return 0
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _hook(command: str) -> dict[str, Any]:
    return {"command": command, "timeout": HOOK_TIMEOUT_SECONDS}


def build_managed_hooks(command_prefix: str) -> dict[str, list[dict[str, Any]]]:
    """Return the exact managed namespace using Antigravity's native schema."""
    managed: dict[str, list[dict[str, Any]]] = {}
    for event in HOOK_EVENTS:
        command = f"{command_prefix} {event}"
        if event in TOOL_EVENTS:
            managed[event] = [{"matcher": TOOL_MATCHER, "hooks": [_hook(command)]}]
        else:
            managed[event] = [_hook(command)]
    return managed


def build_document(command_prefix: str) -> dict[str, Any]:
    return {MANAGED_NAMESPACE: build_managed_hooks(command_prefix)}


def validate_document(document: Any, command_prefix: str | None = None) -> None:
    """Reject schema drift before any config is written or packaged."""
    if not isinstance(document, dict):
        raise ValueError("Antigravity hooks.json must contain an object")
    managed = document.get(MANAGED_NAMESPACE)
    if not isinstance(managed, dict) or set(managed) != set(HOOK_EVENTS):
        raise ValueError("Antigravity managed hooks must contain the exact event set")
    for event in HOOK_EVENTS:
        entries = managed[event]
        if not isinstance(entries, list) or not entries:
            raise ValueError(f"Antigravity {event} must contain hook entries")
        handlers: list[Any]
        if event in TOOL_EVENTS:
            handlers = []
            for group in entries:
                if not isinstance(group, dict) or set(group) != {"matcher", "hooks"}:
                    raise ValueError(f"Antigravity {event} has invalid matcher group")
                if not isinstance(group["matcher"], str) or not group["matcher"]:
                    raise ValueError(f"Antigravity {event} matcher must be non-empty")
                if not isinstance(group["hooks"], list) or not group["hooks"]:
                    raise ValueError(f"Antigravity {event} hooks must be non-empty")
                handlers.extend(group["hooks"])
        else:
            handlers = entries
        for handler in handlers:
            if not isinstance(handler, dict) or set(handler) != {"command", "timeout"}:
                raise ValueError(f"Antigravity {event} handler must be command-only")
            if not isinstance(handler["command"], str) or not handler["command"]:
                raise ValueError(f"Antigravity {event} command must be non-empty")
            if not isinstance(handler["timeout"], int) or not 1 <= handler["timeout"] <= 10:
                raise ValueError(f"Antigravity {event} timeout must be bounded")
            expected_command = f"{command_prefix} {event}"
            if command_prefix is not None and handler["command"] != expected_command:
                raise ValueError(f"Antigravity {event} command was tampered")


def _load_existing(content: bytes | None, path: Path) -> dict[str, Any]:
    if content is None:
        return {}
    try:
        value = json.loads(content)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError(f"Invalid Antigravity hooks JSON at {path}: {error}") from error
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _paths(target_dir: Path, global_install: bool) -> tuple[Path, Path, str]:
    if global_install:
        config_root = target_dir / ".gemini" / "config"
    else:
        config_root = target_dir / ".agents"
    runtime = config_root / "hooks" / RUNTIME_NAME
    return config_root / "hooks.json", runtime, COMMAND_PREFIX


def generate(target_dir: Path, *, global_install: bool = False) -> Path:
    """Merge hooks and write their adjacent runtime transactionally."""
    target = lexical_absolute(target_dir)
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError(f"Unsafe Antigravity target directory: {target}")
    hooks_path, runtime_path, command_prefix = _paths(target, global_install)
    root = nearest_existing_root(target)
    hooks_destination = SecureDestination(hooks_path, root, "Antigravity hooks.json")
    runtime_destination = SecureDestination(
        runtime_path, root, "Antigravity hook runtime"
    )
    destinations = [hooks_destination, runtime_destination]

    managed = build_managed_hooks(command_prefix)
    validate_document({MANAGED_NAMESPACE: managed}, command_prefix)

    def apply(transaction: SecureTransaction) -> None:
        existing = _load_existing(
            transaction.initial_content(hooks_destination), hooks_path
        )
        existing[MANAGED_NAMESPACE] = managed
        validate_document(existing, command_prefix)
        current_runtime = transaction.initial_content(runtime_destination)
        if (
            current_runtime is not None
            and RUNTIME_MARKER.encode() not in current_runtime[:256]
        ):
            raise RuntimeError(f"Refusing user-owned Antigravity runtime: {runtime_path}")
        transaction.atomic_write(runtime_destination, RUNTIME_SOURCE.encode(), 0o755)
        content = (
            json.dumps(existing, indent=2, ensure_ascii=False, sort_keys=True)
            + "\n"
        ).encode()
        transaction.atomic_write(hooks_destination, content, 0o600)

    run_secure_transaction(destinations, apply)
    return hooks_path


def generate_global(home_dir: Path) -> Path:
    return generate(home_dir, global_install=True)


def _is_managed_runtime(content: bytes | None) -> bool:
    return content is not None and RUNTIME_MARKER.encode() in content[:256]


def _cleanup_targets(
    target_dir: Path, global_install: bool
) -> tuple[Path, Path | None, Path | None]:
    """Return (target, hooks.json or None, managed runtime or None).

    Symlinked files are skipped; a symlinked ancestor is refused later by the
    secure transaction.
    """
    target = lexical_absolute(target_dir)
    hooks_path, runtime_path, _ = _paths(target, global_install)
    hooks = hooks_path if hooks_path.is_file() and not hooks_path.is_symlink() else None
    runtime: Path | None = None
    if runtime_path.is_file() and not runtime_path.is_symlink():
        try:
            if _is_managed_runtime(runtime_path.read_bytes()):
                runtime = runtime_path
        except OSError:
            pass
    return target, hooks, runtime


def discover(target_dir: Path, *, global_install: bool = False) -> int:
    """Count what ``cleanup`` removes: the namespace and the managed runtime."""
    _, hooks, runtime = _cleanup_targets(target_dir, global_install)
    count = int(runtime is not None)
    if hooks is not None:
        document = _load_existing(hooks.read_bytes(), hooks)
        count += int(MANAGED_NAMESPACE in document)
    return count


def cleanup(target_dir: Path, *, global_install: bool = False) -> int:
    """Remove only ai-toolkit's namespace and managed adjacent runtime.

    Returns the number of items removed: 1 for the ``ai-toolkit`` namespace
    in hooks.json, 1 for the runtime script. An orphaned managed runtime is
    removed even when hooks.json no longer holds the namespace.
    """
    target, hooks_path, runtime_path = _cleanup_targets(target_dir, global_install)
    if hooks_path is None and runtime_path is None:
        return 0
    root = nearest_existing_root(target)
    hooks_destination: SecureDestination | None = None
    runtime_destination: SecureDestination | None = None
    destinations: list[SecureDestination] = []
    if hooks_path is not None:
        hooks_destination = SecureDestination(hooks_path, root, "Antigravity hooks.json")
        destinations.append(hooks_destination)
    if runtime_path is not None:
        runtime_destination = SecureDestination(
            runtime_path, root, "Antigravity hook runtime"
        )
        destinations.append(runtime_destination)

    def apply(transaction: SecureTransaction) -> int:
        removed = 0
        if hooks_destination is not None and hooks_path is not None:
            document = _load_existing(
                transaction.initial_content(hooks_destination), hooks_path
            )
            if MANAGED_NAMESPACE in document:
                document.pop(MANAGED_NAMESPACE)
                removed += 1
                if document:
                    transaction.atomic_write(
                        hooks_destination,
                        (
                            json.dumps(
                                document, indent=2, ensure_ascii=False, sort_keys=True
                            )
                            + "\n"
                        ).encode(),
                    )
                else:
                    transaction.unlink(hooks_destination)
        if runtime_destination is not None and _is_managed_runtime(
            transaction.initial_content(runtime_destination)
        ):
            transaction.unlink(runtime_destination)
            removed += 1
        return removed

    removed = run_secure_transaction(destinations, apply)
    if runtime_path is not None:
        runtime_dir = runtime_path.parent
        if runtime_dir.is_dir() and not runtime_dir.is_symlink():
            try:
                runtime_dir.rmdir()
            except OSError:
                pass
    return removed


def _runtime_argument(command: str) -> str | None:
    try:
        parts = shlex.split(command)
    except ValueError:
        return None
    return next((part for part in parts if part.endswith(RUNTIME_NAME)), None)


def diagnose(hooks_path: Path) -> list[str]:
    """Return handlers in the managed namespace that cannot start.

    Each handler's runtime argument is resolved the way Antigravity runs it:
    from the directory that holds ``hooks.json``. An empty list means the
    namespace is absent or every handler finds its runtime; ``is_current``
    reports a namespace an older release wrote.
    """
    try:
        document = _load_existing(hooks_path.read_bytes(), hooks_path)
    except (OSError, ValueError) as error:
        return [str(error)]
    managed = document.get(MANAGED_NAMESPACE)
    if managed is None:
        return []
    if not isinstance(managed, dict):
        return [f"{hooks_path}: ai-toolkit namespace must be an object; reinstall"]
    problems: list[str] = []
    for event, entries in managed.items():
        for entry in entries if isinstance(entries, list) else []:
            handlers = entry.get("hooks", [entry]) if isinstance(entry, dict) else []
            for handler in handlers if isinstance(handlers, list) else []:
                command = handler.get("command") if isinstance(handler, dict) else None
                argument = _runtime_argument(command) if isinstance(command, str) else None
                if argument is None:
                    problems.append(f"{hooks_path}: {event} command names no runtime")
                    continue
                expanded = os.path.expanduser(os.path.expandvars(argument))
                runtime = hooks_path.parent / expanded
                if not runtime.is_file():
                    problems.append(
                        f"{hooks_path}: {event} runs {argument!r}, which does not "
                        f"exist from the hooks.json directory ({runtime})"
                    )
    return problems


def is_current(hooks_path: Path) -> bool:
    """True when hooks.json holds no managed namespace or the current one."""
    try:
        document = _load_existing(hooks_path.read_bytes(), hooks_path)
    except (OSError, ValueError):
        return False
    managed = document.get(MANAGED_NAMESPACE)
    return managed is None or managed == build_managed_hooks(COMMAND_PREFIX)


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    path = generate(target)
    relative_path = path.relative_to(lexical_absolute(target))
    print(f"Generated: {relative_path} ({len(HOOK_EVENTS)} events)")


if __name__ == "__main__":
    main()
