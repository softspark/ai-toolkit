# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Augment settings updates preserve user-owned JSONC source bytes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import generate_augment_hooks  # noqa: E402
import mcp_editors  # noqa: E402
from jsonc_edit import JsoncDocument  # noqa: E402


SETTINGS = """{
  // user theme stays byte-for-byte
  "theme": "dark",
  "hooks": {
    "PreToolUse": [
      // company hook stays in place
      {"matcher":"mine","hooks":[{"type":"command","command":"mine"}]},
    ],
  },
  "mcpServers": {
    // user server stays in place
    "mine": {"command":"mine"}, // keep this comment
  },
}
"""

LEGACY_MIXED_GROUP = """{
  "hooks": {
    "PreToolUse": [
      // preserve the mixed group comment
      {
        "matcher": "bash",
        "hooks": [
          {"_source":"ai-toolkit","type":"command","command":"old"},
          // preserve the user handler comment
          {"type":"command","command":"mine"},
        ],
      },
    ],
  },
}
"""


def test_jsonc_parser_accepts_comments_and_trailing_commas() -> None:
    data = JsoncDocument(SETTINGS).value

    assert data["theme"] == "dark"
    assert data["hooks"]["PreToolUse"][0]["matcher"] == "mine"
    assert data["mcpServers"]["mine"] == {"command": "mine"}
    assert mcp_editors.EDITOR_SPECS["augment"] == {
        "label": "Augment",
        "project_path": ".augment/settings.json",
        "global_path": ".augment/settings.json",
        "format": "jsonc",
        "doc_scope": "project + global",
    }


def test_hook_refresh_and_cleanup_preserve_user_jsonc(tmp_path: Path) -> None:
    path = tmp_path / ".augment" / "settings.json"
    path.parent.mkdir()
    path.write_text(SETTINGS)

    generate_augment_hooks.generate(tmp_path)
    first = path.read_bytes()
    generate_augment_hooks.generate(tmp_path)

    assert path.read_bytes() == first
    assert b"// user theme stays byte-for-byte" in first
    assert b"// company hook stays in place" in first
    assert b'"matcher":"mine"' in first
    data = JsoncDocument.from_bytes(first).value
    assert "PromptSubmit" in data["hooks"]

    removed = generate_augment_hooks.cleanup(tmp_path)
    assert removed == sum(len(groups) for groups in generate_augment_hooks.AUGMENT_HOOKS.values())
    cleaned = path.read_bytes()
    assert b"// user theme stays byte-for-byte" in cleaned
    assert b"// company hook stays in place" in cleaned
    assert b'"matcher":"mine"' in cleaned
    assert JsoncDocument.from_bytes(cleaned).value["hooks"] == {
        "PreToolUse": [
            {"matcher": "mine", "hooks": [{"type": "command", "command": "mine"}]}
        ]
    }


def test_mixed_legacy_hook_group_preserves_user_comments_and_handler(tmp_path: Path) -> None:
    path = tmp_path / ".augment" / "settings.json"
    path.parent.mkdir()
    path.write_text(LEGACY_MIXED_GROUP)

    generate_augment_hooks.generate(tmp_path)
    refreshed = path.read_bytes()
    assert b"// preserve the mixed group comment" in refreshed
    assert b"// preserve the user handler comment" in refreshed
    mixed = JsoncDocument.from_bytes(refreshed).value["hooks"]["PreToolUse"][0]
    assert mixed == {
        "matcher": "bash",
        "hooks": [{"type": "command", "command": "mine"}],
    }

    generate_augment_hooks.cleanup(tmp_path)
    cleaned = path.read_bytes()
    assert b"// preserve the mixed group comment" in cleaned
    assert b"// preserve the user handler comment" in cleaned
    assert JsoncDocument.from_bytes(cleaned).value == {
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "bash",
                    "hooks": [{"type": "command", "command": "mine"}],
                }
            ]
        }
    }


def test_project_mcp_merge_remove_preserves_comments(tmp_path: Path) -> None:
    path = tmp_path / ".augment" / "settings.json"
    path.parent.mkdir()
    path.write_text(SETTINGS)

    written = mcp_editors.install_servers(
        ["augment"], {"db": {"command": "db"}},
        scope="project", project_dir=tmp_path,
    )
    assert written == [path]
    installed = path.read_bytes()
    assert b"// user server stays in place" in installed
    assert b"// keep this comment" in installed
    assert JsoncDocument.from_bytes(installed).value["mcpServers"]["db"] == {
        "command": "db"
    }

    mcp_editors.remove_servers(
        ["augment"], ["db"], scope="project", project_dir=tmp_path,
    )
    removed = path.read_bytes()
    assert b"// user server stays in place" in removed
    assert b"// keep this comment" in removed
    assert JsoncDocument.from_bytes(removed).value["mcpServers"] == {
        "mine": {"command": "mine"}
    }


def test_project_mcp_preflight_rejects_concurrent_change(tmp_path: Path) -> None:
    path = tmp_path / ".augment" / "settings.json"
    path.parent.mkdir()
    path.write_text(SETTINGS)
    updates = mcp_editors.prepare_install_servers(
        ["augment"], {"db": {"command": "db"}},
        scope="project", project_dir=tmp_path,
    )
    path.write_text(SETTINGS.replace('"dark"', '"light"'))

    with pytest.raises(RuntimeError, match="changed after preflight"):
        mcp_editors.apply_config_updates(updates)
    assert '"light"' in path.read_text()


def test_project_mcp_refuses_symlinked_augment_config(tmp_path: Path) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(SETTINGS)
    settings = tmp_path / "project" / ".augment" / "settings.json"
    settings.parent.mkdir(parents=True)
    settings.symlink_to(outside)

    with pytest.raises(RuntimeError, match="symlinked"):
        mcp_editors.install_servers(
            ["augment"], {"db": {"command": "db"}},
            scope="project", project_dir=tmp_path / "project",
        )
    assert outside.read_text() == SETTINGS


def test_project_mcp_sync_includes_augment(tmp_path: Path) -> None:
    (tmp_path / ".mcp.json").write_text(
        json.dumps({"mcpServers": {"db": {"command": "db"}}})
    )

    written = mcp_editors.sync_project_mcp_to_editors(tmp_path, ["augment"])

    augment = tmp_path / ".augment" / "settings.json"
    assert augment in written
    assert JsoncDocument(augment.read_text()).value["mcpServers"]["db"] == {
        "command": "db"
    }


def test_template_cleanup_preserves_augment_jsonc(tmp_path: Path) -> None:
    settings = tmp_path / ".augment" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(SETTINGS)
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "fixture.json").write_text(
        json.dumps({"mcpServers": {"owned": {"command": "owned"}}})
    )
    mcp_editors.install_servers(
        ["augment"], {"owned": {"command": "owned"}},
        scope="global", home=tmp_path,
    )

    assert mcp_editors.cleanup_template_servers(
        ["fixture"], home=tmp_path, templates_dir=templates,
    ) == 1
    content = settings.read_bytes()
    assert b"// user server stays in place" in content
    assert b"// keep this comment" in content
    assert JsoncDocument.from_bytes(content).value["mcpServers"] == {
        "mine": {"command": "mine"}
    }
