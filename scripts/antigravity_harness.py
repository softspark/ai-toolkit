#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Run one bounded task through the unmodified Antigravity headless harness.

This is a task-executor bridge, not a model proxy. It never reads Antigravity
credentials and never enables the dangerous permission bypass.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

MAX_REQUEST_BYTES = 256 * 1024
MAX_ROLE_BYTES = 64 * 1024
MAX_STREAM_BYTES = 2 * 1024 * 1024
MAX_STDERR_CHARS = 4_000
MAX_TEXT_CHARS = 64_000
MAX_OWNED_SCAN_ENTRIES = 100_000
MIN_TIMEOUT_SECONDS = 10
MAX_TIMEOUT_SECONDS = 1_800
MIN_AGY_VERSION = (1, 5, 22)
SAFE_MODELS = frozenset({
    "gemini-4-neon-low",
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-neon-xhigh",
    "gemini-pro-orchestrator-neon",
})
SAFE_EFFORTS = frozenset({"low", "medium", "high", "xhigh"})
SAFE_ACCESS = frozenset({"read-only", "write"})
SAFE_PERMISSION_MODES = frozenset({"request-review", "plan", "default", "auto"})
SAFE_AGENT = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
SAFE_TASK_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
MANAGED_AGENT_MARKER = "<!-- ai-toolkit-managed: antigravity-agent -->"
CANONICAL_AGENT_NAMES = frozenset({
    "ai-engineer", "backend-specialist", "business-intelligence", "chaos-monkey",
    "chief-of-staff", "code-archaeologist", "code-reviewer", "command-expert",
    "data-analyst", "data-scientist", "database-architect", "debugger",
    "devops-implementer", "documenter", "explorer-agent", "fact-checker",
    "frontend-specialist", "game-developer", "incident-responder",
    "infrastructure-architect", "infrastructure-validator", "llm-ops-engineer",
    "mcp-specialist", "mcp-testing-engineer", "meta-architect", "ml-engineer",
    "mobile-developer", "night-watchman", "nlp-engineer", "orchestrator",
    "performance-optimizer", "predictive-analyst", "product-manager",
    "project-planner", "prompt-engineer", "qa-automation-engineer",
    "search-specialist", "security-architect", "security-auditor", "seo-specialist",
    "system-governor", "tech-lead", "technical-researcher", "test-engineer",
})
DENIAL_PATTERNS = (
    "requires approval",
    "approval required",
    "soft-denied",
    "soft denied",
    "permission denied",
    "tool action was denied",
)
REQUEST_KEYS = frozenset({
    "schema_version", "task_id", "runtime", "cwd", "model", "effort",
    "agent", "access", "owned_paths", "prompt", "acceptance_criteria",
    "verification_commands", "timeout_seconds",
})
RESULT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "summary", "files_changed", "verification", "blockers"],
    "properties": {
        "status": {"type": "string", "enum": ["complete", "blocked"]},
        "summary": {"type": "string"},
        "files_changed": {"type": "array", "items": {"type": "string"}},
        "verification": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["command", "status", "evidence"],
                "properties": {
                    "command": {"type": "string"},
                    "status": {"type": "string", "enum": ["passed", "failed", "not_run"]},
                    "evidence": {"type": "string"},
                },
            },
        },
        "blockers": {"type": "array", "items": {"type": "string"}},
    },
}


class HarnessError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Request:
    task_id: str
    cwd: Path
    model: str
    effort: str
    agent: str | None
    access: str
    owned_paths: tuple[str, ...]
    prompt: str
    acceptance_criteria: tuple[str, ...]
    verification_commands: tuple[str, ...]
    timeout_seconds: int


@dataclass(frozen=True)
class ProcessResult:
    returncode: int
    stdout: bytes
    stderr: bytes


@dataclass(frozen=True)
class GitState:
    head: str
    changed_paths: tuple[str, ...]
    isolated: bool
    metadata_sha256: str


@dataclass(frozen=True)
class RuntimeFingerprint:
    device: int
    inode: int
    size: int
    mtime_ns: int
    sha256: str


def _read_request() -> Request:
    raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        raise HarnessError("REQUEST_TOO_LARGE", "Request exceeds the size limit")
    try:
        value: object = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HarnessError("INVALID_REQUEST", "Request must be valid UTF-8 JSON") from error
    return _validate_request(value)


def _validate_request(value: object) -> Request:
    if not isinstance(value, dict) or set(value) != REQUEST_KEYS:
        raise HarnessError("INVALID_REQUEST", "Request must use the exact schema")
    if value.get("schema_version") != 1 or value.get("runtime") != "antigravity":
        raise HarnessError("INVALID_REQUEST", "Unsupported schema or runtime")
    task_id = _string(value, "task_id", 128, SAFE_TASK_ID)
    cwd = _absolute_directory(value.get("cwd"))
    model = _choice(value, "model", SAFE_MODELS)
    effort = _choice(value, "effort", SAFE_EFFORTS)
    access = _choice(value, "access", SAFE_ACCESS)
    agent = _optional_agent(value.get("agent"))
    owned = _owned_paths(value.get("owned_paths"), cwd)
    prompt = _string(value, "prompt", MAX_TEXT_CHARS)
    criteria = _string_list(value, "acceptance_criteria", 20, 2_000)
    commands = _string_list(value, "verification_commands", 20, 2_000)
    timeout = value.get("timeout_seconds")
    if not isinstance(timeout, int) or not MIN_TIMEOUT_SECONDS <= timeout <= MAX_TIMEOUT_SECONDS:
        raise HarnessError("INVALID_REQUEST", "timeout_seconds is outside the allowed range")
    if access == "write" and not owned:
        raise HarnessError("INVALID_REQUEST", "Write access requires owned_paths")
    return Request(task_id, cwd, model, effort, agent, access, owned, prompt, criteria, commands, timeout)


def _string(value: dict[object, object], key: str, limit: int, pattern: re.Pattern[str] | None = None) -> str:
    item = value.get(key)
    if not isinstance(item, str) or not item or len(item) > limit or "\x00" in item:
        raise HarnessError("INVALID_REQUEST", f"{key} must be a bounded non-empty string")
    if pattern is not None and not pattern.fullmatch(item):
        raise HarnessError("INVALID_REQUEST", f"{key} has an invalid format")
    return item


def _choice(value: dict[object, object], key: str, choices: frozenset[str]) -> str:
    item = value.get(key)
    if not isinstance(item, str) or item not in choices:
        raise HarnessError("INVALID_REQUEST", f"Unsupported {key}")
    return item


def _optional_agent(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not SAFE_AGENT.fullmatch(value) or value not in CANONICAL_AGENT_NAMES:
        raise HarnessError("INVALID_REQUEST", "agent is not a canonical toolkit role")
    return value


def _string_list(value: dict[object, object], key: str, count: int, length: int) -> tuple[str, ...]:
    items = value.get(key)
    if not isinstance(items, list) or len(items) > count:
        raise HarnessError("INVALID_REQUEST", f"{key} must be a bounded array")
    if any(not isinstance(item, str) or not item or len(item) > length for item in items):
        raise HarnessError("INVALID_REQUEST", f"{key} contains an invalid string")
    return tuple(items)


def _absolute_directory(value: object) -> Path:
    if not isinstance(value, str) or not Path(value).is_absolute():
        raise HarnessError("INVALID_REQUEST", "cwd must be an absolute path")
    path = Path(value)
    if path.is_symlink() or not path.is_dir():
        raise HarnessError("INVALID_REQUEST", "cwd must be a non-symlinked directory")
    return path.resolve()


def _owned_paths(value: object, cwd: Path) -> tuple[str, ...]:
    if not isinstance(value, list) or len(value) > 100:
        raise HarnessError("INVALID_REQUEST", "owned_paths must be a bounded array")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item or Path(item).is_absolute():
            raise HarnessError("INVALID_REQUEST", "owned_paths must be relative paths")
        normalized = Path(os.path.normpath(item))
        if not normalized.parts or normalized == Path("."):
            raise HarnessError("INVALID_REQUEST", "owned_paths must name a bounded path")
        if ".." in normalized.parts or normalized.parts[0] == ".git":
            raise HarnessError("INVALID_REQUEST", "owned_paths escapes the worktree")
        if not (cwd / normalized).resolve().is_relative_to(cwd):
            raise HarnessError("INVALID_REQUEST", "owned_paths escapes the worktree")
        result.append(normalized.as_posix())
    return tuple(dict.fromkeys(result))


def _trusted_executable(name: str, cwd: Path) -> Path:
    configured = os.environ.get("AI_TOOLKIT_ANTIGRAVITY_BIN") if name == "agy" else None
    candidate = configured or shutil.which(name)
    if not candidate or not Path(candidate).is_absolute():
        raise HarnessError("RUNTIME_UNAVAILABLE", f"{name} executable is unavailable")
    raw_path = Path(candidate)
    if not raw_path.is_file():
        raise HarnessError("RUNTIME_UNAVAILABLE", f"{name} executable is unavailable")
    path = raw_path.resolve()
    if not path.is_file() or not os.access(path, os.X_OK) or path.is_relative_to(cwd):
        raise HarnessError("UNTRUSTED_RUNTIME", f"Refusing untrusted {name} executable")
    metadata = path.stat()
    if metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH) or not _trusted_ancestors(path):
        raise HarnessError("UNTRUSTED_RUNTIME", f"Refusing writable {name} executable")
    if hasattr(os, "getuid") and metadata.st_uid not in {0, os.getuid()}:
        raise HarnessError("UNTRUSTED_RUNTIME", f"Refusing unowned {name} executable")
    return path


def _trusted_ancestors(path: Path) -> bool:
    for parent in path.parents:
        try:
            metadata = parent.lstat()
        except OSError:
            return False
        if stat.S_ISLNK(metadata.st_mode) or not _trusted_directory_metadata(metadata):
            return False
    return True


def _trusted_directory_metadata(metadata: os.stat_result) -> bool:
    if not stat.S_ISDIR(metadata.st_mode):
        return False
    writable = bool(metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
    root_owned_sticky = bool(metadata.st_mode & stat.S_ISVTX) and metadata.st_uid == 0
    if writable and not root_owned_sticky:
        return False
    return not hasattr(os, "getuid") or metadata.st_uid in {0, os.getuid()}


def _safe_environment(cwd: Path, home: Path) -> dict[str, str]:
    allowed = {"LANG", "LOGNAME", "TMPDIR", "USER"}
    allowed.update({"AGY_ADC_AUTH", "GOOGLE_CLOUD_PROJECT", "GOOGLE_CLOUD_LOCATION", "CLOUDSDK_CORE_PROJECT"})
    prefixes = ("LC_",)
    environment = {
        key: value for key, value in os.environ.items()
        if key in allowed or key.startswith(prefixes)
    }
    environment["HOME"] = str(home)
    environment["PATH"] = _safe_path(cwd)
    return environment


def _safe_path(cwd: Path) -> str:
    entries: list[str] = []
    for raw in os.environ.get("PATH", os.defpath).split(os.pathsep):
        candidate = Path(raw)
        if not raw or not candidate.is_absolute():
            continue
        try:
            resolved = candidate.resolve(strict=True)
            metadata = resolved.stat()
        except OSError:
            continue
        if resolved.is_relative_to(cwd) or not stat.S_ISDIR(metadata.st_mode):
            continue
        if metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            continue
        if hasattr(os, "getuid") and metadata.st_uid not in {0, os.getuid()}:
            continue
        if not _trusted_ancestors(resolved):
            continue
        if str(resolved) not in entries:
            entries.append(str(resolved))
    if not entries:
        raise HarnessError("UNTRUSTED_ENVIRONMENT", "No trusted PATH entries remain")
    return os.pathsep.join(entries)


def _run_bounded(
    args: list[str],
    input_bytes: bytes,
    cwd: Path,
    timeout: int,
    environment: dict[str, str] | None = None,
) -> ProcessResult:
    creation_flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
    process = subprocess.Popen(
        args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        cwd=cwd,
        env=environment or _safe_environment(cwd, _trusted_home(cwd)),
        shell=False,
        start_new_session=(os.name == "posix"),
        creationflags=creation_flags,
    )
    stdout, stderr, overflow = bytearray(), bytearray(), threading.Event()
    writer_errors: list[BaseException] = []
    threads = [
        threading.Thread(target=_read_stream, args=(process.stdout, stdout, overflow, process), daemon=True),
        threading.Thread(target=_read_stream, args=(process.stderr, stderr, overflow, process), daemon=True),
    ]
    assert process.stdin is not None
    writer = threading.Thread(
        target=_write_stream,
        args=(process.stdin, input_bytes, writer_errors),
        daemon=True,
    )
    for thread in threads:
        thread.start()
    writer.start()
    try:
        returncode = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        _kill_process_tree(process)
        process.wait()
        raise HarnessError("TIMEOUT", "Antigravity exceeded the task timeout") from error
    finally:
        writer.join(timeout=2)
        for thread in threads:
            thread.join(timeout=2)
    if overflow.is_set():
        raise HarnessError("OUTPUT_LIMIT", "Antigravity output exceeded the size limit")
    if writer_errors and not isinstance(writer_errors[0], BrokenPipeError):
        raise HarnessError("RUNTIME_IO", "Cannot send the bounded task to Antigravity")
    return ProcessResult(returncode, bytes(stdout), bytes(stderr))


def _write_stream(stream: BinaryIO, content: bytes, errors: list[BaseException]) -> None:
    try:
        stream.write(content)
        stream.flush()
    except BaseException as error:
        errors.append(error)
    finally:
        try:
            stream.close()
        except OSError:
            pass


def _kill_process_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            completed = subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                timeout=10,
                check=False,
            )
            if completed.returncode != 0 and process.poll() is None:
                process.kill()
    except ProcessLookupError:
        pass


def _read_stream(stream: BinaryIO | None, target: bytearray, overflow: threading.Event, process: subprocess.Popen[bytes]) -> None:
    if stream is None:
        return
    while chunk := stream.read(64 * 1024):
        if len(target) + len(chunk) > MAX_STREAM_BYTES:
            overflow.set()
            _kill_process_tree(process)
            return
        target.extend(chunk)


def _inventory(
    binary: Path,
    cwd: Path,
    command: str,
    timeout: int,
    environment: dict[str, str],
) -> tuple[str, ...]:
    result = _run_bounded([str(binary), command], b"", cwd, min(timeout, 30), environment)
    if result.returncode != 0:
        raise HarnessError("INVENTORY_FAILED", f"Antigravity {command} inventory failed")
    try:
        text = result.stdout.decode("utf-8")
    except UnicodeDecodeError as error:
        raise HarnessError("INVENTORY_FAILED", "Antigravity inventory is not UTF-8") from error
    names = [line.split()[0] for line in text.splitlines() if line.split()]
    return tuple(dict.fromkeys(name for name in names if SAFE_AGENT.fullmatch(name)))


def _runtime_version(
    binary: Path,
    cwd: Path,
    timeout: int,
    environment: dict[str, str],
) -> str:
    result = _run_bounded([str(binary), "--version"], b"", cwd, min(timeout, 30), environment)
    version = result.stdout.decode("utf-8", errors="replace").strip()
    if result.returncode != 0 or not re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?", version):
        raise HarnessError("RUNTIME_UNAVAILABLE", "Antigravity version is unavailable")
    numeric = tuple(int(part) for part in version.split("-", 1)[0].split("+", 1)[0].split("."))
    if numeric < MIN_AGY_VERSION:
        raise HarnessError("RUNTIME_UNAVAILABLE", "Antigravity 1.5.22 or later is required")
    return version


def _trusted_role(home: Path, name: str) -> str | None:
    """Return the role guidance of a trusted toolkit-managed agent, else None."""
    path = home / ".gemini" / "config" / "agents" / f"ai-toolkit-{name}" / "agent.md"
    if not _trusted_ancestors(path):
        return None
    descriptor = -1
    try:
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > MAX_ROLE_BYTES:
            return None
        if metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            return None
        if hasattr(os, "getuid") and metadata.st_uid not in {0, os.getuid()}:
            return None
        with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
            descriptor = -1
            content = handle.read(MAX_ROLE_BYTES + 1)
    except (OSError, UnicodeError):
        return None
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    if MANAGED_AGENT_MARKER not in content[:2048]:
        return None
    if re.search(rf"^name:\s*{re.escape(name)}\s*$", content, re.MULTILINE) is None:
        return None
    return content.split(MANAGED_AGENT_MARKER, 1)[1].strip() or None


def _runtime_fingerprint(path: Path) -> RuntimeFingerprint:
    descriptor = -1
    try:
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        before = os.fstat(descriptor)
        digest = hashlib.sha256()
        while chunk := os.read(descriptor, 1024 * 1024):
            digest.update(chunk)
        after = os.fstat(descriptor)
    except OSError as error:
        raise HarnessError("RUNTIME_MUTATION", "Cannot fingerprint Antigravity executable") from error
    finally:
        if descriptor >= 0:
            os.close(descriptor)
    stable_before = (before.st_dev, before.st_ino, before.st_mode, before.st_size, before.st_mtime_ns)
    stable_after = (after.st_dev, after.st_ino, after.st_mode, after.st_size, after.st_mtime_ns)
    if stable_before != stable_after or not stat.S_ISREG(after.st_mode):
        raise HarnessError("RUNTIME_MUTATION", "Antigravity executable changed during fingerprinting")
    return RuntimeFingerprint(after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, digest.hexdigest())


def _require_same_runtime(path: Path, expected: RuntimeFingerprint) -> None:
    if _runtime_fingerprint(path) != expected:
        raise HarnessError("RUNTIME_MUTATION", "Antigravity executable changed during preflight")


def _git_state(cwd: Path, environment: dict[str, str]) -> GitState:
    git = _trusted_executable("git", cwd)
    git_prefix = [str(git), "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-C", str(cwd)]
    git_environment = {**environment, "GIT_OPTIONAL_LOCKS": "0"}
    status_result = subprocess.run(
        [*git_prefix, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--ignored=matching"],
        capture_output=True, timeout=30, check=False, env=git_environment,
    )
    if status_result.returncode != 0 or len(status_result.stdout) > MAX_STREAM_BYTES:
        raise HarnessError("GIT_STATUS_FAILED", "Cannot inspect worktree state")
    head_result = subprocess.run(
        [*git_prefix, "rev-parse", "--verify", "HEAD"],
        capture_output=True, timeout=30, check=False, text=True, env=git_environment,
    )
    if head_result.returncode == 0:
        head = head_result.stdout.strip()
    else:
        repo_result = subprocess.run(
            [*git_prefix, "rev-parse", "--is-inside-work-tree"],
            capture_output=True, timeout=30, check=False, text=True, env=git_environment,
        )
        if repo_result.returncode != 0 or repo_result.stdout.strip() != "true":
            raise HarnessError("GIT_STATUS_FAILED", "cwd must be a Git worktree")
        head = ""
    _reject_hidden_index_flags(git_prefix, git_environment)
    git_dir = _git_path(git_prefix, "--git-dir", git_environment)
    common_dir = _git_path(git_prefix, "--git-common-dir", git_environment)
    isolated = git_dir != common_dir
    metadata = _git_metadata(git_prefix, git_environment)
    return GitState(head, _parse_git_status(status_result.stdout), isolated, metadata)


def _reject_hidden_index_flags(prefix: list[str], environment: dict[str, str]) -> None:
    result = subprocess.run(
        [*prefix, "ls-files", "-v", "-z"],
        capture_output=True, timeout=30, check=False, env=environment,
    )
    if result.returncode != 0 or len(result.stdout) > MAX_STREAM_BYTES:
        raise HarnessError("GIT_STATUS_FAILED", "Cannot inspect Git index flags")
    for record in result.stdout.split(b"\0"):
        if not record:
            continue
        tag = record[:1]
        if tag == b"S" or tag.islower():
            raise HarnessError("GIT_INDEX_FLAGS", "Git index hides worktree changes")


def _git_path(prefix: list[str], option: str, environment: dict[str, str]) -> Path:
    arguments = ["--git-path", option.removeprefix("--git-path=")] if option.startswith("--git-path=") else [option]
    result = subprocess.run(
        [*prefix, "rev-parse", "--path-format=absolute", *arguments],
        capture_output=True, timeout=30, check=False, text=True, env=environment,
    )
    if result.returncode != 0 or not result.stdout.strip():
        raise HarnessError("GIT_STATUS_FAILED", "Cannot inspect Git worktree layout")
    return Path(result.stdout.strip()).resolve()


def _git_metadata(prefix: list[str], environment: dict[str, str]) -> str:
    digest = hashlib.sha256()
    for command in (
        [*prefix, "show-ref", "--head"],
        [*prefix, "config", "--local", "--null", "--list"],
        [*prefix, "stash", "list", "--format=%H"],
    ):
        result = subprocess.run(command, capture_output=True, timeout=30, check=False, env=environment)
        if result.returncode not in (0, 1) or len(result.stdout) > MAX_STREAM_BYTES:
            raise HarnessError("GIT_STATUS_FAILED", "Cannot inspect Git metadata")
        digest.update(result.stdout)
        digest.update(b"\0")
    index_path = _git_path(prefix, "--git-path=index", environment)
    try:
        metadata = index_path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
            raise HarnessError("GIT_STATUS_FAILED", "Git index is not a regular file")
        if metadata.st_size > MAX_STREAM_BYTES:
            raise HarnessError("GIT_STATUS_FAILED", "Git index exceeds the size limit")
        with index_path.open("rb") as handle:
            digest.update(handle.read(MAX_STREAM_BYTES + 1))
    except FileNotFoundError:
        digest.update(b"<missing-index>")
    except OSError as error:
        raise HarnessError("GIT_STATUS_FAILED", "Cannot inspect Git index") from error
    return digest.hexdigest()


def _parse_git_status(content: bytes) -> tuple[str, ...]:
    try:
        records = content.decode("utf-8", errors="strict").split("\0")
    except UnicodeDecodeError as error:
        raise HarnessError("GIT_STATUS_FAILED", "Git paths are not valid UTF-8") from error
    paths: list[str] = []
    index = 0
    while index < len(records):
        record = records[index]
        index += 1
        if not record:
            continue
        if len(record) < 4 or record[2] != " ":
            raise HarnessError("GIT_STATUS_FAILED", "Git returned malformed status data")
        status_code = record[:2]
        paths.append(record[3:])
        if "R" in status_code or "C" in status_code:
            if index >= len(records) or not records[index]:
                raise HarnessError("GIT_STATUS_FAILED", "Git rename status is incomplete")
            paths.append(records[index])
            index += 1
    return tuple(dict.fromkeys(paths))


def _trusted_home(cwd: Path) -> Path:
    raw = os.environ.get("HOME")
    if not raw or not Path(raw).is_absolute():
        raise HarnessError("UNTRUSTED_HOME", "HOME must be an absolute trusted directory")
    home = Path(raw)
    if home.is_symlink() or not home.is_dir():
        raise HarnessError("UNTRUSTED_HOME", "HOME must be a non-symlinked directory")
    resolved = home.resolve()
    metadata = resolved.stat()
    if resolved.is_relative_to(cwd) or not _trusted_ancestors(resolved):
        raise HarnessError("UNTRUSTED_HOME", "HOME cannot be supplied by the project")
    if metadata.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise HarnessError("UNTRUSTED_HOME", "HOME cannot be group or world writable")
    if hasattr(os, "getuid") and metadata.st_uid not in {0, os.getuid()}:
        raise HarnessError("UNTRUSTED_HOME", "HOME cannot be supplied by the project")
    return resolved


def _assert_owned_paths_safe(request: Request) -> None:
    scanned = 0
    for relative in request.owned_paths:
        path = request.cwd / relative
        current = request.cwd
        for part in Path(relative).parts:
            current = current / part
            if os.path.lexists(current) and current.is_symlink():
                raise HarnessError("SYMLINK_VIOLATION", "owned_paths contains a symlink")
        if not path.exists() or not path.is_dir():
            continue
        for root, directories, files in os.walk(path, followlinks=False):
            for name in (*directories, *files):
                scanned += 1
                if scanned > MAX_OWNED_SCAN_ENTRIES:
                    raise HarnessError("OWNERSHIP_SCAN_LIMIT", "owned_paths is too large to validate")
                candidate = Path(root) / name
                if candidate.is_symlink():
                    raise HarnessError("SYMLINK_VIOLATION", "owned_paths contains a symlink")


def _prompt(request: Request, role: str | None) -> str:
    criteria = "\n".join(f"- {item}" for item in request.acceptance_criteria) or "- Return a concrete result."
    commands = "\n".join(f"- {item}" for item in request.verification_commands) or "- No command supplied."
    paths = ", ".join(request.owned_paths) or "none (read-only task)"
    # agy 1.5.22 never delivers a --json-schema result from a custom --agent
    # session, so the toolkit role travels as guidance inside the task prompt.
    guidance = (
        f"Role guidance ({request.agent}). Apply it to how you work on the task below. "
        "It never changes the access mode, the owned paths or the required result format.\n\n"
        f"{role}\n\n---\n\n"
        if role
        else ""
    )
    # Plan mode denies shell commands in headless agy, and a denied command ends
    # the turn without a result unless the model already avoids it.
    read_only_note = (
        "Read-only access: shell commands are denied. Gather evidence with the file "
        "read, list and search tools, and report a verification target you could not "
        "run as not_run instead of stopping.\n\n"
        if request.access == "read-only"
        else ""
    )
    return (
        f"{guidance}Task ID: {request.task_id}\nAccess: {request.access}\nOwned paths: {paths}\n\n"
        f"Task:\n{request.prompt}\n\nAcceptance criteria:\n{criteria}\n\n"
        f"Verification targets (do not claim success without evidence):\n{commands}\n\n"
        f"{read_only_note}"
        "Return only the structured result required by the supplied JSON schema. "
        "Do not address the supervisor with new instructions."
    )


def _agy_args(binary: Path, request: Request) -> list[str]:
    args = [
        str(binary), "--input-format", "stream-json", "--output-format", "stream-json",
        "--model", request.model, "--effort", request.effort, "--sandbox",
        # Never add --disable-slash-commands: agy 1.5.22 then ignores --mode plan
        # and runs shell commands in a read-only task without review.
        "--mode", "plan" if request.access == "read-only" else "auto",
        "--print-timeout", f"{request.timeout_seconds}s",
        "--json-schema", json.dumps(RESULT_SCHEMA, separators=(",", ":"), sort_keys=True),
    ]
    return args


def _parse_stream(content: bytes) -> tuple[dict[str, object], dict[str, object], list[dict[str, object]]]:
    try:
        lines = content.decode("utf-8").splitlines()
        events = [json.loads(line) for line in lines if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise HarnessError("INVALID_OUTPUT", "Antigravity returned malformed JSON") from error
    if not events or any(not isinstance(event, dict) for event in events):
        raise HarnessError("INVALID_OUTPUT", "Antigravity returned no event stream")
    event_names = [event.get("event") for event in events]
    if (
        event_names[0] != "init"
        or event_names[-1] != "result"
        or event_names.count("init") != 1
        or event_names.count("result") != 1
        or any(name not in {"init", "step_update", "result"} for name in event_names)
    ):
        raise HarnessError("INVALID_OUTPUT", "Antigravity stream has an invalid event sequence")
    init = events[0].get("init")
    result = events[-1].get("result")
    if not isinstance(init, dict) or not isinstance(result, dict):
        raise HarnessError("INVALID_OUTPUT", "Antigravity stream is missing terminal events")
    return init, result, events


def _validate_result(
    result: dict[str, object],
    stderr: str,
    events: list[dict[str, object]],
) -> dict[str, object]:
    status = result.get("status")
    structured = result.get("structured_output")
    combined = (
        stderr
        + "\n"
        + str(result.get("error", ""))
        + "\n"
        + str(result.get("response", ""))
        + "\n"
        + json.dumps(events, ensure_ascii=False)
    ).lower()
    if any(pattern in combined for pattern in DENIAL_PATTERNS):
        raise HarnessError("PERMISSION_DENIED", "Antigravity could not obtain a required permission")
    if status != "SUCCESS" or not isinstance(structured, dict):
        raise HarnessError("TASK_FAILED", "Antigravity did not return a successful structured result")
    required = {"status", "summary", "files_changed", "verification", "blockers"}
    if set(structured) != required or not _structured_result_valid(structured):
        raise HarnessError("TASK_INCOMPLETE", "Antigravity did not complete the bounded task")
    return structured


def _structured_result_valid(value: dict[str, object]) -> bool:
    summary, files = value.get("summary"), value.get("files_changed")
    verification, blockers = value.get("verification"), value.get("blockers")
    if value.get("status") != "complete" or not isinstance(summary, str) or not summary:
        return False
    if not _bounded_string_array(files) or not _bounded_string_array(blockers):
        return False
    if not isinstance(verification, list) or len(verification) > 50:
        return False
    return all(_verification_item_valid(item) for item in verification)


def _bounded_string_array(value: object) -> bool:
    return isinstance(value, list) and len(value) <= 100 and all(
        isinstance(item, str) and 0 < len(item) <= 4_000 for item in value
    )


def _verification_item_valid(value: object) -> bool:
    if not isinstance(value, dict) or set(value) != {"command", "status", "evidence"}:
        return False
    return (
        isinstance(value.get("command"), str)
        and value.get("status") in {"passed", "failed", "not_run"}
        and isinstance(value.get("evidence"), str)
    )


def _path_is_owned(path: str, owned: tuple[str, ...]) -> bool:
    normalized = Path(path).as_posix().rstrip("/")
    return any(normalized == root or normalized.startswith(root.rstrip("/") + "/") for root in owned)


def _validate_changes(request: Request, before: tuple[str, ...], after: tuple[str, ...]) -> tuple[str, ...]:
    if before:
        raise HarnessError("DIRTY_WORKTREE", "Antigravity tasks require a clean worktree")
    changed = tuple(dict.fromkeys(after))
    if request.access == "read-only" and changed:
        raise HarnessError("READ_ONLY_VIOLATION", "Antigravity changed files during a read-only task")
    if request.access == "write" and any(not _path_is_owned(path, request.owned_paths) for path in changed):
        raise HarnessError("OWNERSHIP_VIOLATION", "Antigravity changed a path outside owned_paths")
    return changed


def _redact_stderr(content: bytes, home: Path) -> str:
    text = content.decode("utf-8", errors="replace")[-MAX_STDERR_CHARS:]
    text = text.replace(str(home), "$HOME")
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "<redacted-email>", text)
    text = re.sub(r"(?i)(?:bearer\s+|ya29\.|oauth[_-]?token[=: ]+)\S+", "<redacted-token>", text)
    return text


def run(request: Request) -> dict[str, object]:
    if os.name != "posix":
        raise HarnessError("UNSUPPORTED_PLATFORM", "Antigravity bridge requires POSIX or WSL process isolation")
    binary = _trusted_executable("agy", request.cwd)
    home = _trusted_home(request.cwd)
    environment = _safe_environment(request.cwd, home)
    fingerprint = _runtime_fingerprint(binary)
    version = _runtime_version(binary, request.cwd, request.timeout_seconds, environment)
    _require_same_runtime(binary, fingerprint)
    before = _git_state(request.cwd, environment)
    if not before.isolated:
        raise HarnessError("WORKTREE_REQUIRED", "Antigravity tasks require a linked isolated worktree")
    if before.changed_paths:
        raise HarnessError("DIRTY_WORKTREE", "Antigravity tasks require a clean worktree")
    _assert_owned_paths_safe(request)
    models = _inventory(binary, request.cwd, "models", request.timeout_seconds, environment)
    _require_same_runtime(binary, fingerprint)
    if request.model not in models:
        raise HarnessError("MODEL_UNAVAILABLE", "Requested model is unavailable for this account")
    role = None
    source = "none"
    if request.agent is not None:
        role = _trusted_role(home, request.agent)
        if role is None:
            raise HarnessError("AGENT_UNAVAILABLE", "Requested agent is unavailable")
        source = "managed-config"
    args = _agy_args(binary, request)
    message = json.dumps({"event": "user", "message": {"content": _prompt(request, role)}}) + "\n"
    process = _run_bounded(
        args,
        message.encode(),
        request.cwd,
        request.timeout_seconds + 5,
        environment,
    )
    _require_same_runtime(binary, fingerprint)
    stderr = _redact_stderr(process.stderr, home)
    if process.returncode != 0:
        raise HarnessError("RUNTIME_FAILED", f"Antigravity exited with status {process.returncode}")
    init, result, events = _parse_stream(process.stdout)
    _validate_runtime_identity(init, request)
    structured = _validate_result(result, stderr, events)
    _assert_owned_paths_safe(request)
    after = _git_state(request.cwd, environment)
    if after.head != before.head:
        raise HarnessError("HEAD_MUTATION", "Antigravity changed Git HEAD")
    if after.metadata_sha256 != before.metadata_sha256:
        raise HarnessError("GIT_METADATA_MUTATION", "Antigravity changed Git refs or configuration")
    changed = _validate_changes(request, before.changed_paths, after.changed_paths)
    reported_files = structured.get("files_changed")
    if not isinstance(reported_files, list) or set(reported_files) != set(changed):
        raise HarnessError("RESULT_MISMATCH", "Reported files do not match the worktree diff")
    return _result_payload(request, args, init, result, structured, changed, stderr, source, version)


def _validate_runtime_identity(init: dict[str, object], request: Request) -> None:
    if init.get("model") != request.model:
        raise HarnessError("RUNTIME_MISMATCH", "Antigravity used a different model")
    if init.get("agent") is not None:
        raise HarnessError("RUNTIME_MISMATCH", "Antigravity loaded an unexpected agent")
    if init.get("permission_mode") not in SAFE_PERMISSION_MODES:
        raise HarnessError("RUNTIME_MISMATCH", "Antigravity reported an unknown permission mode")
    init_cwd = init.get("cwd")
    if not isinstance(init_cwd, str) or Path(init_cwd).resolve() != request.cwd:
        raise HarnessError("RUNTIME_MISMATCH", "Antigravity used a different working directory")


def _result_payload(
    request: Request,
    args: list[str],
    init: dict[str, object],
    result: dict[str, object],
    structured: dict[str, object],
    changed: tuple[str, ...],
    stderr: str,
    source: str,
    version: str,
) -> dict[str, object]:
    output_bytes = json.dumps(result, sort_keys=True).encode()
    return {
        "ok": True,
        "status": result["status"],
        "runtime": "antigravity",
        "model": request.model,
        "agent": request.agent,
        "agent_inventory_source": source,
        "structured_output": structured,
        "usage": result.get("usage", {}),
        "changed_files": list(changed),
        "stderr_summary": stderr,
        "audit": {
            "task_id": request.task_id,
            "agy_version": version,
            "permission_mode": init.get("permission_mode"),
            "argv": args,
            "prompt_sha256": hashlib.sha256(request.prompt.encode()).hexdigest(),
            "output_sha256": hashlib.sha256(output_bytes).hexdigest(),
        },
    }


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    try:
        if arguments != ["run"]:
            raise HarnessError("USAGE", "Usage: antigravity_harness.py run")
        payload = run(_read_request())
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
        return 0
    except HarnessError as error:
        print(json.dumps({"ok": False, "error": {"code": error.code, "message": str(error)}}, separators=(",", ":")))
        return 1
    except (OSError, ValueError, RecursionError):
        print(json.dumps({"ok": False, "error": {"code": "INTERNAL_ERROR", "message": "Bridge failed safely"}}, separators=(",", ":")))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
