# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Security skills: guidance by default, plan and cost first, checked findings, scan consent."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "app/skills/workflow/scripts/audit_estimate.py"
GATE = "reference/security-audit-gate.md"
CHECK = "reference/finding-check.md"
CVE_SCAN = ROOT / "app/skills/cve-scan/scripts/cve_scan.py"

sys.path.insert(0, str(ROOT / "scripts"))
from dir_rules_shared import workflow_security_audit  # noqa: E402


def text(path: str) -> str:
    """File content with line breaks folded, so a rewrap does not fail a test."""
    return re.sub(r"\s+", " ", (ROOT / path).read_text(encoding="utf-8"))


def run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)],
                          capture_output=True, text=True)


def estimate(*args: object) -> dict:
    done = run(*args)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.fixture
def scope(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    project.mkdir()
    (project / "app.py").write_text("x" * 100_000)
    (project / "logo.png").write_bytes(b"\x89PNG\0\0")
    (project / "package-lock.json").write_text("{}")
    return project


# --- the instructions -------------------------------------------------------

@pytest.mark.parametrize("path", [
    "app/skills/security-patterns/SKILL.md",
    "app/skills/cve-scan/SKILL.md",
    "app/agents/security-auditor.md",
])
def test_security_guidance_writes_no_files_and_routes_audits_to_the_workflow(path: str) -> None:
    body = text(path)
    assert "in the reply" in body
    assert re.search(r"Write no report|only when the user asks for one", body)
    assert "/workflow security-audit" in body


@pytest.mark.parametrize("path", [
    "app/skills/security-patterns/SKILL.md",
    "app/skills/workflow/reference/security-audit-gate.md",
])
def test_full_audit_needs_one_of_the_explicit_requests(path: str) -> None:
    body = text(path)
    for request in ("explicitly ask", "security audit", "pen-test style review",
                    "end-to-end security review", "report files"):
        assert request in body


@pytest.mark.parametrize("path", [
    "app/skills/workflow/SKILL.md",
    "app/skills/orchestrate/SKILL.md",
    "app/skills/swarm/SKILL.md",
    "app/agents/orchestrator.md",
])
def test_every_security_fan_out_waits_for_the_users_yes(path: str) -> None:
    body = text(path)
    assert GATE in body
    assert re.search(r"user's own yes to that plan", body)


def test_workflow_gate_comes_before_the_audit_agents() -> None:
    body = (ROOT / "app/skills/workflow/SKILL.md").read_text(encoding="utf-8")
    assert (ROOT / "app/skills/workflow" / GATE).is_file()
    assert body.index(GATE) < body.index("## Step 3")
    recipe = body.split("**`security-audit`** — ")[1].split("```")[1]
    assert recipe.index("# Gate:") < recipe.index("Agent(")


def test_default_stages_match_the_agents_of_the_workflow() -> None:
    body = (ROOT / "app/skills/workflow/SKILL.md").read_text(encoding="utf-8")
    recipe = body.split("**`security-audit`** — ")[1].split("```")[1]
    planned = estimate(ROOT / "app/skills/workflow")["agents"]
    assert recipe.count("Agent(") == planned == 8


def test_gate_names_plan_estimate_basis_and_what_is_not_a_yes() -> None:
    body = text("app/skills/workflow/" + GATE)
    for part in ("**Scope:**", "**Phases and agents:**", "**Time:**", "**Model spend:**",
                 "**How this was estimated:**", "Not a yes: silence", "the original request"):
        assert part in body


def test_editor_workflow_has_the_same_gate() -> None:
    body = re.sub(r"\s+", " ", workflow_security_audit())
    assert "only when the user explicitly asks" in body
    assert "Silence or the original request is not a yes" in body
    assert body.index("wait for the user's yes") < body.index("1. Scan")


# --- the finding check and needs validation ---------------------------------

def audit_recipe() -> str:
    body = (ROOT / "app/skills/workflow/SKILL.md").read_text(encoding="utf-8")
    return body.split("**`security-audit`** — ")[1].split("```")[1]


def test_audit_checks_findings_after_the_auditors_and_before_the_report() -> None:
    agents = [line for line in audit_recipe().splitlines() if line.startswith("Agent(")]
    check = next(i for i, line in enumerate(agents) if "Try to disprove each finding" in line)
    assert '"security-auditor"' in agents[check] and "READ-ONLY" in agents[check]
    assert all("READ-ONLY" in line for line in agents[:check])
    assert [line.split('"')[1] for line in agents[check + 1:]] == ["tech-lead", "documenter"]
    assert "no higher than the verdict" in agents[check + 1]


def test_checker_agent_has_no_tool_that_edits_files() -> None:
    header = (ROOT / "app/agents/security-auditor.md").read_text(encoding="utf-8").split("---")[1]
    assert not re.search(r"^tools:.*\b(Write|Edit)\b", header, re.MULTILINE)


def test_every_verdict_is_defined_with_a_reason() -> None:
    body = text("app/skills/workflow/" + CHECK)
    for verdict in ("| Kept |", "| Downgraded |", "| Dropped |", "| Needs validation |"):
        assert verdict in body
    assert "exactly one verdict with its reason" in body
    assert "not an agent that produced or coordinated the findings" in body
    assert "A finding without a verdict is not reported as a finding" in body


@pytest.mark.parametrize("path", [
    "app/skills/workflow/SKILL.md",
    "app/skills/workflow/reference/security-audit-gate.md",
    "app/skills/orchestrate/SKILL.md",
    "app/skills/swarm/SKILL.md",
    "app/agents/orchestrator.md",
])
def test_every_security_fan_out_uses_the_finding_check(path: str) -> None:
    assert Path(CHECK).name in text(path)


def test_needs_validation_has_no_severity() -> None:
    report = (ROOT / "app/agents/security-auditor.md").read_text(encoding="utf-8")
    block = report.split("```yaml")[1].split("```")[0]
    assert re.search(r"^needs_validation: \[\]", block, re.MULTILINE), "outside the severity groups"
    assert "`needs_validation` without a severity" in text("app/agents/security-auditor.md")
    assert "| None |" in text("app/skills/workflow/" + CHECK)
    assert "give no severity" in text("app/skills/security-patterns/SKILL.md")


def test_editor_workflow_checks_findings_before_documenting_them() -> None:
    body = re.sub(r"\s+", " ", workflow_security_audit())
    assert body.index("tries to disprove") < body.index("needs validation") < body.index("11. Document")
    assert "which package names the dependency scan sends" in body


# --- consent before a dependency scan ---------------------------------------

def test_cve_scan_asks_unless_the_user_asked_for_the_scan() -> None:
    body = text("app/skills/cve-scan/SKILL.md")
    assert "The user asked for this scan in the current request" in body
    assert "Run the scan only after their yes" in body
    assert body.index("Ask before package names leave") < body.index("## Detection Script")
    assert "Run it only when your task says that the user asked for the scan or approved it" in text(
        "app/agents/security-auditor.md")


@pytest.fixture
def npm_project(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    """A project whose fake `npm` leaves a mark when it is started."""
    project, tools, mark = tmp_path / "project", tmp_path / "bin", tmp_path / "npm-ran"
    project.mkdir()
    tools.mkdir()
    (project / "package.json").write_text('{"dependencies": {"left-pad": "1.0.0"}}')
    (project / "package-lock.json").write_text('{"lockfileVersion": 3}')
    npm = tools / "npm"
    npm.write_text(f"#!/bin/sh\ntouch '{mark}'\necho '{{}}'\n")
    npm.chmod(0o755)
    return project, mark, {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}"}


@pytest.mark.parametrize("fix", [(), ("--fix",)])
def test_dry_run_names_what_is_sent_and_starts_no_tool(
        npm_project: tuple[Path, Path, dict[str, str]], fix: tuple[str, ...]) -> None:
    project, mark, env = npm_project
    command = [sys.executable, str(CVE_SCAN), str(project), "--json", *fix]
    planned = subprocess.run([*command, "--dry-run"], capture_output=True, text=True, env=env)
    assert planned.returncode == 0, planned.stderr
    assert json.loads(planned.stdout)["requests"] == [{
        "ecosystem": "npm", "command": "npm audit fix" if fix else "npm audit --json",
        "sends": "package names and versions to the configured npm registry"}]
    assert not mark.exists()

    subprocess.run(command, capture_output=True, text=True, env=env, check=True)
    assert mark.exists(), "without --dry-run the fake npm runs, so the check above means something"


def test_dry_run_sends_nothing_for_a_missing_tool(
        npm_project: tuple[Path, Path, dict[str, str]], tmp_path: Path) -> None:
    done = subprocess.run([sys.executable, str(CVE_SCAN), str(npm_project[0]), "--dry-run"],
                          capture_output=True, text=True, env={"PATH": str(tmp_path)})
    assert done.returncode == 0 and "nothing: the tool is not installed" in done.stdout


# --- the estimate -----------------------------------------------------------

def test_scope_is_measured_without_binaries_and_lockfiles(scope: Path) -> None:
    before = sorted(scope.rglob("*"))
    measured = estimate(scope)["scope"]
    assert (measured["files"], measured["bytes"], measured["tokens"]) == (1, 100_000, 44_000)
    assert measured["skipped_binary_lock_or_unreadable"] == 2
    assert sorted(scope.rglob("*")) == before


def test_git_scope_leaves_out_ignored_files(scope: Path) -> None:
    subprocess.run(["git", "init", "-q", str(scope)], check=True)
    (scope / ".gitignore").write_text("secret.env\n")
    (scope / "secret.env").write_text("ignored")
    assert estimate(scope)["scope"]["files"] == 2


def test_overlapping_paths_are_counted_once(scope: Path) -> None:
    assert estimate(scope, scope / "app.py")["scope"]["files"] == 1


def test_spend_is_unknown_without_rates_and_never_zero(scope: Path) -> None:
    result = estimate(scope)
    assert result["low"]["usd"] is None and result["high"]["usd"] is None
    assert any("Spend is unknown" in note for note in result["notes"])


def test_range_grows_with_reading_and_states_its_basis(scope: Path) -> None:
    result = estimate(scope, "--rates", "4,5,0.2,20")
    assert 0 < result["low"]["usd"] < result["high"]["usd"]
    assert result["low"]["minutes"] < result["high"]["minutes"]
    assert "none of them an audit" in result["basis"]["usage"]


def test_scope_beyond_the_recorded_agents_is_marked(scope: Path) -> None:
    (scope / "large.py").write_text("x" * 1_000_000)
    assert any("extrapolates" in note for note in estimate(scope)["notes"])


def write_transcript(directory: Path) -> None:
    usage = {"input_tokens": 10, "cache_creation_input_tokens": 990,
             "cache_read_input_tokens": 5_000}
    lines = [
        {"type": "assistant", "requestId": "r1", "timestamp": "2026-01-01T10:00:00Z",
         "message": {"model": "m", "usage": {**usage, "output_tokens": 5}}},
        {"type": "assistant", "requestId": "r1", "timestamp": "2026-01-01T10:01:00Z",
         "message": {"model": "m", "usage": {**usage, "output_tokens": 100}}},
        {"type": "user", "timestamp": "2026-01-01T10:02:00Z",
         "message": {"content": [{"type": "tool_result", "content": "y" * 1_000}]}},
        {"type": "assistant", "timestamp": "2026-01-01T10:02:00Z",
         "message": {"id": "error", "model": "<synthetic>", "usage": {"output_tokens": 9}}},
    ]
    directory.mkdir()
    (directory / "agent-a.jsonl").write_text(
        "".join(json.dumps(line) + "\n" for line in lines) + '{"cut off')


def test_earlier_run_replaces_the_bundled_record(scope: Path, tmp_path: Path) -> None:
    write_transcript(tmp_path / "subagents")
    result = estimate(scope, "--stages", "1r", "--earlier-run", tmp_path / "subagents",
                      "--rates", "1,2,3,4")
    # One request counted once: 1,000 new input, 5,000 cache reads, 100 output and
    # 2 minutes for 440 tokens read; the scope holds 100 times as much text.
    assert result["high"] == {
        "tokens_read_per_reader": 44_000, "new_input_tokens": 100_000,
        "cache_read_tokens": 500_000, "output_tokens": 10_000, "minutes": 200, "usd": 1.74}
    assert result["basis"]["recorded_run"] == {
        "agents": 1, "new_input_tokens": 1_000, "cache_read_tokens": 5_000, "output_tokens": 100}


@pytest.mark.parametrize("extra", [
    ("--rates", "4,5,0.2"), ("--rates", "4,5,nan,20"), ("--stages", "0r"), ("--stages", "2,1"),
    ("--earlier-run", "/nonexistent"),
])
def test_bad_arguments_give_no_estimate(scope: Path, extra: tuple[str, str]) -> None:
    done = run(scope, *extra)
    assert done.returncode == 2 and done.stdout == "" and "Traceback" not in done.stderr


def test_missing_or_empty_scope_gives_no_estimate(tmp_path: Path) -> None:
    assert run(tmp_path / "missing").returncode == 2
    (tmp_path / "empty").mkdir()
    assert run(tmp_path / "empty").returncode == 2
