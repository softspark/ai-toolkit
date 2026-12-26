#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Compare which skill a prompt starts under the skill descriptions of two Git refs.

  run.py arm NAME REF        take the skills of a Git ref
  run.py run NAME REPS [SKILL...]  every prompt REPS times, each repetition in a new folder; adds to earlier runs
  run.py report NAME NAME    hits per skill, old arm first

Work files go to $SKILL_ROUTING_EVAL_DIR. Sessions cost money; see README.md.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORK = Path(os.environ.get("SKILL_ROUTING_EVAL_DIR", "/nonexistent"))
MODEL = os.environ.get("SKILL_ROUTING_EVAL_MODEL", "claude-sonnet-5-6")
WORKERS = 10
# The routing decision is the Skill call itself. Blocking it keeps forked skills from starting paid subagents.
SETTINGS = {
    "skillListingBudgetFraction": 0.02,
    "hooks": {"PreToolUse": [{"matcher": "Skill", "hooks": [
        {"type": "command", "command": "echo 'Skills are paused. Answer in one sentence.' >&2; exit 2"}]}]},
}


def prompts() -> list[dict[str, Any]]:
    """The prompts of prompts.json, plus the ones the paid-ads evaluation already had."""
    rows = []
    for skill, spec in json.loads((HERE / "prompts.json").read_text(encoding="utf-8")).items():
        rows += [{"skill": skill, "say": say, "load": True} for say in spec["yes"]]
        rows.append({"skill": skill, "say": spec["no"], "load": False})
    existing = json.loads((HERE.parent / "paid-ads/triggers.json").read_text(encoding="utf-8"))
    return rows + [{"skill": "paid-ads", "set": "paid-ads/triggers.json", **row} for row in existing]


def arm(name: str, ref: str) -> None:
    project = WORK / "arms" / name
    skills = project / ".claude/skills"
    skills.mkdir(parents=True)
    archive = subprocess.run(["git", "archive", ref, "app/skills"], cwd=REPO, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "--strip-components=2", "-C", str(skills)], input=archive, check=True)
    (project / ".claude/settings.json").write_text(json.dumps(SETTINGS), encoding="utf-8")
    print(f"{name}: {ref}, {len(list(skills.glob('*/SKILL.md')))} skills")


def ask(project: Path, say: str) -> dict[str, Any]:
    done = subprocess.run(
        ["claude", "-p", say, "--model", MODEL, "--output-format", "stream-json", "--verbose", "--max-turns", "3",
         "--setting-sources", "project", "--strict-mcp-config", "--max-budget-usd", "1", "--tools", "Read,Glob,Grep,Skill"],
        cwd=project, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    final = next((e for e in events if e.get("type") == "result"), None)
    if final is None or final.get("api_error_status"):
        raise SystemExit(f"no result: {done.stdout[-400:]} {done.stderr[-400:]}")
    used = [block["input"].get("skill", "") for event in events if event.get("type") == "assistant"
            for block in event["message"]["content"] if block.get("type") == "tool_use" and block["name"] == "Skill"]
    return {"used": used, "cost": final.get("total_cost_usd", 0)}


def new_folder(name: str) -> Path:
    # The path is part of the prompt and shifts close decisions: two folders with the same skills scored 8/20 and
    # 20/20. So every repetition gets its own, and the random name does not give the arm away.
    folder = WORK / "work" / uuid.uuid4().hex[:8]
    shutil.copytree(WORK / "arms" / name, folder)
    return folder


def run(name: str, reps: int, only: list[str]) -> None:
    rows = [row for row in prompts() if not only or row["skill"] in only]
    jobs = [(folder, row) for folder in [new_folder(name) for _ in range(reps)] for row in rows]
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda job: {**job[1], **ask(job[0], job[1]["say"])}, jobs))
    saved = WORK / f"{name}.json"
    earlier = json.loads(saved.read_text(encoding="utf-8")) if saved.is_file() else []
    saved.write_text(json.dumps(earlier + results, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{name}: {len(results)} sessions, ${sum(r['cost'] for r in results):.2f}")


def report(names: list[str]) -> None:
    arms = [json.loads((WORK / f"{name}.json").read_text(encoding="utf-8")) for name in names]
    groups = list(dict.fromkeys((r["skill"], r.get("set", ""), r["load"]) for r in arms[0]))
    totals: dict[tuple[bool, int], list[int]] = {}
    print("| Skill | Prompts | " + " | ".join(names) + " |\n|---|---|" + "---|" * len(names))
    for skill, source, load in groups:
        cells = []
        for index, rows in enumerate(arms):
            hits = [(r["skill"] in r["used"]) == load for r in rows
                    if (r["skill"], r.get("set", ""), r["load"]) == (skill, source, load)]
            cells.append(f"{sum(hits)}/{len(hits)}")
            total = totals.setdefault((load, index), [0, 0])
            total[0] += sum(hits)
            total[1] += len(hits)
        print(f"| {skill} | {'should start' if load else 'should not'} {source} | " + " | ".join(cells) + " |")
    for load in (True, False):
        print("total", "should start" if load else "should not", [totals[(load, i)] for i in range(len(arms))])


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if "SKILL_ROUTING_EVAL_DIR" not in os.environ:
        print("set SKILL_ROUTING_EVAL_DIR to an empty folder outside the repository", file=sys.stderr)
        return 2
    if args[0] == "arm" and len(args) == 3:
        arm(args[1], args[2])
    elif args[0] == "run" and len(args) >= 3 and args[2].isdigit():
        run(args[1], int(args[2]), args[3:])
    elif args[0] == "report" and len(args) >= 2:
        report(args[1:])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
