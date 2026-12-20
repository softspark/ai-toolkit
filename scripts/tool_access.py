# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Check that skills and agents have the tools their own instructions need.

Two different limits are involved. A skill's `allowed-tools` pre-approves: a
command it does not cover stops at a permission prompt, or is refused when
nobody can answer one. An agent's `tools` is a hard limit: a skill that forks
into an agent without a tool can never use it, whatever the skill allows.

Needs are read from instructions in executable form: shell fences, inline code
that runs a script, injected commands, tools named as tools and knowledge-base
calls. Prose that only implies a tool ("save the plan") is not recognised.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from frontmatter import frontmatter_field

# `mcp__server__tool`, or `mcp__server__*` for every tool of one server.
MCP_TOOL = re.compile(r"mcp__[A-Za-z0-9_-]+__(?:\*|[A-Za-z0-9_-]+)")

KB_SERVER = "rag-mcp"
_KB_NAMES = "smart_query|hybrid_search_kb|get_document|crag_search|multi_hop_search|verify_answer"
_KB_QUALIFIED = re.compile(rf"\bmcp__([A-Za-z0-9-]+)__({_KB_NAMES})\b")
_KB_PLAIN = re.compile(rf"(?<![\w.])({_KB_NAMES})\s*\(")

# A tool counts as needed when it is named as a tool, not when a word matches it.
_TOOL_NAMES = (
    "Read|Write|Edit|Bash|Grep|Glob|Agent|WebSearch|WebFetch|NotebookEdit"
    "|TeamCreate|TeamDelete|SendMessage"
    "|TaskCreate|TaskList|TaskUpdate|TaskGet|TaskOutput|TaskStop"
)
_TOOL_MENTION = re.compile(
    rf"`({_TOOL_NAMES})`|\b({_TOOL_NAMES}) tool\b|(?<![\w.])({_TOOL_NAMES})\("
)
_NEGATION = re.compile(r"\b(?:not|never|no|without|cannot|lacks?)\b|n't\b", re.IGNORECASE)

_SHELL_FENCES = frozenset({"bash", "sh", "shell", "zsh"})
_INJECTED_INLINE = re.compile(r"(?<!\S)!`([^`\n]+)`")
_INLINE_CODE = re.compile(r"`([^`\n]+)`")
_SCRIPT_RUN = re.compile(
    r"(?:python3|python|bash|sh|node)\s+[\"']?([^\s\"']+\.(?:py|sh|js|cjs|mjs))[\"']?(?=\s|$)"
)
_SEPARATOR = re.compile(r"""\s*(?:&&|\|\|?|;)\s*(?=(?:[^"']|"[^"]*"|'[^']*')*$)""")
_HARMLESS_REDIRECT = re.compile(r"\s*\d?>(?:&\d|\s*/dev/null)")
_COMMENT = re.compile(r"(^|\s)#.*$")
_EXAMPLE_HEADING = re.compile(r"\bexamples?\b", re.IGNORECASE)

# Commands Claude Code runs without a prompt (code.claude.com/docs/en/permissions).
_READ_ONLY = re.compile(
    r"(?:ls|cat|echo|pwd|head|tail|grep|find|wc|which|diff|stat|du|cd"
    r"|git (?:diff|log|status|show|ls-files|rev-parse|merge-base|branch --show-current))(?:\s|$)"
)


class Line(NamedTuple):
    """One instruction line; `fence` is None in prose, else the fence language."""

    text: str
    fence: str | None


class Instructions(NamedTuple):
    """What a document tells its reader to do, in executable form."""

    lines: list[Line]
    commands: list[str]
    injected: list[str]


def tool_entries(value: str) -> list[str]:
    """Split a tool list on commas, keeping `Bash(a, b)` in one piece."""
    return [entry.strip() for entry in re.split(r",(?![^(]*\))", value) if entry.strip()]


def bash_rule_allows(entry: str, command: str) -> bool:
    """Match one command against an allowed-tools entry the way Claude Code does."""
    if entry == "Bash":
        return True
    rule = re.fullmatch(r"Bash\((.*)\)", entry)
    if rule is None:
        return False
    pattern = re.sub(r":\*$", " *", rule.group(1))
    tail = ""
    if pattern.endswith(" *"):  # a trailing " *" also matches the bare command
        pattern, tail = pattern[:-2], r"(?:\s.*)?"
    body = ".*".join(re.escape(part) for part in pattern.split("*"))
    return re.fullmatch(body + tail, command, re.DOTALL) is not None


def _body(path: Path) -> str:
    """Markdown after the frontmatter, without HTML comments."""
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^---[ \t]*$", text, maxsplit=2, flags=re.M)
    body = parts[2] if len(parts) == 3 and not parts[0].strip() else text
    return re.sub(r"<!--.*?-->", "", body, flags=re.DOTALL)


def _fenced_lines(text: str) -> Iterator[Line]:
    """Yield every line with the fence it is in, without the fence markers."""
    fence: str | None = None
    opening = ""
    for raw in text.splitlines():
        mark = re.match(r"\s*(`{3,}|~{3,})\s*(\S*)", raw)
        if mark is None:
            yield Line(raw, fence)
        elif fence is None:
            opening, fence = mark.group(1), mark.group(2).lower()
        elif not mark.group(2) and mark.group(1).startswith(opening):
            fence = None
        else:
            yield Line(raw, fence)


def _instruction_lines(text: str) -> Iterator[Line]:
    """Yield the lines outside sections whose heading says they are examples."""
    example_level = 0
    for line in _fenced_lines(text):
        heading = re.match(r"(#+)\s+(.*)", line.text) if line.fence is None else None
        if heading and (not example_level or len(heading.group(1)) <= example_level):
            is_example = _EXAMPLE_HEADING.search(heading.group(2)) is not None
            example_level = len(heading.group(1)) if is_example else 0
        if not example_level:
            yield line


def _split_command(command: str) -> list[str]:
    """Split a shell line into the commands a permission check sees."""
    bare = _HARMLESS_REDIRECT.sub("", _COMMENT.sub("", command))
    return [part.strip() for part in _SEPARATOR.split(bare) if part.strip()]


def _shell_lines(lines: list[Line], languages: frozenset[str]) -> Iterator[str]:
    """Yield shell lines from the given fences, with continuations joined."""
    pending = ""
    for text, fence in lines:
        if fence not in languages:
            continue
        pending += text
        if pending.endswith("\\"):
            pending = pending[:-1]
            continue
        yield pending
        pending = ""


def read_instructions(text: str) -> Instructions:
    """Collect instruction lines and commands from a Markdown body."""
    lines = list(_instruction_lines(text))
    prose = [line.text for line in lines if line.fence is None]
    injected = [command for text in prose for command in _INJECTED_INLINE.findall(text)]
    injected += _shell_lines(lines, frozenset({"!"}))
    inline = [
        part
        for text in prose
        for span in _INLINE_CODE.findall(_INJECTED_INLINE.sub("", text))
        for part in _split_command(span)
        if _SCRIPT_RUN.match(part)
    ]
    fenced = [part for shell in _shell_lines(lines, _SHELL_FENCES) for part in _split_command(shell)]
    return Instructions(
        lines, inline + fenced, [part for command in injected for part in _split_command(command)]
    )


def kb_calls(lines: list[Line]) -> set[tuple[str, str]]:
    """Knowledge-base tools the text says to call, as (server, tool) pairs.

    In a code fence only a call that starts the line is an instruction:
    `result = await smart_query(...)` is product code, not a step to take.
    """
    calls: set[tuple[str, str]] = set()
    for text, fence in lines:
        step = text if fence is None else _COMMENT.sub("", text).strip()
        calls.update(_KB_QUALIFIED.findall(step))
        calls.update(
            (KB_SERVER, match.group(1))
            for match in _KB_PLAIN.finditer(step)
            if fence is None or match.start() == 0
        )
    return calls


def _missing_kb_tools(lines: list[Line], tools: list[str]) -> list[str]:
    return sorted(
        f"mcp__{server}__{tool}"
        for server, tool in kb_calls(lines)
        if f"mcp__{server}__{tool}" not in tools and f"mcp__{server}__*" not in tools
    )


def _agent_tools(agent_file: Path) -> list[str] | None:
    """The agent's tool list, or None when it inherits every tool."""
    tools = tool_entries(frontmatter_field(agent_file, "tools"))
    return None if not tools or "*" in tools else tools


def agent_problems(agent_file: Path) -> list[str]:
    """Knowledge-base calls an agent is told to make but has no tool for."""
    tools = _agent_tools(agent_file)
    if tools is None:
        return []
    lines = read_instructions(_body(agent_file)).lines
    return [
        f"tells the agent to call {tool}, but 'tools' does not list it"
        for tool in _missing_kb_tools(lines, tools)
    ]


def _skill_instructions(skill_dir: Path) -> Instructions:
    """Instructions in SKILL.md and in the skill's own files it links to."""
    body = _body(skill_dir / "SKILL.md")
    lines, commands, injected = read_instructions(body)
    for link in sorted(set(re.findall(r"\]\(([^)#\s]+\.md)", body))):
        path = (skill_dir / link).resolve()
        if path.is_file() and path.is_relative_to(skill_dir.resolve()):
            linked = read_instructions(_body(path))
            lines += linked.lines
            commands += linked.commands  # injection works in SKILL.md only
    return Instructions(lines, commands, injected)


def _approval_problems(skill_file: Path, found: Instructions, allowed: list[str]) -> list[str]:
    """Commands that `allowed-tools` leaves to a prompt or a refusal."""

    def approved(command: str) -> bool:
        return any(bash_rule_allows(entry, command) for entry in allowed)

    problems = [
        f"injects `{command}`, which is neither read-only nor pre-approved, so the "
        f"skill can abort - add a Bash rule for it to allowed-tools"
        for command in found.injected
        if not _READ_ONLY.match(command) and not approved(command)
    ]
    if not allowed:
        return problems
    # audit_skills.py forbids Bash in a knowledge skill, so a prompt is expected
    # there, except for a script the skill itself ships.
    is_knowledge = frontmatter_field(skill_file, "user-invocable") == "false"
    for command in found.commands:
        run = _SCRIPT_RUN.match(command)
        if run is None or approved(command):
            continue
        if not is_knowledge or run.group(1).startswith("${CLAUDE_SKILL_DIR}/"):
            problems.append(f"runs `{command}`, but no allowed-tools entry covers it")
    return problems


def _named_tools(lines: list[Line]) -> set[str]:
    return {
        name
        for text, _fence in lines
        if not _NEGATION.search(text)
        for groups in _TOOL_MENTION.findall(text)
        for name in groups
        if name
    }


def _fork_problems(
    found: Instructions, allowed: list[str], tools: list[str]
) -> tuple[list[str], list[str]]:
    """Tools the instructions need and the agent lacks, and grants it cannot use."""
    available = {entry.split("(", 1)[0] for entry in tools}
    needed = _named_tools(found.lines)
    if any(not command.startswith("/") for command in found.commands):
        needed.add("Bash")
    missing = sorted(needed - available) + _missing_kb_tools(found.lines, tools)

    unused = {entry.split("(", 1)[0] for entry in allowed} - available - needed
    if found.injected:
        unused.discard("Bash")  # Claude Code runs these before the agent starts
    if "Bash" in available:
        unused -= {"Grep", "Glob"}  # the agent searches through Bash
    return missing, sorted(unused)


def skill_problems(skill_dir: Path, agents_dir: Path) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) about the tools one skill needs."""
    skill_file = skill_dir / "SKILL.md"
    found = _skill_instructions(skill_dir)
    allowed = tool_entries(frontmatter_field(skill_file, "allowed-tools"))
    errors = _approval_problems(skill_file, found, allowed)

    agent = frontmatter_field(skill_file, "agent")
    agent_file = agents_dir / f"{agent}.md"
    if frontmatter_field(skill_file, "context") != "fork" or not agent_file.is_file():
        return errors, []
    tools = _agent_tools(agent_file)
    if tools is None:
        return errors, []
    missing, unused = _fork_problems(found, allowed, tools)
    errors += [f"needs {tool}, but its agent '{agent}' does not have it" for tool in missing]
    return errors, [
        f"pre-approves {tool}, which its agent '{agent}' does not have - "
        f"drop the entry or choose another agent"
        for tool in unused
    ]
