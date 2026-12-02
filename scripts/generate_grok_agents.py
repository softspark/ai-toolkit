#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Generate Grok Build Terminal UI subagents under ``.grok/agents``."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from emission import agents_dir
from frontmatter import frontmatter_field
from mcp_editors import ConfigUpdate, apply_config_updates
from prompt_surfaces import strip_claude_code_only
from secure_fs import apply_owned_edits, lexical_absolute

AGENT_PREFIX = "ai-toolkit-"
MANAGED_MARKER = "<!-- ai-toolkit-managed: grok-agent -->"
MUTATING_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash"})


def _agent_body(agent_file: Path) -> str:
    text = agent_file.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return text.strip() + "\n"
    parts = text.split("---", 2)
    return (parts[2] if len(parts) == 3 else text).lstrip("\n")


def _render(agent_file: Path) -> bytes:
    name = frontmatter_field(agent_file, "name")
    description = frontmatter_field(agent_file, "description").replace('"', "'")
    body = strip_claude_code_only(_agent_body(agent_file)).rstrip()
    lines = [
        "---",
        f"name: {name}",
        f'description: "{description}"',
    ]
    source_tools = {
        tool.strip()
        for tool in frontmatter_field(agent_file, "tools").split(",")
        if tool.strip()
    }
    if source_tools and source_tools.isdisjoint(MUTATING_TOOLS):
        lines.append("readonly: true")
    lines.extend(["---", "", MANAGED_MARKER, ""])
    if body:
        lines.append(body)
    lines.append("")
    return "\n".join(lines).encode("utf-8")


def _is_managed(content: bytes) -> bool:
    _header, separator, body = content.partition(b"\n---\n")
    return bool(separator) and body.lstrip(b"\n").startswith(
        MANAGED_MARKER.encode() + b"\n"
    )


def generate(target_dir: Path) -> tuple[int, int]:
    """Write Grok agents without overriding user-owned destinations."""
    target = lexical_absolute(target_dir)
    grok_dir = target / ".grok"
    output_dir = grok_dir / "agents"
    for path in (target, grok_dir, output_dir):
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlinked Grok agents path: {path}")
    output_dir.mkdir(parents=True, exist_ok=True)

    updates: list[ConfigUpdate] = []
    expected: set[str] = set()
    for agent_file in sorted(agents_dir.glob("*.md")):
        name = frontmatter_field(agent_file, "name")
        description = frontmatter_field(agent_file, "description")
        if not name or not description:
            continue
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", name):
            raise ValueError(f"Invalid Grok agent name: {name!r}")
        destination = output_dir / f"{AGENT_PREFIX}{name}.md"
        expected.add(destination.name)
        if destination.is_symlink() or (
            destination.exists() and not destination.is_file()
        ):
            print(f"Warning: preserving unowned Grok agent: {destination}", file=sys.stderr)
            continue
        original = destination.read_bytes() if destination.exists() else None
        if original is not None and not _is_managed(original):
            print(f"Warning: preserving unowned Grok agent: {destination}", file=sys.stderr)
            continue
        updates.append(ConfigUpdate(destination, original, _render(agent_file)))
    apply_config_updates(updates)

    stale = {
        path: (lambda content: None if _is_managed(content) else content)
        for path in sorted(output_dir.glob(f"{AGENT_PREFIX}*.md"))
        if path.name not in expected and path.is_file() and not path.is_symlink()
    }
    removed = apply_owned_edits(
        stale,
        target,
        label="Grok stale agent",
        prune=(output_dir, grok_dir),
    )
    return len(updates), removed


def _apply(target_dir: Path, *, dry_run: bool) -> int:
    target = lexical_absolute(target_dir)
    if target.is_symlink() or not target.is_dir():
        raise RuntimeError(f"Unsafe Grok target directory: {target}")
    grok_dir = target / ".grok"
    output_dir = grok_dir / "agents"
    for path in (grok_dir, output_dir):
        if path.is_symlink():
            raise RuntimeError(f"Refusing symlinked Grok agents path: {path}")
    edits = {
        path: (lambda content: None if _is_managed(content) else content)
        for path in sorted(output_dir.glob(f"{AGENT_PREFIX}*.md"))
        if path.is_file() and not path.is_symlink()
    } if output_dir.is_dir() else {}
    return apply_owned_edits(
        edits,
        target,
        label="Grok agents",
        prune=(output_dir, grok_dir),
        dry_run=dry_run,
    )


def discover(target_dir: Path) -> int:
    """Count managed Grok agent files."""
    return _apply(target_dir, dry_run=True)


def cleanup(target_dir: Path) -> int:
    """Remove only marker-owned Grok agent files."""
    return _apply(target_dir, dry_run=False)


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.cwd()
    written, removed = generate(target)
    detail = f", {removed} stale removed" if removed else ""
    print(f"Generated: .grok/agents/ ({written} agents{detail})")


if __name__ == "__main__":
    main()
