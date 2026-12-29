#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Config resolver for ai-toolkit extends system.

Resolves base configs from npm packages, git URLs, or local paths.
Caches resolved configs in ~/.softspark/ai-toolkit/config-cache/.

Stdlib-only — no external dependencies.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

sys.path.insert(0, str(Path(__file__).resolve().parent))
from install_steps.project_registry import file_lock
from paths import (
    BASE_CONFIG_FILENAME,
    CONFIG_CACHE_DIR,
    LEGACY_PROJECT_CONFIG,
    PROJECT_CONFIG_FILENAME as _PROJECT_CONFIG,
)

MAX_EXTENDS_DEPTH = 5
CONFIG_FILENAME = BASE_CONFIG_FILENAME
PROJECT_CONFIG_FILENAME = _PROJECT_CONFIG
CACHE_DIR_NAME = "config-cache"
EXACT_NPM_VERSION = re.compile(r"\d+\.\d+\.\d+([-+][0-9A-Za-z.+-]+)?")
# In an npm cache directory: the version npm last chose for each range or tag.
RESOLVED_FILENAME = "resolved.json"


def _cache_root() -> Path:
    """Return the cache root directory."""
    return CONFIG_CACHE_DIR


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class BaseConfig:
    """A resolved base configuration."""

    source: str              # original extends string
    root: Path               # directory containing the config
    data: dict[str, Any]     # parsed ai-toolkit.config.json
    version: str = ""        # resolved version (if npm)
    integrity: str = ""      # sha256 hash of config file

    @property
    def name(self) -> str:
        return self.data.get("name", self.source)

    @property
    def extends(self) -> str | None:
        return self.data.get("extends") or None


@dataclass
class ResolutionResult:
    """Result of resolving an extends chain."""

    configs: list[BaseConfig] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class ConfigResolverError(Exception):
    """Raised when config resolution fails."""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def resolve_extends(
    extends_value: str,
    project_root: str | Path,
    *,
    refresh: bool = False,
    persistent: bool = True,
) -> ResolutionResult:
    """Resolve an extends chain into an ordered list of base configs.

    Args:
        extends_value: The extends string from .softspark-toolkit.json.
        project_root: The project directory (for resolving relative paths).
        refresh: Force re-fetch ignoring cache.
        persistent: Allow remote sources to populate the config cache. When
            false, cached sources remain readable and cache misses resolve in
            an isolated staging directory that is removed before return.

    Returns:
        ResolutionResult with ordered configs (deepest ancestor first).

    Raises:
        ConfigResolverError: On resolution failure.
    """
    result = ResolutionResult()
    if persistent:
        _resolve_chain(
            extends_value,
            Path(project_root),
            set(),
            result,
            refresh=refresh,
            staging_root=None,
        )
        return result

    with tempfile.TemporaryDirectory(prefix="ai-toolkit-config-preview-") as tmp:
        _resolve_chain(
            extends_value,
            Path(project_root),
            set(),
            result,
            refresh=refresh,
            staging_root=Path(tmp),
        )
    return result


def load_project_config(project_root: str | Path) -> dict[str, Any] | None:
    """Load .softspark-toolkit.json from the project root.

    Falls back to legacy .ai-toolkit.json if the new file doesn't exist.
    Returns None if neither file exists.
    """
    config_path = Path(project_root) / PROJECT_CONFIG_FILENAME
    if not config_path.is_file():
        # Fallback to legacy filename
        legacy_path = Path(project_root) / LEGACY_PROJECT_CONFIG
        if legacy_path.is_file():
            return _load_json(legacy_path)
        return None
    return _load_json(config_path)


def load_base_config(config_dir: str | Path) -> dict[str, Any]:
    """Load ai-toolkit.config.json from a directory."""
    config_path = Path(config_dir) / CONFIG_FILENAME
    if not config_path.is_file():
        raise ConfigResolverError(
            f"Base config not found: {config_path}\n"
            f"Expected {CONFIG_FILENAME} in the extends target directory."
        )
    return _load_json(config_path)


# ---------------------------------------------------------------------------
# Internal: chain resolution
# ---------------------------------------------------------------------------

def _resolve_chain(
    extends_value: str,
    project_root: Path,
    visited: set[str],
    result: ResolutionResult,
    *,
    refresh: bool = False,
    staging_root: Path | None,
) -> None:
    """Recursively resolve extends chain with cycle + depth detection."""
    # Cycle detection
    canonical = _canonical_source(extends_value)
    if canonical in visited:
        raise ConfigResolverError(
            f"Circular extends detected: '{extends_value}' already in chain "
            f"{' -> '.join(visited)}.\n"
            f"Check your base config's 'extends' field."
        )

    # Depth check
    if len(visited) >= MAX_EXTENDS_DEPTH:
        raise ConfigResolverError(
            f"Extends chain too deep (max {MAX_EXTENDS_DEPTH} levels).\n"
            f"Chain: {' -> '.join(visited)}"
        )

    visited.add(canonical)

    # Resolve this source
    base_config = _resolve_source(
        extends_value,
        project_root,
        result,
        refresh=refresh,
        staging_root=staging_root,
    )
    _validate_resolved_base(base_config)

    # Recurse if this base also extends something
    if base_config.extends:
        _resolve_chain(
            base_config.extends,
            base_config.root,
            visited,
            result,
            refresh=refresh,
            staging_root=staging_root,
        )

    # Append after recursion (deepest ancestor first)
    result.configs.append(base_config)


def _validate_resolved_base(base_config: BaseConfig) -> None:
    """Reject an invalid base before consumers merge or inspect it."""
    from config_validator import validate_base_config

    errors = validate_base_config(base_config.data, base_config.root)
    if not errors:
        return
    details = "\n".join(f"  - {error}" for error in errors)
    raise ConfigResolverError(
        f"Invalid base config '{base_config.source}':\n{details}"
    )


def _resolve_source(
    source: str,
    project_root: Path,
    result: ResolutionResult,
    *,
    refresh: bool = False,
    staging_root: Path | None,
) -> BaseConfig:
    """Resolve a single extends source."""
    if source.startswith("git+"):
        return _resolve_git(
            source,
            result,
            refresh=refresh,
            staging_root=staging_root,
        )
    if source.startswith(".") or source.startswith("/") or source.startswith("~"):
        return _resolve_local(source, project_root)
    # Default: npm package
    return _resolve_npm(
        source,
        result,
        refresh=refresh,
        staging_root=staging_root,
    )


# ---------------------------------------------------------------------------
# Resolvers: npm
# ---------------------------------------------------------------------------

def _resolve_npm(
    source: str,
    result: ResolutionResult,
    *,
    refresh: bool = False,
    staging_root: Path | None,
) -> BaseConfig:
    """Resolve from npm registry via npm pack."""
    package_name, version_spec = _parse_npm_source(source)
    cache_dir = _npm_cache_dir(package_name)
    exact = version_spec if EXACT_NPM_VERSION.fullmatch(version_spec) else ""

    # Check cache first (unless refresh). A range or tag has to ask npm which
    # version it means, so only an exact version or none at all is served here.
    if not refresh and exact == version_spec:
        cached = _find_cached_npm(cache_dir, exact)
        if cached:
            try:
                return _load_cached_config(cached, source)
            except ConfigResolverError:
                pass  # cache corrupt, re-fetch

    def fall_back(reason: str) -> BaseConfig:
        version = exact or _recorded_version(cache_dir, version_spec)
        # A range without a record has no known version: any cached one may be outside it.
        cached = _find_cached_npm(cache_dir, version) if version or not version_spec else None
        return _offline_fallback(cached, source, result, reason)

    # Fetch via npm pack
    pack_source = f"{package_name}@{version_spec}" if version_spec else package_name

    with tempfile.TemporaryDirectory(prefix="ai-toolkit-npm-") as tmp:
        tmp_path = Path(tmp)
        try:
            proc = subprocess.run(
                ["npm", "pack", pack_source, "--pack-destination", str(tmp_path)],
                capture_output=True,
                text=True,
                timeout=60,
            )
        except FileNotFoundError:
            return fall_back("npm not found in PATH")
        except subprocess.TimeoutExpired:
            return fall_back("npm pack timed out (60s)")

        if proc.returncode != 0:
            return fall_back(f"npm pack failed: {proc.stderr.strip()}")

        # Find the tarball
        tarballs = list(tmp_path.glob("*.tgz"))
        if not tarballs:
            return fall_back("npm pack produced no tarball")

        tarball = tarballs[0]
        version = _extract_version_from_tarball(tarball.name, package_name)

        dest = _remote_destination(
            cache_dir / version,
            staging_root,
            "npm",
            pack_source,
            version,
        )
        dest.mkdir(parents=True, exist_ok=True)
        _extract_tarball(tarball, dest)

    if staging_root is None and version_spec and not exact:
        _record_version(cache_dir, version_spec, version)
    return _load_cached_config(dest, source, version=version)


def _recorded_versions(cache_dir: Path) -> dict[str, str]:
    try:
        data = json.loads((cache_dir / RESOLVED_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _recorded_version(cache_dir: Path, version_spec: str) -> str:
    """The version npm last chose for a range or tag; empty when unknown."""
    version = _recorded_versions(cache_dir).get(version_spec)
    return version if isinstance(version, str) and EXACT_NPM_VERSION.fullmatch(version) else ""


def _record_version(cache_dir: Path, version_spec: str, version: str) -> None:
    # Projects are updated in parallel: the lock keeps the entries of the others, and
    # replacing the file whole keeps a reader, which takes no lock, from half of it.
    path = cache_dir / RESOLVED_FILENAME
    with file_lock(path.with_suffix(".lock")):
        versions = _recorded_versions(cache_dir) | {version_spec: version}
        with tempfile.NamedTemporaryFile("w", dir=cache_dir, delete=False, encoding="utf-8") as handle:
            json.dump(versions, handle, indent=2)
        os.replace(handle.name, path)


def _parse_npm_source(source: str) -> tuple[str, str]:
    """Parse 'package@version' into (package, version); the @ of a scope is no separator."""
    name, separator, version = source[1:].rpartition("@")
    if not separator:
        return source, ""
    # npm reads v1.0.0 as the exact version 1.0.0.
    if EXACT_NPM_VERSION.fullmatch(version.removeprefix("v")):
        version = version.removeprefix("v")
    return source[0] + name, version


def _npm_cache_dir(package_name: str) -> Path:
    """Cache directory for an npm package."""
    # @scope/pkg -> @scope/pkg/
    return _cache_root() / package_name


def _find_cached_npm(cache_dir: Path, version: str = "") -> Path | None:
    """Find the cached directory of an exact version, or of the latest one."""
    if not cache_dir.is_dir():
        return None
    if version:
        exact = cache_dir / version
        return exact if exact.is_dir() else None
    versions = [d for d in cache_dir.iterdir() if d.is_dir()]
    return max(versions, key=_version_order, default=None)


def _version_order(directory: Path) -> tuple[list[int], bool, list[tuple[bool, int, str]]]:
    """Order of https://semver.org/#spec-item-11; build metadata does not count."""
    core, _, prerelease = directory.name.partition("+")[0].partition("-")
    numbers = [int(part) if part.isdecimal() else -1 for part in core.split(".")]
    # Numbers compare as numbers and come before words.
    identifiers = [
        (False, int(part), "") if part.isdecimal() else (True, 0, part)
        for part in prerelease.split(".")]
    return numbers, not prerelease, identifiers


def _extract_tarball(tarball: Path, dest: Path) -> None:
    """Extract npm tarball (which has a package/ prefix) to dest.

    Validates that extracted paths stay within dest to prevent path traversal.
    Rejects symlinks and absolute paths. Uses tarfile filter="data" on 3.12+
    as defense in depth (Python 3.14 will require it).
    """
    dest_resolved = dest.resolve()
    # filter="data" landed in 3.12 and becomes the default in 3.14
    supports_filter = sys.version_info >= (3, 12)
    with tarfile.open(tarball, "r:gz") as tf:
        for member in tf.getmembers():
            # npm tarballs have a "package/" prefix
            if not member.name.startswith("package/"):
                continue
            member.name = member.name[len("package/"):]
            if not member.name:  # skip empty (the "package/" dir itself)
                continue
            # Reject symlinks and absolute paths
            if member.issym() or member.islnk() or member.name.startswith("/"):
                continue
            # Path traversal protection
            target = (dest / member.name).resolve()
            if not str(target).startswith(str(dest_resolved)):
                continue
            if supports_filter:
                tf.extract(member, dest, filter="data")
            else:
                tf.extract(member, dest)


def _extract_version_from_tarball(filename: str, package_name: str) -> str:
    """Extract version from tarball filename."""
    # Pattern: scope-pkg-1.0.0.tgz or pkg-1.0.0.tgz
    name = filename.removesuffix(".tgz")
    # Remove scope prefix if present
    clean_pkg = package_name.replace("@", "").replace("/", "-")
    if name.startswith(clean_pkg + "-"):
        return name[len(clean_pkg) + 1:]
    return name


# ---------------------------------------------------------------------------
# Resolvers: git
# ---------------------------------------------------------------------------

def _resolve_git(
    source: str,
    result: ResolutionResult,
    *,
    refresh: bool = False,
    staging_root: Path | None,
) -> BaseConfig:
    """Resolve from git URL (git+https://...)."""
    url = source.removeprefix("git+")
    if not url.startswith("https://"):
        raise ConfigResolverError(
            f"Only HTTPS git URLs are supported (got: {url.split('://')[0]}://)"
        )
    cache_key = hashlib.sha256(url.encode()).hexdigest()[:16]
    cache_dir = _cache_root() / "git" / cache_key

    if not refresh and cache_dir.is_dir() and (cache_dir / CONFIG_FILENAME).is_file():
        return _load_cached_config(cache_dir, source)

    destination = _remote_destination(
        cache_dir,
        staging_root,
        "git",
        url,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)

    def fall_back(reason: str) -> BaseConfig:
        cached = cache_dir if (cache_dir / CONFIG_FILENAME).is_file() else None
        return _offline_fallback(cached, source, result, reason)

    # Next to the destination, so that the finished clone can be renamed into place.
    with tempfile.TemporaryDirectory(prefix=f".{cache_key}-", dir=destination.parent) as tmp:
        clone = Path(tmp) / "clone"
        try:
            proc = subprocess.run(
                ["git", "clone", "--depth", "1", url, str(clone)],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except FileNotFoundError:
            return fall_back("git not found in PATH")
        except subprocess.TimeoutExpired:
            return fall_back("git clone timed out (120s)")

        if proc.returncode != 0:
            return fall_back(f"git clone failed: {proc.stderr.strip()}")

        _load_cached_config(clone, source)  # raises before the old clone is touched
        _swap_in(clone, destination, Path(tmp) / "previous")

    return _load_cached_config(destination, source)


def _swap_in(clone: Path, destination: Path, previous: Path) -> None:
    """Put the clone in place; when that fails, the previous one stays or comes back."""
    try:
        if destination.is_dir():
            destination.rename(previous)
        clone.rename(destination)
    except OSError as error:
        # Projects are updated in parallel: another run may have been faster.
        if (destination / CONFIG_FILENAME).is_file():
            return
        if previous.is_dir():
            previous.rename(destination)
        raise ConfigResolverError(f"Cannot replace the cached config in {destination}: {error}") from error


# ---------------------------------------------------------------------------
# Resolvers: local path
# ---------------------------------------------------------------------------

def _resolve_local(source: str, project_root: Path) -> BaseConfig:
    """Resolve from a local path (relative or absolute)."""
    if source.startswith("~"):
        resolved = Path(source).expanduser()
    else:
        resolved = (project_root / source).resolve()

    if not resolved.is_dir():
        raise ConfigResolverError(
            f"Local extends path not found: {resolved}\n"
            f"Source: '{source}' resolved from project root: {project_root}"
        )

    return _load_cached_config(resolved, source)


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _remote_destination(
    persistent_path: Path,
    staging_root: Path | None,
    source_kind: str,
    source: str,
    version: str = "",
) -> Path:
    """Choose a persistent cache path or an isolated preview path."""
    if staging_root is None:
        return persistent_path
    source_key = hashlib.sha256(source.encode()).hexdigest()[:16]
    destination = staging_root / source_kind / source_key
    return destination / version if version else destination

def _load_cached_config(
    config_dir: Path,
    source: str,
    version: str = "",
) -> BaseConfig:
    """Load a BaseConfig from a directory."""
    config_path = config_dir / CONFIG_FILENAME
    if not config_path.is_file():
        raise ConfigResolverError(
            f"Base config not found: {config_path}\n"
            f"Expected '{CONFIG_FILENAME}' in extends target.\n"
            f"Source: {source}"
        )

    data = _load_json(config_path)
    integrity = _file_hash(config_path)

    return BaseConfig(
        source=source,
        root=config_dir,
        data=data,
        version=version or data.get("version", ""),
        integrity=integrity,
    )


def _offline_fallback(
    cached: Path | None,
    source: str,
    result: ResolutionResult,
    reason: str,
) -> BaseConfig:
    """Use the cached config when the fetch failed, and say which version that is."""
    if cached is None:
        raise ConfigResolverError(
            f"Cannot resolve extends '{source}': {reason}\n"
            f"No cached version found.\n"
            f"Run 'ai-toolkit update --local --refresh-base' when online."
        )
    config = _load_cached_config(cached, source)
    version = f"version {config.version}" if config.version else "config"
    result.warnings.append(
        f"Using cached {version} for '{source}' (offline). Reason: {reason}"
    )
    return config


def _load_json(path: Path) -> dict[str, Any]:
    """Load and parse a JSON file."""
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except json.JSONDecodeError as e:
        raise ConfigResolverError(f"Invalid JSON in {path}: {e}") from e
    except UnicodeDecodeError as e:
        raise ConfigResolverError(
            f"Cannot decode {path} as UTF-8: {e}"
        ) from e
    except OSError as e:
        raise ConfigResolverError(f"Cannot read {path}: {e}") from e
    if not isinstance(config, dict):
        raise ConfigResolverError(f"{path} must contain a JSON object.")
    return config


def _file_hash(path: Path) -> str:
    """SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return f"sha256:{h.hexdigest()}"


def _canonical_source(source: str) -> str:
    """Normalize source string for cycle detection."""
    # Strip version specifiers for comparison
    s = source.strip()
    if s.startswith("git+"):
        return s.lower()
    # npm: strip version
    name, _ = _parse_npm_source(s)
    return name.lower()


# ---------------------------------------------------------------------------
# CLI entry point (for testing)
# ---------------------------------------------------------------------------

def main() -> None:
    """CLI: resolve extends and print result as JSON."""
    if len(sys.argv) < 2:
        print("Usage: config_resolver.py <project-dir> [--refresh]", file=sys.stderr)
        sys.exit(1)

    project_dir = Path(sys.argv[1])
    refresh = "--refresh" in sys.argv

    config = load_project_config(project_dir)
    if config is None:
        print(json.dumps({"error": f"No {PROJECT_CONFIG_FILENAME} found in {project_dir}"}))
        sys.exit(1)

    extends = config.get("extends")
    if not extends:
        print(json.dumps({"configs": [], "warnings": []}))
        sys.exit(0)

    try:
        result = resolve_extends(extends, project_dir, refresh=refresh)
        print(json.dumps({
            "configs": [
                {
                    "source": c.source,
                    "name": c.name,
                    "version": c.version,
                    "root": str(c.root),
                    "integrity": c.integrity,
                }
                for c in result.configs
            ],
            "warnings": result.warnings,
        }, indent=2))
    except ConfigResolverError as e:
        print(json.dumps({"error": str(e)}))
        sys.exit(1)


if __name__ == "__main__":
    main()
