#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""ai-toolkit doctor -- Installation health and configuration diagnostics.

Checks:
  1. Environment prerequisites (node, bash, python3, bats) + check_deps
  2. Local AI runtime availability and versions (credential-blind)
  3. Global install integrity (symlinks, settings.json hooks)
  4. Hook scripts (existence, executable)
  5. Hook configuration (valid event names)
  6. Generated artifacts (llms.txt, llms-full.txt)
  7. Planned assets
  8. Benchmark freshness
  9. Stale rules
  10. URL hook sources
  11. Language rules drift (project-local)
  12. Plugin double-load (Claude app plugin vs global install)

Exit codes:
  0  all checks pass
  1  one or more checks failed
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import toolkit_dir
from frontmatter import FrontmatterError, load_frontmatter
from paths import HOOKS_DIR as _HOOKS_DIR, RULES_DIR as _RULES_DIR, EXTERNAL_HOOKS_DIR as _EXTERNAL_HOOKS_DIR
from paths import STATS_FILE as _STATS_FILE, user_path as _user_path


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

CLAUDE_DIR = Path.home() / ".claude"
HOOKS_DIR = _HOOKS_DIR
RULES_DIR = _RULES_DIR
EXTERNAL_HOOKS_DIR = _EXTERNAL_HOOKS_DIR
BENCHMARK_DASHBOARD = toolkit_dir / "benchmarks" / "ecosystem-dashboard.json"
PLUGIN_REGISTRY = CLAUDE_DIR / "plugins" / "installed_plugins.json"
STATS_FILE = _STATS_FILE

# Context budget (check 12). Estimates only: tokens ~= characters / 4.
# Claude Code caps the model-visible skill listing at a fraction of the context
# window (settings key `skillListingBudgetFraction`, default 1%). The window
# size is not readable from disk, so the smallest production window is assumed.
CONTEXT_WINDOW_TOKENS = 200_000
DEFAULT_SKILL_LISTING_FRACTION = 0.01
# Below this many recorded startups a zero usage counter is thin evidence.
MIN_STARTUPS_FOR_USAGE_VERDICT = 200

VALID_EVENTS = frozenset({
    "SessionStart", "Notification", "PreSkillShellCommand", "PreToolUse", "PostToolUse", "Stop",
    "PreCompact", "SubagentStop", "UserPromptSubmit", "TaskCompleted",
    "TeammateIdle", "SubagentStart", "SessionEnd", "PermissionRequest", "Setup",
    "InstructionsLoaded", "ConfigChange", "PostToolUseFailure", "PostToolBatch",
    "UserPromptExpansion", "PostCompact", "StopFailure", "CwdChanged",
    "FileChanged", "PermissionDenied", "Elicitation", "ElicitationResult",
    "WorktreeCreate", "WorktreeRemove",
})

EXPECTED_HOOKS = [
    "_devin-file-hook.py",
    "_guard_args.py",
    "_guard_commands.py",
    "_guard_make.py",
    "_guard_python.py",
    "_guard_rules.py",
    "_guard_shell.py",
    "_guard_sql.py",
    "_guard_state.py",
    "_project-guards.py",
    "_project-guards.sh",
    "_project-settings.sh",
    "_session-handoff.py",
    "_hook-io.sh",
    "_locate-toolkit.sh",
    "_search-capability.sh",
    "guard-destructive.sh",
    "guard-path.sh",
    "config-desync-guard.sh",
    "instructions-audit.sh",
    "post-tool-use.sh",
    "loop-guard.sh",
    "secret-column-check.sh",
    "quality-check.sh",
    "quality-gate.sh",
    "revert-guard.sh",
    "search-tracker.sh",
    "save-session.sh",
    "session-start.sh",
    "stop-search-check.sh",
    "test-cohesion.sh",
    "pre-compact.sh",
    "user-prompt-submit.sh",
    "track-usage.sh",
    "subagent-start.sh",
    "subagent-stop.sh",
    "session-end.sh",
]

PLANNED_ASSETS = [
    toolkit_dir / "app" / ".claude-plugin" / "plugin.json",
    toolkit_dir / "app" / "claude-app" / "hooks" / "hooks.json",
    toolkit_dir / "app" / "claude-app" / "skills" / "ai-toolkit-rules" / "SKILL.md",
    toolkit_dir / "app" / "claude-app" / "global-instructions.md",
    toolkit_dir / "scripts" / "claude_app.py",
    toolkit_dir / "scripts" / "benchmark_ecosystem.py",
    toolkit_dir / "scripts" / "harvest_ecosystem.py",
    toolkit_dir / "kb" / "reference" / "claude-ecosystem-benchmark-snapshot.md",
    toolkit_dir / "kb" / "reference" / "plugin-pack-conventions.md",
    toolkit_dir / "app" / "skills" / "plugin-creator" / "SKILL.md",
    toolkit_dir / "app" / "skills" / "hook-creator" / "SKILL.md",
    toolkit_dir / "app" / "skills" / "command-creator" / "SKILL.md",
    toolkit_dir / "app" / "skills" / "agent-creator" / "SKILL.md",
]

AI_RUNTIME_BINARIES = (
    ("codex", "Codex"),
    ("claude", "Claude Code"),
    ("copilot", "GitHub Copilot"),
)
AI_RUNTIME_VERSION_TIMEOUT_SECONDS = 5
_SEMVER_NUMERIC_IDENTIFIER = r"(?:0|[1-9][0-9]*)"
_SEMVER_PRERELEASE_IDENTIFIER = (
    rf"(?:{_SEMVER_NUMERIC_IDENTIFIER}|"
    r"[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
)
_SEMVER_BUILD_IDENTIFIER = r"[0-9A-Za-z-]+"
SEMVER_OUTPUT = re.compile(
    r"(?<![0-9A-Za-z.+-])v?"
    rf"(?P<version>{_SEMVER_NUMERIC_IDENTIFIER}\."
    rf"{_SEMVER_NUMERIC_IDENTIFIER}\."
    rf"{_SEMVER_NUMERIC_IDENTIFIER}"
    rf"(?:-{_SEMVER_PRERELEASE_IDENTIFIER}"
    rf"(?:\.{_SEMVER_PRERELEASE_IDENTIFIER})*)?"
    rf"(?:\+{_SEMVER_BUILD_IDENTIFIER}"
    rf"(?:\.{_SEMVER_BUILD_IDENTIFIER})*)?)"
    r"(?![0-9A-Za-z+-]|\.(?!\s|$))"
)
VERSION_LIKE_OUTPUT = re.compile(r"(?<![0-9])[0-9]+\.[0-9]+\.[^\s,;()]+")


# ---------------------------------------------------------------------------
# Status helpers
# ---------------------------------------------------------------------------

class DiagResult:
    """Accumulates pass/fail/warn/fix/skip counts."""

    def __init__(self) -> None:
        self.errors = 0
        self.warnings = 0

    def ok(self, msg: str) -> None:
        print(f"  OK: {msg}")

    def fail(self, msg: str) -> None:
        print(f"  FAIL: {msg}")
        self.errors += 1

    def warn(self, msg: str) -> None:
        print(f"  WARN: {msg}")
        self.warnings += 1

    def skip(self, msg: str) -> None:
        print(f"  SKIP: {msg}")

    def fixed(self, msg: str) -> None:
        print(f"  FIXED: {msg}")

    def info(self, msg: str) -> None:
        print(f"  INFO: {msg}")


# ---------------------------------------------------------------------------
# Version extraction
# ---------------------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class VersionProbe:
    """Result of a bounded, non-authenticating ``--version`` probe."""

    version: str | None
    error: str | None


def _probe_version(executable: str) -> VersionProbe:
    """Run the exact discovered executable and parse its SemVer output."""
    try:
        result = subprocess.run(
            [executable, "--version"],
            capture_output=True,
            text=True,
            timeout=AI_RUNTIME_VERSION_TIMEOUT_SECONDS,
        )
    except FileNotFoundError:
        return VersionProbe(None, "executable disappeared before version check")
    except subprocess.TimeoutExpired:
        return VersionProbe(None, "version check timed out")
    except UnicodeError:
        return VersionProbe(None, "version output is not valid text")
    except OSError as error:
        detail = error.strerror or type(error).__name__
        return VersionProbe(None, f"version check failed: {detail}")

    if result.returncode != 0:
        return VersionProbe(
            None,
            f"version command exited with status {result.returncode}",
        )
    try:
        output = result.stdout.strip() or result.stderr.strip()
    except UnicodeError:
        return VersionProbe(None, "version output is not valid text")
    match = SEMVER_OUTPUT.search(output)
    if not match:
        if VERSION_LIKE_OUTPUT.search(output):
            return VersionProbe(None, "version output contained invalid SemVer")
        return VersionProbe(None, "version output did not contain SemVer")
    return VersionProbe(match.group("version"), None)


def _get_version(executable: str) -> str:
    """Compatibility helper for required environment binary reporting."""
    return _probe_version(executable).version or ""


# ---------------------------------------------------------------------------
# Check 1: Environment
# ---------------------------------------------------------------------------

def check_environment(dr: DiagResult, fix_mode: bool) -> None:
    """Check that required and optional binaries are present."""
    print("## Environment")

    # Basic binary checks (matching original bash behavior)
    for binary, label, required in [
        ("node", "node", True),
        ("bash", "bash", True),
        ("python3", "python3", False),
        ("bats", "bats", False),
    ]:
        if executable := shutil.which(binary):
            version = _get_version(executable)
            ver_str = f" {version}" if version else ""
            dr.ok(f"{label}{ver_str}")
        else:
            if required:
                dr.fail(f"{label} not found")
            else:
                dr.warn(f"{label} not found" + (" (needed for hook merge)" if binary == "python3" else " (needed for tests)"))

    # Enhanced: also run check_deps logic
    try:
        from check_deps import check_deps as run_check_deps

        results = run_check_deps(verbose=False)
        if not results["all_ok"]:
            for dep in results["required"]:
                if not dep["found"] or not dep["version_ok"]:
                    hint = f" (fix: {dep['install_hint']})" if dep["install_hint"] else ""
                    dr.warn(f"check_deps: {dep['name']} -- {dep['reason']}{hint}")
    except ImportError:
        dr.warn("check_deps.py not available for enhanced dependency check")

    print()


def check_ai_runtimes(dr: DiagResult) -> None:
    """Report local AI runtime availability without inspecting login state."""
    print("## AI Runtimes")
    for binary, label in AI_RUNTIME_BINARIES:
        executable = shutil.which(binary)
        if not executable:
            dr.skip(f"{label} ({binary}) not found")
            continue
        probe = _probe_version(executable)
        if probe.version:
            dr.ok(f"{label} ({binary}) {probe.version}")
        else:
            dr.warn(f"{label} ({binary}) detected but {probe.error}")
    print()


# ---------------------------------------------------------------------------
# Check 2: Global Install
# ---------------------------------------------------------------------------

def _check_symlinks(dr: DiagResult, fix_mode: bool, directory: Path,
                    source_subdir: str, label: str, glob_pattern: str,
                    is_file_check: bool) -> None:
    """Check symlinks in a directory, optionally fixing broken ones."""
    if not directory.is_dir():
        dr.fail(f"{label} directory missing")
        return

    link_count = 0
    broken_count = 0
    for item in sorted(directory.glob(glob_pattern) if glob_pattern != "*" else directory.iterdir()):
        if not item.is_symlink():
            continue
        link_count += 1
        if not item.exists():
            if fix_mode:
                item.unlink()
                source = toolkit_dir / "app" / source_subdir / item.name
                check_fn = source.is_file if is_file_check else source.is_dir
                if check_fn():
                    item.symlink_to(source)
                    dr.fixed(f"re-linked {label[:-1]}: {item.name}")
                else:
                    dr.fixed(f"removed broken {label[:-1]} symlink: {item.name}")
            else:
                broken_count += 1
                dr.warn(f"broken symlink: {item}")

    if link_count > 0 and broken_count == 0:
        dr.ok(f"{label}: {link_count} symlinks (0 broken)")
    elif link_count == 0:
        dr.fail(f"{label}: no symlinks found")


def _without_source_tags(value: object) -> object:
    """Return a JSON-compatible hook value without private source markers."""
    if isinstance(value, dict):
        return {
            key: _without_source_tags(item)
            for key, item in value.items()
            if key != "_source"
        }
    if isinstance(value, list):
        return [_without_source_tags(item) for item in value]
    return value


def _hook_signature(entry: dict) -> str:
    """Build a stable behavior signature for tagged or legacy hook entries."""
    return json.dumps(
        _without_source_tags(entry),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _has_toolkit_source(entry: dict) -> bool:
    if entry.get("_source") == "ai-toolkit":
        return True
    return any(
        isinstance(handler, dict) and handler.get("_source") == "ai-toolkit"
        for handler in entry.get("hooks", [])
    )


def _installed_toolkit_hook_count(settings: dict) -> tuple[int, int]:
    """Count canonical hooks even if Claude removed private `_source` tags."""
    source_path = toolkit_dir / "app" / "hooks.json"
    try:
        source_hooks = json.loads(source_path.read_text(encoding="utf-8")).get(
            "hooks", {}
        )
    except (OSError, json.JSONDecodeError):
        return 0, 0

    expected = sum(
        len(entries) for entries in source_hooks.values() if isinstance(entries, list)
    )
    signatures = {
        event: {
            _hook_signature(entry)
            for entry in entries
            if isinstance(entry, dict)
        }
        for event, entries in source_hooks.items()
        if isinstance(entries, list)
    }
    installed = 0
    for event, entries in settings.get("hooks", {}).items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            if _has_toolkit_source(entry) or _hook_signature(entry) in signatures.get(
                event, set()
            ):
                installed += 1
    return installed, expected


def _check_settings_json(dr: DiagResult) -> None:
    """Check settings.json hooks and legacy hooks.json."""
    settings_json = CLAUDE_DIR / "settings.json"
    if settings_json.is_file():
        try:
            settings = json.loads(settings_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            dr.fail("settings.json is not valid JSON")
            settings = {}
        hook_count, expected_count = _installed_toolkit_hook_count(settings)
        if expected_count and hook_count == expected_count:
            dr.ok(f"settings.json: {hook_count}/{expected_count} toolkit hook entries")
        elif hook_count:
            dr.warn(
                f"settings.json has {hook_count}/{expected_count} toolkit hook entries "
                "(run: ai-toolkit update --only hooks)"
            )
        else:
            dr.warn("settings.json exists but has no toolkit hooks")
    else:
        dr.fail("settings.json not found")

    legacy_hooks = CLAUDE_DIR / "hooks.json"
    if legacy_hooks.is_file():
        dr.warn("legacy hooks.json still exists (run: ai-toolkit update)")


def check_global_install(dr: DiagResult, fix_mode: bool) -> None:
    """Check symlinks and settings.json in ~/.claude/."""
    print("## Global Install")

    if CLAUDE_DIR.is_dir():
        dr.ok(f"{CLAUDE_DIR} exists")
    else:
        dr.fail(f"{CLAUDE_DIR} not found (run: ai-toolkit install)")
        print()
        return

    _check_symlinks(dr, fix_mode, CLAUDE_DIR / "agents", "agents", "agents", "*.md", True)
    _check_symlinks(dr, fix_mode, CLAUDE_DIR / "skills", "skills", "skills", "*", False)
    _check_settings_json(dr)

    print()


# ---------------------------------------------------------------------------
# Check 3: Hook Scripts
# ---------------------------------------------------------------------------

def check_hook_scripts(dr: DiagResult, fix_mode: bool) -> None:
    """Check that expected hook scripts exist, and are executable where the package ships them so.

    The Python helpers are run through ``python3`` or imported, so they ship
    without the executable bit.
    """
    print("## Hook Scripts")

    if not HOOKS_DIR.is_dir():
        dr.fail(f"hook scripts directory missing: {HOOKS_DIR}")
        print()
        return

    for hook in EXPECTED_HOOKS:
        hook_path = HOOKS_DIR / hook
        source_path = toolkit_dir / "app" / "hooks" / hook
        runs_directly = not source_path.is_file() or os.access(source_path, os.X_OK)

        if hook_path.is_file() and (not runs_directly or os.access(hook_path, os.X_OK)):
            dr.ok(hook)
        elif hook_path.is_file():
            if fix_mode:
                hook_path.chmod(hook_path.stat().st_mode | 0o111)
                dr.fixed(f"{hook} made executable")
            else:
                dr.warn(f"{hook} exists but is not executable")
        else:
            if fix_mode and source_path.is_file():
                HOOKS_DIR.mkdir(parents=True, exist_ok=True)
                import shutil as _shutil
                _shutil.copy2(source_path, hook_path)
                dr.fixed(f"restored {hook}")
            else:
                dr.fail(f"{hook} missing from {HOOKS_DIR}")

    print()


# ---------------------------------------------------------------------------
# Check 4: Hook Configuration
# ---------------------------------------------------------------------------

def check_hook_configuration(dr: DiagResult) -> None:
    """Validate event names in app/hooks.json."""
    print("## Hook Configuration")

    hooks_file = toolkit_dir / "app" / "hooks.json"
    if not hooks_file.is_file():
        dr.fail("app/hooks.json not found")
        print()
        return

    try:
        with open(hooks_file, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        dr.warn("could not parse hook events from app/hooks.json")
        print()
        return

    hooks = data.get("hooks", {})
    if not hooks:
        dr.warn("could not parse hook events from app/hooks.json")
    else:
        for event in hooks:
            if event in VALID_EVENTS:
                dr.ok(f"event: {event}")
            else:
                dr.fail(f"unknown hook event: {event}")

    print()


# ---------------------------------------------------------------------------
# Check 5: Generated Artifacts
# ---------------------------------------------------------------------------

def check_generated_artifacts(dr: DiagResult, fix_mode: bool) -> None:
    """Check existence and staleness of generated artifacts."""
    print("## Generated Artifacts")

    # AGENTS.md is not here: in this repository it is committed contributor
    # instructions, and `ai-toolkit agents-md` prints the core on demand.
    artifacts = {
        "llms.txt": ("generate_llms_txt.py", []),
        "llms-full.txt": ("generate_llms_txt.py", ["--full"]),
    }

    for artifact, (gen_script, gen_args) in artifacts.items():
        path = toolkit_dir / artifact
        if path.is_file():
            dr.ok(f"{artifact} exists")
        else:
            if fix_mode:
                result = subprocess.run(
                    ["python3", str(toolkit_dir / "scripts" / gen_script)] + gen_args,
                    capture_output=True,
                    text=True,
                )
                if result.returncode == 0:
                    path.write_text(result.stdout, encoding="utf-8")
                    dr.fixed(f"regenerated {artifact}")
                else:
                    dr.fail(f"could not regenerate {artifact}")
            else:
                dr.warn(f"{artifact} missing (run: ai-toolkit generate-all)")

    print()


# ---------------------------------------------------------------------------
# Check 6: Planned Assets
# ---------------------------------------------------------------------------

def check_antigravity_workflows(dr: DiagResult, project: Path | None = None, home: Path | None = None) -> None:
    """Warn only when a legacy command has no same-named skill replacement."""
    # The CLI runs doctor inside the package; the user's project travels in
    # AI_TOOLKIT_USER_CWD.
    project = project or _user_path(".")
    home = home or Path.home()
    global_config = home / ".gemini/config"
    workflow_dirs = (project / ".agents/workflows", project / ".agent/workflows",
                     global_config / "workflows", global_config / "global_workflows")
    for workflows in workflow_dirs:
        if not workflows.is_dir():
            continue
        root = workflows.parent
        for workflow in sorted(workflows.glob("*.md")):
            replacements = [root / "skills" / workflow.stem / "SKILL.md"]
            if root == project / ".agent":
                replacements.append(project / ".agents/skills" / workflow.stem / "SKILL.md")
            if not any(path.is_file() for path in replacements):
                install_scope = "" if root == global_config else " --local"
                dr.warn(
                    f"Antigravity workflow {workflow.name} has no same-named skill. "
                    "Migrate manually or run /migrate-workflows in Antigravity App 2.12.0+ "
                    f"(toolkit commands: ai-toolkit install{install_scope} --editors antigravity)"
                )


def check_antigravity_config(dr: DiagResult, project: Path | None = None,
                             home: Path | None = None) -> None:
    """Report Antigravity hooks that cannot start and rules it would drop.

    Hook runtimes are resolved from the directory holding hooks.json, the
    working directory Antigravity gives every handler.
    """
    from generate_antigravity import diagnose_rules
    from generate_antigravity_hooks import diagnose, is_current

    project = project or _user_path(".")
    home = home or Path.home()
    scope = {project / ".agents" / "hooks.json": " --local",
             home / ".gemini" / "config" / "hooks.json": ""}
    for hooks_path, install_scope in scope.items():
        if not hooks_path.is_file():
            continue
        fix = f"run: ai-toolkit install{install_scope} --editors antigravity"
        for problem in diagnose(hooks_path):
            dr.fail(f"Antigravity hook cannot start: {problem} ({fix})")
        if not is_current(hooks_path):
            dr.warn(f"Antigravity hooks in {hooks_path} are from an older release ({fix})")
    if (project / ".agents").is_dir() or (home / ".gemini").is_dir():
        for problem in diagnose_rules(project, home):
            dr.warn(f"Antigravity rule: {problem}")


CODEX_PROJECT_DOC_MAX_BYTES = 32 * 1024


def check_opencode_plugin(dr: DiagResult, project: Path | None = None,
                          home: Path | None = None) -> None:
    """Warn about toolkit-owned V1-only plugins without altering user files."""
    from generate_opencode_plugin import GENERATED_HEADER, PLUGIN_NAME

    project = project or _user_path(".")
    home = home or Path.home()
    for root, scope in ((project / ".opencode", " --local"),
                        (home / ".config/opencode", "")):
        path = root / "plugins" / PLUGIN_NAME
        if any(candidate.is_symlink() for candidate in (root, path.parent, path)):
            continue
        try:
            content = path.read_bytes()
        except OSError:
            continue
        if (GENERATED_HEADER in content[:512]
                and b"export const AiToolkitHooks" in content
                and b"export default" not in content):
            dr.warn(
                f"OpenCode V1-only toolkit plugin at {path} cannot load in V2; "
                f"run: ai-toolkit install{scope} --editors opencode "
                "(updated plugin supports V2 and V1 >= 1.18.29)"
            )


def check_codex_instructions(dr: DiagResult, project: Path | None = None,
                             codex_home: Path | None = None) -> None:
    """Warn when Codex would stop reading instructions before the project's.

    Codex concatenates ``$CODEX_HOME/AGENTS.md`` and the project's AGENTS.md
    files and stops once they reach ``project_doc_max_bytes`` (32 KiB unless
    config.toml sets it).
    """
    import tomllib

    project = project or _user_path(".")
    codex_home = codex_home or Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    global_md, project_md = codex_home / "AGENTS.md", project / "AGENTS.md"
    if not (global_md.is_file() and project_md.is_file()):
        return
    limit = CODEX_PROJECT_DOC_MAX_BYTES
    try:
        configured = tomllib.loads((codex_home / "config.toml").read_text(encoding="utf-8"))
        if isinstance(configured.get("project_doc_max_bytes"), int):
            limit = configured["project_doc_max_bytes"]
    except (OSError, ValueError):
        pass
    total = global_md.stat().st_size + project_md.stat().st_size
    if total > limit:
        dr.warn(
            f"Codex instructions: {global_md} + {project_md} = {total} bytes, above "
            f"project_doc_max_bytes ({limit}); Codex drops the rest. Trim AGENTS.md "
            "or raise project_doc_max_bytes in config.toml"
        )


def check_planned_assets(dr: DiagResult) -> None:
    """Check that planned assets exist and are non-empty."""
    print("## Planned Assets")

    for asset in PLANNED_ASSETS:
        if asset.is_file() and asset.stat().st_size > 0:
            dr.ok(f"{asset.name} present")
        else:
            rel = str(asset.relative_to(toolkit_dir))
            dr.fail(f"missing or empty asset: {rel}")

    # Plugin pack count
    plugins_dir = toolkit_dir / "app" / "plugins"
    if plugins_dir.is_dir():
        pack_count = sum(1 for d in plugins_dir.iterdir() if d.is_dir())
        if pack_count > 0:
            dr.ok(f"plugin packs: {pack_count} experimental pack(s) present")
        else:
            dr.warn("no plugin packs found in app/plugins")
    else:
        dr.warn("no plugin packs found in app/plugins")

    print()


# ---------------------------------------------------------------------------
# Check 7: Benchmark Freshness
# ---------------------------------------------------------------------------

def check_benchmark_freshness(dr: DiagResult) -> None:
    """Check benchmark dashboard freshness."""
    print("## Benchmark Freshness")

    if BENCHMARK_DASHBOARD.is_file():
        try:
            with open(BENCHMARK_DASHBOARD, encoding="utf-8") as f:
                data = json.load(f)
            freshness = data.get("freshness", {})
            status = freshness.get("status", "unknown")
            age = freshness.get("age_days", "?")
            threshold = freshness.get("stale_threshold_days", "?")

            if status == "fresh":
                dr.ok(f"benchmark dashboard is fresh ({age} day(s) old, threshold {threshold})")
            elif status == "aging":
                dr.warn(f"benchmark dashboard is aging ({age} day(s) old, threshold {threshold})")
            elif status == "stale":
                dr.warn(f"benchmark dashboard is stale ({age} day(s) old, threshold {threshold}) -- run: python3 scripts/harvest_ecosystem.py")
            else:
                dr.warn("benchmark dashboard freshness unknown")
        except (json.JSONDecodeError, OSError):
            dr.warn("could not parse benchmark dashboard freshness")
    else:
        dr.fail("benchmark dashboard missing: benchmarks/ecosystem-dashboard.json")

    harvest = toolkit_dir / "benchmarks" / "ecosystem-harvest.json"
    if harvest.is_file():
        dr.ok("ecosystem-harvest.json present")
    else:
        dr.warn("ecosystem-harvest.json missing (run: python3 scripts/harvest_ecosystem.py)")

    print()


# ---------------------------------------------------------------------------
# Check 8: Stale Rules
# ---------------------------------------------------------------------------

def check_stale_rules(dr: DiagResult, fix_mode: bool) -> None:
    """Check for stale symlinks and empty rule files."""
    print()
    print("## 8. Stale Rules")

    if not RULES_DIR.is_dir():
        dr.skip("No rules directory")
        return

    stale = 0
    for rule_file in sorted(RULES_DIR.iterdir()):
        # Check for stale symlinks
        if rule_file.is_symlink() and not rule_file.exists():
            dr.warn(f"Stale symlink: {rule_file}")
            stale += 1
            if fix_mode:
                rule_file.unlink()
                dr.fixed(f"removed stale symlink: {rule_file.name}")
        elif rule_file.is_file() and rule_file.stat().st_size == 0:
            dr.warn(f"Empty rule file: {rule_file}")
            stale += 1

    if stale == 0:
        dr.ok("All rules healthy")


# ---------------------------------------------------------------------------
# Check 9: URL Hook Sources
# ---------------------------------------------------------------------------

def check_url_hooks(dr: DiagResult, fix_mode: bool) -> None:
    """Check URL-sourced hook cache integrity."""
    print()
    print("## 9. URL Hook Sources")

    sources_file = EXTERNAL_HOOKS_DIR / "sources.json"
    if not sources_file.is_file():
        dr.skip("No URL hook sources registered")
        return

    try:
        with open(sources_file, encoding="utf-8") as f:
            data = json.load(f)
        sources = data.get("hooks", {})
    except (json.JSONDecodeError, OSError) as exc:
        dr.fail(f"Corrupt sources.json: {exc}")
        return

    if not sources:
        dr.ok("No URL hook sources registered")
        return

    issues = 0
    for name, entry in sources.items():
        cached = EXTERNAL_HOOKS_DIR / f"{name}.json"
        url = entry.get("url", "")

        if not cached.is_file():
            dr.warn(f"Missing cached file for '{name}' ({url})")
            issues += 1
            if fix_mode:
                try:
                    from url_fetch import fetch_url
                    content = fetch_url(url)
                    json.loads(content)  # validate
                    EXTERNAL_HOOKS_DIR.mkdir(parents=True, exist_ok=True)
                    cached.write_bytes(content)
                    print(f"    FIXED: re-fetched {name}")
                except Exception as exc:
                    print(f"    Could not re-fetch: {exc}")
            continue

        # Validate cached file is valid JSON with hooks key
        try:
            with open(cached, encoding="utf-8") as f:
                hook_data = json.load(f)
            if "hooks" not in hook_data:
                dr.warn(f"Cached file '{name}' missing 'hooks' key")
                issues += 1
            else:
                dr.ok(f"{name} ({url})")
        except json.JSONDecodeError:
            dr.warn(f"Corrupt cached file: {cached}")
            issues += 1
            if fix_mode:
                try:
                    from url_fetch import fetch_url
                    content = fetch_url(url)
                    json.loads(content)
                    cached.write_bytes(content)
                    print(f"    FIXED: re-fetched {name}")
                except Exception as exc:
                    print(f"    Could not re-fetch: {exc}")


# ---------------------------------------------------------------------------
# Check 10: Language Rules Drift (project-local)
# ---------------------------------------------------------------------------

def check_language_drift(dr: DiagResult) -> None:
    """Warn when the current project gained a language but its rules were not injected.

    Runs only inside a local-install project (cwd has .claude/CLAUDE.md with the
    language-rules block). A new Cargo.toml / go.mod that appears after install
    otherwise leaves the matching <lang>-rules unlinked with zero signal.
    """
    print()
    print("## 10. Language Rules Drift")

    claude_md = Path.cwd() / ".claude" / "CLAUDE.md"
    if not claude_md.is_file():
        dr.skip("not a local-install project (no .claude/CLAUDE.md)")
        return
    try:
        content = claude_md.read_text(encoding="utf-8")
    except OSError:
        dr.skip("could not read .claude/CLAUDE.md")
        return
    if "TOOLKIT:language-rules" not in content:
        dr.skip("no language-rules block in .claude/CLAUDE.md")
        return

    try:
        from install_steps.detect_language import detect_languages
    except Exception:
        dr.skip("language detection unavailable")
        return

    missing = []
    for module in detect_languages(Path.cwd(), toolkit_dir):
        if not module.startswith("rules-"):
            continue
        skill = f"{module[len('rules-'):]}-rules"
        if skill not in content:
            missing.append(skill)

    if not missing:
        dr.ok("project language rules in sync")
        return
    for skill in missing:
        lang = skill[: -len("-rules")]
        dr.warn(f"{lang} detected but {skill} not injected — run: ai-toolkit install --local --lang {lang}")


# ---------------------------------------------------------------------------
# Check 11: Plugin Double-Load
# ---------------------------------------------------------------------------

def _registered_toolkit_plugins(registry: dict) -> list[str]:
    """Return ai-toolkit plugin keys from the Claude Code plugin registry."""
    plugins = registry.get("plugins", {})
    if not isinstance(plugins, dict):
        return []
    return [
        key for key in plugins
        if str(key).split("@", 1)[0] == "ai-toolkit" and key != "ai-toolkit@synced"
    ]


def _registered_plugin_versions(registry: dict, keys: list[str]) -> dict[str, str]:
    """Map plugin key to the version recorded in the Claude Code registry."""
    plugins = registry.get("plugins", {})
    versions: dict[str, str] = {}
    for key in keys:
        entries = plugins.get(key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("version"), str):
                versions[key] = entry["version"]
                break
    return versions


def _toolkit_package_version() -> str | None:
    """Version of the installed toolkit package, or None when unreadable."""
    try:
        data = json.loads((toolkit_dir / "package.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    version = data.get("version")
    return version if isinstance(version, str) else None


def disable_toolkit_plugins_for_claude_code() -> list[str]:
    """Disable every enabled ai-toolkit plugin in ``~/.claude/settings.json``.

    Returns the keys that were flipped. Uploading the Claude app plugin re-enables
    it for Claude Code every time, so this is re-asserted rather than fixed once.
    Raises OSError when settings.json cannot be written.
    """
    if not PLUGIN_REGISTRY.is_file():
        return []
    try:
        registry = json.loads(PLUGIN_REGISTRY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    keys = _registered_toolkit_plugins(registry)
    if not keys:
        return []

    settings_json = CLAUDE_DIR / "settings.json"
    try:
        settings = json.loads(settings_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    enabled = settings.get("enabledPlugins", {})
    if not isinstance(enabled, dict):
        enabled = {}

    active = [key for key in keys if enabled.get(key, True)]
    if not active:
        return []

    enabled.update({key: False for key in active})
    settings["enabledPlugins"] = enabled
    settings_json.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    return active


def _synced_toolkit_manifest_exists() -> bool:
    """Find a toolkit manifest without assuming the account cache layout."""
    root = CLAUDE_DIR / "plugins" / "synced"
    if not root.is_dir() or root.is_symlink():
        return False
    for path in root.rglob(".claude-plugin/plugin.json"):
        try:
            path.resolve().relative_to(root.resolve())
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(manifest, dict) and manifest.get("name") == "ai-toolkit":
            return True
    return False


def _check_synced_plugin_double_load(dr: DiagResult) -> bool:
    """Account cache is evidence of a potential collision, not runtime state."""
    if not _synced_toolkit_manifest_exists():
        return False
    try:
        settings = json.loads((CLAUDE_DIR / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    enabled = settings.get("enabledPlugins", {})
    disabled = isinstance(enabled, dict) and enabled.get("ai-toolkit@synced") is False
    if disabled or settings.get("syncClaudeAiPlugins") is False:
        dr.skip("ai-toolkit@synced has a disabled user preference; verify effective "
                "state with `claude plugin list` (organization policy is not inspected)")
    elif _installed_toolkit_hook_count(settings)[0] == 0:
        dr.ok("ai-toolkit@synced cache found without global hooks")
    else:
        dr.warn("ai-toolkit@synced cache found next to global hooks: potential double-load; "
                "confirm with `claude plugin list`. For an optional plugin, run "
                "`claude plugin disable ai-toolkit@synced`; an organization-required "
                "plugin needs an administrator decision (--fix does not change synced plugins)")
    return True


def check_plugin_double_load(dr: DiagResult, fix_mode: bool) -> None:
    """Warn when the Claude app plugin and the global install both feed Claude Code.

    Uploading the ``claude-app export`` ZIP from the Claude app registers it under
    ``~/.claude/plugins``, which Claude Code reads as well. The plugin carries the
    same skills, agents, and hooks as the global install, and Claude Code merges
    plugin hooks with user hooks without deduplication, so every toolkit hook runs
    twice per event.
    """
    print()
    print("## 11. Plugin Double-Load")

    found_synced = _check_synced_plugin_double_load(dr)
    if not PLUGIN_REGISTRY.is_file():
        if not found_synced:
            dr.skip("no Claude Code plugin registry")
        return
    try:
        registry = json.loads(PLUGIN_REGISTRY.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        dr.warn(f"{PLUGIN_REGISTRY} is not valid JSON")
        return

    keys = _registered_toolkit_plugins(registry)
    if not keys:
        dr.ok("no ai-toolkit plugin registered in Claude Code")
        return

    # Version drift is independent of whether the plugin is enabled here: a
    # plugin disabled for Claude Code still feeds Chat and Cowork, and those
    # runtimes have no other channel for skills, agents, hooks, or rules. Report
    # it before the enabled/disabled branch, which returns early on the healthy
    # path and would otherwise let a stale upload pass unnoticed.
    toolkit_version = _toolkit_package_version()
    if toolkit_version:
        for key, plugin_version in _registered_plugin_versions(registry, keys).items():
            if plugin_version != toolkit_version:
                dr.warn(
                    f"{key} is v{plugin_version} but the toolkit is v{toolkit_version}: "
                    "Chat and Cowork keep running the older skills, agents, hooks, and "
                    "rules until you re-run `ai-toolkit claude-app export` and upload "
                    "the ZIP again (--fix cannot do this; the upload is manual)"
                )

    settings_json = CLAUDE_DIR / "settings.json"
    try:
        settings = json.loads(settings_json.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        settings = {}
    enabled = settings.get("enabledPlugins", {})
    if not isinstance(enabled, dict):
        enabled = {}

    active = [key for key in keys if enabled.get(key, True)]
    if not active:
        dr.ok("ai-toolkit plugin registered but disabled for Claude Code")
        return

    hook_count, _ = _installed_toolkit_hook_count(settings)
    if hook_count == 0:
        dr.ok("ai-toolkit plugin active without global hooks (single source)")
        return

    for key in active:
        dr.warn(
            f"{key} is active next to the global install: {hook_count} toolkit hooks "
            "fire twice per event and skills/agents load twice "
            "(run: ai-toolkit doctor --fix)"
        )

    if not fix_mode:
        return

    try:
        disabled = disable_toolkit_plugins_for_claude_code()
    except OSError as exc:
        dr.fail(f"could not disable plugin in settings.json: {exc}")
        return
    for key in disabled:
        dr.fixed(f"disabled {key} for Claude Code (global install stays authoritative)")


# ---------------------------------------------------------------------------
# Check 12: Context Budget
# ---------------------------------------------------------------------------

def _frontmatter_top_level(path: Path) -> dict[str, str]:
    """Top-level scalar fields of a skill or agent file, as the listing sees them.

    Tolerant: doctor describes a broken file rather than refusing it, so the
    parser runs non-strict and anything it still rejects reads as empty.
    Block scalars come back folded onto one line, which is how description
    length is measured by the runtime; list and map values are dropped.
    """
    try:
        data = load_frontmatter(path, strict=False)
    except (OSError, FrontmatterError):
        return {}
    return {
        key: value.replace("\n", " ").strip()
        for key, value in data.items()
        if isinstance(value, str)
    }


def _est_tokens(chars: int) -> int:
    return chars // 4


def _always_loaded_rule(path: Path) -> bool:
    """A rule with no ``paths``, or ``paths: ["**/*"]``, loads in every session."""
    try:
        paths = load_frontmatter(path, strict=False).get("paths")
    except (FrontmatterError, OSError, UnicodeDecodeError):
        return True
    return not isinstance(paths, list) or not paths or paths == ["**/*"]


def _load_json_keys(path: Path, keys: tuple[str, ...]) -> dict:
    """Read only the named top-level keys from a JSON file.

    Settings files carry secrets next to the keys this check needs, so
    nothing else leaves this function.
    """
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: data[k] for k in keys if k in data}


def _usage_counts(claude_json: Path, stats_file: Path) -> tuple[dict[str, int], int | None]:
    """Merge Claude Code's lifetime skill counters with the toolkit's stats.json.

    Returns ``(counts by skill name, numStartups or None when unknown)``.
    Both sources are lifetime totals, never windowed.
    """
    counts: dict[str, int] = {}
    startups: int | None = None
    cc = _load_json_keys(claude_json, ("skillUsage", "numStartups"))
    usage = cc.get("skillUsage")
    if isinstance(usage, dict):
        for name, info in usage.items():
            if isinstance(info, dict):
                n = info.get("usageCount", 0)
                if isinstance(n, int):
                    # Nested skills are keyed "<dir>:<name>"; count under both.
                    bare = str(name).rsplit(":", 1)[-1]
                    counts[bare] = counts.get(bare, 0) + n
    if isinstance(cc.get("numStartups"), int):
        startups = cc["numStartups"]
    try:
        with open(stats_file, encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, json.JSONDecodeError):
        raw = {}
    if isinstance(raw, dict):
        for name, info in raw.items():
            if isinstance(info, dict) and isinstance(info.get("count"), int):
                counts[str(name)] = counts.get(str(name), 0) + info["count"]
    return counts, startups


def check_context_budget(dr: DiagResult) -> None:
    """Estimate always-resident context and list skills with no recorded use.

    Read-only by design: the verdict on a zero-use skill belongs to the user.
    The output ends with the exact ``skillOverrides`` key to paste.
    """
    print()
    print("## 12. Context Budget")

    skills_dir = CLAUDE_DIR / "skills"
    if not skills_dir.is_dir():
        dr.skip("No ~/.claude/skills directory")
        return

    settings = _load_json_keys(
        CLAUDE_DIR / "settings.json",
        ("skillOverrides", "skillListingBudgetFraction"),
    )
    overrides = settings.get("skillOverrides")
    disabled = {
        name for name, state in overrides.items() if state == "off"
    } if isinstance(overrides, dict) else set()
    fraction = settings.get("skillListingBudgetFraction")
    if not isinstance(fraction, (int, float)) or fraction <= 0:
        fraction = DEFAULT_SKILL_LISTING_FRACTION

    # Skill listing: name + description of every model-invocable skill.
    listing_chars = 0
    listed: dict[str, int] = {}
    for skill_dir in sorted(skills_dir.iterdir()):
        skill_file = skill_dir / "SKILL.md"
        if not skill_file.is_file() or skill_dir.name in disabled:
            continue
        fm = _frontmatter_top_level(skill_file)
        if fm.get("disable-model-invocation", "").lower() == "true":
            continue
        chars = len(fm.get("name", skill_dir.name)) + len(fm.get("description", ""))
        listed[skill_dir.name] = chars
        listing_chars += chars

    budget_tokens = int(CONTEXT_WINDOW_TOKENS * fraction)
    listing_tokens = _est_tokens(listing_chars)
    listing_msg = (
        f"skill listing: {len(listed)} model-invocable skills, "
        f"~{listing_tokens} est. tokens "
        f"(budget ~{budget_tokens} at {fraction:.0%} of a {CONTEXT_WINDOW_TOKENS // 1000}k window)"
    )
    if listing_tokens > budget_tokens:
        dr.warn(listing_msg + " - over budget on a 200k-window model, entries get truncated "
                "and skill routing degrades")
    else:
        dr.ok(listing_msg)

    # Agents listing.
    agents_dir = CLAUDE_DIR / "agents"
    if agents_dir.is_dir():
        agent_chars = 0
        agent_count = 0
        for agent_file in sorted(agents_dir.glob("*.md")):
            fm = _frontmatter_top_level(agent_file)
            if "name" not in fm:
                continue
            agent_count += 1
            agent_chars += len(fm["name"]) + len(fm.get("description", ""))
        dr.ok(f"agents listing: {agent_count} agents, ~{_est_tokens(agent_chars)} est. tokens")

    # Always-loaded user memory: ~/.claude/CLAUDE.md and the ~/.claude/rules/*.md
    # without a narrowing `paths` scope. A path-scoped rule (testing,
    # performance) loads only when a matching file is touched.
    rule_files = sorted((CLAUDE_DIR / "rules").glob("*.md")) \
        if (CLAUDE_DIR / "rules").is_dir() else []
    memory_files = [CLAUDE_DIR / "CLAUDE.md"] + [p for p in rule_files if _always_loaded_rule(p)]
    memory_chars = sum(p.stat().st_size for p in memory_files if p.is_file())
    memory_count = sum(1 for p in memory_files if p.is_file())
    scoped_count = len(rule_files) - (memory_count - (1 if (CLAUDE_DIR / "CLAUDE.md").is_file() else 0))
    dr.ok(
        f"user memory: {memory_count} always-loaded files "
        f"(~/.claude/CLAUDE.md + rules), ~{_est_tokens(memory_chars)} est. tokens"
        + (f"; {scoped_count} path-scoped rule(s) load on demand" if scoped_count else "")
    )

    # Zero-use skills. Evidence: Claude Code lifetime counters + toolkit stats.
    # The default claude-switch account's config, ~/.claude.json without one.
    from mcp_editors import claude_user_configs

    claude_json = claude_user_configs()[0]
    counts, startups = _usage_counts(claude_json, STATS_FILE)
    if not claude_json.is_file():
        dr.skip(f"usage evidence: {claude_json} not found, cannot judge unused skills")
        return
    if startups is None or startups < MIN_STARTUPS_FOR_USAGE_VERDICT:
        dr.skip(
            f"usage evidence: {startups or 0} startups recorded "
            f"(need {MIN_STARTUPS_FOR_USAGE_VERDICT} before a zero counter means anything)"
        )
        return

    unused = sorted(name for name in listed if counts.get(name, 0) == 0)
    used = len(listed) - len(unused)
    dr.ok(f"usage evidence: {startups} startups, {used} of {len(listed)} listed skills ever dispatched")
    if not unused:
        return

    unused_tokens = _est_tokens(sum(listed[n] for n in unused))
    # Language knowledge skills are generated from app/rules/<lang>/; a zero
    # there almost always means "not your stack", unlike domain skills.
    rules_root = toolkit_dir / "app" / "rules"
    languages = {
        p.name for p in rules_root.iterdir() if p.is_dir() and p.name != "common"
    } if rules_root.is_dir() else set()
    language = [
        n for n in unused
        if n.rsplit("-", 1)[-1] in ("rules", "patterns") and n.rsplit("-", 1)[0] in languages
    ]
    other = [n for n in unused if n not in language]
    dr.info(
        f"{len(unused)} listed skills have zero recorded use over {startups} startups "
        f"(~{unused_tokens} est. tokens in every session)"
    )
    if language:
        dr.info("language skills (safe to turn off for stacks you do not work in): "
                + ", ".join(language))
    if other:
        dr.info("other zero-use skills (a zero here may mean never triggered, not useless): "
                + ", ".join(other))
    dr.info('to turn one off: ~/.claude/settings.json -> "skillOverrides": {"<name>": "off"} '
            "(reversible; doctor never writes this for you)")


# ---------------------------------------------------------------------------
# Check 13: Permission Rules
# ---------------------------------------------------------------------------

# Bash allow rules are prefix string matches with no flag analysis. A wildcard
# on any of these pre-approves arbitrary code execution or writes, whatever the
# rule's author had in mind when they clicked "always allow".
_EXEC_COMMANDS = frozenset({
    "python", "python3", "node", "deno", "bun", "ruby", "perl", "php",
    "bash", "sh", "zsh", "fish", "npx", "bunx", "pnpx", "eval", "exec", "xargs",
    "ssh", "sudo", "su", "docker", "kubectl",
})
_TASK_RUNNERS = frozenset({"npm run", "yarn", "pnpm run", "make", "just", "task", "rake", "gradle", "mvn", "cargo run"})
# Package installs run lifecycle scripts (postinstall, build.rs, setup.py).
_PACKAGE_INSTALLS = frozenset({
    "npm install", "npm i", "npm ci", "pnpm install", "pnpm add", "yarn add",
    "pip install", "pip3 install", "uv pip", "cargo install", "gem install", "composer install",
})
_NETWORK_FETCHERS = frozenset({"curl", "wget", "http", "nc", "ncat", "netcat"})
_GIT_EXEC_SUBCOMMANDS = frozenset({"git fetch", "git pull", "git clone", "git submodule"})
_DESTRUCTIVE = frozenset({"rm", "rmdir", "mv", "dd", "mkfs", "shred", "truncate", "chmod", "chown"})


def _bash_rule_body(rule: str) -> str | None:
    """Return the command pattern inside ``Bash(...)`` or None for other tools."""
    if not rule.startswith("Bash(") or not rule.endswith(")"):
        return None
    return rule[len("Bash("):-1].strip()


def _classify_allow_rule(rule: str) -> str | None:
    """Return why an allow rule is over-broad, or None when it looks fine.

    Only patterns are judged, never the user's intent: an exact rule is
    left alone even for an interpreter, since it pre-approves one string.
    Wildcards (``*`` or trailing ``:*``) are what turn a rule into a class.
    """
    body = _bash_rule_body(rule)
    if body is None:
        return None
    wildcard = "*" in body
    if not wildcard:
        return None
    head = body.replace(":*", " *").rstrip("* ").strip()
    tokens = head.split()
    if not tokens:
        return "matches every Bash command"
    first = tokens[0]
    two = " ".join(tokens[:2])
    if first in _EXEC_COMMANDS:
        return f"wildcard on interpreter/executor '{first}' (arbitrary code execution)"
    if two in _TASK_RUNNERS or first in _TASK_RUNNERS:
        return f"wildcard on task runner '{two if two in _TASK_RUNNERS else first}' (runs whatever the project script says)"
    if two in _PACKAGE_INSTALLS:
        return f"wildcard on '{two}' (package lifecycle scripts execute on install)"
    if first in _NETWORK_FETCHERS:
        return f"wildcard on '{first}' (can POST data out or fetch and pipe code)"
    if two == "gh api":
        return "wildcard on 'gh api' (also matches POST/DELETE and GraphQL mutations)"
    if two in _GIT_EXEC_SUBCOMMANDS:
        return f"wildcard on '{two}' (remote helpers and ext:: URLs execute commands)"
    if first in _DESTRUCTIVE:
        return f"wildcard on '{first}' (destructive)"
    if first == "find" and ("-exec" in body or "-delete" in body):
        return "find with -exec/-delete"
    return None


def check_permission_rules(dr: DiagResult) -> None:
    """Flag allow rules that pre-approve more than a read-only class of commands.

    Read-only. Deny/ask rules are never touched and never flagged.
    """
    print()
    print("## 13. Permission Rules")

    candidates = [
        ("~/.claude/settings.json", CLAUDE_DIR / "settings.json"),
        (".claude/settings.json", Path.cwd() / ".claude" / "settings.json"),
        (".claude/settings.local.json", Path.cwd() / ".claude" / "settings.local.json"),
    ]
    seen_any = False
    flagged = 0
    for label, path in candidates:
        if not path.is_file():
            continue
        perms = _load_json_keys(path, ("permissions",)).get("permissions")
        if not isinstance(perms, dict):
            continue
        allow = perms.get("allow")
        if not isinstance(allow, list):
            continue
        seen_any = True
        for rule in allow:
            if not isinstance(rule, str):
                continue
            reason = _classify_allow_rule(rule)
            if reason:
                flagged += 1
                dr.warn(f"{label}: allow rule {rule} - {reason}")
    if not seen_any:
        dr.skip("no permissions.allow lists in user or project settings")
        return
    if flagged == 0:
        dr.ok("allow rules pre-approve nothing beyond read-only commands")
    else:
        dr.info("doctor never edits permissions; remove a rule from its file, or narrow it to the exact command you meant")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    fix_mode = "--fix" in sys.argv[1:]

    print("ai-toolkit doctor")
    print("========================")
    print()

    dr = DiagResult()

    check_environment(dr, fix_mode)
    check_ai_runtimes(dr)
    check_global_install(dr, fix_mode)
    check_hook_scripts(dr, fix_mode)
    check_hook_configuration(dr)
    check_generated_artifacts(dr, fix_mode)
    check_antigravity_workflows(dr)
    check_antigravity_config(dr)
    check_opencode_plugin(dr)
    check_codex_instructions(dr)
    check_planned_assets(dr)
    check_benchmark_freshness(dr)
    check_stale_rules(dr, fix_mode)
    check_url_hooks(dr, fix_mode)
    check_language_drift(dr)
    check_plugin_double_load(dr, fix_mode)
    check_context_budget(dr)
    check_permission_rules(dr)

    # Summary
    print("========================")
    if fix_mode:
        print("Mode: --fix (auto-repair enabled)")
    print(f"Errors: {dr.errors} | Warnings: {dr.warnings}")

    if dr.errors > 0:
        print("HEALTH CHECK FAILED")
        sys.exit(1)
    else:
        print("HEALTH CHECK PASSED")
        sys.exit(0)


if __name__ == "__main__":
    main()
