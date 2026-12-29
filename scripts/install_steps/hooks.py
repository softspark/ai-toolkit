# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Hook installation: copy scripts, merge JSON, output styles."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from _common import app_dir, should_install, toolkit_dir
from output_filter_retirement import (
    cleanup_global_artifacts,
    find_global_artifacts,
)
from minimum_version_ownership import (
    PreviousMinimum,
    read_marker,
    requires_floor_update,
    write_marker,
)


def cleanup_retired_output_filter(hooks_scripts_dir: Path, dry_run: bool) -> None:
    """Reclaim the v4.16.x tool-output filter files left on disk by an upgrade.

    Runs outside ``should_install`` because the feature is gone: an install
    that skips the hooks component still must not leave an orphaned hook
    script, a global policy, or private recovery data behind. Silent when the
    machine never ran v4.16.x.
    """
    toolkit_data_dir = hooks_scripts_dir.parent

    if dry_run:
        for label in find_global_artifacts(toolkit_data_dir):
            print(f"  Would migrate: remove retired output-filter {label}")
        return

    removed, warnings = cleanup_global_artifacts(toolkit_data_dir)
    for label in removed:
        print(f"  Migrated: removed retired output-filter {label}")
    for warning in warnings:
        print(f"  Warning: output-filter retirement {warning}")


def install_hooks(claude_dir: Path, hooks_scripts_dir: Path,
                  only: str, skip: str, dry_run: bool) -> None:
    """Install hooks: copy scripts, merge JSON, install output styles."""
    if not should_install("hooks", only, skip):
        print("  Skipped: hooks")
        return

    hooks_json = app_dir / "hooks.json"
    if not hooks_json.is_file():
        return

    if dry_run:
        print("  Would merge: .claude/settings.json hooks (toolkit entries into user settings)")
        output_styles_dir = app_dir / "output-styles"
        if output_styles_dir.is_dir():
            print("  Would install: output styles to ~/.claude/output-styles/ + set outputStyle in settings.json")
        print("  Would set: env.CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 in settings.json")
        print("  Would set: skillListingBudgetFraction=0.02 in settings.json (only if absent)")
        return

    settings_path = claude_dir / "settings.json"
    data_dir = hooks_scripts_dir.parent
    previous_minimum = _previous_minimum(settings_path)
    marker = read_marker(data_dir)
    if marker is None and requires_floor_update(previous_minimum):
        write_marker(data_dir, previous_minimum)

    _copy_hook_scripts(claude_dir, hooks_scripts_dir)
    _copy_hook_runtime_scripts(hooks_scripts_dir.parent / "scripts")
    _run_merge_hooks(
        "inject",
        str(hooks_json),
        str(settings_path),
    )
    print("  Merged: .claude/settings.json (hooks)")

    legacy_hooks_json = claude_dir / "hooks.json"
    if legacy_hooks_json.is_file():
        legacy_hooks_json.unlink()
        print("  Removed: .claude/hooks.json (legacy)")

    _install_output_styles(claude_dir)
    _install_env_vars(claude_dir)
    _install_skill_listing_budget(claude_dir)


def _previous_minimum(settings_path: Path) -> PreviousMinimum:
    if settings_path.is_symlink() or not settings_path.is_file():
        return PreviousMinimum(False)
    with settings_path.open(encoding="utf-8") as handle:
        settings = json.load(handle)
    if not isinstance(settings, dict):
        raise ValueError(f"Claude settings must contain a JSON object: {settings_path}")
    if "requiredMinimumVersion" in settings:
        return PreviousMinimum(True, settings["requiredMinimumVersion"])
    return PreviousMinimum(False)


def _copy_hook_scripts(claude_dir: Path, hooks_scripts_dir: Path) -> None:
    hooks_src = app_dir / "hooks"
    if not hooks_src.is_dir():
        return
    copied = 0
    for hook_file in sorted(hooks_src.glob("*.sh")):
        dst = hooks_scripts_dir / hook_file.name
        shutil.copy2(hook_file, dst)
        dst.chmod(dst.stat().st_mode | 0o111)
        copied += 1
    for runtime_file in sorted(hooks_src.iterdir()):
        if not runtime_file.is_file() or runtime_file.suffix not in {".json", ".py"}:
            continue
        shutil.copy2(runtime_file, hooks_scripts_dir / runtime_file.name)
        copied += 1
    print(f"  Copied: {copied} hook scripts to ~/.softspark/ai-toolkit/hooks/")
    legacy_hooks = claude_dir / "hooks"
    if legacy_hooks.is_symlink():
        legacy_hooks.unlink()
        print("  Removed: .claude/hooks (legacy symlink)")


# Python helpers that hooks invoke at runtime, git hooks included. Kept narrow on
# purpose — only scripts that a deployed hook actually executes belong here.
HOOK_RUNTIME_SCRIPTS: tuple[str, ...] = (
    "antigravity_harness.py",
    "check_private_names.py",
    "claude_antigravity_capability.py",
    "claude_codex_capability.py",
    "paths.py",
    "project_gate.py",
    "project_settings.py",
    "session_state.py",
    "session_token_stats.py",
    "test_cohesion.py",
    "version_check.py",
)


def _copy_hook_runtime_scripts(scripts_dst: Path) -> None:
    """Copy the small set of Python helpers that deployed hooks invoke.

    Without this, hooks that call e.g. session_token_stats.py only work when
    the npm-global @softspark/ai-toolkit package is up to date. Shipping these
    alongside the hooks means ~/.softspark/ai-toolkit/ is self-sufficient.
    """
    scripts_src = toolkit_dir / "scripts"
    if not scripts_src.is_dir():
        return
    scripts_dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    for name in HOOK_RUNTIME_SCRIPTS:
        src = scripts_src / name
        if not src.is_file():
            continue
        dst = scripts_dst / name
        shutil.copy2(src, dst)
        dst.chmod(dst.stat().st_mode | 0o111)
        copied += 1
    if copied:
        print(f"  Copied: {copied} hook runtime assets to ~/.softspark/ai-toolkit/scripts/")


def _run_merge_hooks(action: str, *args: str) -> None:
    cmd = ["python3", str(toolkit_dir / "scripts" / "merge-hooks.py"), action, *args]
    subprocess.run(cmd, check=True, timeout=120)


def _install_output_styles(claude_dir: Path) -> None:
    output_styles_src = app_dir / "output-styles"
    if not output_styles_src.is_dir():
        return
    output_styles_dst = claude_dir / "output-styles"
    output_styles_dst.mkdir(parents=True, exist_ok=True)
    styles_copied = 0
    for style_file in sorted(output_styles_src.glob("*.md")):
        shutil.copy2(style_file, output_styles_dst / style_file.name)
        styles_copied += 1
    if styles_copied > 0:
        print(f"  Copied: {styles_copied} output style(s) to ~/.claude/output-styles/")
        settings_path = claude_dir / "settings.json"
        if settings_path.is_file():
            with open(settings_path, encoding="utf-8") as f:
                settings_data = json.load(f)
        else:
            settings_data = {}
        if "outputStyle" not in settings_data:
            settings_data["outputStyle"] = "Golden Rules"
            with open(settings_path, "w", encoding="utf-8") as f:
                json.dump(settings_data, f, indent=4)
            print("  Set: outputStyle = 'Golden Rules' in settings.json")


# Toolkit env vars injected into settings.json
TOOLKIT_ENV_VARS = {
    "CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS": "1",
}


def _install_env_vars(claude_dir: Path) -> None:
    """Ensure toolkit env vars are set in settings.json."""
    settings_path = claude_dir / "settings.json"
    if settings_path.is_file():
        with open(settings_path, encoding="utf-8") as f:
            settings_data = json.load(f)
    else:
        settings_data = {}

    env = settings_data.setdefault("env", {})
    changed = False
    for key, value in TOOLKIT_ENV_VARS.items():
        if env.get(key) != value:
            env[key] = value
            changed = True

    if changed:
        with open(settings_path, "w", encoding="utf-8") as f:
            json.dump(settings_data, f, indent=4)
        print("  Set: env vars in settings.json (CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1)")


# Default for skill listing budget. 0.02 (~2% of context) keeps all 112+ skill
# descriptions loadable without truncation. Only applied if the user has not
# already set the key — explicit user overrides are preserved.
SKILL_LISTING_BUDGET_DEFAULT = 0.02


def _install_skill_listing_budget(claude_dir: Path) -> None:
    """Set skillListingBudgetFraction default if user has not configured one."""
    settings_path = claude_dir / "settings.json"
    if settings_path.is_file():
        with open(settings_path, encoding="utf-8") as f:
            settings_data = json.load(f)
    else:
        settings_data = {}

    if "skillListingBudgetFraction" in settings_data:
        return

    settings_data["skillListingBudgetFraction"] = SKILL_LISTING_BUDGET_DEFAULT
    with open(settings_path, "w", encoding="utf-8") as f:
        json.dump(settings_data, f, indent=4)
    print(f"  Set: skillListingBudgetFraction = {SKILL_LISTING_BUDGET_DEFAULT} in settings.json")
