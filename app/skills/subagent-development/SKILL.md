---
name: subagent-development
description: "Executes plans via fresh subagents per task with two-stage review (spec → quality). Triggers: subagent execution, execute plan, fresh agent per task, spec compliance review."
user-invocable: true
effort: high
argument-hint: "[plan file or task description]"
allowed-tools: Read, Write, Edit, Grep, Glob, Bash, Agent, TaskCreate, TaskList, TaskUpdate, TaskGet
---

# Subagent Development

$ARGUMENTS

Execute implementation plans by dispatching fresh subagents per task, then running a two-stage review gate: spec compliance first, code quality second. Fresh context per subagent prevents accumulated confusion. Two-stage review catches different failure modes: spec review catches wrong behavior, quality review catches bad structure.

## Usage

```
/subagent-development [plan file or task description]
```

## Why This Works

| Property | Benefit |
|----------|---------|
| Fresh subagent per task | No accumulated context drift or confusion |
| Spec review first | Catches wrong behavior before quality review wastes time on wrong code |
| Quality review second | Catches structural issues after behavior is confirmed correct |
| Sequential tasks | No merge conflicts, each task builds on verified previous work |

## Process Flow

```
Read plan
    |
    v
Extract ordered task list
    |
    v
For each task:
    |
    +---> [1] Dispatch IMPLEMENTER subagent
    |         |
    |         v
    |     Handle status (see Status Protocol)
    |         |
    |         v
    +---> [2] Dispatch SPEC REVIEWER subagent
    |         |
    |         v
    |     APPROVED? --no--> fix issues, re-review
    |         |
    |        yes
    |         |
    |         v
    +---> [3] Dispatch QUALITY REVIEWER subagent
    |         |
    |         v
    |     Critical issues? --yes--> fix, re-review
    |         |
    |         no
    |         v
    |     Mark task complete
    |
    v
Next task (or done)
```

## Step 1 -- Read and Parse Plan

Read the plan file. Extract:

1. **Ordered task list** -- each task with description, acceptance criteria, file scope
2. **Global constraints** -- what must NOT change, architecture rules, shared conventions
3. **Dependencies** -- which tasks depend on which (execute in dependency order)

Present the task list to the user. Wait for approval before proceeding.

Run the project's full test command once before Task 1 and record the failures
that already exist, so they are not blamed on a task later.

Conversation memory does not survive compaction. After each task, append to the
session checkpoint file (Constitution Art. I §5): task id, `BASE..HEAD`, review
verdicts and deferred findings. After a compaction, trust the checkpoint and
`git log` over memory, and never re-dispatch a task the checkpoint marks complete.

## Step 2 -- Execute Tasks Sequentially

<!-- CLAUDE_CODE_ONLY_START -->
Only in Claude Code, apply the `model-routing-patterns` skill when choosing
executors or creating agent definitions. Choose explicitly among native Claude
agents, callable `codex:codex-rescue`, and the audited Antigravity external
harness executor through `antigravity_harness.py`. The external route is not an
Agent teammate. It requires user-approved provider spend, a clean isolated
worktree, disjoint owned paths and the wrapper's verified structured result.
Never call `agy` directly, export credentials, bypass permissions or silently
substitute a model/provider. Preserve explicit choices and verify actual
completion before accepting any delegated result.
<!-- CLAUDE_CODE_ONLY_END -->

For each task in order:

### 2a. Gather Context

Before dispatching the implementer, gather:

- The task base: record `BASE=$(git rev-parse HEAD)`. Every review of this
  task diffs `BASE..HEAD` (the `{BASE_SHA}` in the reviewer prompts); `HEAD~1`
  would drop all but the last commit of a multi-commit task
- Relevant source files the task will read or modify
- Related test files
- Any output/artifacts from previously completed tasks
- Global constraints from the plan

### 2b. Dispatch Implementer

Use the `Agent` tool with the [implementer prompt template](reference/implementer-prompt.md).

Keep the agent's configured model and effort by default. If the user has approved
model routing, select an available, capability-compatible route using this
workload guide; do not infer permission to change tier or spending from task size:

| Task Type | Model | Examples |
|-----------|-------|---------|
| Mechanical | Approved low-latency route | Rename, move, config change, 1-2 files with clear spec |
| Integration | Approved balanced route | Wire up existing components, add endpoint using established patterns |
| Design/Complex | Approved higher-capability route, if evals justify it | New architecture, complex algorithms, cross-cutting concerns |

### 2c. Handle Implementer Status

The implementer reports one of four statuses:

| Status | Handling |
|--------|----------|
| **DONE** | Proceed to spec review |
| **DONE_WITH_CONCERNS** | Read concerns. If they relate to correctness or scope violations, address them before review. If observational only (style preference, future improvement), note them and proceed to spec review |
| **NEEDS_CONTEXT** | Provide the missing context the implementer identified. Re-dispatch with the same task plus the additional context |
| **BLOCKED** | Assess the blocker. Context problem: re-dispatch with better context. Capability problem: use a compatible route only within an approved model/budget policy, otherwise ask. Plan is wrong or ambiguous: escalate to user for clarification |

### 2d. Spec Review (Stage 1)

Use the `Agent` tool with the [spec reviewer prompt template](reference/spec-reviewer-prompt.md).

The spec reviewer checks:

- All requirements from the task are implemented
- Nothing extra was added beyond the spec
- Nothing is missing
- Behavior matches acceptance criteria

If **APPROVED**: proceed to quality review.

If **issues found**: judge them first (see 2f), then fix the valid ones (re-dispatch implementer with specific fix instructions or fix inline if trivial) and re-run spec review. Do not proceed to quality review until spec review passes.

### 2e. Quality Review (Stage 2)

Use the `Agent` tool with the [quality reviewer prompt template](reference/code-quality-reviewer-prompt.md).

The quality reviewer categorizes findings:

| Category | Action |
|----------|--------|
| **Critical** | Must fix before proceeding. Re-dispatch implementer or fix inline |
| **Important** | Should fix. Fix now unless time-boxed, then document for follow-up |
| **Suggestions** | Nice to have. Note for future improvement, do not block progress |

After fixing any Critical issues, re-run quality review to confirm.

### 2f. Judge Findings Before Fixing

A finding is a claim, not an order. Before you dispatch a fix, check each one
against the code and mark it:

- **valid**: goes to the implementer, quoted verbatim
- **wrong**: not fixed; record the code or source that contradicts it
- **deferred**: real, but not needed for this task; goes to the final review

If you cannot show that a finding is wrong, treat it as valid.

### 2g. Mark Task Complete

Record:

- Task ID and description
- Files modified
- Commit SHA (if commits were made)
- Any concerns or suggestions deferred for later

### 2h. Fix Loop Limits

One fix round is one fix dispatch plus one re-review limited to the fix diff.
A task gets at most 2 rounds. The first goes back to the same implementer with
the valid findings quoted verbatim; the second goes to a fresh implementer with
the previous report, on a stronger model only if that route is already approved.

When the loop ends with findings still open, stop dispatching and rule on each:
reviewer wrong, real but deferrable, or real and blocking. Record every ruling
in the report and escalate blocking ones to the user. Never drop a finding
silently, and never tell a reviewer what not to flag.

## Step 2.5 -- Final Branch Review

After the last task, run the project's full test suite once: you integrate the work,
so this run is yours and no implementer's. Then dispatch one reviewer over `$(git merge-base main HEAD)..HEAD`
and hand it the deferred findings, so it can decide which must be fixed before
merge. Send everything it finds to a single fix agent (one wave, not one agent
per finding), then run one re-review limited to that fix and the full suite again,
because the code has changed. List each ruling you
made, and what it costs if it is wrong, under "Decisions made" in the report.

## Step 3 -- Summary Report

After all tasks complete, produce:

```markdown
## Subagent Development Report

### Plan
[Plan file or description]

### Tasks Completed
| # | Task | Files Modified | Status | Notes |
|---|------|---------------|--------|-------|
| 1 | ... | ... | Done | ... |
| 2 | ... | ... | Done | ... |

### Deferred Items
- [Any "Important" or "Suggestion" issues not addressed]

### Decisions made
- [Each ruling on an open finding, and what it costs if it is wrong]

### Verification
- [ ] All tasks implemented
- [ ] All spec reviews passed
- [ ] All quality reviews passed (no Critical issues remaining)
- [ ] Final branch review done; its findings fixed or ruled on
- [ ] Full test suite run; failures listed, pre-existing ones marked
```

## Model Selection Guidance

Before dispatching, check the configured agent model, user choice, client
availability, tool/output capabilities and budget. Keep those settings unless
an override is explicitly approved. An API model ID is not an editor picker
label, and a Claude alias is not a portable identifier for another provider.

For an approved routing experiment, compare representative mechanical,
integration, design and review tasks at fixed acceptance criteria. Review
quality depends on evidence and coverage, not simply the highest-priced model.
Use `model-routing-patterns` and `kb/reference/model-compatibility.md`; do not
select a universally cheapest or most capable model from a static prompt table.

## Review Order Rule

```
Spec compliance review MUST pass BEFORE quality review starts.
```

Rationale: quality-reviewing code that does the wrong thing wastes everyone's time. Confirm the code does what was asked first, then confirm it does it well.

## Red Flags -- STOP Immediately

If you observe any of these, stop and correct course:

- **Skipping reviews**: Every task is reviewed. A small mechanical task (rename, move, config value) may get one review that covers both spec and quality
- **Proceeding with unfixed Critical issues**: Critical means critical. Fix before moving on
- **Dispatching multiple implementers in parallel**: Tasks are sequential. The next implementer needs to see the previous task's completed state
- **Implementer modifying files outside its scope**: Re-dispatch with explicit constraints
- **Review rubber-stamping**: If a reviewer approves in under 10 seconds with no specifics, the review is suspect. Re-dispatch with instructions to be thorough
- **Accumulated context**: If you find yourself passing growing context between tasks, you are doing it wrong. Each subagent gets fresh context relevant to its task only

## Checklist Per Task

```
[ ] Context gathered for this specific task
[ ] Implementer dispatched with correct model
[ ] Implementer status handled per protocol
[ ] Spec review passed (all requirements met, nothing extra, nothing missing)
[ ] Quality review passed (no Critical issues)
[ ] Findings judged before fixing; fix rounds within the limit of 2; rulings recorded
[ ] Task marked complete with file list and notes; checkpoint appended
```

## Sources
The per-task review pipeline, task base recording, fix-loop limit, progress
ledger and final branch review adapt [obra/superpowers](https://github.com/obra/superpowers)
`subagent-driven-development` (MIT; notice in `NOTICE`).
