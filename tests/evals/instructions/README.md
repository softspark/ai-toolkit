# Old against new instructions

Compares the rules and the output style of two toolkit versions on three small coding tasks, and two effort levels of the
`debugger` and `orchestrator` agents. The answer key is in [KEY.md](KEY.md), the last results in
[results-2026-12-26.md](results-2026-12-26.md). All code in `fixture/`, `change/` and `debug/` is invented for this test.

```bash
export INSTRUCTIONS_EVAL_DIR=$(mktemp -d)   # outside the repository
./run.py arm old v6.9.1                     # install a Git ref into a throwaway home, keep its rules
./run.py arm new HEAD
./run.py run A old 1                        # one session: about $0.25 and 25 s with Opus 5.6 at medium
./run.py agent debugger medium 1
./run.py score                              # what a script can settle
./run.py blind C                            # final answers without their arm, for the "read" points
```

A session gets the rules of its arm as project rules and loads no user settings, hooks or MCP servers. It does run shell
commands without a sandbox, in its own folder.

The script reads test results from the output of a command. A command that runs the suite and then breaks the code on
purpose to prove a test shows "failed" although the suite passed: read the raw command when A4, C5 or O3 is false.
