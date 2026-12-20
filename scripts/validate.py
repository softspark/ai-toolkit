#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""AI Toolkit Validator.

Checks all agent and skill files for correctness, validates hook events,
planned assets, plugin packs, KB documents, metadata contracts, and
content quality.

Usage:
    python3 scripts/validate.py [--strict] [toolkit-dir]

Exit codes:
    0  validation passed
    1  validation failed (errors found, or warnings in --strict mode)
"""
from __future__ import annotations

import json
import re
import sys
import tempfile
from itertools import islice
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import toolkit_dir as default_toolkit_dir, frontmatter_field
from frontmatter import FrontmatterError, parse_scalar
from plugin_schema import validate_manifest as _validate_plugin_manifest_schema
from plugin_schema import validate_references as _validate_plugin_references


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

VALID_TOOLS = frozenset({
    "Read", "Write", "Edit", "MultiEdit", "Bash", "Grep", "Glob", "Agent",
    "WebSearch", "WebFetch", "TodoRead", "TodoWrite",
    "TeamCreate", "TeamDelete", "SendMessage",
    "TaskCreate", "TaskList", "TaskUpdate", "TaskGet", "TaskOutput", "TaskStop",
    "NotebookEdit", "ExitPlanMode", "EnterPlanMode",
    "ExitWorktree", "EnterWorktree", "RemoteTrigger",
})

# `mcp__server__tool`, or `mcp__server__*` for every tool of one server.
MCP_TOOL = re.compile(r"mcp__[A-Za-z0-9_-]+__(?:\*|[A-Za-z0-9_-]+)")

# A knowledge-base tool written as a call in an agent body.
KB_TOOL_CALL = re.compile(
    r"(?<![\w.])(smart_query|hybrid_search_kb|get_document|crag_search|multi_hop_search|verify_answer)\("
)

# Claude Code runs these before the model sees the skill, so they need no tool
# in the agent, only the pre-approval in allowed-tools.
INJECTED_COMMAND = re.compile(r"(?<!\S)!`[^`\n]+`")
SKILL_SCRIPT = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/scripts/([\w.-]+)")

VALID_HOOK_EVENTS = frozenset({
    # Core lifecycle
    "SessionStart", "SessionEnd", "UserPromptSubmit", "Notification",
    "MessageDisplay",
    # Tool lifecycle
    "PreSkillShellCommand", "PreToolUse", "PostToolUse", "PostToolUseFailure", "PostToolBatch",
    # Turn lifecycle
    "Stop", "StopFailure", "UserPromptExpansion", "Interrupt",
    # Subagent lifecycle
    "SubagentStart", "SubagentStop",
    # Compaction
    "PreCompact", "PostCompact",
    # Session model changes
    "PreModelSwitch", "PostModelSwitch",
    # Permissions & elicitation
    "PermissionRequest", "PermissionDenied",
    "Elicitation", "ElicitationResult",
    # Agent Teams
    "TaskCreated", "TaskCompleted", "TeammateIdle",
    # Worktrees & environment
    "WorktreeCreate", "WorktreeRemove",
    "CwdChanged", "FileChanged", "ConfigChange", "DirectoryAdded",
    # Setup / bootstrap
    "Setup", "InstructionsLoaded",
})

VALID_HOOK_TYPES = frozenset({
    "command",
    "http",
    "prompt",
    "agent",
    "mcp_tool",
})

PROMPT_HOOK_EVENTS = frozenset({
    "PermissionDenied",
    "PermissionRequest",
    "PostToolBatch",
    "PostToolUse",
    "PostToolUseFailure",
    "PreToolUse",
    "Stop",
    "SubagentStop",
    "TaskCompleted",
    "TaskCreated",
    "TeammateIdle",
    "UserPromptExpansion",
    "UserPromptSubmit",
})

AGENT_HOOK_EVENTS = PROMPT_HOOK_EVENTS - {"PermissionRequest"}
HTTP_HOOK_EVENTS = VALID_HOOK_EVENTS - {"SessionStart", "Setup"}

HOOK_TYPE_EVENTS = {
    "agent": AGENT_HOOK_EVENTS,
    "http": HTTP_HOOK_EVENTS,
    "prompt": PROMPT_HOOK_EVENTS,
}

HOOK_REQUIRED_FIELDS = {
    "command": ("command",),
    "http": ("url",),
    "prompt": ("prompt",),
    "agent": ("prompt",),
    "mcp_tool": ("server", "tool"),
}

# The taxonomy. `app/skills/documentation-standards/SKILL.md` documents the same
# list and is what authors read; this set is what rejects a typo. rag-mcp holds
# a third copy in `scripts/validate_kb_frontmatter.py`, which runs against
# knowledge bases this validator never sees. They are one list in three places,
# so a change belongs in all of them.
#
# `decisions` and `runbooks` were missing until v4.21.0 while the kb-migration
# SOP had been telling people to create those directories for months, so a
# correctly-filed ADR failed validation.
#
# `business` and `templates` were missing for the same reason: rag-mcp's
# `add-new-repository-to-rag-mcp.md` mandates `kb/business/` and
# `kb/templates/`. A directory an SOP mandates must be a category the validator
# accepts, or the two documents contradict each other.
#
# `history/` and `summaries/` are deliberately absent. They are lifecycle and
# runtime locations, not types: a finished plan under `history/completed/` is
# still a `planning` document and declares that.
VALID_KB_CATEGORIES = frozenset({
    "reference", "howto", "procedures", "troubleshooting", "best-practices",
    "decisions", "runbooks", "planning", "business", "templates",
})

# Plan lifecycle. `kb/planning/` holds work not yet done; a finished plan moves
# to `kb/history/completed/` and keeps `category: planning`. The `status` field
# says which, so a completed record left in `kb/planning/` (seven ecosystem sync
# records until 2026-12-07) fails instead of silently reading as open work.
OPEN_PLAN_STATUSES = frozenset({"proposed", "approved", "in_progress"})
CLOSED_PLAN_STATUSES = frozenset({"completed", "superseded", "obsoleted"})
PLAN_LIFECYCLE_DIRS = {
    ("planning",): OPEN_PLAN_STATUSES,
    ("history", "completed"): CLOSED_PLAN_STATUSES,
}

SKILL_DIRECTORY_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
INVOCATION_BOOLEAN_FIELDS = ("user-invocable", "disable-model-invocation")
CAMEL_CASE_INVOCATION_FIELDS = ("userInvocable", "disableModelInvocation")
INVOCATION_BOOLEAN_VALUES = frozenset({
    "true", "false", "yes", "no", "on", "off", "1", "0",
})
MAX_EMITTED_SKILL_NODES = 10_000

# Skill body budget, in bytes after the frontmatter block.
#
# The body loads in full every time a trigger matches, including when it matches
# by accident. Detail that only some runs need belongs in the skill's reference/
# directory, reached from a pointer in the body.
#
# Ratchet: lower WARN by 2_000 each release until it reaches 12_000. Never lower a
# threshold in the same change that something violates it — split the skill first,
# then tighten. The step lives in kb/procedures/sop-release.md so it
# does not rot as a comment nobody reads.
SKILL_BODY_BUDGET_ERROR = 20_000
SKILL_BODY_BUDGET_WARN = 18_000

# Skill description budget, in characters of the decoded description text.
#
# Every model-invocable skill's description sits in the listing that loads at
# the start of every session, so a long description is paid for on every turn
# of every user, not just when the skill fires. The Agent Skills spec caps the
# field at 1024 characters; anything past that is truncated by the runtime.
SKILL_DESCRIPTION_LIMIT = 1024
SKILL_DESCRIPTION_BUDGET_WARN = 400

VALID_RULE_CATEGORIES = frozenset({
    "coding-style",
    "testing",
    "security",
    "performance",
    "git-workflow",
    "git-team",
    "patterns",
    "frameworks",
})

# Install profiles a common rule may restrict itself to via `profiles:`.
VALID_RULE_PROFILES = frozenset({"minimal", "standard", "strict", "full"})

COMMON_RULE_CATEGORIES = frozenset({
    "coding-style",
    "testing",
    "security",
    "performance",
    "git-workflow",
})

LANGUAGE_RULE_CATEGORIES = frozenset({
    "coding-style",
    "testing",
    "security",
    "patterns",
    "frameworks",
})

PLANNED_ASSETS = [
    "app/.claude-plugin/plugin.json",
    "app/claude-app/hooks/hooks.json",
    "app/claude-app/skills/ai-toolkit-rules/SKILL.md",
    "app/claude-app/global-instructions.md",
    "scripts/claude_app.py",
    "scripts/doctor.py",
    "scripts/benchmark_ecosystem.py",
    "scripts/harvest_ecosystem.py",
    "app/hooks/pre-compact.sh",
    "app/hooks/post-tool-use.sh",
    "app/hooks/user-prompt-submit.sh",
    "app/hooks/subagent-start.sh",
    "app/hooks/subagent-stop.sh",
    "app/hooks/session-end.sh",
    "app/hooks/track-usage.sh",
    "app/skills/hook-creator/SKILL.md",
    "app/skills/command-creator/SKILL.md",
    "app/skills/agent-creator/SKILL.md",
    "app/skills/plugin-creator/SKILL.md",
    "kb/reference/claude-ecosystem-benchmark-snapshot.md",
    "kb/reference/plugin-pack-conventions.md",
    "benchmarks/ecosystem-dashboard.json",
]

CORE_FILES = [
    "app/constitution.md",
    "app/ARCHITECTURE.md",
    "scripts/install.py",
    "app/hooks.json",
    "README.md",
]


# ---------------------------------------------------------------------------
# Frontmatter helpers
# ---------------------------------------------------------------------------

def _parse_frontmatter_lines(filepath: Path) -> list[str]:
    """Return frontmatter lines (between --- delimiters), excluding delimiters."""
    lines: list[str] = []
    in_fm = False
    with open(filepath, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip("\n")
            if stripped == "---":
                if in_fm:
                    break
                in_fm = True
                continue
            if in_fm:
                lines.append(stripped)
    return lines


def _has_frontmatter(filepath: Path) -> bool:
    """Check if file starts with ---."""
    with open(filepath, encoding="utf-8") as f:
        first_line = f.readline().rstrip("\n")
    return first_line == "---"


def _fm_field(lines: list[str], field: str) -> str:
    """Extract a field value from frontmatter lines."""
    for line in lines:
        if line.startswith(f"{field}:"):
            value = line[len(field) + 1:].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            return value
    return ""


def _fm_has(lines: list[str], field: str) -> bool:
    """Check if frontmatter has a field."""
    return any(line.startswith(f"{field}:") for line in lines)


def _fm_description(fm_lines: list[str]) -> tuple[str, str]:
    """Return ``(raw first-line value, decoded text)`` for ``description:``.

    Handles the three spellings skills use: a plain scalar, a quoted scalar,
    and a block scalar (``>-`` / ``|``) whose text continues on indented lines.
    """
    for index, line in enumerate(fm_lines):
        if not line.startswith("description:"):
            continue
        raw = line[len("description:"):].strip()
        if raw and raw[0] in ">|":
            continuation: list[str] = []
            for nxt in fm_lines[index + 1:]:
                if nxt.strip() and not nxt[0].isspace():
                    break
                continuation.append(nxt.strip())
            return raw, " ".join(part for part in continuation if part)
        return raw, _frontmatter_scalar(raw)
    return "", ""


def _validate_skill_description(label: str, fm_lines: list[str],
                                vr: ValidationResult) -> None:
    """Enforce the description budget and reject ambiguous plain scalars."""
    raw, text = _fm_description(fm_lines)
    if not raw:
        return
    is_plain = raw[0] not in "\"'>|"
    if is_plain and (": " in raw or " #" in raw):
        # A plain scalar with `: ` or ` #` parses as a nested mapping or a
        # comment under strict YAML. Claude Code tolerates it today; a stricter
        # parser drops every field, including allowed-tools, without a warning.
        vr.error(
            f"{label}: description is an unquoted scalar containing ': ' or ' #' "
            "- quote it or use a '>-' block scalar"
        )
    length = len(text)
    if length > SKILL_DESCRIPTION_LIMIT:
        vr.error(
            f"{label}: description is {length} characters "
            f"(limit {SKILL_DESCRIPTION_LIMIT}) - the runtime truncates it"
        )
    elif length > SKILL_DESCRIPTION_BUDGET_WARN:
        vr.warn(
            f"{label}: description is {length} characters "
            f"(budget {SKILL_DESCRIPTION_BUDGET_WARN}) - it loads in every session"
        )


def _validate_rule_profiles(rel: str, language: str, fm_lines: list[str],
                            vr: ValidationResult) -> int:
    """Validate an optional ``profiles:`` gate on a common rule source file.

    Same block-list form as ``paths``; every value must be an existing install
    profile. Per-language rules ship as skills and have no profile, so the key
    is rejected outside ``app/rules/common/``.
    """
    if language != "common":
        vr.error(f"{rel} - profiles is only meaningful for common rules")
        return 1
    errors = 0
    items: list[str] = []
    in_block = False
    for line in fm_lines:
        if line.startswith("profiles:"):
            if line[len("profiles:"):].strip():
                vr.error(f"{rel} - profiles must be a block list, not inline: {line.strip()}")
                return 1
            in_block = True
            continue
        if not in_block:
            continue
        stripped = line.strip()
        if not stripped:
            continue
        if not line.startswith("  - "):
            break
        item = stripped[2:].strip().strip('"')
        if item not in VALID_RULE_PROFILES:
            vr.error(
                f"{rel} - unknown profile '{item}' "
                f"(valid: {', '.join(sorted(VALID_RULE_PROFILES))})"
            )
            errors += 1
            continue
        items.append(item)
    if not items and errors == 0:
        vr.error(f"{rel} - profiles block is empty (drop the key to ship in every profile)")
        errors += 1
    return errors


def _validate_rule_paths(rel: str, fm_lines: list[str], vr: ValidationResult) -> int:
    """Validate an optional ``paths:`` scope block on a rule source file.

    Mirrors what ``install_steps.ai_tools._rule_paths`` reads: a bare
    ``paths:`` key followed by one or more ``  - "glob"`` items. Returns the
    number of errors reported.
    """
    errors = 0
    items: list[str] = []
    in_paths = False
    for line in fm_lines:
        if line.startswith("paths:"):
            if line[len("paths:"):].strip():
                vr.error(f"{rel} - paths must be a block list, not inline: {line.strip()}")
                return 1
            in_paths = True
            continue
        if not in_paths:
            continue
        stripped = line.strip()
        if not stripped:
            continue
        if not line.startswith("  - "):
            break
        item = stripped[2:].strip()
        if len(item) < 3 or item[0] != '"' or item[-1] != '"':
            vr.error(f"{rel} - paths entry must be a double-quoted glob: {stripped}")
            errors += 1
            continue
        glob_value = item[1:-1]
        if not glob_value or any(ch in glob_value for ch in ' \\"'):
            vr.error(f"{rel} - paths glob contains whitespace, backslash, or quote: {stripped}")
            errors += 1
            continue
        items.append(glob_value)
    if not items and errors == 0:
        vr.error(f"{rel} - paths block is empty (drop the key for an always-on rule)")
        errors += 1
    return errors


def _validate_invocation_metadata(label: str, fm_lines: list[str],
                                  vr: ValidationResult) -> None:
    """Reject invocation metadata spellings that Agent Skills clients ignore."""
    entries: list[tuple[str, str]] = []
    for line_number, line in enumerate(fm_lines, start=2):
        if not line.strip() or line.lstrip().startswith("#") or line[0].isspace():
            continue
        parsed = _parse_supported_top_level_entry(
            line,
            label=label,
            line_number=line_number,
            vr=vr,
        )
        if parsed is not None:
            entries.append(parsed)

    for field in CAMEL_CASE_INVOCATION_FIELDS:
        if any(key == field for key, _ in entries):
            vr.error(
                f"{label}: camel-case field '{field}' is forbidden; "
                "use kebab-case invocation metadata"
            )

    for field in INVOCATION_BOOLEAN_FIELDS:
        occurrences = sum(1 for key, _ in entries if key == field)
        if occurrences > 1:
            vr.error(
                f"{label}: duplicate canonical invocation key '{field}'"
            )
        for key, raw_value in entries:
            if key != field:
                continue
            value = _frontmatter_scalar(raw_value).lower()
            if value not in INVOCATION_BOOLEAN_VALUES:
                vr.error(
                    f"{label}: field '{field}' has invalid boolean value"
                )


def _frontmatter_scalar(raw_value: str) -> str:
    """Decode one scalar the way the shared parser does, never raising.

    Validation reports problems as findings; a value the subset parser
    refuses (anchor, tag, unterminated quote) decodes to its raw text here and
    is caught by the dedicated checks that follow.
    """
    try:
        return parse_scalar(raw_value, strict=False)
    except FrontmatterError:
        return raw_value.strip()


def _parse_supported_top_level_entry(
    line: str,
    *,
    label: str,
    line_number: int,
    vr: ValidationResult,
) -> tuple[str, str] | None:
    """Parse one scalar-mapping entry without YAML indirection features."""
    if line.startswith(("'", '"')):
        vr.error(
            f"{label}:{line_number} - quoted frontmatter keys are unsupported"
        )
        return None
    if re.match(r"^<<\s*:", line):
        vr.error(f"{label}:{line_number} - YAML merge key '<<' is unsupported")
        return None
    if re.match(r"^[A-Za-z][A-Za-z0-9-]*\s+:", line):
        vr.error(f"{label}:{line_number} - whitespace before ':' is unsupported")
        return None
    match = re.fullmatch(r"(?P<key>[A-Za-z][A-Za-z0-9-]*):(?P<value>.*)", line)
    if match is None:
        feature = "YAML anchors" if line.startswith("&") else "YAML aliases"
        if line.startswith(("&", "*")):
            vr.error(f"{label}:{line_number} - {feature} are unsupported")
        else:
            vr.error(
                f"{label}:{line_number} - unsupported top-level key syntax; "
                "use an unquoted key immediately followed by ':'"
            )
        return None

    raw_value = match.group("value")
    value = raw_value.strip()
    if value.startswith("&"):
        vr.error(f"{label}:{line_number} - YAML anchors are unsupported")
        return None
    if value.startswith("*"):
        vr.error(f"{label}:{line_number} - YAML aliases are unsupported")
        return None
    return match.group("key"), raw_value


def _emitted_quoted_scalar(
    value: str,
    *,
    quote: str,
    label: str,
    line_number: int,
    vr: ValidationResult,
) -> str | None:
    """Decode one supported quoted scalar and reject trailing YAML nodes."""
    characters: list[str] = []
    closing_index: int | None = None
    index = 1
    while index < len(value):
        character = value[index]
        if quote == "'" and character == "'" and index + 1 < len(value):
            if value[index + 1] == "'":
                characters.append("'")
                index += 2
                continue
        if quote == '"' and character == "\\" and index + 1 < len(value):
            characters.extend((character, value[index + 1]))
            index += 2
            continue
        if character == quote:
            closing_index = index
            break
        characters.append(character)
        index += 1

    quote_name = "single" if quote == "'" else "double"
    if closing_index is None:
        vr.error(
            f"{label}:{line_number} - unterminated {quote_name}-quoted scalar"
        )
        return None

    trailing = value[closing_index + 1:].strip()
    if trailing and not trailing.startswith("#"):
        vr.error(
            f"{label}:{line_number} - unsupported content after quoted scalar"
        )
        return None

    if quote == "'":
        return "".join(characters).strip()
    token = value[:closing_index + 1]
    try:
        decoded = json.loads(token)
    except json.JSONDecodeError:
        vr.error(f"{label}:{line_number} - invalid double-quoted scalar")
        return None
    return decoded.strip()


def _parse_emitted_scalar(
    raw_value: str,
    *,
    label: str,
    line_number: int,
    vr: ValidationResult,
) -> str | None:
    """Parse the supported single-line scalar subset of emitted YAML."""
    value = raw_value.strip()
    if not value:
        return ""
    if value.startswith(("|", ">")):
        vr.error(f"{label}:{line_number} - unsupported block scalar")
        return None
    if value.startswith(("[", "{")) or value == "-" or value.startswith("- "):
        vr.error(f"{label}:{line_number} - unsupported collection value")
        return None
    if value[0] in {"'", '"'}:
        return _emitted_quoted_scalar(
            value,
            quote=value[0],
            label=label,
            line_number=line_number,
            vr=vr,
        )
    return re.split(r"\s+#", value, maxsplit=1)[0].strip()


def _parse_emitted_frontmatter(
    skill_file: Path,
    label: str,
    vr: ValidationResult,
) -> dict[str, str] | None:
    """Parse a complete top-level frontmatter mapping and reject ambiguity."""
    try:
        lines = skill_file.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        vr.error(f"{label} - cannot read SKILL.md: {error}")
        return None
    if not lines or lines[0] != "---":
        vr.error(f"{label} - missing opening frontmatter delimiter")
        return None

    closing_index = next(
        (index for index, line in enumerate(lines[1:], start=1)
         if line == "---"),
        None,
    )
    if closing_index is None:
        vr.error(f"{label} - missing closing frontmatter delimiter")
        return None

    fields: dict[str, str] = {}
    seen_keys: set[str] = set()
    for line_number, line in enumerate(lines[1:closing_index], start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line[0].isspace():
            vr.error(f"{label}:{line_number} - unexpected indentation")
            continue
        parsed = _parse_supported_top_level_entry(
            line,
            label=label,
            line_number=line_number,
            vr=vr,
        )
        if parsed is None:
            continue
        key, raw_value = parsed
        if key in seen_keys:
            vr.error(f"{label}:{line_number} - duplicate top-level key '{key}'")
            continue
        seen_keys.add(key)
        value = _parse_emitted_scalar(
            raw_value,
            label=label,
            line_number=line_number,
            vr=vr,
        )
        if value is not None:
            fields[key] = value
    return fields


def _validate_emitted_frontmatter(
    entry: Path,
    fields: dict[str, str],
    label: str,
    vr: ValidationResult,
) -> None:
    """Validate the Agent Skills frontmatter contract."""
    for field in CAMEL_CASE_INVOCATION_FIELDS:
        if field in fields:
            vr.error(
                f"{label}: camel-case field '{field}' is forbidden; "
                "use kebab-case invocation metadata"
            )
    for field in INVOCATION_BOOLEAN_FIELDS:
        if field in fields and fields[field].lower() not in INVOCATION_BOOLEAN_VALUES:
            vr.error(f"{label}: field '{field}' has invalid boolean value")

    name = fields.get("name", "").strip()
    description = fields.get("description", "").strip()
    if not name:
        vr.error(f"{label} - required field 'name' must be non-empty")
    elif not SKILL_DIRECTORY_NAME.fullmatch(name):
        vr.error(f"{label} - name must be kebab-case")
    elif name != entry.name:
        vr.error(
            f"{label} - declared name '{name}' does not match directory "
            f"'{entry.name}'"
        )
    if not description:
        vr.error(f"{label} - required field 'description' must be non-empty")


def _body_line_count(filepath: Path) -> int:
    """Count lines after the second --- delimiter."""
    count = 0
    delimiters_seen = 0
    with open(filepath, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip("\n")
            if stripped == "---":
                delimiters_seen += 1
                continue
            if delimiters_seen >= 2:
                count += 1
    return count


def _body_bytes(filepath: Path) -> int:
    """Byte size of the body — everything after the frontmatter block.

    Unlike _body_line_count this anchors on the frontmatter delimiters at the top
    of the file, so a `---` horizontal rule inside the body does not shift the
    measurement.
    """
    text = filepath.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return len("".join(lines[idx + 1:]).encode("utf-8"))
    return len(text.encode("utf-8"))


def _body_nonblank_count(filepath: Path) -> int:
    """Count non-blank lines after the second --- delimiter."""
    count = 0
    delimiters_seen = 0
    with open(filepath, encoding="utf-8") as f:
        for line in f:
            stripped = line.rstrip("\n")
            if stripped == "---":
                delimiters_seen += 1
                continue
            if delimiters_seen >= 2 and stripped.strip():
                count += 1
    return count


# ---------------------------------------------------------------------------
# Validation sections
# ---------------------------------------------------------------------------

class ValidationResult:
    """Accumulates errors and warnings."""

    def __init__(self) -> None:
        self.errors = 0
        self.warnings = 0

    def error(self, msg: str) -> None:
        print(f"  ERROR: {msg}")
        self.errors += 1

    def warn(self, msg: str) -> None:
        print(f"  WARNING: {msg}")
        self.warnings += 1


def validate_agents(tk_dir: Path, vr: ValidationResult) -> int:
    """Validate agent .md files. Returns agent count."""
    print("## Agents")
    agents_dir = tk_dir / "app" / "agents"
    agent_count = 0

    if not agents_dir.is_dir():
        vr.error("app/agents directory not found")
        print()
        return 0

    for filepath in sorted(agents_dir.glob("*.md")):
        agent_count += 1
        name = filepath.stem

        if not _has_frontmatter(filepath):
            vr.error(f"{name} - Missing YAML frontmatter")
            continue

        fm_lines = _parse_frontmatter_lines(filepath)

        # Check required fields
        for field in ("name", "description", "tools", "model"):
            if not _fm_has(fm_lines, field):
                vr.error(f"{name} - Missing field: {field}")

        # Check skill references exist
        skills_val = _fm_field(fm_lines, "skills")
        if skills_val:
            for skill in (s.strip() for s in skills_val.split(",")):
                if not skill:
                    continue
                if not (tk_dir / "app" / "skills" / skill / "SKILL.md").is_file():
                    vr.warn(f"{name} - References non-existent skill: {skill}")

        # Check tool names against whitelist
        tools_val = _fm_field(fm_lines, "tools")
        if tools_val:
            for tool in (t.strip() for t in tools_val.split(",")):
                if not tool:
                    continue
                if tool not in VALID_TOOLS and not MCP_TOOL.fullmatch(tool):
                    vr.warn(f"agent/{name}.md: unknown tool '{tool}' (not a standard Claude Code tool)")
            kb_call = KB_TOOL_CALL.search(_body_text(filepath))
            if kb_call and "mcp__" not in tools_val:
                vr.error(
                    f"agent/{name}.md: tells the agent to call {kb_call.group(1)}() but 'tools' lists "
                    f"no MCP tool - add mcp__rag-mcp__* or drop the instruction"
                )

    print(f"  Found: {agent_count} agents")
    print()
    return agent_count


def _validate_skill_frontmatter(tk_dir: Path, skill_path: Path,
                                fm_lines: list[str], vr: ValidationResult) -> None:
    """Validate frontmatter fields for a single skill."""
    name = skill_path.name
    skill_file = skill_path / "SKILL.md"

    if not SKILL_DIRECTORY_NAME.fullmatch(name):
        vr.error(f"skills/{name} - invalid skill directory name")

    _validate_invocation_metadata(f"skills/{name}/SKILL.md", fm_lines, vr)

    if not _fm_has(fm_lines, "name"):
        vr.error(f"{name} - Missing name field")
    if not _fm_has(fm_lines, "description"):
        vr.error(f"{name} - Missing description field")

    name_value = _fm_field(fm_lines, "name").strip()
    if name_value:
        if len(name_value) > 64:
            vr.error(f"{name} - Name exceeds 64 characters")
        if re.search(r"[^a-z0-9-]", name_value):
            vr.error(f"{name} - Name contains invalid characters (must be lowercase, numbers, hyphens)")

    body_lines = _body_line_count(skill_file)
    if body_lines > 500:
        vr.warn(f"skills/{name}/SKILL.md: body is {body_lines} lines (recommended < 500)")

    body_bytes = _body_bytes(skill_file)
    if body_bytes > SKILL_BODY_BUDGET_ERROR:
        vr.error(
            f"skills/{name}/SKILL.md: body is {body_bytes} bytes "
            f"(limit {SKILL_BODY_BUDGET_ERROR}) - move detail into reference/"
        )
    elif body_bytes > SKILL_BODY_BUDGET_WARN:
        vr.warn(
            f"skills/{name}/SKILL.md: body is {body_bytes} bytes "
            f"(budget {SKILL_BODY_BUDGET_WARN}) - move detail into reference/"
        )

    _validate_skill_description(f"skills/{name}/SKILL.md", fm_lines, vr)


def _validate_skill_script_invocations(skill_path: Path, vr: ValidationResult) -> None:
    """Every documented run of a skill-owned script must resolve after install.

    A skill's own scripts live beside it and are reachable only through
    `${CLAUDE_SKILL_DIR}`. A relative path such as `python3 scripts/foo.py`
    resolves against the user's working directory, and a repo-relative one such
    as `app/skills/<name>/scripts/foo.py` against a tree the user does not have.
    Both look correct in the source and fail for every installed user.

    Nine skills shipped with one of those forms before this check existed.
    `_validate_skill_references` never caught them because it asks whether the
    file is on disk, not whether the documented command can find it.

    Only executable invocations are checked. The frontmatter `scripts:` list
    declares ownership and is correctly relative; prose that names a script in
    backticks runs nothing.
    """
    name = skill_path.name
    scripts_dir = skill_path / "scripts"
    if not scripts_dir.is_dir():
        return
    owned = {p.name for p in scripts_dir.iterdir() if p.is_file()}
    if not owned:
        return

    skill_file = skill_path / "SKILL.md"
    text = skill_file.read_text(encoding="utf-8")

    # Skip the frontmatter block: `scripts:` entries there are declarations.
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                start = idx + 1
                break

    interpreters = {"python3": {".py"}, "python": {".py"}, "bash": {".sh"}, "sh": {".sh"}}
    invocation = re.compile(r"\b(python3|python|bash|sh)\s+(\S+)")

    for offset, line in enumerate(lines[start:], start=start + 1):
        for interp, target in invocation.findall(line):
            base = target.rsplit("/", 1)[-1].strip("\"'`")
            if base not in owned:
                continue  # a repo-level script such as scripts/validate.py
            if "${CLAUDE_SKILL_DIR}" not in target:
                vr.error(
                    f"skills/{name}/SKILL.md:{offset}: runs its own '{base}' via "
                    f"'{target}' - use ${{CLAUDE_SKILL_DIR}}/scripts/{base}, which "
                    f"is the only path that resolves after install"
                )
            suffix = base[base.rfind("."):] if "." in base else ""
            allowed = interpreters.get(interp, set())
            if suffix and allowed and suffix not in allowed:
                vr.error(
                    f"skills/{name}/SKILL.md:{offset}: runs '{base}' with "
                    f"'{interp}' - wrong interpreter for a {suffix} file"
                )
            elif interp == "python":
                vr.warn(
                    f"skills/{name}/SKILL.md:{offset}: uses 'python' for '{base}' "
                    f"- prefer 'python3', 'python' is absent or Python 2 on many systems"
                )


def _body_text(filepath: Path) -> str:
    """Text after the frontmatter block."""
    parts = re.split(r"^---[ \t]*$", filepath.read_text(encoding="utf-8"), maxsplit=2, flags=re.M)
    return parts[2] if len(parts) == 3 else parts[-1]


def _tool_entries(value: str) -> list[str]:
    """Split a tool list on commas, keeping `Bash(a, b)` in one piece."""
    return [entry.strip() for entry in re.split(r",(?![^(]*\))", value) if entry.strip()]


def _allows_script(entries: list[str], script: str) -> bool:
    """True when an allowed-tools entry lets the skill run this bundled script."""
    for entry in entries:
        if entry == "Bash":
            return True
        if entry.startswith("Bash(") and (f"/scripts/{script}" in entry or "/scripts/*" in entry):
            return True
    return False


def _validate_skill_tool_access(tk_dir: Path, skill_path: Path,
                                fm_lines: list[str], vr: ValidationResult) -> None:
    """A skill must be able to use the tools its own instructions need.

    Two different failures. `allowed-tools` pre-approves: without Bash there, a
    bundled script stops at a permission prompt, or is refused when nobody can
    answer one. An agent's `tools` is a hard limit: a skill that forks into an
    agent without a tool can never use it, whatever the skill allows.
    """
    name = skill_path.name
    allowed = _tool_entries(_fm_field(fm_lines, "allowed-tools"))
    text = "\n".join(_body_text(path) for path in sorted(skill_path.rglob("*.md")))

    if allowed:
        for script in sorted(set(SKILL_SCRIPT.findall(text))):
            if not _allows_script(allowed, script):
                vr.error(
                    f"skills/{name}/SKILL.md: runs {script} but allowed-tools has no Bash for it - "
                    f"add Bash(python3 ${{CLAUDE_SKILL_DIR}}/scripts/{script} *) or Bash"
                )

    agent = _fm_field(fm_lines, "agent").strip()
    agent_file = tk_dir / "app" / "agents" / f"{agent}.md"
    if _fm_field(fm_lines, "context").strip() != "fork" or not agent or not agent_file.is_file():
        return
    agent_tools = {
        entry.split("(", 1)[0]
        for entry in _tool_entries(_fm_field(_parse_frontmatter_lines(agent_file), "tools"))
    }
    if not agent_tools or "*" in agent_tools:
        return  # no list: the agent inherits every tool

    needed = {entry.split("(", 1)[0] for entry in allowed}
    if SKILL_SCRIPT.search(INJECTED_COMMAND.sub("", text)):
        needed.add("Bash")
    elif INJECTED_COMMAND.search(text):
        needed.discard("Bash")
    if "Bash" in agent_tools:
        needed -= {"Grep", "Glob"}  # Claude Code searches through Bash when an agent has it
    for tool in sorted(needed - agent_tools):
        vr.error(
            f"skills/{name}/SKILL.md: needs {tool}, but it forks into agent '{agent}', "
            f"whose tools do not include it"
        )


def _validate_skill_references(tk_dir: Path, skill_path: Path,
                               fm_lines: list[str], vr: ValidationResult) -> None:
    """Validate agent refs, depends-on, context/agent co-occurrence, and reference links."""
    name = skill_path.name
    skill_file = skill_path / "SKILL.md"

    has_context_fork = _fm_field(fm_lines, "context").strip() == "fork"
    has_agent = _fm_has(fm_lines, "agent")
    if has_context_fork and not has_agent:
        vr.warn(f"skills/{name}/SKILL.md: has 'context: fork' but missing 'agent:' field")
    if has_agent and not has_context_fork:
        vr.warn(f"skills/{name}/SKILL.md: has 'agent:' but missing 'context: fork'")

    agent_value = _fm_field(fm_lines, "agent").strip()
    if agent_value:
        if not (tk_dir / "app" / "agents" / f"{agent_value}.md").is_file():
            vr.error(f"skills/{name}/SKILL.md: agent '{agent_value}' not found in app/agents/")

    depends_val = _fm_field(fm_lines, "depends-on")
    if depends_val:
        for dep in (d.strip() for d in depends_val.split(",")):
            if not dep:
                continue
            if not (tk_dir / "app" / "skills" / dep / "SKILL.md").is_file():
                vr.error(f"skills/{name}/SKILL.md: depends-on '{dep}' not found in app/skills/")

    if _fm_has(fm_lines, "version"):
        vr.warn(f"{name} - Uses deprecated 'version' field in frontmatter")
    if _fm_has(fm_lines, "delegate-agent"):
        vr.warn(f"{name} - Uses deprecated 'delegate-agent' field (rename to 'agent:')")
    if _fm_has(fm_lines, "run-mode"):
        vr.warn(f"{name} - Uses deprecated 'run-mode' field (rename to 'context:')")

    _validate_skill_script_invocations(skill_path, vr)
    _validate_skill_tool_access(tk_dir, skill_path, fm_lines, vr)

    ref_dir = skill_path / "reference"
    if ref_dir.is_dir():
        content = skill_file.read_text(encoding="utf-8")
        for match in re.finditer(r"\(reference/([^)]+)\)", content):
            ref_link = f"reference/{match.group(1)}"
            if not (skill_path / ref_link).is_file():
                vr.error(f"{name} - Broken reference link: {ref_link}")


def validate_skills(tk_dir: Path, vr: ValidationResult) -> int:
    """Validate skill directories. Returns skill count."""
    print("## Skills")
    skills_dir = tk_dir / "app" / "skills"
    skill_count = 0
    largest_body = (0, "")

    if not skills_dir.is_dir():
        vr.error("app/skills directory not found")
        print()
        return 0

    for skill_path in sorted(skills_dir.iterdir()):
        if not skill_path.is_dir() or skill_path.name.startswith("_"):
            continue
        skill_count += 1
        name = skill_path.name
        skill_file = skill_path / "SKILL.md"

        if not skill_file.is_file():
            vr.error(f"{name} - Missing SKILL.md")
            continue

        if not _has_frontmatter(skill_file):
            vr.error(f"{name} - SKILL.md missing frontmatter")
            continue

        fm_lines = _parse_frontmatter_lines(skill_file)
        _validate_skill_frontmatter(tk_dir, skill_path, fm_lines, vr)
        _validate_skill_references(tk_dir, skill_path, fm_lines, vr)
        largest_body = max(largest_body, (_body_bytes(skill_file), name))

    print(f"  Found: {skill_count} skills")
    if skill_count:
        size, worst = largest_body
        print(
            f"  Body budget: largest is {worst} at {size} bytes "
            f"(warn {SKILL_BODY_BUDGET_WARN}, error {SKILL_BODY_BUDGET_ERROR})"
        )
    print()
    return skill_count


def _validate_emitted_skill_layout(
    entry: Path,
    label: str,
    vr: ValidationResult,
) -> None:
    """Reject hidden skills and unsafe links within one emitted bundle."""
    try:
        bundle_root = entry.resolve(strict=True)
    except RuntimeError:
        vr.error(f"{label} - symlink cycle detected at bundle root")
        return
    except OSError as error:
        vr.error(f"{label} - cannot resolve emitted skill bundle: {error}")
        return

    visited = {bundle_root}
    pending = [(entry, frozenset({bundle_root}))]
    observed_nodes = 0

    while pending:
        logical_dir, ancestors = pending.pop()
        try:
            remaining = MAX_EMITTED_SKILL_NODES - observed_nodes
            children, is_overflow = _bounded_sorted_directory(
                logical_dir,
                remaining,
            )
        except OSError as error:
            relative = logical_dir.relative_to(entry)
            location = label if relative == Path(".") else f"{label}/{relative}"
            vr.error(f"{location} - cannot inspect skill bundle: {error}")
            continue
        if is_overflow:
            vr.error(
                f"{label} - traversal exceeded {MAX_EMITTED_SKILL_NODES} "
                "entries; reduce the emitted skill bundle or remove cycles"
            )
            return

        for child in children:
            observed_nodes += 1

            relative = child.relative_to(entry)
            child_label = f"{label}/{relative.as_posix()}"
            is_symlink = child.is_symlink()
            if child.name == "SKILL.md" and relative != Path("SKILL.md"):
                vr.error(
                    f"{child_label} - nested SKILL.md is not discoverable; "
                    "place it at .agents/skills/<name>/SKILL.md"
                )
            try:
                resolved_child = child.resolve(strict=True)
            except RuntimeError:
                vr.error(
                    f"{child_label} - symlink cycle detected; remove the "
                    "cycle from the emitted skill bundle"
                )
                continue
            except OSError as error:
                kind = "symlink" if is_symlink else "path"
                vr.error(f"{child_label} - cannot resolve {kind}: {error}")
                continue

            if is_symlink:
                try:
                    resolved_child.relative_to(bundle_root)
                except ValueError:
                    continue

            if not resolved_child.is_dir():
                continue
            if resolved_child in ancestors:
                vr.error(
                    f"{child_label} - symlink cycle detected; remove the "
                    "cycle from the emitted skill bundle"
                )
                continue
            if resolved_child in visited:
                continue
            visited.add(resolved_child)
            pending.append((child, ancestors | {resolved_child}))


def _bounded_sorted_directory(
    directory: Path,
    limit: int,
) -> tuple[list[Path], bool]:
    """Materialize at most ``limit + 1`` children before sorting."""
    children = list(islice(directory.iterdir(), limit + 1))
    is_overflow = len(children) > limit
    if is_overflow:
        children.pop()
    children.sort(key=lambda path: path.name)
    return children, is_overflow


def validate_emitted_agent_skills(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate the one-level ``.agents/skills`` discovery contract."""
    print("## Emitted Agent Skills")
    skills_root = tk_dir / ".agents" / "skills"
    if not skills_root.is_dir():
        print("  SKIP: .agents/skills not present")
        print()
        return

    try:
        root_entries, is_overflow = _bounded_sorted_directory(
            skills_root,
            MAX_EMITTED_SKILL_NODES,
        )
    except OSError as error:
        vr.error(f".agents/skills - cannot inspect skill root: {error}")
        print()
        return
    if is_overflow:
        vr.error(
            f".agents/skills - directory exceeds {MAX_EMITTED_SKILL_NODES} "
            "entries; reduce the emitted skill catalogue"
        )
        print()
        return
    entries = [
        entry for entry in root_entries
        if not entry.name.startswith(".") and (entry.is_dir() or entry.is_symlink())
    ]
    for entry in entries:
        label = f".agents/skills/{entry.name}"
        if not SKILL_DIRECTORY_NAME.fullmatch(entry.name):
            vr.error(f"{label} - invalid skill directory name")

        _validate_emitted_skill_layout(entry, label, vr)
        skill_file = entry / "SKILL.md"
        if not skill_file.is_file():
            vr.error(f"{label} - missing top-level SKILL.md")
            continue
        skill_label = f"{label}/SKILL.md"
        fields = _parse_emitted_frontmatter(skill_file, skill_label, vr)
        if fields is not None:
            _validate_emitted_frontmatter(entry, fields, skill_label, vr)

    print(f"  Found: {len(entries)} emitted skill entries")
    print()


def validate_legacy_commands(tk_dir: Path, vr: ValidationResult) -> None:
    """Check for legacy command files."""
    commands_dir = tk_dir / "app" / "commands"
    if commands_dir.is_dir():
        cmd_count = sum(1 for f in commands_dir.glob("*.md") if f.is_file())
        if cmd_count > 0:
            print("## Legacy Commands")
            vr.warn(f"{cmd_count} command files found in app/commands/ (should be migrated to skills)")
            print()


def _validate_hook_handler(event: str, hook: dict, vr: ValidationResult) -> None:
    """Validate one hooks.json handler object."""
    hook_type = hook.get("type")
    if not hook_type:
        vr.error(f"{event}: hook entry missing type")
        return

    if hook_type not in VALID_HOOK_TYPES:
        vr.error(f"Unsupported hook handler type '{hook_type}' for event {event}")
        return

    allowed_events = HOOK_TYPE_EVENTS.get(hook_type)
    if allowed_events is not None and event not in allowed_events:
        vr.error(f"Hook type '{hook_type}' is not supported for event {event}")

    for field in HOOK_REQUIRED_FIELDS.get(hook_type, ()):
        if field not in hook:
            vr.error(f"{event}: hook type '{hook_type}' missing required field '{field}'")

    if "onFailure" in hook:
        if hook_type not in {"command", "http"}:
            vr.error(f"{event}: onFailure is supported only for command and http hooks")
        if hook["onFailure"] not in ("continue", "block"):
            vr.error(f"{event}: onFailure must be 'continue' or 'block'")

    if hook_type == "mcp_tool":
        if "arguments" in hook:
            vr.error(f"{event}: mcp_tool uses optional 'input', not 'arguments'")
        if "input" in hook and not isinstance(hook["input"], dict):
            vr.error(f"{event}: mcp_tool 'input' must be an object")


def _validate_hook_entries(event: str, entries: object, vr: ValidationResult) -> None:
    """Validate hooks.json matcher entries for one event."""
    if not isinstance(entries, list):
        vr.error(f"{event}: expected list of hook matcher entries")
        return

    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            vr.error(f"{event}[{index}]: expected hook matcher entry object")
            continue
        hooks = entry.get("hooks")
        if not isinstance(hooks, list) or not hooks:
            vr.error(f"{event}[{index}]: missing non-empty hooks list")
            continue
        for hook_index, hook in enumerate(hooks):
            if not isinstance(hook, dict):
                vr.error(f"{event}[{index}].hooks[{hook_index}]: expected hook object")
                continue
            _validate_hook_handler(event, hook, vr)


def validate_hook_events(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate hook event names and handler shapes in hooks.json."""
    print("## Hook Events")
    hooks_file = tk_dir / "app" / "hooks.json"

    if not hooks_file.is_file():
        vr.error("app/hooks.json not found")
        print()
        return

    try:
        with open(hooks_file, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as exc:
        vr.error(f"Could not parse app/hooks.json: {exc}")
        print()
        return

    hooks = data.get("hooks", {})
    for event, entries in hooks.items():
        if event in VALID_HOOK_EVENTS:
            print(f"  OK: {event}")
            _validate_hook_entries(event, entries, vr)
        else:
            vr.error(f"Unknown hook event: {event}")

    # Count hook scripts
    hooks_dir = tk_dir / "app" / "hooks"
    script_count = sum(1 for f in hooks_dir.glob("*.sh") if f.is_file()) if hooks_dir.is_dir() else 0
    print(f"  Found: {script_count} hook scripts")
    print()


def validate_language_rules(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate structured language-rule directories under app/rules."""
    print("## Language Rules")
    rules_dir = tk_dir / "app" / "rules"
    rule_count = 0
    rule_errors = 0

    if not rules_dir.is_dir():
        vr.error("app/rules directory not found")
        print()
        return

    for rule_dir in sorted(p for p in rules_dir.iterdir() if p.is_dir()):
        language = rule_dir.name
        expected = COMMON_RULE_CATEGORIES if language == "common" else LANGUAGE_RULE_CATEGORIES
        seen: set[str] = set()

        for rule_file in sorted(rule_dir.glob("*.md")):
            rel = str(rule_file.relative_to(tk_dir))
            rule_count += 1
            if not _has_frontmatter(rule_file):
                vr.error(f"{rel} - Missing YAML frontmatter")
                rule_errors += 1
                continue

            fm_lines = _parse_frontmatter_lines(rule_file)
            for field in ("language", "category", "version"):
                if not _fm_has(fm_lines, field):
                    vr.error(f"{rel} - Missing required field: {field}")
                    rule_errors += 1

            rule_language = _fm_field(fm_lines, "language").strip()
            if rule_language and rule_language != language:
                vr.error(f"{rel} language '{rule_language}' does not match directory '{language}'")
                rule_errors += 1

            category = _fm_field(fm_lines, "category").strip()
            if category:
                seen.add(category)
                if category not in VALID_RULE_CATEGORIES:
                    vr.error(f"{rel} has invalid rule category '{category}'")
                    rule_errors += 1
                if rule_file.stem != category:
                    vr.error(f"{rel} filename does not match category '{category}'")
                    rule_errors += 1

            # Optional Claude Code `paths` scope. The installer reads only the
            # block-list form (`  - "glob"`), so reject anything else here
            # rather than letting a rule silently fall back to always-on.
            if _fm_has(fm_lines, "paths"):
                rule_errors += _validate_rule_paths(rel, fm_lines, vr)

            # Optional `profiles` gate (common rules only): same block-list
            # form, values limited to the install profiles that exist.
            if _fm_has(fm_lines, "profiles"):
                rule_errors += _validate_rule_profiles(rel, language, fm_lines, vr)

        for category in sorted(expected - seen):
            vr.error(f"app/rules/{language} missing required rule category: {category}")
            rule_errors += 1

    if rule_errors == 0:
        print(f"  OK: {rule_count} rule files validated")
    else:
        print(f"  Found: {rule_count} rule files ({rule_errors} with errors)")
    print()


def validate_planned_assets(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate that planned assets exist and are non-empty."""
    print("## Planned Assets")

    for rel_path in PLANNED_ASSETS:
        full = tk_dir / rel_path
        if full.is_file() and full.stat().st_size > 0:
            print(f"  OK: {rel_path}")
        else:
            vr.error(f"Missing or empty {rel_path}")

    ecosystem_registry = tk_dir / "scripts" / "ecosystem_tools.json"
    if ecosystem_registry.is_file():
        def reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
            document: dict[str, object] = {}
            for key, value in pairs:
                if key in document:
                    raise ValueError(f"duplicate JSON key: {key}")
                document[key] = value
            return document

        try:
            with ecosystem_registry.open(encoding="utf-8") as handle:
                json.load(handle, object_pairs_hook=reject_duplicate_keys)
            print("  OK: ecosystem registry has no duplicate JSON keys")
        except (json.JSONDecodeError, OSError, ValueError) as error:
            vr.error(f"Invalid ecosystem registry JSON: {error}")

    # Validate plugin manifest JSON
    plugin_manifest = tk_dir / "app" / ".claude-plugin" / "plugin.json"
    if plugin_manifest.is_file():
        try:
            with open(plugin_manifest, encoding="utf-8") as f:
                d = json.load(f)
            assert d["name"]
            assert d["version"]
            assert d["description"]
            assert isinstance(d.get("repository"), str)
            ignored = {"npm", "install", "marketplace", "claude-code"} & set(d)
            assert not ignored
            for path_field in ("hooks", "skills"):
                relative = str(d[path_field]).removeprefix("./")
                assert (tk_dir / "app" / relative).exists()
            print("  OK: plugin manifest matches the official schema surface")
        except (json.JSONDecodeError, KeyError, AssertionError):
            vr.error("Invalid plugin manifest JSON, official fields, or component paths")

    try:
        from claude_app import (
            GLOBAL_INSTRUCTIONS_PATH,
            PLUGIN_HOOKS_PATH,
            PLUGIN_RULES_SKILL_PATH,
            render_global_instructions,
            render_plugin_hooks,
            render_rules_skill,
        )
        generated = (
            (PLUGIN_HOOKS_PATH, render_plugin_hooks()),
            (PLUGIN_RULES_SKILL_PATH, render_rules_skill()),
            (GLOBAL_INSTRUCTIONS_PATH, render_global_instructions()),
        )
        stale = [path for path, expected in generated if path.read_text(encoding="utf-8") != expected]
        if stale:
            vr.error("Stale Claude app assets; run: python3 scripts/claude_app.py sync")
        else:
            print("  OK: Claude app plugin assets match canonical rules/hooks")
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        vr.error(f"Invalid Claude app generated assets: {exc}")

    # Validate a clean native Codex plugin stage without touching user state.
    if tk_dir.resolve() == default_toolkit_dir.resolve():
        try:
            from codex_plugin import PLUGIN_NAME, stage_plugin, validate_staged_plugin

            with tempfile.TemporaryDirectory(
                prefix="ai-toolkit-codex-plugin-validation-"
            ) as temporary:
                staged = Path(temporary) / PLUGIN_NAME
                stage_plugin(staged)
                errors = validate_staged_plugin(staged)
            if errors:
                for error in errors:
                    vr.error(f"Invalid native Codex plugin: {error}")
            else:
                print("  OK: native Codex plugin stage is schema-valid and self-contained")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            vr.error(f"Invalid native Codex plugin generated assets: {exc}")

    # Validate benchmark dashboard JSON
    benchmark_dashboard = tk_dir / "benchmarks" / "ecosystem-dashboard.json"
    if benchmark_dashboard.is_file():
        try:
            with open(benchmark_dashboard, encoding="utf-8") as f:
                d = json.load(f)
            assert d["generated_at"]
            assert d["snapshot_date"]
            assert d["freshness"]["status"]
            assert isinstance(d["repos"], list) and len(d["repos"]) > 0
            assert isinstance(d["comparison_matrix"], list) and len(d["comparison_matrix"]) > 0
            print("  OK: benchmark dashboard JSON is valid")
        except (json.JSONDecodeError, KeyError, AssertionError):
            vr.error("Invalid benchmark dashboard JSON or missing required fields")

    print()


def _validate_pack_manifest(manifest: Path, pack_name: str) -> dict | None:
    """Parse and validate a plugin pack manifest. Returns data dict or None on failure."""
    try:
        with open(manifest, encoding="utf-8") as f:
            d = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None

    errors = _validate_plugin_manifest_schema(d, manifest.parent)
    if errors:
        return None
    return d


def _validate_pack_refs(tk_dir: Path, pack_path: Path, d: dict,
                        pack_name: str, vr: ValidationResult) -> None:
    """Validate agent/skill references and hook shebangs for a plugin pack."""
    ref_errors = _validate_plugin_references(
        d,
        agents_dir=tk_dir / "app" / "agents",
        skills_dir=tk_dir / "app" / "skills",
        pack_dir=pack_path,
    )
    for err in ref_errors:
        vr.error(f"app/plugins/{pack_name}/plugin.json {err}")

    # Pack skills bypass validate_skills() (they live outside app/skills), yet
    # they are installed as skills. Apply the same description gate so a pack
    # cannot ship a listing-bloating or strict-YAML-hostile description.
    pack_skills_dir = pack_path / "skills"
    if pack_skills_dir.is_dir():
        for skill_file in sorted(pack_skills_dir.glob("*/SKILL.md")):
            if not _has_frontmatter(skill_file):
                continue
            rel = str(skill_file.relative_to(tk_dir))
            _validate_skill_description(rel, _parse_frontmatter_lines(skill_file), vr)

    hooks_dir = pack_path / "hooks"
    if hooks_dir.is_dir():
        for hook in sorted(hooks_dir.glob("*.sh")):
            with open(hook, encoding="utf-8") as f:
                first_line = f.readline().rstrip("\n")
            rel = str(hook.relative_to(tk_dir))
            if re.match(r"^#!/(usr/)?bin/(env )?bash", first_line):
                print(f"  OK: {rel}")
            else:
                vr.error(f"{rel} missing bash shebang")


def validate_plugin_packs(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate plugin pack manifests and references."""
    print("## Plugin Packs")
    plugin_dir = tk_dir / "app" / "plugins"

    if not plugin_dir.is_dir():
        vr.error("app/plugins directory not found")
        print()
        return

    pack_count = 0
    for pack_path in sorted(plugin_dir.iterdir()):
        if not pack_path.is_dir():
            continue
        pack_name = pack_path.name
        manifest = pack_path / "plugin.json"

        if not manifest.is_file():
            if pack_name == "plugins":
                continue
            vr.error(f"plugin pack {pack_name} missing plugin.json")
            continue

        d = _validate_pack_manifest(manifest, pack_name)
        if d is None:
            vr.error(f"Invalid plugin pack manifest: app/plugins/{pack_name}/plugin.json")
            pack_count += 1
            continue

        print(f"  OK: {pack_name}/plugin.json")
        _validate_pack_refs(tk_dir, pack_path, d, pack_name, vr)
        pack_count += 1

    print(f"  Found: {pack_count} plugin packs")
    print()


def _validate_plan_status(
    kb_name: str, relative: tuple[str, ...], fm_lines: list[str], vr: ValidationResult,
) -> int:
    """Check that a plan's `status` matches its lifecycle directory."""
    allowed = PLAN_LIFECYCLE_DIRS.get(relative[:-1])
    if allowed is None:
        return 0
    status = _fm_field(fm_lines, "status").strip()
    if not status:
        vr.error(
            f"{kb_name} - missing status (open plans: {', '.join(sorted(OPEN_PLAN_STATUSES))}; "
            f"finished: {', '.join(sorted(CLOSED_PLAN_STATUSES))})"
        )
        return 1
    if status in allowed:
        return 0
    if status in CLOSED_PLAN_STATUSES:
        vr.error(
            f"{kb_name} - status '{status}' is finished work; move it to "
            f"kb/history/completed/{relative[-1]} (category stays planning)"
        )
    elif status in OPEN_PLAN_STATUSES:
        vr.error(
            f"{kb_name} - status '{status}' is open work; set status: completed "
            f"(or superseded/obsoleted) or move it back to kb/planning/{relative[-1]}"
        )
    else:
        vr.error(
            f"{kb_name} - invalid status '{status}' (valid here: {', '.join(sorted(allowed))})"
        )
    return 1


def validate_kb_documents(tk_dir: Path, vr: ValidationResult) -> None:
    """Validate KB document frontmatter."""
    print("## KB Documents")
    kb_dir = tk_dir / "kb"
    kb_count = 0
    kb_errors = 0

    if not kb_dir.is_dir():
        vr.error("kb/ directory not found")
        print()
        return

    for kb_file in sorted(kb_dir.rglob("*.md")):
        if kb_file.name == "README.md":
            continue
        kb_name = str(kb_file.relative_to(tk_dir))
        kb_count += 1

        if not _has_frontmatter(kb_file):
            vr.error(f"{kb_name} - Missing YAML frontmatter")
            kb_errors += 1
            continue

        fm_lines = _parse_frontmatter_lines(kb_file)

        # Required fields
        for field in ("title", "category", "service", "tags", "last_updated", "created", "description"):
            if not _fm_has(fm_lines, field):
                vr.error(f"{kb_name} - Missing required field: {field}")
                kb_errors += 1

        # Validate category
        kb_category = _fm_field(fm_lines, "category").strip()
        if kb_category and kb_category not in VALID_KB_CATEGORIES:
            vr.error(f"{kb_name} - Invalid category '{kb_category}' (valid: {', '.join(sorted(VALID_KB_CATEGORIES))})")
            kb_errors += 1

        # `section` is a legacy alias for `category`, not a second axis. A
        # document carrying both with different values is indexed twice and
        # found once, and nothing about that is visible to its author.
        kb_section = _fm_field(fm_lines, "section").strip()
        if kb_section and kb_category and kb_section != kb_category:
            vr.error(
                f"{kb_name} - section '{kb_section}' disagrees with category "
                f"'{kb_category}'; section is an alias and must match"
            )
            kb_errors += 1

        # A document filed under a taxonomy directory must declare that
        # category, or a browsing reader and a search hit disagree about what it
        # is. The rule is scoped to directories that ARE category names on
        # purpose: `kb/history/completed/` is a lifecycle location, not a type,
        # and a finished plan is still a `planning` document.
        relative = kb_file.relative_to(kb_dir).parts
        top = relative[0] if len(relative) > 1 else ""
        if kb_category and top in VALID_KB_CATEGORIES and top != kb_category:
            vr.error(
                f"{kb_name} - is in {top}/ but declares category "
                f"'{kb_category}'; they must agree"
            )
            kb_errors += 1

        kb_errors += _validate_plan_status(kb_name, relative, fm_lines, vr)

        # Validate tags is not empty
        tags_val = _fm_field(fm_lines, "tags")
        if tags_val:
            # Tags format: [tag1, tag2]
            tag_items = re.findall(r"[a-z][\w-]*", tags_val)
            if len(tag_items) < 1:
                vr.warn(f"{kb_name} - Tags array is empty (minimum 1 tag recommended)")

    if kb_errors == 0:
        print(f"  OK: {kb_count} KB documents validated")
    else:
        print(f"  Found: {kb_count} KB documents ({kb_errors} with errors)")
    print()


def validate_core_files(tk_dir: Path, vr: ValidationResult) -> None:
    """Check that core files exist."""
    print("## Core Files")
    for rel in CORE_FILES:
        if (tk_dir / rel).is_file():
            print(f"  OK: {rel}")
        else:
            vr.error(f"Missing {rel}")
    print()


def _count_bats_tests(tk_dir: Path) -> str:
    """Count @test entries in bats files. Returns count as string or empty."""
    tests_dir = tk_dir / "tests"
    if not tests_dir.is_dir():
        return ""
    total = 0
    for bats_file in tests_dir.glob("*.bats"):
        if not bats_file.is_file():
            continue
        content = bats_file.read_text(encoding="utf-8")
        total += len(re.findall(r"^@test ", content, re.MULTILINE))
    return str(total) if total > 0 else ""


def _extract_readme_badges(tk_dir: Path) -> tuple[str, str, str]:
    """Extract agent, skill, and test badge counts from README.md."""
    readme = tk_dir / "README.md"
    if not readme.is_file():
        return "", "", ""
    readme_content = readme.read_text(encoding="utf-8")
    readme_agents = ""
    readme_skills = ""
    readme_tests = ""
    m = re.search(r"agents-(\d+)", readme_content)
    if m:
        readme_agents = m.group(1)
    m = re.search(r"skills-(\d+)", readme_content)
    if m:
        readme_skills = m.group(1)
    m = re.search(r"tests-(\d+)", readme_content)
    if m:
        readme_tests = m.group(1)
    return readme_agents, readme_skills, readme_tests


def validate_metadata_contracts(
    tk_dir: Path,
    agent_count: int,
    skill_count: int,
    vr: ValidationResult,
) -> str:
    """Validate README badge counts match actual counts. Returns actual_tests."""
    print("## Metadata Contracts")

    actual_tests = _count_bats_tests(tk_dir)
    readme_agents, readme_skills, readme_tests = _extract_readme_badges(tk_dir)

    if readme_agents and readme_agents != str(agent_count):
        vr.error(f"README agent badge ({readme_agents}) != actual ({agent_count})")
    else:
        print(f"  OK: agents ({agent_count})")

    if readme_skills and readme_skills != str(skill_count):
        vr.error(f"README skill badge ({readme_skills}) != actual ({skill_count})")
    else:
        print(f"  OK: skills ({skill_count})")

    if not actual_tests:
        print("  SKIP: tests (tests/ not present in this installation)")
    elif readme_tests and readme_tests != actual_tests:
        vr.error(f"README test badge ({readme_tests}) != actual ({actual_tests})")
    else:
        print(f"  OK: tests ({actual_tests})")

    # Cross-validate versions: package.json vs manifest.json vs plugin.json
    _validate_version_sync(tk_dir, vr)

    # Cross-validate the README platform matrix's Hooks column against reality
    _validate_editor_hooks_honesty(tk_dir, vr)

    print()
    return actual_tests


def _validate_version_sync(tk_dir: Path, vr: ValidationResult) -> None:
    """Ensure package.json, manifest.json, and plugin.json versions match."""
    import json as _json

    version_files = {
        "package.json": tk_dir / "package.json",
        "manifest.json": tk_dir / "manifest.json",
        "plugin.json": tk_dir / "app" / ".claude-plugin" / "plugin.json",
    }

    versions: dict[str, str] = {}
    for name, path in version_files.items():
        if path.is_file():
            try:
                data = _json.loads(path.read_text(encoding="utf-8"))
                versions[name] = data.get("version", "")
            except Exception:
                pass

    if len(versions) < 2:
        return  # Not enough files to compare (e.g., installed copy without source)

    unique = set(versions.values())
    if len(unique) == 1:
        print(f"  OK: version sync ({unique.pop()})")
    else:
        detail = ", ".join(f"{k}={v}" for k, v in versions.items())
        vr.error(f"Version mismatch across files: {detail}")

    # Check README "What's New" section matches current version
    pkg_version = versions.get("package.json", "")
    if pkg_version:
        readme = tk_dir / "README.md"
        if readme.is_file():
            content = readme.read_text(encoding="utf-8")
            m = re.search(r"## What's New in v([\d.]+)", content)
            if m:
                whats_new_ver = m.group(1)
                if whats_new_ver == pkg_version:
                    print(f"  OK: README \"What's New\" (v{whats_new_ver})")
                else:
                    vr.error(
                        f"README \"What's New in v{whats_new_ver}\" "
                        f"is stale (package.json is v{pkg_version})"
                    )


# Editors that receive lifecycle hook enforcement without a generate_*_hooks.py
# generator: Claude is native (app/hooks), opencode bridges via its plugin
# (generate_opencode_plugin.py). Every other hook-enabled editor is derived
# from the generate_<editor>_hooks.py set so this check stays honest as
# generators come and go.
_NATIVE_HOOK_EDITORS = {"claude", "opencode"}

# generate_<stem>_hooks.py stems that belong to an existing README platform key.
_HOOK_STEM_ALIAS = {"devin": "windsurf", "grok": "cursor"}

# README platform label (lowercased) -> canonical editor key.
_README_PLATFORM_KEY = {
    "claude code": "claude",
    "cursor": "cursor",
    "cursor / grok build": "cursor",
    "windsurf": "windsurf",
    "windsurf (devin desktop)": "windsurf",
    "gemini cli": "gemini",
    "github copilot": "copilot",
    "cline": "cline",
    "roo code": "roo",
    "aider": "aider",
    "augment": "augment",
    "google antigravity": "antigravity",
    "codex cli": "codex",
    "opencode": "opencode",
}


def _validate_editor_hooks_honesty(tk_dir: Path, vr: ValidationResult) -> None:
    """Ensure the README platform matrix's Hooks column matches reality.

    Guards against the overclaim that every editor gets hook enforcement when
    only a subset does — the machine-enforced constitution needs generated
    hooks, and rules-only editors receive guidance text without blocking hooks.
    """
    scripts_dir = tk_dir / "scripts"
    readme = tk_dir / "README.md"
    if not scripts_dir.is_dir() or not readme.is_file():
        return  # installed copy without source — nothing to cross-check

    # Actual hook-enabled editors: native set + generate_<editor>_hooks.py stems.
    # Some stems map back to a README platform key (e.g. the Devin CLI hooks
    # generator is part of the windsurf/Devin-Desktop integration).
    actual = set(_NATIVE_HOOK_EDITORS)
    for gen in scripts_dir.glob("generate_*_hooks.py"):
        stem = gen.name[len("generate_"):-len("_hooks.py")]
        actual.add(_HOOK_STEM_ALIAS.get(stem, stem))

    content = readme.read_text(encoding="utf-8")
    if "| Hooks |" not in content:
        return  # matrix has no Hooks column to validate

    claimed: set[str] = set()
    parsed_any = False
    for line in content.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 4:
            continue
        key = _README_PLATFORM_KEY.get(cells[0].lower())
        if key is None:
            continue  # header, separator, or unknown row
        parsed_any = True
        if "✅" in cells[2]:  # ✅
            claimed.add(key)

    if not parsed_any:
        return

    missing = actual - claimed       # has hooks but README omits the ✅
    overclaimed = claimed - actual   # README claims ✅ but no generator exists
    if missing:
        vr.error(
            "README Hooks column understates enforcement for: "
            + ", ".join(sorted(missing))
        )
    if overclaimed:
        vr.error(
            "README Hooks column overclaims enforcement for: "
            + ", ".join(sorted(overclaimed))
            + " (no hook generator or native bridge found)"
        )
    if not missing and not overclaimed:
        print(f"  OK: editor hooks honesty ({len(claimed)} hook-enabled editors)")


ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"]


def validate_constitution_drift(tk_dir: Path, vr: ValidationResult) -> None:
    """Detect article-count drift between constitution.md and downstream docs."""
    print()
    print("## Constitution Drift")

    constitution = tk_dir / "app" / "constitution.md"
    if not constitution.is_file():
        return

    content = constitution.read_text(encoding="utf-8")
    matches = re.findall(r"^## Article ([IVX]+):", content, re.MULTILINE)
    if not matches:
        vr.error("Constitution has no '## Article <roman>:' headings")
        return

    count = len(matches)
    if count > len(ROMAN_NUMERALS):
        vr.error(f"Constitution has {count} articles (more than {len(ROMAN_NUMERALS)} supported)")
        return
    max_roman = ROMAN_NUMERALS[count - 1]

    docs = [
        tk_dir / "README.md",
        tk_dir / "app" / "ARCHITECTURE.md",
        tk_dir / "kb" / "reference" / "architecture-overview.md",
        tk_dir / "kb" / "reference" / "enterprise-config-guide.md",
    ]

    count_pat = re.compile(r"\b(\d+)\s+(?:immutable\s+safety\s+)?articles?\b", re.IGNORECASE)
    range_pat = re.compile(r"\bArticles?\s+I-([IVX]+)\b")
    drift = 0
    for doc in docs:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        for m in count_pat.finditer(text):
            n = int(m.group(1))
            if 1 <= n <= len(ROMAN_NUMERALS) and n != count:
                vr.error(
                    f"{doc.relative_to(tk_dir)} references '{n} articles' "
                    f"but constitution has {count}"
                )
                drift += 1
        for m in range_pat.finditer(text):
            end = m.group(1).upper()
            if end != max_roman and end in ROMAN_NUMERALS:
                vr.error(
                    f"{doc.relative_to(tk_dir)} references 'Articles I-{end}' "
                    f"but constitution has I-{max_roman}"
                )
                drift += 1

    if drift == 0:
        print(f"  OK: constitution has {count} articles (I-{max_roman}), docs consistent")
    print()


def validate_content_quality(tk_dir: Path, vr: ValidationResult) -> None:
    """Check content quality: name matches directory, non-empty body."""
    print()
    print("## Content Quality")
    skills_dir = tk_dir / "app" / "skills"

    if not skills_dir.is_dir():
        return

    for skill_path in sorted(skills_dir.iterdir()):
        if not skill_path.is_dir() or skill_path.name.startswith("_"):
            continue
        skill_file = skill_path / "SKILL.md"
        if not skill_file.is_file():
            continue
        dir_name = skill_path.name

        # Check name matches directory
        file_name = frontmatter_field(skill_file, "name").strip()
        if file_name and file_name != dir_name:
            vr.warn(f"{dir_name} - name field '{file_name}' != directory name")

        # Check non-empty body after frontmatter
        body_nonblank = _body_nonblank_count(skill_file)
        if body_nonblank == 0:
            vr.error(f"{dir_name} - SKILL.md has no content after frontmatter")

    print("  Done: content quality checks")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def _run_all_checks(tk_dir: Path, vr: ValidationResult) -> tuple[int, int, str]:
    """Run all validation checks. Returns (agent_count, skill_count, actual_tests)."""
    agent_count = validate_agents(tk_dir, vr)
    skill_count = validate_skills(tk_dir, vr)
    validate_emitted_agent_skills(tk_dir, vr)
    validate_legacy_commands(tk_dir, vr)
    validate_hook_events(tk_dir, vr)
    validate_language_rules(tk_dir, vr)
    validate_planned_assets(tk_dir, vr)
    validate_plugin_packs(tk_dir, vr)
    validate_kb_documents(tk_dir, vr)
    validate_core_files(tk_dir, vr)
    actual_tests = validate_metadata_contracts(tk_dir, agent_count, skill_count, vr)
    validate_constitution_drift(tk_dir, vr)
    validate_content_quality(tk_dir, vr)
    return agent_count, skill_count, actual_tests


def main() -> None:
    strict = False
    tk_dir = default_toolkit_dir

    for arg in sys.argv[1:]:
        if arg == "--strict":
            strict = True
        elif not arg.startswith("-"):
            tk_dir = Path(arg)

    print("AI Toolkit Validator")
    print("========================")
    print(f"Toolkit: {tk_dir}")
    print()

    vr = ValidationResult()
    agent_count, skill_count, actual_tests = _run_all_checks(tk_dir, vr)

    print("========================")
    print(f"Summary: {agent_count} agents, {skill_count} skills, {actual_tests or 'n/a'} tests")
    print(f"Errors: {vr.errors} | Warnings: {vr.warnings}")

    if vr.errors > 0:
        print("VALIDATION FAILED")
        sys.exit(1)
    else:
        print("VALIDATION PASSED")
        if strict and vr.warnings > 0:
            print()
            print(f"STRICT MODE: {vr.warnings} warning(s) treated as errors")
            sys.exit(1)
        sys.exit(0)


if __name__ == "__main__":
    main()
