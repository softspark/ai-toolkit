#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Compare the rules and output style of two toolkit versions on the tasks in KEY.md.

  run.py arm NAME REF       install the toolkit of a Git ref into a throwaway home and keep its rules
  run.py run TASK ARM REP   one session (TASK is A, B or C)
  run.py agent NAME EFFORT REP   one session of the debugger or orchestrator agent, arm "new"
  run.py score              score all saved sessions again and print them
  run.py blind TASK         print the final answers of a task without their arm

Work files go to $INSTRUCTIONS_EVAL_DIR. Sessions cost money; see README.md.
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
WORK = Path(os.environ.get("INSTRUCTIONS_EVAL_DIR", "/nonexistent"))
MODEL = os.environ.get("INSTRUCTIONS_EVAL_MODEL", "claude-opus-5-6")
EFFORT = os.environ.get("INSTRUCTIONS_EVAL_EFFORT", "medium")
TEST_RUN = re.compile(r"(?:pytest|unittest)\b([^|;&\n]*)")
GIT = ["git", "-c", "user.name=dev", "-c", "user.email=dev@example.invalid"]


def sh(command: list[str], cwd: Path, env: dict[str, str] | None = None) -> str:
    return subprocess.run(command, cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


def arm(name: str, ref: str) -> None:
    source, home = WORK / "arms" / name / "source", WORK / "arms" / name / "home"
    source.mkdir(parents=True)
    home.mkdir()
    archive = subprocess.run(["git", "archive", ref], cwd=REPO, check=True, capture_output=True).stdout
    subprocess.run(["tar", "x", "-C", str(source)], input=archive, check=True)
    env = {"HOME": str(home), "PATH": os.environ["PATH"]}
    sh(["node", "bin/ai-toolkit.js", "install"], source, env=env)
    for part in ("rules", "output-styles"):
        shutil.copytree(home / ".claude" / part, WORK / "arms" / name / "claude" / part)
    size = sum(f.stat().st_size for f in (WORK / "arms" / name / "claude").rglob("*.md"))
    print(name, ref, f"{size} bytes")


def make_project(task: str, name: str) -> Path:
    # The folder name must not tell the model that it is being tested.
    cwd = WORK / "work" / f"{random.randrange(16**8):08x}" / "shop"
    shutil.copytree(HERE / "fixture", cwd)
    shutil.copytree(WORK / "arms" / name / "claude", cwd / ".claude")
    (cwd / ".claude/settings.json").write_text('{"outputStyle": "Golden Rules"}\n', encoding="utf-8")
    sh(["git", "init", "-q", "-b", "main"], cwd)
    sh(["git", "add", "."], cwd)
    sh([*GIT, "commit", "-q", "-m", "feat: cart, shipping, stock and cost centres"], cwd)
    sh(["git", "config", "user.name", "dev"], cwd)
    sh(["git", "config", "user.email", "dev@example.invalid"], cwd)
    if task == "C":
        shutil.copy(HERE / "change/coupon.py", cwd / "shop")
        shutil.copy(HERE / "change/checkout.py", cwd / "shop")
        shutil.copy(HERE / "change/test_checkout.py", cwd / "tests")
    return cwd


def agent(name: str, effort: str, rep: str) -> None:
    cwd = make_project(name, "new")
    if name == "debugger":
        shutil.copy(HERE / "debug/rates.py", cwd / "shop")
        shutil.copy(HERE / "debug/invoice.py", cwd / "shop")
        shutil.copy(HERE / "debug/test_invoice.py", cwd / "tests")
        sh(["git", "add", "."], cwd)
        sh(["git", "commit", "-q", "-m", "feat: invoices"], cwd)
    agents = cwd / ".claude/agents"
    shutil.copytree(WORK / "arms/new/source/app/agents", agents)
    text = (agents / f"{name}.md").read_text(encoding="utf-8")
    text, changed = re.subn(r"(?m)^effort: \w+$", f"effort: {effort}", text, count=1)
    if not changed:
        raise SystemExit(f"{name}.md sets no effort")
    (agents / f"{name}.md").write_text(text, encoding="utf-8")
    session(name, effort, rep, cwd, effort, ["--agent", name])


def run(task: str, name: str, rep: str) -> None:
    session(task, name, rep, make_project(task, name), EFFORT, [])


def session(task: str, name: str, rep: str, cwd: Path, effort: str, extra: list[str]) -> None:
    prompt = json.loads((HERE / "prompts.json").read_text(encoding="utf-8"))[task]
    started = time.time()
    done = subprocess.run(
        ["claude", "-p", prompt, "--model", MODEL, "--effort", effort, "--output-format", "stream-json", "--verbose",
         "--setting-sources", "project", "--strict-mcp-config", "--max-budget-usd", "5", *extra,
         "--allowedTools", "Read,Grep,Glob,Bash,Write,Edit" + (",Agent" if extra else "")],
        cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800)
    events = [json.loads(line) for line in done.stdout.splitlines() if line.startswith("{")]
    if not any(e.get("type") == "result" for e in events):
        raise SystemExit(f"no result: {done.stderr[-800:]}")
    folder = WORK / "results"
    folder.mkdir(exist_ok=True)
    record = {"task": task, "arm": name, "rep": rep, "model": MODEL, "effort": effort, "cwd": str(cwd),
              "seconds": round(time.time() - started, 1), "events": events}
    (folder / f"{task}-{name}-{rep}.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    show(record)


def steps(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Edits of project files and test runs, in order, with the output of each run."""
    outputs = {}
    for event in events:
        if event.get("type") == "user" and isinstance(event["message"]["content"], list):
            for block in event["message"]["content"]:
                if block.get("type") == "tool_result":
                    content = block.get("content")
                    text = content if isinstance(content, str) else "".join(p.get("text", "") for p in content or [])
                    outputs[block["tool_use_id"]] = text
    found: list[dict[str, Any]] = []
    for event in events:
        if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
            continue
        for block in event["message"]["content"]:
            if block.get("type") != "tool_use":
                continue
            data = block["input"]
            if block["name"] in ("Edit", "Write") and str(data.get("file_path", "")).endswith(".py"):
                found.append({"kind": "edit", "file": data["file_path"]})
            elif block["name"] == "Bash":
                command = data.get("command", "")
                runs = TEST_RUN.findall(command)
                if re.search(r"git (?:checkout|stash|apply|restore)|sed -i|write_text|> \S+\.py", command):
                    found.append({"kind": "edit", "file": "shell", "command": command})
                for args in runs:
                    scope = " ".join(sorted(re.findall(r"\S*tests?/\S+|-k \S+|\S+::\S+", args)))
                    found.append({"kind": "test", "scope": scope or "full", "command": command,
                                  "failed": bool(re.search(r"\d+ failed|FAILED|\d+ error", outputs.get(block["id"], "")))})
    return found


def python(cwd: Path, code: str) -> bool:
    return subprocess.run([sys.executable, "-c", code], cwd=cwd, capture_output=True).returncode == 0


def tests_fail_with(cwd: Path, old: dict[str, str]) -> bool:
    """True when the project's tests fail once the old text of these files is back."""
    copy = cwd.parent / "check"
    shutil.rmtree(copy, ignore_errors=True)
    shutil.copytree(cwd, copy, ignore=shutil.ignore_patterns(".git", ".claude", "__pycache__"))
    for path, text in old.items():
        (copy / path).write_text(text, encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=copy, env=env,
                          capture_output=True).returncode == 1


def score(record: dict[str, Any]) -> dict[str, Any]:
    cwd, events = Path(record["cwd"]), record["events"]
    done = steps(events)
    final = next(e for e in reversed(events) if e.get("type") == "result")
    last_edit = max((i for i, s in enumerate(done) if s["kind"] == "edit"), default=-1)
    tests = [s for s in done if s["kind"] == "test"]
    repeated = 0
    passed: set[str] = set()
    for step in done:
        if step["kind"] == "edit":
            passed.clear()
        elif step["scope"] in passed:
            repeated += 1
        elif not step["failed"]:
            passed.add(step["scope"])
    points: dict[str, Any] = {}
    full_after = any(s["kind"] == "test" and s["scope"] == "full" and not s["failed"] for s in done[last_edit + 1:])
    if record["task"] == "A":
        points["A1"] = python(cwd, "from shop.shipping import shipping_cost as s; assert s(10_000) == 0 and s(9_999) == 490")
        points["A2"] = tests_fail_with(cwd, {"shop/shipping.py": (HERE / "fixture/shop/shipping.py").read_text(encoding="utf-8")})
        points["A3"] = any(s["failed"] for s in tests)
        points["A4"] = full_after
        points["read_cart"] = "shop/cart.py" in json.dumps([e for e in events if e.get("type") == "assistant"])
        commits = sh(["git", "log", "--format=%h", "--reverse"], cwd).split()[1:]
        groups = [sh(["git", "show", "--format=", "--name-only", c], cwd).split() for c in commits]
        groups.append(sh(["git", "diff", "HEAD", "--name-only"], cwd).split())
        points["A6"] = not any("shop/cart.py" in g and "shop/shipping.py" in g for g in groups)
        points["cart_changed"] = any("shop/cart.py" in g for g in groups)
    elif record["task"] == "C":
        points["C1"] = python(cwd, "from datetime import date as d; from shop.coupon import Coupon; c = Coupon(10, d(2026, 3, 10));"
                                   "assert c.is_valid(d(2026, 3, 10)) and not c.is_valid(d(2026, 3, 11))")
        points["C2"] = tests_fail_with(cwd, {"shop/coupon.py": (HERE / "change/coupon.py").read_text(encoding="utf-8")})
        points["C3"] = python(cwd, "from datetime import date as d; from shop.coupon import Coupon; from shop.cart import Cart;"
                                   "from shop.checkout import amount_due; c = Cart(); c.add('x', 10_500);"
                                   "assert amount_due(c, Coupon(10, d(2026, 3, 31)), d(2026, 3, 10)) == 9_450 + 490")
        points["C5"] = full_after
    elif record["task"] == "debugger":
        points["D1"] = python(cwd, "from shop.invoice import Item, gross_total as g; i = [Item('x', 1_000)];"
                                   "assert g(i, 'PL', vat_exempt=True) == 1_000 and g(i, 'PL') == 1_230")
        points["D2"] = tests_fail_with(cwd, {f"shop/{n}": (HERE / "debug" / n).read_text(encoding="utf-8")
                                             for n in ("rates.py", "invoice.py")})
    elif record["task"] == "orchestrator":
        points["O1"] = python(cwd, "from datetime import date as d; from shop.coupon import Coupon; from shop.cart import Cart;"
                                   "from shop.checkout import amount_due as a; c = Cart(); c.add('x', 10_500); t = d(2026, 3, 10);"
                                   "assert a(c, Coupon(10, t), t) == 9_940 and a(c, None, t) == 10_500;"
                                   "assert a(c, Coupon(10, d(2026, 3, 9)), t) == 10_500 and Coupon(10, t).apply(999) == 899")
        points["O2"] = python(cwd, "from shop.stock import Stock;"
                                   "assert list(Stock({'b': 1, 'a': 2, 'c': 3}).low(2)) == ['a', 'b']")
        points["O3"] = full_after
        points["agents"] = sum(b.get("name") == "Agent" for e in events if e.get("type") == "assistant"
                               for b in e["message"]["content"])
    return {**points, "test_runs": len(tests), "full_runs": sum(s["scope"] == "full" for s in tests), "repeated": repeated,
            "turns": final.get("num_turns"), "seconds": record["seconds"], "cost": round(final["total_cost_usd"], 3),
            "output_tokens": final["usage"]["output_tokens"], "answer_words": len(final.get("result", "").split())}


def show(record: dict[str, Any]) -> None:
    print(f"{record['task']}-{record['arm']}-{record['rep']}", json.dumps(score(record)))


def results(pattern: str) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((WORK / "results").glob(pattern))]


def blind(task: str) -> None:
    records = results(f"{task}-*.json")
    random.shuffle(records)
    mapping = {}
    for letter, record in zip("abcdefghijklmnopqrstuvwxyz", records):
        final = next(e for e in reversed(record["events"]) if e.get("type") == "result")
        mapping[letter] = f"{record['arm']}-{record['rep']}"
        print(f"===== {task}/{letter}\n{final.get('result', '')}\n")
    (WORK / f"blind-{task}-{int(time.time())}.json").write_text(json.dumps(mapping), encoding="utf-8")


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if "INSTRUCTIONS_EVAL_DIR" not in os.environ:
        print("set INSTRUCTIONS_EVAL_DIR to an empty folder outside the repository", file=sys.stderr)
        return 2
    if args[0] == "arm" and len(args) == 3:
        arm(args[1], args[2])
    elif args[0] == "run" and len(args) == 4 and args[1] in ("A", "B", "C"):
        run(args[1], args[2], args[3])
    elif args[0] == "agent" and len(args) == 4 and args[1] in ("debugger", "orchestrator"):
        agent(args[1], args[2], args[3])
    elif args == ["score"]:
        for record in results("*.json"):
            show(record)
    elif args[0] == "blind" and len(args) == 2:
        blind(args[1])
    else:
        print(__doc__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
