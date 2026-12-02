#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Generate native Grok Build Terminal UI hooks under ``.grok/hooks``.

Grok also reads ``.cursor/hooks.json``. This native adapter intentionally emits
only the fail-closed destructive-command guard. Duplicating Cursor's passive and
quality hooks would run the same work twice in Terminal UI sessions.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp_editors import ConfigUpdate, apply_config_updates
from secure_fs import apply_owned_edits, lexical_absolute

CONFIG_NAME = "ai-toolkit.json"
RUNTIME_NAME = "grok_hook.py"
RUNTIME_MARKER = "# ai-toolkit-managed: grok-hook"
PROJECT_RUNTIME = ".grok/hooks/ai-toolkit/grok_hook.py"
USER_RUNTIME = "$HOME/.grok/hooks/ai-toolkit/grok_hook.py"

HOOK_RUNTIME = r'''#!/usr/bin/env python3
# ai-toolkit-managed: grok-hook
"""Self-contained fail-closed guard for Grok Build Terminal UI."""
from __future__ import annotations

import json
import re
import sys
from typing import Any


DESTRUCTIVE_PATTERNS = tuple(re.compile(pattern) for pattern in (
    r"\brm\s+(?:-[rRf]{2,}|-r\s+-f|-f\s+-r|--recursive|--force)\b",
    r"\bsudo\s+rm\b",
    r"\b(?:xargs\s+rm|find\s+.+(?:-delete|-exec\s+rm))\b",
    r"\b(?:mkfs|shred)\b",
    r"\bdd\s+if=",
    r"\bgit\s+push\s+.*(?:--force(?:\s|$)|-f(?:\s|$))",
    r"\bgit\s+(?:reset\s+--hard|clean\s+-[a-z]*f|branch\s+-D)\b",
    r"\bchmod\s+(?:-R\s+)?(?:777|000)\b",
    r"\bdocker\s+(?:system\s+prune|rm\s+-f|rmi\s+-f)\b",
    r"\bkubectl\s+delete\s+(?:namespace|ns|all|node)\b",
    r"\bterraform\s+destroy\b",
    r"\bsystemctl\s+(?:stop|disable)\s+",
    r">\s*/dev/sd[a-z]",
))
DESTRUCTIVE_PATTERNS_NOCASE = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA|INDEX)\b",
    r"\bTRUNCATE\s+",
    r"\bDELETE\s+FROM\s+\S+\s*(?:;|$|WHERE\s+1)\b",
    r"\bformat\s+/",
))


def _payload() -> dict[str, Any]:
    raw = sys.stdin.read()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("hook input must be a JSON object")
    return value


def _command_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if not isinstance(value, dict):
        return ""
    for key in ("command", "commandLine", "command_line", "script", "code"):
        command = value.get(key)
        if isinstance(command, str):
            return command
    return ""


def _destructive(command: str) -> bool:
    normalized = " ".join(command.replace("\\", "").split())
    if not normalized:
        return False
    if not re.search(r"&&|\|\||;|\|", normalized):
        if re.match(r"\s*(?:echo|printf|git\s+(?:commit|tag))(?:\s|$)", normalized):
            return False
    normalized = re.sub(r"--force-with-lease(?:=\S+)?|--force-if-includes", "", normalized)
    return any(pattern.search(normalized) for pattern in DESTRUCTIVE_PATTERNS) or any(
        pattern.search(normalized) for pattern in DESTRUCTIVE_PATTERNS_NOCASE
    )


def main() -> None:
    payload = _payload()
    arguments = payload.get("toolInput", payload.get("tool_input", {}))
    if _destructive(_command_text(arguments)):
        print(json.dumps({
            "decision": "deny",
            "reason": "Potentially destructive command requires explicit user review.",
        }, separators=(",", ":")))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
'''


def _runtime_command(scope: str = "project") -> str:
    if scope == "global":
        return f'exec python3 "{USER_RUNTIME}"'
    if scope != "project":
        raise ValueError(f"Unsupported Grok hook scope: {scope}")
    return (
        f'if [ -f "{PROJECT_RUNTIME}" ]; then '
        f'exec python3 "{PROJECT_RUNTIME}"; '
        f'else exec python3 "{USER_RUNTIME}"; fi'
    )


def _document(scope: str = "project") -> dict[str, object]:
    return {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "Bash",
                    "hooks": [
                        {
                            "type": "command",
                            "command": _runtime_command(scope),
                            "timeout": 5,
                            "failClosed": True,
                        }
                    ],
                }
            ]
        }
    }


def _is_managed_config(content: bytes) -> bool:
    try:
        document = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return False
    hooks = document.get("hooks") if isinstance(document, dict) else None
    groups = hooks.get("PreToolUse") if isinstance(hooks, dict) else None
    if not isinstance(groups, list) or not groups:
        return False
    commands = [
        handler.get("command")
        for group in groups
        if isinstance(group, dict)
        for handler in group.get("hooks", [])
        if isinstance(handler, dict)
    ]
    return bool(commands) and all(
        isinstance(command, str)
        and (PROJECT_RUNTIME in command or USER_RUNTIME in command)
        for command in commands
    )


def _is_managed_runtime(content: bytes) -> bool:
    return RUNTIME_MARKER.encode() in content[:256]


def generate(target_dir: Path, *, scope: str = "project") -> Path:
    """Write the native Grok hook manifest and managed runtime."""
    target = lexical_absolute(target_dir)
    grok_dir = target / ".grok"
    hooks_dir = grok_dir / "hooks"
    runtime_dir = hooks_dir / "ai-toolkit"
    config_path = hooks_dir / CONFIG_NAME
    runtime_path = runtime_dir / RUNTIME_NAME
    for path in (target, grok_dir, hooks_dir, runtime_dir, config_path, runtime_path):
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlinked Grok hook path: {path}")
    for directory in (grok_dir, hooks_dir, runtime_dir):
        if directory.exists() and not directory.is_dir():
            raise RuntimeError(f"Grok hook path is not a directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True)

    config_original = config_path.read_bytes() if config_path.exists() else None
    runtime_original = runtime_path.read_bytes() if runtime_path.exists() else None
    if config_original is not None and not _is_managed_config(config_original):
        raise RuntimeError(f"Refusing user-owned Grok hook manifest: {config_path}")
    if runtime_original is not None and not _is_managed_runtime(runtime_original):
        raise RuntimeError(f"Refusing user-owned Grok hook runtime: {runtime_path}")
    config_content = (
        json.dumps(_document(scope), indent=4, ensure_ascii=False, sort_keys=True) + "\n"
    ).encode("utf-8")
    apply_config_updates([
        ConfigUpdate(config_path, config_original, config_content),
        ConfigUpdate(runtime_path, runtime_original, HOOK_RUNTIME.encode("utf-8")),
    ])
    runtime_path.chmod(0o755)
    return config_path


def _remove_config(content: bytes) -> bytes | None:
    return None if _is_managed_config(content) else content


def _remove_runtime(content: bytes) -> bytes | None:
    return None if _is_managed_runtime(content) else content


def _apply(target_dir: Path, *, dry_run: bool) -> int:
    target = lexical_absolute(target_dir)
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError(f"Unsafe Grok target directory: {target}")
    hooks_dir = target / ".grok" / "hooks"
    runtime_dir = hooks_dir / "ai-toolkit"
    return apply_owned_edits(
        {
            hooks_dir / CONFIG_NAME: _remove_config,
            runtime_dir / RUNTIME_NAME: _remove_runtime,
        },
        target,
        label="Grok hooks",
        prune=(runtime_dir, hooks_dir, target / ".grok"),
        dry_run=dry_run,
    )


def discover(target_dir: Path) -> int:
    """Count managed Grok hook artifacts."""
    return _apply(target_dir, dry_run=True)


def cleanup(target_dir: Path) -> int:
    """Remove only the managed Grok hook manifest and runtime."""
    return _apply(target_dir, dry_run=False)


def main() -> None:
    target = lexical_absolute(Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd())
    path = generate(target)
    print(f"Generated: {path.relative_to(target)}")


if __name__ == "__main__":
    main()
