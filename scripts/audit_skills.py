#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Skill & Agent Security Auditor.

Deterministic scanner for ai-toolkit skills and agents.
Detects dangerous code patterns, hardcoded secrets, permission issues, and
invisible/smuggled Unicode in shipped prompt text.

Stdlib-only. JSON output to stdout. Non-zero exit on HIGH findings.

Usage:
    python3 scripts/audit_skills.py [toolkit-dir]               # scan all
    python3 scripts/audit_skills.py [toolkit-dir] --json        # JSON output
    python3 scripts/audit_skills.py [toolkit-dir] --sarif       # SARIF 2.1.0 output
    python3 scripts/audit_skills.py [toolkit-dir] --permissions # per-skill tool permission report
    python3 scripts/audit_skills.py [toolkit-dir] --ci          # exit 1 on HIGH

Exit codes:
    0  no HIGH findings
    1  HIGH findings detected (or errors)
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import toolkit_dir as default_toolkit_dir
from frontmatter import frontmatter_field

# ---------------------------------------------------------------------------
# Pattern definitions
# ---------------------------------------------------------------------------

PYTHON_HIGH = [
    (r'\beval\s*\(', "eval() — arbitrary code execution"),
    (r'\bexec\s*\(', "exec() — arbitrary code execution"),
    (r'\bos\.system\s*\(', "os.system() — shell injection risk"),
    (r'subprocess\.[a-z]+\(.*shell\s*=\s*True', "subprocess with shell=True — shell injection"),
    (r'\b__import__\s*\(', "__import__() — dynamic import"),
    (r'\bpickle\.loads?\s*\(', "pickle.load/loads — deserialization attack"),
    (r'\bmarshall?\.loads?\s*\(', "marshal.load/loads — deserialization attack"),
]

PYTHON_WARN = [
    (r'open\s*\(.*["\']w["\']', "open() with write mode — verify path is validated"),
    (r'\bcompile\s*\(.*\bexec\b', "compile() with exec — dynamic code generation"),
    (r'\bgetattr\s*\(.*input', "getattr with user input — attribute injection risk"),
]

BASH_HIGH = [
    (r'curl\s+.*\|\s*(ba)?sh', "curl | bash — remote code execution"),
    (r'wget\s+.*\|\s*(ba)?sh', "wget | bash — remote code execution"),
    (r'rm\s+-rf\s+/', "rm -rf / — destructive"),
    (r'rm\s+-rf\s+~', "rm -rf ~ — destructive"),
    (r'rm\s+-rf\s+\$HOME', "rm -rf $HOME — destructive"),
]

BASH_WARN = [
    (r'chmod\s+(-R\s+)?777', "chmod 777 — overly permissive"),
    (r'eval\s+"\$', "eval with variable — injection risk"),
]

SECRET_PATTERNS = [
    (r'AKIA[0-9A-Z]{16}', "HIGH", "AWS access key"),
    (r'sk-[a-zA-Z0-9]{20,}', "HIGH", "API key (sk-* pattern)"),
    (r'ghp_[a-zA-Z0-9]{36}', "HIGH", "GitHub personal access token"),
    (r'gho_[a-zA-Z0-9]{36}', "HIGH", "GitHub OAuth token"),
    (r'-----BEGIN\s+(RSA|DSA|EC|OPENSSH)?\s*PRIVATE\s+KEY', "HIGH", "Private key"),
    (r'password\s*=\s*["\'][^"\']{4,}["\']', "WARN", "Hardcoded password"),
    (r'token\s*=\s*["\'][^"\']{8,}["\']', "WARN", "Hardcoded token"),
    (r'secret\s*=\s*["\'][^"\']{8,}["\']', "WARN", "Hardcoded secret"),
    (r'api_key\s*=\s*["\'][^"\']{8,}["\']', "WARN", "Hardcoded API key"),
]

# Placeholder values that the WARN-severity secret patterns must ignore to cut
# false positives on docs, fixtures, and .env.example-style files.
SECRET_PLACEHOLDER_PREFIXES = (
    "REPLACE_", "CHANGEME_", "CHANGE_ME", "YOUR_", "EXAMPLE_", "PLACEHOLDER_",
    "${", "{{", "$ENV_", "$(", "<", "xxx", "XXX",
)

# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------

class Finding:
    __slots__ = ("severity", "file", "line", "pattern", "description")

    def __init__(self, severity: str, file: str, line: int,
                 pattern: str, description: str) -> None:
        self.severity = severity
        self.file = file
        self.line = line
        self.pattern = pattern
        self.description = description

    def to_dict(self) -> dict:
        return {
            "severity": self.severity,
            "file": self.file,
            "line": self.line,
            "pattern": self.pattern,
            "description": self.description,
        }


def scan_file_patterns(filepath: Path, patterns: list[tuple],
                       severity: str, findings: list[Finding]) -> None:
    """Scan a single file against a list of regex patterns."""
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    rel = str(filepath)
    for lineno, line in enumerate(text.splitlines(), 1):
        for regex, desc in patterns:
            if re.search(regex, line, re.IGNORECASE):
                findings.append(Finding(severity, rel, lineno, regex, desc))


def _is_placeholder_value(match: re.Match) -> bool:
    """Return True if the matched value looks like a docs placeholder."""
    # Extract content between quotes (group 0 is the full match)
    inner = re.search(r'["\']([^"\']+)["\']', match.group(0))
    if not inner:
        return False
    value = inner.group(1)
    return value.startswith(SECRET_PLACEHOLDER_PREFIXES)


def scan_secrets(filepath: Path, findings: list[Finding]) -> None:
    """Scan a file for hardcoded secrets."""
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    rel = str(filepath)
    for lineno, line in enumerate(text.splitlines(), 1):
        for regex, severity, desc in SECRET_PATTERNS:
            m = re.search(regex, line)
            if not m:
                continue
            # Skip placeholder values for WARN-level hardcoded-* patterns.
            # HIGH-level patterns (real AWS/GitHub/etc. keys) are structural —
            # no need to allowlist.
            if severity == "WARN" and _is_placeholder_value(m):
                continue
            findings.append(Finding(severity, rel, lineno, regex, desc))


# ---------------------------------------------------------------------------
# Unicode safety — invisible / smuggled characters in shipped prompt text.
# Prompt files (skills, agents, rules, personas, mcp-templates) ARE the
# product. A poisoned PR can carry instructions a human reviewer cannot see:
# regex-over-decoded-text checks (above) never catch them.
# ---------------------------------------------------------------------------

# ASCII smuggling: U+E0000–U+E007F mirror ASCII inside Unicode "tag" chars.
_UNICODE_TAG_BLOCK = range(0xE0000, 0xE0080)

# Trojan Source bidi controls (CVE-2021-42574) — reorder rendered text vs. its
# logical/source order, hiding instructions from a reviewer.
_UNICODE_BIDI_HIGH = frozenset({
    0x202A, 0x202B, 0x202C, 0x202D, 0x202E,  # LRE RLE PDF LRO RLO
    0x2066, 0x2067, 0x2068, 0x2069,          # LRI RLI FSI PDI
})

# Invisible / zero-width formatting that can hide or splice text.
# U+200D (ZERO WIDTH JOINER) is deliberately EXCLUDED — it is required by
# legitimate emoji sequences and i18n text, so flagging it floods false
# positives and trains maintainers to disable the gate.
_UNICODE_INVISIBLE_WARN = frozenset({
    0x200B, 0x200C, 0x200E, 0x200F, 0x2060, 0xFEFF, 0x00AD,
    0x180E, 0x115F, 0x1160, 0x3164, 0xFFA0, 0x17B4, 0x17B5,
})


def _char_name(cp: int) -> str:
    """Best-effort Unicode name for diagnostics."""
    try:
        return unicodedata.name(chr(cp))
    except ValueError:
        return f"U+{cp:04X}"


def scan_unicode(filepath: Path, findings: list[Finding]) -> None:
    """Flag invisible / smuggled Unicode in shipped prompt text."""
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    rel = str(filepath)
    for lineno, line in enumerate(text.splitlines(), 1):
        for ch in line:
            cp = ord(ch)
            if cp < 0x80:  # plain ASCII — fast path, always safe
                continue
            if cp in _UNICODE_TAG_BLOCK:
                findings.append(Finding(
                    "HIGH", rel, lineno, "unicode-tag-block",
                    f"Unicode tag char {_char_name(cp)} (U+{cp:04X}) — "
                    "ASCII smuggling / invisible prompt injection",
                ))
            elif cp in _UNICODE_BIDI_HIGH:
                findings.append(Finding(
                    "HIGH", rel, lineno, "unicode-bidi-control",
                    f"Bidi control {_char_name(cp)} (U+{cp:04X}) — "
                    "Trojan Source text reordering",
                ))
            elif cp in _UNICODE_INVISIBLE_WARN:
                findings.append(Finding(
                    "WARN", rel, lineno, "unicode-invisible",
                    f"Invisible/zero-width char {_char_name(cp)} (U+{cp:04X}) — "
                    "verify it is intentional",
                ))


# Description quality — per Anthropic docs (code.claude.com/docs/en/skills.md):
# description + when_to_use combined ≤ 1536 chars; first sentence carries
# the trigger keywords that let the LLM route to this skill.
DESCRIPTION_MAX_CHARS = 1536
DESCRIPTION_MIN_CHARS = 80

# Weak patterns — fail-fast on the historical "Loaded when user asks about X"
# shape that carries no action verb and no concrete keywords.
WEAK_DESCRIPTION_PATTERNS = [
    (r'^Loaded when user asks about ', "starts with 'Loaded when user asks about' — no action verb, no trigger keywords"),
    (r'^Loaded when user asks to ', "starts with 'Loaded when user asks to' — no action verb, no trigger keywords"),
]


def check_description(skill_md: Path, findings: list[Finding]) -> None:
    """Check that SKILL.md description is specific enough for auto-loading.

    Only enforces for knowledge skills (user-invocable: false). Task skills
    invoked via `/name` do not rely on description for routing.
    """
    user_invocable = frontmatter_field(skill_md, "user-invocable")
    disable_model = frontmatter_field(skill_md, "disable-model-invocation")

    # Skip strictly-task skills — description is a menu label, not a trigger.
    if disable_model == "true" and user_invocable != "false":
        return

    desc = frontmatter_field(skill_md, "description")
    when = frontmatter_field(skill_md, "when_to_use")
    combined_len = len(desc) + len(when)
    rel = str(skill_md)

    if not desc:
        findings.append(Finding(
            "WARN", rel, 0, "missing-description",
            "Skill has no description — auto-loaded skills need one to be routable",
        ))
        return

    if combined_len > DESCRIPTION_MAX_CHARS:
        findings.append(Finding(
            "WARN", rel, 0, "description-too-long",
            f"description + when_to_use is {combined_len} chars (limit {DESCRIPTION_MAX_CHARS}). "
            "Anthropic truncates past this — trigger keywords may be lost.",
        ))

    # Knowledge skills must have routable descriptions.
    if user_invocable == "false":
        if len(desc) < DESCRIPTION_MIN_CHARS:
            findings.append(Finding(
                "WARN", rel, 0, "description-too-short",
                f"Knowledge skill description is {len(desc)} chars — needs "
                f"≥{DESCRIPTION_MIN_CHARS} with concrete trigger keywords",
            ))

        for regex, reason in WEAK_DESCRIPTION_PATTERNS:
            if re.match(regex, desc):
                findings.append(Finding(
                    "WARN", rel, 0, "description-weak-pattern",
                    f"Weak description: {reason}. "
                    "Use the shape '[capability]. Triggers: [keywords]. Load when [...].'",
                ))
                break


def check_frontmatter(skill_dir: Path, findings: list[Finding]) -> None:
    """Check SKILL.md frontmatter for permission issues."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        return
    rel = str(skill_md)

    # Description quality (routability)
    check_description(skill_md, findings)

    allowed = frontmatter_field(skill_md, "allowed-tools")
    user_invocable = frontmatter_field(skill_md, "user-invocable")
    disable_model = frontmatter_field(skill_md, "disable-model-invocation")

    # Knowledge skill with Bash = suspicious
    if user_invocable == "false" and "Bash" in allowed:
        findings.append(Finding(
            "HIGH", rel, 0,
            "knowledge-skill-with-bash",
            "Knowledge skill (user-invocable: false) has Bash access — "
            "auto-loaded skills should not execute shell commands",
        ))

    # No allowed-tools at all = unrestricted
    if not allowed and not disable_model:
        findings.append(Finding(
            "WARN", rel, 0,
            "missing-allowed-tools",
            "No allowed-tools declared — skill has unrestricted tool access. "
            "Add allowed-tools with principle of least privilege.",
        ))

    # Overly permissive: Bash + Write + Edit without justification
    if allowed:
        tools = {t.strip() for t in allowed.split(",")}
        if {"Bash", "Write", "Edit"}.issubset(tools) and len(tools) >= 5:
            findings.append(Finding(
                "INFO", rel, 0,
                "broad-tool-access",
                f"Skill has broad tool access ({len(tools)} tools including Bash+Write+Edit). "
                "Verify this is necessary.",
            ))


def check_agent(agent_md: Path, findings: list[Finding]) -> None:
    """Check agent definition for issues."""
    rel = str(agent_md)
    tools = frontmatter_field(agent_md, "tools")
    if tools == "*":
        findings.append(Finding(
            "INFO", rel, 0,
            "agent-all-tools",
            "Agent has access to all tools (*). Consider restricting.",
        ))


# ---------------------------------------------------------------------------
# Per-skill permission report
# ---------------------------------------------------------------------------

def collect_permissions(toolkit_root: Path) -> list[dict]:
    """Read each SKILL.md frontmatter and return permission metadata per skill."""
    skills = toolkit_root / "app" / "skills"
    rows: list[dict] = []
    if not skills.is_dir():
        return rows
    for skill_dir in sorted(skills.iterdir()):
        if not skill_dir.is_dir() or skill_dir.name.startswith("_"):
            continue
        skill_md = skill_dir / "SKILL.md"
        if not skill_md.is_file():
            continue
        allowed_raw = frontmatter_field(skill_md, "allowed-tools") or ""
        tools = [t.strip() for t in allowed_raw.split(",") if t.strip()]
        rows.append({
            "name": skill_dir.name,
            "tools": tools,
            "user_invocable": frontmatter_field(skill_md, "user-invocable") or "",
            "disable_model_invocation": frontmatter_field(
                skill_md, "disable-model-invocation"
            ) or "",
        })
    return rows


def print_permissions(rows: list[dict], json_mode: bool = False) -> None:
    """Emit the per-skill permission report."""
    # Aggregate tool usage counts
    by_tool: dict[str, list[str]] = {}
    for row in rows:
        for tool in {entry.split("(", 1)[0] for entry in row["tools"]}:
            by_tool.setdefault(tool, []).append(row["name"])
    broad = [
        row["name"] for row in rows
        if {"Bash", "Write", "Edit"}.issubset(set(row["tools"]))
    ]

    if json_mode:
        report = {
            "total": len(rows),
            "by_tool": {k: sorted(v) for k, v in by_tool.items()},
            "broad_access": sorted(broad),
            "skills": rows,
        }
        print(json.dumps(report, indent=2))
        return

    print("Skill Permissions Report")
    print("=" * 40)
    print(f"Total skills: {len(rows)}")
    print()
    print("By tool (skill count):")
    for tool in sorted(by_tool, key=lambda t: (-len(by_tool[t]), t)):
        print(f"  {tool:<12} {len(by_tool[tool])}")
    print()
    if broad:
        print(f"Skills with Bash + Write + Edit ({len(broad)}):")
        for name in sorted(broad):
            print(f"  - {name}")
        print()
    print("Full table:")
    print(f"  {'skill':<32} {'invocable':<10} {'tools'}")
    for row in rows:
        inv = row["user_invocable"] or "-"
        tools = ",".join(row["tools"]) or "(none declared)"
        print(f"  {row['name']:<32} {inv:<10} {tools}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def audit(toolkit_root: Path) -> list[Finding]:
    """Run full audit and return findings."""
    findings: list[Finding] = []
    app = toolkit_root / "app"
    skills = app / "skills"
    agents = app / "agents"

    # Scan skills
    if skills.is_dir():
        for skill_dir in sorted(skills.iterdir()):
            if not skill_dir.is_dir():
                continue
            # Frontmatter checks
            check_frontmatter(skill_dir, findings)

            # Python scripts
            for py in skill_dir.rglob("*.py"):
                scan_file_patterns(py, PYTHON_HIGH, "HIGH", findings)
                scan_file_patterns(py, PYTHON_WARN, "WARN", findings)
                scan_secrets(py, findings)

            # Bash scripts
            for sh in skill_dir.rglob("*.sh"):
                scan_file_patterns(sh, BASH_HIGH, "HIGH", findings)
                scan_file_patterns(sh, BASH_WARN, "WARN", findings)
                scan_secrets(sh, findings)

            # Secrets + invisible Unicode in any text file
            for md in skill_dir.rglob("*.md"):
                scan_secrets(md, findings)
                scan_unicode(md, findings)

    # Scan agents
    if agents.is_dir():
        for agent_md in sorted(agents.glob("*.md")):
            check_agent(agent_md, findings)
            scan_secrets(agent_md, findings)
            scan_unicode(agent_md, findings)

    # Scan plugin packs. Pack code ships and executes exactly like skill code,
    # and a pack may carry an install script that runs at install time, so
    # leaving app/plugins out of the HIGH gate exempted the highest-risk code
    # in the repo from the check that exists to catch it.
    plugins = app / "plugins"
    if plugins.is_dir():
        for pack_dir in sorted(plugins.iterdir()):
            if not pack_dir.is_dir():
                continue
            for py in sorted(pack_dir.rglob("*.py")):
                scan_file_patterns(py, PYTHON_HIGH, "HIGH", findings)
                scan_file_patterns(py, PYTHON_WARN, "WARN", findings)
                scan_secrets(py, findings)
            for sh in sorted(pack_dir.rglob("*.sh")):
                scan_file_patterns(sh, BASH_HIGH, "HIGH", findings)
                scan_file_patterns(sh, BASH_WARN, "WARN", findings)
                scan_secrets(sh, findings)
            for md in sorted(pack_dir.rglob("*.md")):
                scan_secrets(md, findings)
                scan_unicode(md, findings)

    # Unicode safety across the rest of the shipped prompt surface.
    for extra in ("rules", "personas", "mcp-templates"):
        extra_dir = app / extra
        if not extra_dir.is_dir():
            continue
        for f in sorted(extra_dir.rglob("*")):
            if f.is_file() and f.suffix in (".md", ".json"):
                scan_unicode(f, findings)

    # Sort: HIGH first, then WARN, then INFO
    order = {"HIGH": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda f: (order.get(f.severity, 9), f.file, f.line))
    return findings


def print_text(findings: list[Finding]) -> None:
    """Print human-readable report."""
    high = sum(1 for f in findings if f.severity == "HIGH")
    warn = sum(1 for f in findings if f.severity == "WARN")
    info = sum(1 for f in findings if f.severity == "INFO")

    print("Skill Security Audit")
    print("=" * 40)
    print(f"HIGH: {high} | WARN: {warn} | INFO: {info}")
    print()

    if not findings:
        print("No findings. All clear.")
        return

    for f in findings:
        loc = f"{f.file}:{f.line}" if f.line else f.file
        print(f"[{f.severity}] {loc}")
        print(f"  {f.description}")
        print()


def print_json(findings: list[Finding]) -> None:
    """Print JSON report."""
    high = sum(1 for f in findings if f.severity == "HIGH")
    report = {
        "summary": {
            "high": high,
            "warn": sum(1 for f in findings if f.severity == "WARN"),
            "info": sum(1 for f in findings if f.severity == "INFO"),
            "total": len(findings),
        },
        "findings": [f.to_dict() for f in findings],
    }
    print(json.dumps(report, indent=2))


# SARIF severity maps to GitHub Advanced Security Code Scanning levels.
_SARIF_LEVEL = {"HIGH": "error", "WARN": "warning", "INFO": "note"}


def _sarif_rules(findings: list[Finding]) -> list[dict]:
    """Build the tool.driver.rules array from unique (severity, description) pairs."""
    seen: dict[str, dict] = {}
    for f in findings:
        rule_id = f"{f.severity}-{hash(f.description) & 0xFFFFFFFF:08x}"
        if rule_id in seen:
            continue
        seen[rule_id] = {
            "id": rule_id,
            "name": f.description.split(" — ")[0].replace(" ", "-").lower()[:64],
            "shortDescription": {"text": f.description},
            "defaultConfiguration": {"level": _SARIF_LEVEL.get(f.severity, "note")},
        }
    return list(seen.values())


def print_sarif(findings: list[Finding], toolkit_root: Path) -> None:
    """Print SARIF 2.1.0 report for GitHub Code Scanning ingestion."""
    rules = _sarif_rules(findings)
    rule_index = {r["shortDescription"]["text"]: i for i, r in enumerate(rules)}
    results = []
    for f in findings:
        idx = rule_index.get(f.description, 0)
        rule_id = rules[idx]["id"] if rules else "unknown"
        try:
            rel = str(Path(f.file).resolve().relative_to(toolkit_root.resolve()))
        except ValueError:
            rel = f.file
        results.append({
            "ruleId": rule_id,
            "ruleIndex": idx,
            "level": _SARIF_LEVEL.get(f.severity, "note"),
            "message": {"text": f.description},
            "locations": [{
                "physicalLocation": {
                    "artifactLocation": {"uri": rel},
                    "region": {"startLine": max(1, f.line)},
                }
            }],
        })
    sarif = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "ai-toolkit-audit-skills",
                    "informationUri": "https://github.com/softspark/ai-toolkit",
                    "rules": rules,
                }
            },
            "results": results,
        }],
    }
    print(json.dumps(sarif, indent=2))


def main() -> None:
    args = sys.argv[1:]
    toolkit_root = default_toolkit_dir
    json_mode = False
    sarif_mode = False
    permissions_mode = False
    ci_mode = False

    for arg in args:
        if arg == "--json":
            json_mode = True
        elif arg == "--sarif":
            sarif_mode = True
        elif arg == "--permissions":
            permissions_mode = True
        elif arg == "--ci":
            ci_mode = True
        elif not arg.startswith("-"):
            toolkit_root = Path(arg)

    if permissions_mode:
        rows = collect_permissions(toolkit_root)
        print_permissions(rows, json_mode=json_mode)
        return

    findings = audit(toolkit_root)

    if sarif_mode:
        print_sarif(findings, toolkit_root)
    elif json_mode:
        print_json(findings)
    else:
        print_text(findings)

    high_count = sum(1 for f in findings if f.severity == "HIGH")
    if ci_mode and high_count > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
