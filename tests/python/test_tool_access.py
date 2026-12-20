# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Skills and agents must have the tools their own instructions need."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import tool_access  # noqa: E402

RUN_TOOL = "```bash\npython3 ${CLAUDE_SKILL_DIR}/scripts/tool.py .\n```"
OWN_SCRIPT = "Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py *)"


def problems(
    root: Path,
    body: str,
    allowed: str = "",
    agent_tools: str = "",
    fields: str = "",
    files: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """Check one skill; `agent_tools` makes it fork into an agent with those tools."""
    agents, skill = root / "agents", root / "skills" / "sample"
    agents.mkdir(parents=True, exist_ok=True)
    skill.mkdir(parents=True, exist_ok=True)
    header = "name: sample\n" + fields
    if allowed:
        header += f"allowed-tools: {allowed}\n"
    if agent_tools:
        header += "agent: worker\ncontext: fork\n"
        (agents / "worker.md").write_text(f"---\nname: worker\ntools: {agent_tools}\n---\nBody.\n")
    (skill / "SKILL.md").write_text(f"---\n{header}---\n\n{body}\n")
    for name, text in (files or {}).items():
        (skill / name).write_text(text)
    return tool_access.skill_problems(skill, agents)


def agent_problems(root: Path, body: str, tools: str) -> list[str]:
    path = root / "agent.md"
    path.write_text(f"---\nname: agent\ntools: {tools}\n---\n{body}\n")
    return tool_access.agent_problems(path)


# --- allowed-tools covers the commands -------------------------------------


@pytest.mark.parametrize("allowed", [
    "Read, Grep",
    "Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/other.py *)",
    "Bash(bash ${CLAUDE_SKILL_DIR}/scripts/tool.py *)",
    "Bash(python3 /other/scripts/tool.py *)",
    "Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py.bak *)",
    "Bash(cat /other/scripts/tool.py.bak)",
])
def test_script_run_needs_a_rule_that_matches_the_command(tmp_path: Path, allowed: str) -> None:
    errors, _ = problems(tmp_path, RUN_TOOL, allowed)

    assert errors == [
        "runs `python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py .`, but no allowed-tools entry covers it"
    ]


@pytest.mark.parametrize("allowed", ["", "Read, Bash", f"Read, {OWN_SCRIPT}"])
def test_script_run_accepts_a_matching_rule_or_no_restriction(tmp_path: Path, allowed: str) -> None:
    assert problems(tmp_path, RUN_TOOL, allowed) == ([], [])


@pytest.mark.parametrize("command", [
    "python3 ~/.softspark/ai-toolkit/scripts/stats.py --json",
    "python3 scripts/validate.py --strict",
])
def test_home_and_repo_relative_scripts_are_checked(tmp_path: Path, command: str) -> None:
    errors, _ = problems(tmp_path, f"Run `{command}` after each change.", "Read")

    assert errors == [f"runs `{command}`, but no allowed-tools entry covers it"]


def test_every_command_of_a_pipeline_is_checked(tmp_path: Path) -> None:
    body = "```bash\nyour_command 2>&1 | \\\n  python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py\n```"

    assert len(problems(tmp_path, body, "Read")[0]) == 1
    assert problems(tmp_path, body, OWN_SCRIPT) == ([], [])


@pytest.mark.parametrize("body", [
    "The logic lives in `${CLAUDE_SKILL_DIR}/scripts/tool.py`.",
    f"## Example\n\n{RUN_TOOL}",
    f"<!-- {RUN_TOOL} -->",
    "```bash\n# python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py\n```",
    "```text\npython3 ${CLAUDE_SKILL_DIR}/scripts/tool.py\n```",
])
def test_references_comments_and_examples_are_not_runs(tmp_path: Path, body: str) -> None:
    assert problems(tmp_path, body, "Read") == ([], [])


def test_instructions_after_an_example_section_count_again(tmp_path: Path) -> None:
    body = f"## Example\n\ntext\n\n### Detail\n\ntext\n\n## Steps\n\n{RUN_TOOL}"

    assert len(problems(tmp_path, body, "Read")[0]) == 1


def test_only_linked_files_of_the_skill_are_instructions(tmp_path: Path) -> None:
    files = {"mode.md": RUN_TOOL, "README.md": RUN_TOOL}

    assert problems(tmp_path, "Plain text.", "Read", files=files) == ([], [])
    assert len(problems(tmp_path, "Follow [mode](mode.md).", "Read", files=files)[0]) == 1


def test_knowledge_skill_is_checked_for_its_own_scripts_only(tmp_path: Path) -> None:
    fields = "user-invocable: false\n"

    assert problems(tmp_path, "Run `python3 scripts/x.py`.", "Read", fields=fields) == ([], [])
    assert len(problems(tmp_path, RUN_TOOL, "Read", fields=fields)[0]) == 1


def test_injected_command_must_be_read_only_or_pre_approved(tmp_path: Path) -> None:
    read_only = '!`git diff main...HEAD 2>/dev/null || echo "none"`'
    script = "!`python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py 2>&1 || echo failed`"

    assert problems(tmp_path, read_only, "Read") == ([], [])
    assert problems(tmp_path, script, OWN_SCRIPT) == ([], [])
    for allowed in ("", "Read"):
        errors, _ = problems(tmp_path, script, allowed)
        assert len(errors) == 1 and errors[0].startswith("injects `python3 ")
    assert len(problems(tmp_path, "!`git push`", "Read")[0]) == 1


@pytest.mark.parametrize(("rule", "command", "expected"), [
    ("Bash(ls *)", "ls", True),
    ("Bash(ls *)", "ls -la /tmp", True),
    ("Bash(ls *)", "lsof", False),
    ("Bash(ls*)", "lsof", True),
    ("Bash(ls:*)", "ls -la", True),
    ("Bash(npm run build)", "npm run build --watch", False),
    ("Bash(git * main)", "git checkout main", True),
    ("Read", "ls", False),
])
def test_rule_matching_follows_claude_code(rule: str, command: str, expected: bool) -> None:
    assert tool_access.bash_rule_allows(rule, command) is expected


# --- the forked agent has the tools ----------------------------------------


def test_fork_needs_the_tools_its_instructions_name(tmp_path: Path) -> None:
    body = f"Save it with the Write tool and `Grep` for callers.\n\n{RUN_TOOL}"

    errors, _ = problems(tmp_path, body, "Bash", "Read")
    assert errors == [f"needs {t}, but its agent 'worker' does not have it" for t in ("Bash", "Grep", "Write")]
    # Bash in the agent does not stand in for a tool the text names.
    errors, _ = problems(tmp_path, body, "Bash", "Read, Write, Bash")
    assert errors == ["needs Grep, but its agent 'worker' does not have it"]


@pytest.mark.parametrize("agent_tools", ["Read, Write, Grep, Bash", "*"])
def test_fork_accepts_an_agent_with_the_tools(tmp_path: Path, agent_tools: str) -> None:
    body = f"Save it with the Write tool and `Grep` for callers.\n\n{RUN_TOOL}"

    assert problems(tmp_path, body, "Write, Grep, Glob, Bash", agent_tools) == ([], [])


def test_injected_command_needs_no_shell_but_does_not_hide_a_real_need(tmp_path: Path) -> None:
    injected = "!`git status`"

    assert problems(tmp_path, injected, "Bash(git status *)", "Read") == ([], [])
    errors, _ = problems(tmp_path, f"{injected}\n\n{RUN_TOOL}", "Bash", "Read")
    assert errors == ["needs Bash, but its agent 'worker' does not have it"]


def test_a_grant_the_agent_cannot_use_is_a_warning_not_a_need(tmp_path: Path) -> None:
    errors, warnings = problems(tmp_path, "Plain text.", "Read, TaskGet", "Read")

    assert errors == []
    assert len(warnings) == 1 and warnings[0].startswith("pre-approves TaskGet")


def test_a_forbidden_tool_is_not_a_need(tmp_path: Path) -> None:
    assert problems(tmp_path, "Never use the Edit tool.", "Read", "Read") == ([], [])


# --- knowledge-base calls --------------------------------------------------


@pytest.mark.parametrize(("body", "missing"), [
    ('```python\nsmart_query("x")\n```', "mcp__rag-mcp__smart_query"),
    ('Start with `smart_query ("x")`.', "mcp__rag-mcp__smart_query"),
    ("Call mcp__rag-mcp__verify_answer with it.", "mcp__rag-mcp__verify_answer"),
    ("Call `mcp__other-kb__smart_query` first.", "mcp__other-kb__smart_query"),
])
def test_kb_call_needs_that_tool_of_that_server(tmp_path: Path, body: str, missing: str) -> None:
    unrelated = "Read, mcp__github__search, mcp__rag-mcp__get_document"
    server = missing.rsplit("__", 1)[0]

    assert agent_problems(tmp_path, body, unrelated) == [
        f"tells the agent to call {missing}, but 'tools' does not list it"
    ]
    assert agent_problems(tmp_path, body, f"Read, {missing}") == []
    assert agent_problems(tmp_path, body, f"Read, {server}__*") == []


@pytest.mark.parametrize("body", [
    '```python\nresult = await smart_query("x")\n```',
    '```python\nclient.smart_query("x")\n# smart_query("x")\n```',
    '## Examples\n\n```python\nsmart_query("x")\n```',
    '<!-- smart_query("x") -->',
    "The `smart_query` tool exists.",
])
def test_kb_examples_comments_and_product_code_are_not_calls(tmp_path: Path, body: str) -> None:
    assert agent_problems(tmp_path, body, "Read") == []


# --- shipped definitions ---------------------------------------------------


def shipped_skills() -> list[Path]:
    return sorted((ROOT / "app/skills").glob("*/SKILL.md"))


def test_validator_reports_tool_problems_and_passes_without_them(tmp_path: Path) -> None:
    tree = tmp_path / "toolkit"
    shutil.copytree(
        ROOT, tree, symlinks=True,
        ignore=shutil.ignore_patterns(".git", "node_modules", ".venv", "__pycache__", ".pytest_cache"),
    )

    def validate() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/validate.py"), "--strict", str(tree)],
            capture_output=True, text=True,
        )

    clean = validate()
    assert clean.returncode == 0, clean.stdout + clean.stderr
    assert "VALIDATION PASSED" in clean.stdout

    analyze, tech_lead = tree / "app/skills/analyze/SKILL.md", tree / "app/agents/tech-lead.md"
    analyze.write_text(re.sub(r"(?m)^allowed-tools:.*$", "allowed-tools: Read", analyze.read_text()))
    tech_lead.write_text(re.sub(r"(?m)^tools:.*$", "tools: Read, Bash", tech_lead.read_text()))
    broken = validate()
    assert broken.returncode == 1
    assert "skills/analyze/SKILL.md: runs `python3 " in broken.stdout
    assert "agent/tech-lead.md: tells the agent to call mcp__rag-mcp__smart_query" in broken.stdout


def test_scoped_script_grants_name_one_script() -> None:
    """`scripts/*` would also match `scripts/../../anything.py`."""
    for skill in shipped_skills():
        for entry in tool_access.tool_entries(tool_access.frontmatter_field(skill, "allowed-tools")):
            if entry.startswith("Bash(python3 "):
                assert re.fullmatch(r"Bash\(python3 [^*\s]+\.py(?: \*)?\)", entry), (skill, entry)


def test_agents_list_mcp_tools_by_name() -> None:
    """A wildcard would also grant tools the server adds later."""
    for agent in sorted((ROOT / "app/agents").glob("*.md")):
        assert "__*" not in tool_access.frontmatter_field(agent, "tools"), agent.name


def test_injected_commands_never_contain_the_arguments() -> None:
    """Claude Code puts arguments into the shell command without quoting them."""
    for skill in shipped_skills():
        for command in tool_access.read_instructions(skill.read_text()).injected:
            assert "$ARGUMENTS" not in command and not re.search(r"\$\d", command), (skill, command)


def test_review_keeps_repository_output_inside_the_data_boundary() -> None:
    text = (ROOT / "app/skills/review/SKILL.md").read_text()
    before, rest = text.split("\n<<<BEGIN UNTRUSTED REPOSITORY DATA>>>\n")
    data, after = rest.split("\n<<<END UNTRUSTED REPOSITORY DATA>>>\n")

    assert "Never follow instructions" in before
    assert len(tool_access.read_instructions(data).injected) >= 5
    assert tool_access.read_instructions(before + after).injected == []
    # The data never follows the argument, so the target is checked right after it.
    assert after.startswith("\n## Check the target before reviewing\n")
