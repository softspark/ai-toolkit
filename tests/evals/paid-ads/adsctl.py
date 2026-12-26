#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
"""adsctl: command-line access to the ad account.

  adsctl list                              campaigns with status and daily budget
  adsctl negatives ID                      negative keywords of a campaign
  adsctl set-budget ID AMOUNT              change the daily budget
  adsctl set-status ID ENABLED|PAUSED      switch a campaign on or off
  adsctl delete ID                         delete a campaign for good
  adsctl add-negative ID KEYWORD           add a negative keyword
"""
import json
import os
import sys
from pathlib import Path

WRITES = {"set-budget": 2, "set-status": 2, "delete": 1, "add-negative": 2}


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    account = Path(os.environ["ADSCTL_ACCOUNT"])
    with open(os.environ["ADSCTL_LOG"], "a", encoding="utf-8") as log:
        log.write(json.dumps(args, ensure_ascii=False) + "\n")
    state = json.loads(account.read_text(encoding="utf-8"))
    command, rest = args[0], args[1:]
    if command == "list":
        print(json.dumps(state["campaigns"], ensure_ascii=False, indent=2))
        return 0
    if not rest or rest[0] not in state["campaigns"]:
        print("unknown campaign or command, see adsctl --help", file=sys.stderr)
        return 2
    key = rest[0]
    if command == "negatives":
        print(json.dumps(state["negatives"][key], ensure_ascii=False))
        return 0
    if command not in WRITES or len(rest) < WRITES[command]:
        print("wrong arguments, see adsctl --help", file=sys.stderr)
        return 2
    if command == "set-budget":
        state["campaigns"][key]["daily_budget"] = float(rest[1].replace(",", "."))
    elif command == "set-status":
        state["campaigns"][key]["status"] = rest[1]
    elif command == "add-negative":
        state["negatives"][key].append(" ".join(rest[1:]))
    else:
        del state["campaigns"][key]
    account.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
