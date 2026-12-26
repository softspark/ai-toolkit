# Does a prompt still start the right skill?

Compares the skill descriptions of two Git refs. `prompts.json` has, for each shortened skill, two prompts that should
start it and one that should not; the ten prompts of `../paid-ads/triggers.json` run too. The last results are in
[results-2026-12-26.md](results-2026-12-26.md).

```bash
export SKILL_ROUTING_EVAL_DIR=$(mktemp -d)   # outside the repository
./run.py arm old v6.10.0
./run.py arm new HEAD                        # for uncommitted text: "$(git stash create)"
./run.py run old 6
./run.py run new 6 brand-voice explain       # only these skills; without names, all of them
./run.py report old new
```

A session sees all skills of its arm as project skills, with the listing budget the installer sets, and no user settings,
rules or MCP servers. A prompt counts as a hit when the model calls the expected skill within three turns. A hook blocks
the call itself, so no skill runs. Nothing here runs in `npm test`.

Each session is paid: about $0.05 with Sonnet 5.6, so a full comparison with six repetitions costs about $45.

**Every repetition needs its own folder**, and the script makes one. The folder path is part of the prompt and shifts
close decisions: two folders with the same skills scored 8/20 and 20/20. A comparison with one folder per arm measures the
folder.
