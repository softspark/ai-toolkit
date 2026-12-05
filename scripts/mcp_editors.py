#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Editor-specific MCP config adapters for ai-toolkit."""

from __future__ import annotations

import copy
import errno
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from jsonc_edit import JsoncDocument

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.11+ should have tomllib
    tomllib = None  # type: ignore[assignment]


def _claude_app_config_relpath() -> str:
    """Home-relative Claude app MCP config path for the running platform."""
    if sys.platform == "darwin":
        return "Library/Application Support/Claude/claude_desktop_config.json"
    if os.name == "nt":
        return "AppData/Roaming/Claude/claude_desktop_config.json"
    return ".config/Claude/claude_desktop_config.json"


CLAUDE_APP_CONFIG_RELPATH = _claude_app_config_relpath()


EDITOR_SPECS: dict[str, dict[str, str | None]] = {
    "claude": {
        "label": "Claude Code",
        "project_path": ".mcp.json",
        "global_path": ".claude.json",
        "format": "json",
        "doc_scope": "project + global",
    },
    "cursor": {
        "label": "Cursor",
        "project_path": ".cursor/mcp.json",
        "global_path": ".cursor/mcp.json",
        "format": "json",
        "doc_scope": "project + global",
    },
    "copilot": {
        "label": "GitHub Copilot",
        "project_path": ".github/mcp.json",
        "global_path": ".copilot/mcp-config.json",
        "format": "json",
        "doc_scope": "project + global",
    },
    "gemini": {
        "label": "Gemini CLI",
        "project_path": ".gemini/settings.json",
        "global_path": ".gemini/settings.json",
        "format": "json",
        "doc_scope": "project + global",
    },
    "antigravity": {
        "label": "Google Antigravity",
        "project_path": ".agents/mcp_config.json",
        "global_path": ".gemini/config/mcp_config.json",
        "format": "json",
        "doc_scope": "project + global",
    },
    "roo": {
        "label": "Roo Code",
        "project_path": ".roo/mcp.json",
        "global_path": None,
        "format": "json",
        "doc_scope": "project",
    },
    "windsurf": {
        "label": "Windsurf",
        "project_path": None,
        "global_path": ".codeium/windsurf/mcp_config.json",
        "format": "json",
        "doc_scope": "global",
    },
    "cline": {
        "label": "Cline",
        "project_path": None,
        "global_path": ".cline/data/settings/cline_mcp_settings.json",
        "format": "json",
        "doc_scope": "global",
    },
    "augment": {
        "label": "Augment",
        "project_path": ".augment/settings.json",
        "global_path": ".augment/settings.json",
        "format": "jsonc",
        "doc_scope": "project + global",
    },
    "codex": {
        "label": "Codex CLI",
        "project_path": ".codex/config.toml",
        "global_path": ".codex/config.toml",
        "format": "toml",
        "doc_scope": "project + global",
    },
    "claude-app": {
        "label": "Claude Chat / Cowork",
        "project_path": None,
        "global_path": CLAUDE_APP_CONFIG_RELPATH,
        "format": "json",
        "doc_scope": "global",
    },
}


CODEX_MCP_BLOCK_START = "# >>> ai-toolkit managed Codex MCP servers >>>"
CODEX_MCP_BLOCK_END = "# <<< ai-toolkit managed Codex MCP servers <<<"

_TOML_BARE_KEY_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_ENDPOINT_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^{}]*))?\}")
_CODEX_SHARED_SERVER_KEYS = frozenset(
    {
        "startup_timeout_sec",
        "startup_timeout_ms",
        "tool_timeout_sec",
        "enabled",
        "required",
        "enabled_tools",
        "disabled_tools",
        "scopes",
        "oauth_resource",
        "default_tools_approval_mode",
        "tools",
    }
)
_CODEX_STDIO_SERVER_KEYS = frozenset(
    {
        "command",
        "args",
        "env",
        "env_vars",
        "cwd",
        "experimental_environment",
    }
)
_CODEX_HTTP_SERVER_KEYS = frozenset(
    {
        "url",
        "auth",
        "bearer_token_env_var",
        "http_headers",
        "env_http_headers",
    }
)
_CODEX_PORTABLE_TRANSPORT_KEYS = {
    "http": "url",
    "local": "command",
    "stdio": "command",
}
_CODEX_APPROVAL_MODES = frozenset({"auto", "prompt", "writes", "approve"})
_CODEX_POLICY_KEYS = frozenset({
    "enabled", "enabled_tools", "disabled_tools", "default_tools_approval_mode", "tools",
})
_UNSUPPORTED_DIRECTORY_FSYNC_ERRNOS = frozenset(
    {
        errno.EBADF,
        errno.EINVAL,
        getattr(errno, "ENOTSUP", errno.EINVAL),
        getattr(errno, "EOPNOTSUPP", errno.EINVAL),
    }
)


PROJECT_SCOPED_EDITORS = {
    name for name, spec in EDITOR_SPECS.items() if spec.get("project_path")
}


@dataclass(frozen=True, slots=True)
class ConfigUpdate:
    """A preflighted config-file replacement used by an MCP transaction."""

    path: Path
    original: bytes | None
    content: bytes | None


def supported_editors() -> list[str]:
    """Return all editor ids with native MCP adapters."""
    return sorted(EDITOR_SPECS)


def editor_rows() -> list[dict[str, str]]:
    """Return display metadata for `ai-toolkit mcp editors`."""
    rows: list[dict[str, str]] = []
    for name in supported_editors():
        spec = EDITOR_SPECS[name]
        rows.append(
            {
                "name": name,
                "label": str(spec["label"]),
                "scope": str(spec["doc_scope"]),
                "project_path": str(spec.get("project_path") or "—"),
                "global_path": str(spec.get("global_path") or "—"),
                "format": str(spec["format"]),
            }
        )
    return rows


def _resolve_global_config_root(
    *,
    home: Path | None,
    env_name: str,
    default_dir: str,
) -> Path:
    """Resolve an editor config root without following an environment symlink."""
    if home is not None:
        return (home / default_dir).expanduser().absolute()

    configured = os.environ.get(env_name, "").strip()
    if not configured:
        return (Path.home() / default_dir).absolute()

    return _validate_configured_config_root(env_name, configured)


def _validate_configured_config_root(env_name: str, configured: str) -> Path:
    """Validate an operator-supplied config root without resolving symlinks."""
    config_root = Path(configured).expanduser()
    if not config_root.is_absolute():
        raise ValueError(f"Configured {env_name} must be absolute: {configured}")
    config_root = config_root.absolute()
    if config_root.is_symlink():
        raise RuntimeError(
            f"Configured {env_name} must not be a symlink: {config_root}"
        )
    if not config_root.exists():
        raise FileNotFoundError(f"Configured {env_name} does not exist: {config_root}")
    if not config_root.is_dir():
        raise NotADirectoryError(
            f"Configured {env_name} is not a directory: {config_root}"
        )
    return config_root


def _resolve_claude_app_config_path(*, home: Path | None) -> Path:
    """Resolve ``claude_desktop_config.json`` for the Claude app.

    The Claude app honors ``CLAUDE_USER_DATA_DIR`` for its user-data root, so we
    honor it too. Unlike ``COPILOT_HOME``/``CODEX_HOME`` the default directory is
    platform-specific and need not exist yet -- ``_atomic_write_bytes`` creates it
    -- so only an explicitly configured root is validated.
    """
    if home is not None:
        return (home / CLAUDE_APP_CONFIG_RELPATH).expanduser().absolute()

    configured = os.environ.get("CLAUDE_USER_DATA_DIR", "").strip()
    if configured:
        root = _validate_configured_config_root("CLAUDE_USER_DATA_DIR", configured)
        return root / "claude_desktop_config.json"

    if os.name == "nt":  # pragma: no cover - exercised on Windows only
        appdata = os.environ.get("APPDATA", "").strip()
        if appdata:
            return (Path(appdata) / "Claude" / "claude_desktop_config.json").absolute()

    return (Path.home() / CLAUDE_APP_CONFIG_RELPATH).absolute()


def _claude_switch_account_dirs() -> list[str | None]:
    """claude-switch account directories, default account first (None = ~/.claude)."""
    try:
        from claude_switch import read_registry, registry_path

        registry = read_registry(registry_path())
    except (ImportError, ValueError, OSError):
        return []
    names = [registry.default, *(n for n in registry.accounts if n != registry.default)]
    return [registry.accounts[name] for name in names]


def claude_user_configs(home: Path | None = None) -> list[Path]:
    """Return every user-scope Claude Code config a global MCP change must reach.

    Claude Code reads user-scope MCP servers from ``$CLAUDE_CONFIG_DIR/.claude.json``
    when that variable is set, otherwise from ``~/.claude.json``. claude-switch
    launches each account with its own ``CLAUDE_CONFIG_DIR``, so a global
    server goes to every registered account (the default account first) and to
    an active ``CLAUDE_CONFIG_DIR``. An active directory outside ``HOME``
    belongs to another environment (a sandbox that redirected ``HOME``) and is
    left alone. An explicit ``home`` (tests, sandboxes) ignores both and
    resolves ``<home>/.claude.json`` only.
    """
    base = home or Path.home()
    if home is not None:
        return [base / ".claude.json"]
    paths = [
        (Path(directory) if directory else base) / ".claude.json"
        for directory in _claude_switch_account_dirs()
    ]
    configured = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
    if configured and Path(configured).expanduser().resolve().is_relative_to(base.resolve()):
        paths.append(Path(configured).expanduser() / ".claude.json")
    unique: list[Path] = []
    for path in paths or [base / ".claude.json"]:
        if path.absolute() not in {p.absolute() for p in unique}:
            unique.append(path)
    return unique


def resolve_editor_paths(
    editor: str,
    scope: str,
    *,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> list[Path]:
    """Resolve every native config path an editor + scope change must write."""
    if editor == "claude" and scope == "global":
        return claude_user_configs(home)
    return [resolve_editor_path(editor, scope, project_dir=project_dir, home=home)]


def resolve_editor_path(
    editor: str,
    scope: str,
    *,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> Path:
    """Resolve the native config path for an editor + scope.

    For Claude's global scope this is the primary user config (see
    ``claude_user_configs``); writers use ``resolve_editor_paths``.
    """
    if editor not in EDITOR_SPECS:
        raise ValueError(f"Unsupported editor: {editor}")
    spec = EDITOR_SPECS[editor]
    if scope == "project":
        rel = spec.get("project_path")
        if not rel:
            raise ValueError(
                f"Editor '{editor}' does not support project-scoped MCP config"
            )
        base = project_dir or Path.cwd()
        return base / str(rel)
    if scope == "global":
        rel = spec.get("global_path")
        if not rel:
            raise ValueError(f"Editor '{editor}' does not support global MCP config")
        if editor == "copilot":
            copilot_home = _resolve_global_config_root(
                home=home,
                env_name="COPILOT_HOME",
                default_dir=".copilot",
            )
            return copilot_home / "mcp-config.json"
        if editor == "codex":
            codex_home = _resolve_global_config_root(
                home=home,
                env_name="CODEX_HOME",
                default_dir=".codex",
            )
            return codex_home / "config.toml"
        if editor == "claude-app":
            return _resolve_claude_app_config_path(home=home)
        if editor == "claude":
            return claude_user_configs(home)[0]
        return (home or Path.home()) / str(rel)
    raise ValueError(f"Unsupported scope: {scope}")


def load_project_mcp_servers(project_dir: Path) -> dict:
    """Load `.mcp.json` servers from a project directory."""
    config_path = project_dir / ".mcp.json"
    _assert_safe_config_path(config_path)
    if not config_path.exists():
        raise FileNotFoundError(f"{config_path} not found")
    data = load_json_config(config_path)
    servers = data.get("mcpServers", {})
    if not isinstance(servers, dict):
        raise ValueError(f"{config_path} has invalid mcpServers data")
    return servers


def install_servers(
    editors: list[str],
    servers: dict,
    *,
    scope: str,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> list[Path]:
    """Merge servers into native editor config files."""
    updates = prepare_install_servers(
        editors,
        servers,
        scope=scope,
        project_dir=project_dir,
        home=home,
    )
    apply_config_updates(updates)
    return [update.path for update in updates]


def prepare_install_servers(
    editors: list[str],
    servers: dict,
    *,
    scope: str,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> list[ConfigUpdate]:
    """Preflight all native editor merges without mutating any destination."""
    updates: list[ConfigUpdate] = []
    seen_paths: set[Path] = set()
    for editor in editors:
        for path in resolve_editor_paths(
            editor,
            scope,
            project_dir=project_dir,
            home=home,
        ):
            identity = path.absolute()
            if identity in seen_paths:
                continue
            seen_paths.add(identity)
            if EDITOR_SPECS[editor]["format"] == "toml":
                updates.append(_prepare_merge_toml_servers(path, servers))
            else:
                updates.append(_prepare_merge_json_servers(path, editor, servers))
    return updates


def remove_servers(
    editors: list[str],
    server_names: list[str],
    *,
    scope: str,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> list[Path]:
    """Remove servers from native editor config files."""
    updates = prepare_remove_servers(
        editors,
        server_names,
        scope=scope,
        project_dir=project_dir,
        home=home,
    )
    apply_config_updates(updates)
    return [update.path for update in updates]


def prepare_remove_servers(
    editors: list[str],
    server_names: list[str],
    *,
    scope: str,
    project_dir: Path | None = None,
    home: Path | None = None,
) -> list[ConfigUpdate]:
    """Preflight all native editor removals without mutating any destination."""
    updates: list[ConfigUpdate] = []
    seen_paths: set[Path] = set()
    for editor in editors:
        for path in resolve_editor_paths(
            editor,
            scope,
            project_dir=project_dir,
            home=home,
        ):
            identity = path.absolute()
            if identity in seen_paths:
                continue
            seen_paths.add(identity)
            if EDITOR_SPECS[editor]["format"] == "toml":
                updates.append(_prepare_remove_toml_servers(path, server_names))
            else:
                updates.append(_prepare_remove_json_servers(path, editor, server_names))
    return updates


def sync_project_mcp_to_editors(project_dir: Path, editors: list[str]) -> list[Path]:
    """Mirror `.mcp.json` into project-scoped editor configs.

    Claude project settings are always synced when `.mcp.json` exists.
    """
    config_path = project_dir / ".mcp.json"
    _assert_safe_config_path(config_path)
    if not config_path.exists():
        return []

    servers = load_project_mcp_servers(project_dir)
    selected = {"claude"}
    selected.update(e for e in editors if e in PROJECT_SCOPED_EDITORS)
    return install_servers(
        sorted(selected),
        servers,
        scope="project",
        project_dir=project_dir,
    )


_TEMPLATE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")
TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "app" / "mcp-templates"


def _recorded_template_servers(
    template_names: list[str],
    templates_dir: Path,
) -> dict[str, dict]:
    """Return the servers of built-in templates recorded as globally installed."""
    servers: dict[str, dict] = {}
    for name in template_names:
        if not isinstance(name, str) or not _TEMPLATE_NAME_RE.fullmatch(name):
            continue
        path = templates_dir / f"{name}.json"
        if path.is_symlink() or not path.is_file():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        bucket = data.get("mcpServers") if isinstance(data, dict) else None
        if isinstance(bucket, dict):
            servers.update(
                (key, value) for key, value in bucket.items() if isinstance(value, dict)
            )
    return servers


def _global_config_groups(home: Path | None) -> dict[Path, list[str]]:
    """Map each existing global MCP config path to the editors that write it."""
    groups: dict[Path, list[str]] = {}
    for editor in supported_editors():
        if not EDITOR_SPECS[editor].get("global_path"):
            continue
        try:
            paths = resolve_editor_paths(editor, "global", home=home)
        except FileNotFoundError:
            continue  # configured *_HOME does not exist: nothing installed there
        for path in paths:
            groups.setdefault(path.absolute(), []).append(editor)
    return groups


def _template_removal(
    path: Path,
    editors: list[str],
    servers: dict[str, dict],
) -> tuple[ConfigUpdate, int] | None:
    if EDITOR_SPECS[editors[0]]["format"] == "toml":
        original, text = _load_toml_document(path)
        if original is None:
            return None
        base, managed = _split_codex_managed_block(text, path)
        owned = [
            name for name, server in servers.items()
            if name in managed and managed[name] == _normalize_toml_server(server)
        ]
        if not owned:
            return None
        for name in owned:
            del managed[name]
        rendered = _compose_codex_toml(base, managed)
        return ConfigUpdate(path, original, rendered.encode("utf-8")), len(owned)
    is_jsonc = EDITOR_SPECS[editors[0]]["format"] == "jsonc"
    if is_jsonc:
        original, document = _load_jsonc_document(path)
        data = document.value
    else:
        original, data = _load_json_document(path)
    if not isinstance(data, dict):  # pragma: no cover - loaders enforce this
        return None
    bucket = data.get("mcpServers")
    if original is None or not isinstance(bucket, dict):
        return None
    owned = [
        name for name, server in servers.items()
        if name in bucket
        and any(bucket[name] == _normalize_server(editor, server) for editor in editors)
    ]
    if not owned:
        return None
    if is_jsonc:
        for name in owned:
            document.remove_member(("mcpServers",), name)
        content = document.to_bytes()
    else:
        for name in owned:
            del bucket[name]
        content = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    return ConfigUpdate(path, original, content), len(owned)


def _prepare_template_cleanup(
    template_names: list[str],
    home: Path | None,
    templates_dir: Path | None,
) -> tuple[list[ConfigUpdate], int]:
    servers = _recorded_template_servers(template_names, templates_dir or TEMPLATES_DIR)
    return prepare_owned_server_removal(servers, home=home)


def prepare_owned_server_removal(
    servers: dict[str, dict],
    *,
    home: Path | None = None,
) -> tuple[list[ConfigUpdate], int]:
    """Preflight removal of toolkit-written copies of ``servers`` from global configs.

    An entry goes only when its name is in ``servers`` and its value equals what
    ``install_servers`` wrote for that editor (Codex: inside the managed block).
    Returns ``(updates, removed_entries)`` for :func:`apply_config_updates`.
    """
    if not servers:
        return [], 0
    updates: list[ConfigUpdate] = []
    removed = 0
    for path, editors in _global_config_groups(home).items():
        result = _template_removal(path, editors, servers)
        if result is None:
            continue
        updates.append(result[0])
        removed += result[1]
    return updates, removed


def cleanup_template_servers(
    template_names: list[str],
    *,
    home: Path | None = None,
    templates_dir: Path | None = None,
) -> int:
    """Remove globally installed built-in template servers from editor configs.

    ``template_names`` is the ownership record (``state.json`` ``mcp_templates``,
    written by ``ai-toolkit mcp install`` at global scope). A server entry is
    removed only when its name comes from one of those templates AND its value
    still equals what the toolkit wrote for that editor, so a user-edited or
    user-added server of the same name survives. Codex entries are matched only
    inside the ai-toolkit managed block. Files are rewritten, never deleted.
    ``home=None`` honors ``CODEX_HOME``/``COPILOT_HOME``/``CLAUDE_USER_DATA_DIR``.
    Returns the number of server entries removed across all configs.
    """
    updates, removed = _prepare_template_cleanup(template_names, home, templates_dir)
    apply_config_updates(updates)
    return removed


def discover_template_servers(
    template_names: list[str],
    *,
    home: Path | None = None,
    templates_dir: Path | None = None,
) -> int:
    """Count what :func:`cleanup_template_servers` would remove, without writing."""
    return _prepare_template_cleanup(template_names, home, templates_dir)[1]


def _load_json_file(path: Path) -> dict:
    _original, data = _load_json_document(path)
    return data


def _load_json_document(path: Path) -> tuple[bytes | None, dict]:
    original = _read_optional_file(path)
    if original is None:
        return None, {}
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path} is not valid UTF-8 JSON: {error}") from error
    if not text.strip():
        # An empty file holds no settings yet (Antigravity creates mcp_config.json empty).
        return original, {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ValueError(f"{path} contains invalid JSON: {error}") from error
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return original, data


def _load_jsonc_document(path: Path) -> tuple[bytes | None, JsoncDocument]:
    original = _read_optional_file(path)
    if original is None:
        return None, JsoncDocument("{}")
    try:
        document = JsoncDocument.from_bytes(original)
    except ValueError as error:
        raise ValueError(f"{path} contains invalid JSONC: {error}") from error
    if not isinstance(document.value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return original, document


def load_json_config(path: Path) -> dict:
    """Load a native JSON config after validating its destination path."""
    return _load_json_file(path)


def prepare_json_config(path: Path, data: dict) -> ConfigUpdate:
    """Build a validated JSON replacement without writing it."""
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    original, _existing = _load_json_document(path)
    content = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    return ConfigUpdate(path=path, original=original, content=content)


def write_json_config(path: Path, data: dict) -> None:
    """Atomically write a native JSON MCP document without following symlinks."""
    apply_config_updates([prepare_json_config(path, data)])


def apply_config_updates(updates: list[ConfigUpdate]) -> None:
    """Apply preflighted file updates atomically, rolling back on any failure."""
    unique_updates = _coalesce_config_updates(updates)
    pending = [
        update
        for update in unique_updates
        if update.content is not None and update.content != update.original
    ]

    # Validate every snapshot before the first write. This catches symlinks,
    # concurrent changes, invalid destination types, and stale plans without
    # leaving a partially updated editor set.
    for update in pending:
        _verify_config_snapshot(update)

    attempted: list[ConfigUpdate] = []
    try:
        for update in pending:
            _verify_config_snapshot(update)
            attempted.append(update)
            content = update.content
            if content is None:  # pragma: no cover - filtered by pending above
                continue
            _atomic_write_bytes(update.path, content)
    except Exception as error:
        rollback_errors: list[str] = []
        for update in reversed(attempted):
            try:
                _rollback_config_update(update)
            except Exception as rollback_error:  # pragma: no cover - catastrophic I/O
                rollback_errors.append(f"{update.path}: {rollback_error}")
        if rollback_errors:
            details = "; ".join(rollback_errors)
            raise RuntimeError(
                f"MCP config update failed ({error}); rollback also failed: {details}"
            ) from error
        raise


def _coalesce_config_updates(updates: list[ConfigUpdate]) -> list[ConfigUpdate]:
    unique: dict[Path, ConfigUpdate] = {}
    for update in updates:
        identity = update.path.absolute()
        previous = unique.get(identity)
        if previous is None:
            unique[identity] = update
            continue
        if previous.original != update.original or previous.content != update.content:
            raise ValueError(f"Conflicting MCP config updates for {update.path}")
    return list(unique.values())


def _verify_config_snapshot(update: ConfigUpdate) -> None:
    current = _read_optional_file(update.path)
    if current != update.original:
        raise RuntimeError(
            f"MCP config changed after preflight; refusing to overwrite: {update.path}"
        )


def _rollback_config_update(update: ConfigUpdate) -> None:
    current = _read_optional_file(update.path)
    if current == update.original:
        return
    if current != update.content:
        raise RuntimeError(
            f"MCP config changed during rollback; refusing to overwrite: {update.path}"
        )
    if update.original is None:
        _assert_safe_config_path(update.path)
        update.path.unlink()
        _fsync_directory(update.path.parent)
        return
    _atomic_write_bytes(update.path, update.original)


def resolve_endpoint_url(value: str) -> str:
    """Resolve portable endpoint variables once, without executing shell code."""
    def replace(match: re.Match[str]) -> str:
        name, default = match.groups()
        resolved = os.environ.get(name) or default
        if resolved is None:
            raise ValueError(f"MCP endpoint environment variable '{name}' is unset or empty")
        return resolved

    return _ENDPOINT_ENV_RE.sub(replace, value)


def _resolve_server_endpoints(server: dict) -> dict:
    data = copy.deepcopy(server)
    for key in ("url", "serverUrl", "httpUrl"):
        if isinstance(data.get(key), str):
            data[key] = resolve_endpoint_url(data[key])
    return data


def _normalize_server(editor: str, server: dict) -> dict:
    server = _resolve_server_endpoints(server)
    if editor == "antigravity":
        return _normalize_antigravity_server(server)
    if editor == "claude-app":
        return _normalize_claude_app_server(server)
    data = copy.deepcopy(server)
    if editor == "copilot":
        if "url" in data:
            data.setdefault("type", "http")
        elif "command" in data:
            data.setdefault("type", "local")
        data.setdefault("tools", ["*"])
    return data


MCP_REMOTE_PACKAGE = "mcp-remote"


def _normalize_claude_app_server(server: dict) -> dict:
    """Emit the Claude app's stdio-only MCP schema, bridging remote endpoints.

    ``claude_desktop_config.json`` validates each entry as ``{command, args,
    env}``; remote servers live in a separate app-managed ``remoteMcpServers``
    surface that is not file-configurable. Portable HTTP/SSE templates are
    therefore wrapped in ``mcp-remote``, which negotiates the transport itself,
    so one bridge shape covers both the ``http`` and ``sse`` spellings.
    """
    if not isinstance(server, dict):
        raise ValueError("Claude app MCP server configuration must be an object")

    data = copy.deepcopy(server)
    for key in ("_source", "transport", "type", "tools"):
        data.pop(key, None)

    url = data.pop("url", None)
    server_url = data.pop("serverUrl", None)
    if url is not None and server_url is not None:
        raise ValueError(
            "Claude app MCP server requires exactly one of 'url' or 'serverUrl'"
        )
    url = url if url is not None else server_url

    if "command" in data and url is not None:
        raise ValueError(
            "Claude app MCP server requires either 'command' or a URL, not both"
        )

    if url is not None:
        if not isinstance(url, str) or not url.strip():
            raise ValueError("Claude app MCP server URL must be a non-empty string")
        headers = data.pop("headers", None)
        args = ["-y", MCP_REMOTE_PACKAGE, url.strip()]
        if headers is not None:
            if not isinstance(headers, dict):
                raise ValueError("Claude app MCP 'headers' must be an object")
            for name, value in headers.items():
                if not isinstance(name, str) or not isinstance(value, str):
                    raise ValueError(
                        "Claude app MCP 'headers' must map strings to strings"
                    )
                args.extend(["--header", f"{name}: {value}"])
        bridged: dict = {"command": "npx", "args": args}
        if "env" in data:
            bridged["env"] = data["env"]
        return bridged

    command = data.get("command")
    if not isinstance(command, str) or not command.strip():
        raise ValueError(
            "Claude app MCP server requires a non-empty 'command' or a URL"
        )
    return {key: data[key] for key in ("command", "args", "env") if key in data}


def _normalize_antigravity_server(server: dict) -> dict:
    """Validate and emit Antigravity's current ``serverUrl`` MCP schema."""
    if not isinstance(server, dict):
        raise ValueError("Antigravity MCP server configuration must be an object")

    data = copy.deepcopy(server)
    data.pop("_source", None)
    data.pop("transport", None)
    if "httpUrl" in data:
        raise ValueError("Antigravity MCP does not support the legacy 'httpUrl' field")

    transport_keys = [key for key in ("command", "serverUrl", "url") if key in data]
    if len(transport_keys) != 1:
        raise ValueError(
            "Antigravity MCP server requires exactly one of "
            "'command', 'serverUrl', or 'url'"
        )
    transport_key = transport_keys[0]
    _require_antigravity_string(data, transport_key)

    # Current Antigravity documentation emits only serverUrl. Accept the old
    # portable `url` input so existing .mcp.json templates keep working, but
    # never persist that legacy spelling in native Antigravity configuration.
    if transport_key == "url":
        data["serverUrl"] = data.pop("url")
        transport_key = "serverUrl"

    if transport_key == "command":
        _validate_antigravity_stdio(data)
    else:
        _validate_antigravity_remote(data)
    if "disabled" in data and not isinstance(data["disabled"], bool):
        raise ValueError("Antigravity MCP 'disabled' must be a boolean")
    _validate_antigravity_string_list(data, "disabledTools")
    return data


def _validate_antigravity_stdio(data: dict) -> None:
    incompatible = {"headers", "authProviderType", "oauth"} & set(data)
    if incompatible:
        fields = ", ".join(sorted(incompatible))
        raise ValueError(f"Incompatible Antigravity STDIO MCP field(s): {fields}")
    _validate_antigravity_string_list(data, "args")
    _validate_antigravity_string_map(data, "env")
    if "cwd" in data:
        _require_antigravity_string(data, "cwd")


def _validate_antigravity_remote(data: dict) -> None:
    incompatible = {"args", "env", "cwd"} & set(data)
    if incompatible:
        fields = ", ".join(sorted(incompatible))
        raise ValueError(f"Incompatible Antigravity remote MCP field(s): {fields}")
    _validate_antigravity_string_map(data, "headers")
    if "authProviderType" in data:
        _require_antigravity_string(data, "authProviderType")
    if "oauth" in data and not isinstance(data["oauth"], dict):
        raise ValueError("Antigravity MCP 'oauth' must be an object")


def _require_antigravity_string(data: dict, key: str) -> None:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"Antigravity MCP '{key}' must be a non-empty string")


def _validate_antigravity_string_list(data: dict, key: str) -> None:
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ValueError(f"Antigravity MCP '{key}' must be a list of non-empty strings")


def _validate_antigravity_string_map(data: dict, key: str) -> None:
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, dict) or not all(
        isinstance(item_key, str) and item_key and isinstance(item_value, str)
        for item_key, item_value in value.items()
    ):
        raise ValueError(
            f"Antigravity MCP '{key}' must map non-empty strings to strings"
        )


def _prepare_merge_json_servers(
    path: Path,
    editor: str,
    servers: dict,
) -> ConfigUpdate:
    if EDITOR_SPECS[editor]["format"] == "jsonc":
        return _prepare_merge_jsonc_servers(path, editor, servers)
    original, data = _load_json_document(path)
    bucket = data.setdefault("mcpServers", {})
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid mcpServers data")
    for key, value in servers.items():
        # Claude's project config is also the portable source for later syncs.
        bucket[key] = (
            copy.deepcopy(value)
            if editor == "claude" and path.name == ".mcp.json"
            else _normalize_server(editor, value)
        )
    content = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    return ConfigUpdate(path=path, original=original, content=content)


def _prepare_merge_jsonc_servers(
    path: Path,
    editor: str,
    servers: dict,
) -> ConfigUpdate:
    original, document = _load_jsonc_document(path)
    if not document.has_member((), "mcpServers"):
        document.set_member((), "mcpServers", {})
    bucket = document.get(("mcpServers",))
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid mcpServers data")
    for key, value in servers.items():
        document.set_member(("mcpServers",), key, _normalize_server(editor, value))
    content = document.to_bytes()
    if original is None:
        content = (json.dumps(document.value, indent=2) + "\n").encode("utf-8")
    return ConfigUpdate(path=path, original=original, content=content)


def _prepare_remove_json_servers(
    path: Path,
    editor: str,
    server_names: list[str],
) -> ConfigUpdate:
    if EDITOR_SPECS[editor]["format"] == "jsonc":
        return _prepare_remove_jsonc_servers(path, server_names)
    original, data = _load_json_document(path)
    if original is None:
        return ConfigUpdate(path=path, original=None, content=None)
    bucket = data.get("mcpServers", {})
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid mcpServers data")
    changed = False
    for name in server_names:
        if name in bucket:
            del bucket[name]
            changed = True
    if not changed:
        return ConfigUpdate(path=path, original=original, content=original)
    data["mcpServers"] = bucket
    content = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    return ConfigUpdate(path=path, original=original, content=content)


def _prepare_remove_jsonc_servers(
    path: Path,
    server_names: list[str],
) -> ConfigUpdate:
    original, document = _load_jsonc_document(path)
    if original is None:
        return ConfigUpdate(path=path, original=None, content=None)
    if not document.has_member((), "mcpServers"):
        return ConfigUpdate(path=path, original=original, content=original)
    bucket = document.get(("mcpServers",))
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid mcpServers data")
    changed = False
    for name in server_names:
        changed = document.remove_member(("mcpServers",), name) or changed
    return ConfigUpdate(
        path=path,
        original=original,
        content=document.to_bytes() if changed else original,
    )


def _prepare_merge_toml_servers(path: Path, servers: dict) -> ConfigUpdate:
    original_bytes, original = _load_toml_document(path)
    base, managed = _split_codex_managed_block(original, path)
    previous = _parse_toml(original, path).get("mcp_servers", {})
    normalized = {
        _validate_server_name(name): _preserve_codex_policy(
            previous.get(name, {}), _normalize_toml_server(value)
        )
        for name, value in servers.items()
    }
    base = _remove_selected_toml_server_tables(base, set(normalized), path)
    managed.update(normalized)
    rendered = _compose_codex_toml(base, managed)
    _parse_toml(rendered, path)
    return ConfigUpdate(
        path=path,
        original=original_bytes,
        content=rendered.encode("utf-8"),
    )


def _preserve_codex_policy(previous: dict, incoming: dict) -> dict:
    """Keep omitted local policy without granting trust to a new connection."""
    connection_keys = _CODEX_STDIO_SERVER_KEYS | _CODEX_HTTP_SERVER_KEYS | {
        "scopes", "oauth_resource",
    }
    previous_connection = {
        key: previous[key] for key in connection_keys
        if key in previous and previous[key] not in (None, {}, [])
    }
    incoming_connection = {
        key: incoming[key] for key in connection_keys
        if key in incoming and incoming[key] not in (None, {}, [])
    }
    if previous_connection != incoming_connection:
        return incoming
    merged = dict(incoming)
    for key in _CODEX_POLICY_KEYS:
        if key not in incoming and key in previous:
            merged[key] = copy.deepcopy(previous[key])
    return _normalize_toml_server(merged)


def _prepare_remove_toml_servers(
    path: Path,
    server_names: list[str],
) -> ConfigUpdate:
    original_bytes, original = _load_toml_document(path)
    if original_bytes is None:
        return ConfigUpdate(path=path, original=None, content=None)
    base, managed = _split_codex_managed_block(original, path)
    normalized_names = {_validate_server_name(name) for name in server_names}
    base = _remove_selected_toml_server_tables(base, normalized_names, path)
    for name in normalized_names:
        managed.pop(name, None)
    rendered = _compose_codex_toml(base, managed)
    _parse_toml(rendered, path)
    return ConfigUpdate(
        path=path,
        original=original_bytes,
        content=rendered.encode("utf-8"),
    )


def _normalize_toml_server(server: dict) -> dict:
    if not isinstance(server, dict):
        raise ValueError("Codex MCP server configuration must be an object")

    source = _resolve_server_endpoints(server)
    source.pop("_source", None)
    _strip_compatible_codex_transport_type(source)
    if "tools" in source and not isinstance(source["tools"], dict):
        raise ValueError(
            "Codex MCP 'tools' must be a per-tool policy object, not a Copilot tool list"
        )

    data = {
        key: value for key, value in source.items()
        if value is not None and (key in _CODEX_POLICY_KEYS or value not in ({}, []))
    }
    has_command = "command" in data
    has_url = "url" in data
    if has_command == has_url:
        raise ValueError("Codex MCP server requires exactly one of 'command' or 'url'")

    transport_keys = (
        _CODEX_STDIO_SERVER_KEYS if has_command else _CODEX_HTTP_SERVER_KEYS
    )
    unknown = set(data) - transport_keys - _CODEX_SHARED_SERVER_KEYS
    if unknown:
        raise ValueError(
            "Unsupported Codex MCP field(s): " + ", ".join(sorted(unknown))
        )

    incompatible = set(data) & (
        _CODEX_HTTP_SERVER_KEYS if has_command else _CODEX_STDIO_SERVER_KEYS
    )
    if incompatible:
        transport = "STDIO" if has_command else "HTTP"
        raise ValueError(
            f"Incompatible {transport} Codex MCP field(s): "
            + ", ".join(sorted(incompatible))
        )

    if has_command:
        _require_nonempty_string(data, "command")
        _validate_optional_string_list(data, "args")
        _validate_optional_string_map(data, "env")
        _validate_env_vars(data)
        _validate_optional_string(data, "cwd")
        if "experimental_environment" in data:
            _require_choice(data, "experimental_environment", {"remote"})
    else:
        _require_nonempty_string(data, "url")
        _validate_optional_string(data, "bearer_token_env_var")
        _validate_optional_string_map(data, "http_headers")
        _validate_optional_string_map(data, "env_http_headers")
        if "auth" in data:
            _require_choice(data, "auth", {"oauth", "chatgpt"})

    for key in ("startup_timeout_sec", "tool_timeout_sec"):
        if key in data:
            value = data[key]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
            ):
                raise ValueError(f"Codex MCP '{key}' must be a positive number")
    if "startup_timeout_ms" in data:
        value = data["startup_timeout_ms"]
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(
                "Codex MCP 'startup_timeout_ms' must be a positive integer"
            )
    for key in ("enabled", "required"):
        if key in data and not isinstance(data[key], bool):
            raise ValueError(f"Codex MCP '{key}' must be a boolean")
    for key in ("enabled_tools", "disabled_tools"):
        _validate_optional_string_list(data, key)
    _validate_optional_string_list(data, "scopes")
    _validate_optional_string(data, "oauth_resource")
    if "default_tools_approval_mode" in data:
        _require_choice(data, "default_tools_approval_mode", _CODEX_APPROVAL_MODES)
    _validate_tool_policies(data)

    key_order = (
        "command",
        "args",
        "env_vars",
        "cwd",
        "experimental_environment",
        "url",
        "auth",
        "bearer_token_env_var",
        "startup_timeout_sec",
        "startup_timeout_ms",
        "tool_timeout_sec",
        "enabled",
        "required",
        "enabled_tools",
        "disabled_tools",
        "default_tools_approval_mode",
        "scopes",
        "oauth_resource",
        "env",
        "http_headers",
        "env_http_headers",
        "tools",
    )
    return {key: data[key] for key in key_order if key in data}


def _strip_compatible_codex_transport_type(source: dict) -> None:
    """Validate portable MCP transport metadata before rendering Codex TOML."""
    if "type" not in source:
        return

    transport_type = source.pop("type")
    if not isinstance(transport_type, str):
        raise ValueError("Codex MCP portable 'type' must be a string")
    expected_key = _CODEX_PORTABLE_TRANSPORT_KEYS.get(transport_type)
    if expected_key is None:
        raise ValueError(
            "Codex MCP supports portable types 'http', 'local', and 'stdio'; "
            f"got {transport_type!r}"
        )

    incompatible_key = "command" if expected_key == "url" else "url"
    if expected_key not in source or incompatible_key in source:
        raise ValueError(
            f"Codex MCP type '{transport_type}' requires '{expected_key}' "
            f"and excludes '{incompatible_key}'"
        )


def _validate_server_name(name: object) -> str:
    if not isinstance(name, str) or not name:
        raise ValueError("Codex MCP server names must be non-empty strings")
    if "\n" in name or "\r" in name:
        raise ValueError("Codex MCP server names cannot contain newlines")
    return name


def _require_nonempty_string(data: dict, key: str) -> None:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(f"Codex MCP '{key}' must be a non-empty string")


def _validate_optional_string(data: dict, key: str) -> None:
    if key in data:
        _require_nonempty_string(data, key)


def _validate_optional_string_list(data: dict, key: str) -> None:
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, list) or not all(
        isinstance(item, str) and item for item in value
    ):
        raise ValueError(f"Codex MCP '{key}' must be a list of non-empty strings")


def _validate_optional_string_map(data: dict, key: str) -> None:
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, dict) or not all(
        isinstance(item_key, str) and item_key and isinstance(item_value, str)
        for item_key, item_value in value.items()
    ):
        raise ValueError(f"Codex MCP '{key}' must map non-empty strings to strings")


def _validate_env_vars(data: dict) -> None:
    if "env_vars" not in data:
        return
    value = data["env_vars"]
    if not isinstance(value, list):
        raise ValueError("Codex MCP 'env_vars' must be a list")
    for entry in value:
        if isinstance(entry, str) and entry:
            continue
        if not isinstance(entry, dict) or set(entry) - {"name", "source"}:
            raise ValueError(
                "Codex MCP env_vars entries must be strings or name/source objects"
            )
        if not isinstance(entry.get("name"), str) or not entry["name"]:
            raise ValueError("Codex MCP env_vars object requires a non-empty name")
        if entry.get("source", "local") not in {"local", "remote"}:
            raise ValueError("Codex MCP env_vars source must be 'local' or 'remote'")


def _require_choice(data: dict, key: str, choices: set[str] | frozenset[str]) -> None:
    if data[key] not in choices:
        allowed = ", ".join(sorted(choices))
        raise ValueError(f"Codex MCP '{key}' must be one of: {allowed}")


def _validate_tool_policies(data: dict) -> None:
    if "tools" not in data:
        return
    tools = data["tools"]
    if not isinstance(tools, dict):
        raise ValueError("Codex MCP 'tools' must be an object")
    for name, policy in tools.items():
        if not isinstance(name, str) or not name or not isinstance(policy, dict):
            raise ValueError("Codex MCP tools must map names to policy objects")
        if set(policy) != {"approval_mode"}:
            raise ValueError(
                f"Codex MCP tool '{name}' supports only the approval_mode field"
            )
        _require_choice(policy, "approval_mode", _CODEX_APPROVAL_MODES)


def _format_toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value)
    if isinstance(value, list):
        return "[" + ", ".join(_format_toml_value(v) for v in value) + "]"
    if isinstance(value, dict):
        values = ", ".join(
            f"{_format_toml_key(str(key))} = {_format_toml_value(item)}"
            for key, item in value.items()
        )
        return "{ " + values + " }"
    raise TypeError(f"Unsupported TOML value: {value!r}")


def _format_toml_key(key: str) -> str:
    if _TOML_BARE_KEY_RE.fullmatch(key):
        return key
    return json.dumps(key)


def _render_toml_table(prefix: str, data: dict, lines: list[str]) -> None:
    scalars = [(k, v) for k, v in data.items() if not isinstance(v, dict)]
    tables = [(k, v) for k, v in data.items() if isinstance(v, dict) and v]

    if prefix:
        lines.append(f"[{prefix}]")
    for key, value in scalars:
        lines.append(f"{_format_toml_key(key)} = {_format_toml_value(value)}")

    for key, value in tables:
        if lines and lines[-1] != "":
            lines.append("")
        child_key = _format_toml_key(key)
        child_prefix = f"{prefix}.{child_key}" if prefix else child_key
        _render_toml_table(child_prefix, value, lines)


def _render_managed_codex_block(servers: dict[str, dict]) -> str:
    lines: list[str] = []
    lines.append(CODEX_MCP_BLOCK_START)
    for name in sorted(servers):
        if len(lines) > 1 and lines[-1] != "":
            lines.append("")
        prefix = f"mcp_servers.{_format_toml_key(name)}"
        _render_toml_table(prefix, servers[name], lines)
    lines.append(CODEX_MCP_BLOCK_END)
    return "\n".join(lines) + "\n"


def _compose_codex_toml(base: str, managed: dict[str, dict]) -> str:
    if not managed:
        return base
    if not base:
        return _render_managed_codex_block(managed)
    prefix = base
    if not prefix.endswith("\n"):
        prefix += "\n"
    if not prefix.endswith("\n\n"):
        prefix += "\n"
    return prefix + _render_managed_codex_block(managed)


def _split_codex_managed_block(text: str, path: Path) -> tuple[str, dict[str, dict]]:
    lines = text.splitlines(keepends=True)
    starts = [
        i for i, line in enumerate(lines) if line.strip() == CODEX_MCP_BLOCK_START
    ]
    ends = [i for i, line in enumerate(lines) if line.strip() == CODEX_MCP_BLOCK_END]
    if not starts and not ends:
        return text, {}
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise ValueError(f"{path} has malformed ai-toolkit Codex MCP markers")

    start, end = starts[0], ends[0]
    block_text = "".join(lines[start + 1 : end])
    block_data = _parse_toml(block_text, path) if block_text.strip() else {}
    if set(block_data) - {"mcp_servers"}:
        raise ValueError(f"{path} has unexpected data inside the managed MCP block")
    bucket = block_data.get("mcp_servers", {})
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid managed mcp_servers data")
    managed = {
        _validate_server_name(name): _normalize_toml_server(server)
        for name, server in bucket.items()
    }
    base = "".join(lines[:start] + lines[end + 1 :])
    _parse_toml(base, path)
    return base, managed


def _remove_selected_toml_server_tables(
    text: str,
    server_names: set[str],
    path: Path,
) -> str:
    if not server_names:
        return text
    lines = text.splitlines(keepends=True)
    headers = _toml_table_headers(lines)
    remove_lines: set[int] = set()
    for position, (line_index, table_path) in enumerate(headers):
        next_index = (
            headers[position + 1][0] if position + 1 < len(headers) else len(lines)
        )
        if (
            len(table_path) >= 2
            and table_path[0] == "mcp_servers"
            and table_path[1] in server_names
        ):
            remove_lines.update(range(line_index, next_index))

    rendered = "".join(
        line for index, line in enumerate(lines) if index not in remove_lines
    )
    data = _parse_toml(rendered, path)
    bucket = data.get("mcp_servers", {})
    if not isinstance(bucket, dict):
        raise ValueError(f"{path} has invalid mcp_servers data")
    remaining = server_names & set(bucket)
    if remaining:
        names = ", ".join(sorted(remaining))
        raise ValueError(
            f"Cannot safely replace inline/dotted Codex MCP server definition(s): {names}"
        )
    return rendered


def _toml_table_headers(lines: list[str]) -> list[tuple[int, tuple[str, ...]]]:
    headers: list[tuple[int, tuple[str, ...]]] = []
    multiline: str | None = None
    for index, line in enumerate(lines):
        if multiline is None:
            table_path = _toml_table_header_path(line)
            if table_path is not None:
                headers.append((index, table_path))
        multiline = _toml_multiline_state(line, multiline)
    return headers


def _toml_table_header_path(line: str) -> tuple[str, ...] | None:
    stripped = line.strip()
    if not stripped.startswith("[") or stripped.startswith("[["):
        return None
    if tomllib is None:  # pragma: no cover
        raise RuntimeError("tomllib is unavailable")
    probe = "__ai_toolkit_table_probe__"
    try:
        parsed = tomllib.loads(f"{stripped}\n{probe} = true\n")
    except tomllib.TOMLDecodeError:
        return None
    found = _find_toml_probe_path(parsed, probe, ())
    return found


def _find_toml_probe_path(
    data: dict, probe: str, path: tuple[str, ...]
) -> tuple[str, ...] | None:
    if data.get(probe) is True:
        return path
    for key, value in data.items():
        if isinstance(value, dict):
            found = _find_toml_probe_path(value, probe, path + (key,))
            if found is not None:
                return found
    return None


def _toml_multiline_state(line: str, state: str | None) -> str | None:
    index = 0
    while index < len(line):
        if state == "basic":
            if line.startswith('"""', index) and not _is_escaped(line, index):
                state = None
                index += 3
            else:
                index += 1
            continue
        if state == "literal":
            if line.startswith("'''", index):
                state = None
                index += 3
            else:
                index += 1
            continue

        if line[index] == "#":
            break
        if line.startswith('"""', index):
            state = "basic"
            index += 3
            continue
        if line.startswith("'''", index):
            state = "literal"
            index += 3
            continue
        if line[index] == '"':
            index = _skip_single_line_basic_string(line, index + 1)
            continue
        if line[index] == "'":
            closing = line.find("'", index + 1)
            index = len(line) if closing < 0 else closing + 1
            continue
        index += 1
    return state


def _skip_single_line_basic_string(line: str, index: int) -> int:
    while index < len(line):
        if line[index] == '"' and not _is_escaped(line, index):
            return index + 1
        index += 1
    return index


def _is_escaped(text: str, index: int) -> bool:
    backslashes = 0
    index -= 1
    while index >= 0 and text[index] == "\\":
        backslashes += 1
        index -= 1
    return backslashes % 2 == 1


def _load_toml_document(path: Path) -> tuple[bytes | None, str]:
    original = _read_optional_file(path)
    if original is None:
        return None, ""
    try:
        text = original.decode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path} is not valid UTF-8 TOML: {error}") from error
    _parse_toml(text, path)
    return original, text


def _read_optional_file(path: Path) -> bytes | None:
    _assert_safe_config_path(path)
    if not path.exists():
        return None
    if not path.is_file():
        raise RuntimeError(f"MCP config destination is not a file: {path}")
    return path.read_bytes()


def _parse_toml(text: str, path: Path) -> dict:
    if not text.strip():
        return {}
    if tomllib is None:  # pragma: no cover
        raise RuntimeError("tomllib is unavailable")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        raise ValueError(f"{path} contains invalid TOML: {error}") from error
    if not isinstance(data, dict):  # pragma: no cover - tomllib always returns dict
        raise ValueError(f"{path} must contain a TOML document")
    return data


def _assert_safe_config_path(path: Path) -> None:
    # The config itself, its editor directory, and the caller-provided project
    # or HOME root must not redirect writes through symlinks. Checking the
    # grandparent is necessary for layouts such as `.codex/config.toml`.
    for candidate in (path, path.parent, path.parent.parent):
        if candidate.is_symlink():
            raise RuntimeError(f"Refusing symlinked MCP config path: {candidate}")


def _atomic_write_bytes(path: Path, content: bytes) -> None:
    _assert_safe_config_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    _assert_safe_config_path(path)
    mode = path.stat().st_mode & 0o777 if path.exists() and path.is_file() else None
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        if mode is not None:
            if hasattr(os, "fchmod"):
                os.fchmod(fd, mode)
            else:  # Windows chmod supports the read-only bit.
                os.chmod(temp_path, mode)
        with os.fdopen(fd, "wb") as handle:
            fd = -1
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        _assert_safe_config_path(path)
        os.replace(temp_path, path)
        _fsync_directory(path.parent)
    except Exception:
        if fd >= 0:
            os.close(fd)
        temp_path.unlink(missing_ok=True)
        raise


def _fsync_directory(path: Path) -> None:
    if os.name == "nt":
        return
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    try:
        fd = os.open(path, flags)
    except OSError as error:
        if error.errno in _UNSUPPORTED_DIRECTORY_FSYNC_ERRNOS:
            return
        raise
    try:
        try:
            os.fsync(fd)
        except OSError as error:
            if error.errno not in _UNSUPPORTED_DIRECTORY_FSYNC_ERRNOS:
                raise
    finally:
        os.close(fd)
