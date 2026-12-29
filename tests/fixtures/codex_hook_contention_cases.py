# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""Both config layers under contention, with the pairing helper exactly as installed.

Past its limits the helper gives up and both hooks run. These cases reach each limit
on purpose instead of by machine load, and assert only what must hold on any machine.
"""
from __future__ import annotations

import concurrent.futures
import fcntl
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import time
from unittest import mock

root, toolkit = map(Path, sys.argv[1:])
sys.path.insert(0, str(toolkit / "scripts"))
from generate_codex_hooks import generate  # noqa: E402

PROMPT = "Investigate the failing test"
STOP_HOOK = "codex-stop-search-check.sh"
START_HOOK = "subagent-start.sh"

home, project = root / "home", root / "project"
home.mkdir()
project.mkdir()
generate(home, global_install=True, codex_home=home / ".codex")
generate(project, global_install=False)
environment = {
    **os.environ, "HOME": str(home), "USERPROFILE": str(home),
    "CODEX_HOME": str(home / ".codex"), "TOOLKIT_HOOK_PROFILE": "standard",
    "AI_TOOLKIT_DISABLED_HOOKS": "", "AI_TOOLKIT_SEARCH_FIRST": "strict",
}
assets = [home / ".codex/ai-toolkit-hooks", project / ".codex/hooks"]
state = home / ".softspark/ai-toolkit/state"
records = state / "codex-hook-dedup"


def payload(event: str, session: str, turn: str) -> dict[str, str]:
    data = {"session_id": session, "turn_id": turn, "hook_event_name": event}
    if event == "SubagentStart":
        data |= {"agent_id": "agent", "agent_type": "reviewer"}
    return data


def run_both(name: str, data: dict[str, str]) -> list[str]:
    """Run the hook from both layers at once; return the outputs that say something."""
    def invoke(directory: Path) -> str:
        return subprocess.run(["bash", str(directory / name)], input=json.dumps(data),
                              env=environment, text=True, capture_output=True, check=True).stdout

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        return [output for output in pool.map(invoke, assets) if output.strip()]


def existing_record(name: str, event: str, session: str) -> Path:
    """The record both layers share. A slow machine may need more than one call to get it."""
    known = set(records.glob("*.json"))
    for attempt in range(100):
        run_both(name, payload(event, session, f"warm-up-{attempt}"))
        created = set(records.glob("*.json")) - known
        if created:
            assert len(created) == 1, created
            return created.pop()
    raise AssertionError("the pairing helper never wrote a record")


def assert_one_block(session: str, turn: str) -> None:
    (state / f"search-required-{session}.flag").write_text(f"0\n{PROMPT}\n")
    outputs = run_both(STOP_HOOK, payload("Stop", session, turn))
    assert len(outputs) == 1 and PROMPT in json.loads(outputs[0])["reason"], outputs


# The lock limit: while another process holds the record, no hook waits for it for
# ever and none is dropped. Two search checks that both run still ask only once.
with existing_record(START_HOOK, "SubagentStart", "locked").open() as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    assert len(run_both(START_HOOK, payload("SubagentStart", "locked", "turn"))) == 2
with existing_record(STOP_HOOK, "Stop", "locked").open() as held:
    fcntl.flock(held, fcntl.LOCK_EX)
    for attempt in range(5):
        assert_one_block("locked", f"turn-{attempt}")

# The time limit: a clock that jumps past it at every reading stands for a stalled
# machine. Neither copy may then be reported as a duplicate (exit 0).
clock = iter(range(1_000_000))
for directory in assets:
    script = directory / START_HOOK
    helper = directory / "_codex-hook-dedup.py"
    data = io.StringIO(json.dumps(payload("SubagentStart", "slow", "turn")))
    with (mock.patch.dict(os.environ, environment), mock.patch.object(sys, "stdin", data),
          mock.patch.object(sys, "argv", [str(helper), str(script)]),
          mock.patch.object(time, "monotonic", lambda: next(clock))):
        try:
            runpy.run_path(str(helper), run_name="__main__")
        except SystemExit as result:
            assert result.code == 1, result.code

# Real contention: many turns end at once. Whether a pair is matched or gives up
# depends on the machine; one reminder with its prompt per turn does not.
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as turns:
    list(turns.map(lambda index: assert_one_block(f"busy-{index}", "turn"), range(24)))
assert not list(state.glob("search-required-*")), "a flag was left behind"
