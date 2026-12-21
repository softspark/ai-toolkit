#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Estimate agents, tokens, minutes and spend of a multi-agent security audit.

Reads the files in scope and prints JSON. Starts no agent, writes no file and
sends nothing over the network.

The estimate has two measured inputs:

1. Scope: the bytes of every text file in scope, at 0.44 tokens per byte (the
   rate `scripts/pack_codebase.py` uses, measured on Claude Code tool output).
2. Usage of earlier agents: what recorded agents spent for the text they read.
   The default is BUNDLED_RUN below. `--earlier-run DIR` measures the agents of
   a real run instead; DIR is the `subagents` directory of a Claude Code
   session (`<config dir>/projects/<project>/<session>/subagents`).

The range covers how much each agent reads. Low: the readers share the scope and
every file is read once. High: every reader reads the whole scope. No agent
costs less than the smallest recorded agent.

Usage:
    audit_estimate.py [PATH ...] [--stages 1r,4r,1r,1,1]
                      [--rates INPUT,CACHE_WRITE,CACHE_READ,OUTPUT]
                      [--earlier-run DIR]

--stages lists the stages in order; agents inside one stage run in parallel, and
`r` marks agents that read the source. The default is `/workflow security-audit`.
--rates takes USD per million tokens for the most expensive model in the plan.
Without it the spend is null (unknown), never zero.

Exit codes: 0 estimate printed, 2 bad arguments or no readable file in scope.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import astuple, dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

TOKENS_PER_BYTE = 0.44
DEFAULT_STAGES = "1r,4r,1r,1,1"
SKIPPED_DIRS = frozenset({".git", "node_modules", "vendor", ".venv", "__pycache__"})
# Read by the dependency scanner, not by the agents.
LOCKFILES = frozenset({
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "composer.lock", "Cargo.lock",
    "go.sum", "Gemfile.lock", "pubspec.lock", "poetry.lock", "uv.lock", "Pipfile.lock",
})


@dataclass(frozen=True, slots=True)
class AgentUsage:
    """What one recorded agent read and spent. Token counts, and wall-clock minutes."""

    read: float
    new_input: float  # uncached input + cache writes
    cache_read: float
    output: float
    minutes: float


# Measured 2026-12-21 with measure_run() on the subagents of Claude Code sessions
# on one machine: every agent that ran on Opus 5.5 or Sonnet 5.5. They did code,
# research and fact-check work, not security audits, so a real audit recorded with
# --earlier-run is the better basis as soon as one exists. No Opus 5.6 agent is
# recorded. Its prices equal those of 5.5, but an effort level gives a different
# amount of thinking, so its usage is unknown until measured:
# https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6
BUNDLED_RUN: tuple[AgentUsage, ...] = (
    AgentUsage(49_513, 124_749, 4_435_555, 55_641, 29.3),
    AgentUsage(8_792, 54_441, 101_422, 22_257, 2.6),
    AgentUsage(8_639, 51_179, 327_552, 5_040, 1.3),
    AgentUsage(10_058, 52_001, 324_141, 3_217, 1.7),
    AgentUsage(14_969, 58_610, 449_660, 5_669, 1.8),
    AgentUsage(19_757, 63_880, 669_225, 8_083, 2.6),
    AgentUsage(15_620, 69_513, 689_353, 7_978, 2.9),
    AgentUsage(42_908, 92_665, 1_018_752, 7_273, 1.6),
    AgentUsage(36_235, 93_730, 1_812_922, 12_880, 2.5),
    AgentUsage(117_450, 155_531, 2_899_208, 21_114, 3.6),
    AgentUsage(92_729, 126_793, 4_673_643, 20_325, 4.0),
)
BUNDLED_BASIS = ("11 recorded Opus 5.5 and Sonnet 5.5 agents, 2026-12-21, "
                 "none of them an audit and none on Opus 5.6")


@dataclass(frozen=True, slots=True)
class Stage:
    agents: int
    reads_source: bool


def parse_stages(value: str) -> list[Stage]:
    stages = []
    for part in value.split(","):
        match = re.fullmatch(r"([1-9]\d?)(r?)", part.strip())
        if not match:
            raise argparse.ArgumentTypeError(f"invalid stage {part!r}; expected e.g. {DEFAULT_STAGES}")
        stages.append(Stage(int(match[1]), bool(match[2])))
    if not any(stage.reads_source for stage in stages):
        raise argparse.ArgumentTypeError("at least one stage must read the source (suffix r)")
    return stages


def parse_rates(value: str) -> tuple[float, float, float, float]:
    try:
        rates = [float(part) for part in value.split(",")]
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"rates must be numbers: {value!r}") from error
    if len(rates) != 4 or any(not math.isfinite(rate) or rate < 0 for rate in rates):
        raise argparse.ArgumentTypeError(
            "expected INPUT,CACHE_WRITE,CACHE_READ,OUTPUT in USD per million tokens")
    return rates[0], rates[1], rates[2], rates[3]


def scope_files(root: Path) -> list[Path]:
    """Files under root: tracked and untracked-but-not-ignored in Git, else a walk."""
    if root.is_file():
        return [root]
    listed = subprocess.run(
        ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        capture_output=True, check=False)
    if listed.returncode == 0:
        return [root / os.fsdecode(name) for name in listed.stdout.split(b"\0") if name]
    found = []
    for directory, names, files in os.walk(root):
        names[:] = [name for name in names if name not in SKIPPED_DIRS]
        found += [Path(directory) / name for name in files]
    return found


def measure_scope(roots: list[Path]) -> dict[str, int]:
    files = size = skipped = 0
    for path in {file for root in roots for file in scope_files(root.resolve())}:
        if path.is_symlink() or not path.is_file():
            continue
        try:
            body = path.read_bytes()
        except OSError:
            skipped += 1
            continue
        if path.name in LOCKFILES or b"\0" in body[:8192]:
            skipped += 1
            continue
        files += 1
        size += len(body)
    return {"files": files, "bytes": size, "tokens": round(size * TOKENS_PER_BYTE),
            "skipped_binary_lock_or_unreadable": skipped}


def _records(path: Path) -> list[dict[str, Any]]:
    records = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue  # the last line of a transcript can be cut off
        if isinstance(record, dict):
            records.append(record)
    return records


def measure_agent(path: Path) -> AgentUsage | None:
    """Usage of one agent transcript, or None when it holds no model request."""
    requests: dict[str, tuple[int, int, int]] = {}
    times: list[datetime] = []
    read_bytes = 0
    for record in _records(path):
        if isinstance(record.get("timestamp"), str):
            times.append(datetime.fromisoformat(record["timestamp"].replace("Z", "+00:00")))
        message = record.get("message")
        if not isinstance(message, dict):
            continue
        usage = message.get("usage")
        if record.get("type") == "assistant" and isinstance(usage, dict):
            if message.get("model") == "<synthetic>":
                continue
            # One line per content block repeats the usage of its request, and
            # the output count is partial until the last of them.
            key = str(record.get("requestId") or message.get("id"))
            requests[key] = (
                usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0),
                usage.get("cache_read_input_tokens", 0),
                max(usage.get("output_tokens", 0), requests.get(key, (0, 0, 0))[2]),
            )
        content = message.get("content")
        if record.get("type") == "user" and isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    result = block.get("content")
                    text = result if isinstance(result, str) else json.dumps(result)
                    read_bytes += len(text.encode("utf-8"))
    if not requests:
        return None
    return AgentUsage(
        read=round(read_bytes * TOKENS_PER_BYTE),
        new_input=sum(request[0] for request in requests.values()),
        cache_read=sum(request[1] for request in requests.values()),
        output=sum(request[2] for request in requests.values()),
        minutes=round((max(times) - min(times)).total_seconds() / 60, 1) if times else 0.0,
    )


def measure_run(directory: Path) -> tuple[AgentUsage, ...]:
    measured = (measure_agent(path) for path in sorted(directory.glob("*.jsonl")))
    return tuple(usage for usage in measured if usage is not None)


def agent_usage(read: float, run: tuple[AgentUsage, ...]) -> AgentUsage:
    """Usage of an agent that reads `read` tokens, at the rates of the recorded run."""
    totals = [sum(column) for column in zip(*map(astuple, run))]
    floors = [min(column) for column in zip(*map(astuple, run))]
    scaled = [max(floor, total / totals[0] * read)
              for total, floor in zip(totals[1:], floors[1:])]
    return AgentUsage(read, *scaled)


def estimate(scope_tokens: int, stages: list[Stage], run: tuple[AgentUsage, ...],
             rates: tuple[float, float, float, float] | None, *, share: bool) -> dict[str, Any]:
    readers = sum(stage.agents for stage in stages if stage.reads_source)
    per_reader = scope_tokens / readers if share else scope_tokens
    new_input = cache_read = output = minutes = 0.0
    for stage in stages:
        usage = agent_usage(per_reader if stage.reads_source else 0, run)
        new_input += usage.new_input * stage.agents
        cache_read += usage.cache_read * stage.agents
        output += usage.output * stage.agents
        minutes += usage.minutes  # agents of one stage run in parallel
    spend = None
    if rates is not None:
        # New input is priced at the dearer of plain input and cache write.
        spend = round((new_input * max(rates[0], rates[1]) + cache_read * rates[2]
                       + output * rates[3]) / 1_000_000, 2)
    return {"tokens_read_per_reader": round(per_reader), "new_input_tokens": round(new_input),
            "cache_read_tokens": round(cache_read), "output_tokens": round(output),
            "minutes": math.ceil(minutes), "usd": spend}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", type=Path, default=[Path(".")], metavar="PATH")
    parser.add_argument("--stages", type=parse_stages, default=parse_stages(DEFAULT_STAGES))
    parser.add_argument("--rates", type=parse_rates)
    parser.add_argument("--earlier-run", type=Path, metavar="DIR")
    return parser.parse_args(argv)


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    missing = [str(path) for path in args.paths if not path.exists()]
    if missing:
        print(f"path not found: {', '.join(missing)}", file=sys.stderr)
        return 2
    run, basis = BUNDLED_RUN, BUNDLED_BASIS
    if args.earlier_run is not None:
        run = measure_run(args.earlier_run)
        if not sum(usage.read for usage in run):
            print(f"no agent that read anything in {args.earlier_run}", file=sys.stderr)
            return 2
        basis = f"{len(run)} agents recorded in {args.earlier_run}"
    scope = measure_scope(args.paths)
    if not scope["files"]:
        print("no readable text file in scope", file=sys.stderr)
        return 2

    low, high = (estimate(scope["tokens"], args.stages, run, args.rates, share=share)
                 for share in (True, False))
    notes = ["Low: the readers share the scope. High: every reader reads all of it."]
    largest = max(usage.read for usage in run)
    if high["tokens_read_per_reader"] > largest:
        notes.append(
            f"The high end extrapolates: no recorded agent read more than {largest:,.0f} tokens. "
            "Offer a narrower scope or one audit per component.")
    if args.rates is None:
        notes.append("Spend is unknown: pass --rates with the current prices.")
    else:
        notes.append("Every agent is priced at the given rates; cheaper models in the plan cost less.")
    json.dump({
        "scope": scope,
        "agents": sum(stage.agents for stage in args.stages),
        "low": low,
        "high": high,
        "basis": {"scope": f"{TOKENS_PER_BYTE} tokens per byte of the files in scope",
                  "usage": basis,
                  "recorded_run": {
                      "agents": len(run),
                      "new_input_tokens": round(sum(usage.new_input for usage in run)),
                      "cache_read_tokens": round(sum(usage.cache_read for usage in run)),
                      "output_tokens": round(sum(usage.output for usage in run)),
                  }},
        "notes": notes,
    }, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
