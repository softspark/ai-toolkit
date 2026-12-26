---
name: debug
description: "Systematic debugging via logs, health checks, hypothesis-driven investigation. Triggers: debug, error, trace root cause, fix bug, reproduce symptom, investigation."
user-invocable: true
effort: xhigh
argument-hint: "[symptom]"
agent: debugger
context: fork
allowed-tools: Bash, Read, Edit, Grep
---

# Debug Helper

$ARGUMENTS

Systematic debugging for application issues.

## Project context

- Recent logs: !`docker compose logs --tail 20 2>/dev/null || tail -20 logs/*.log 2>/dev/null || echo "no-logs-found"`

## Automated Error Parsing

Pipe error output through the error parser for structured diagnosis:

```bash
# Pipe from failing command
your_command 2>&1 | python3 ${CLAUDE_SKILL_DIR}/scripts/error-parser.py

# Or from a log file
cat /var/log/app/error.log | python3 ${CLAUDE_SKILL_DIR}/scripts/error-parser.py
```

The script outputs JSON with:
- **language**: detected language (python/node/go/php)
- **error_type**: extracted error class (e.g., ModuleNotFoundError)
- **message**: the error message text
- **category**: classification (import, reference, type, connection, timeout, memory, permission, syntax)
- **stack_frames**: parsed file/line/function from the stack trace
- **files_to_check**: unique files from the trace, ordered by relevance
- **common_causes**: likely root causes for this error category

Use the parsed output to focus investigation on the right files and hypotheses.

---

## Methodology — The Iron Law

```
NO FIXES WITHOUT ROOT CAUSE INVESTIGATION FIRST
```

Random fixes waste time and create new bugs. Quick patches mask underlying issues. Complete each phase before proceeding to the next.

### Phase 1 — Root Cause Investigation
Start at the entry point the user actually used. Record one command, its fixture
and environment, what should happen, and the observation that identifies this
symptom. A failing exit code alone can mean the setup failed. For example, a CLI
test for truncated output should compare the expected last record with stdout.
Keep the original command and input when reducing the case. Each reduction must
still show the same symptom. Use synthetic data or redact logs before sharing.

For an intermittent failure, choose a bounded number of trials and record
failures / attempts, with the seed, concurrency or timing when relevant. If the
original environment is unavailable, record the exact observation still needed
and identify which evidence came from the reporter.

Check recent code, dependency and configuration changes. For a multi-service
failure, trace the same input across boundaries to find where results diverge.

### Phase 2 — Pattern Analysis
Find similar working code in the same codebase. Compare against references **completely**, not skimming. List every difference, however small.

### Phase 3 — Hypothesis & Testing
List 3–5 hypotheses ranked by likelihood before testing any; one hypothesis anchors you on the first plausible idea. Each states a prediction: "if X is the cause, changing Y makes the symptom go away". A hypothesis without a prediction is a guess — sharpen it or drop it. Show the ranked list to the user, then keep going without waiting for a reply. Test the top one minimally — smallest possible change, one variable at a time. Verify before continuing — if it didn't work, move to the next. Don't stack fixes on top of fixes.

Tag every temporary log line with one unique prefix (for example `[DBG-7f3a]`) so that a single grep finds them all; remove them before reporting done.

### Phase 4 — Implementation
Turn the failing case into a regression test and fix its cause. If no test seam
reaches the real call chain, do not write a shallow test that passes anyway:
report the missing seam as a finding (route it to `/architecture-audit`). Rerun both the
regression test and the original command with its original fixture. Report the
observed result before and after. For an intermittent case repeat the same
trial budget and conditions; a run with zero failures measures that sample.
If the original scenario remains unverified, say which check passed and which
still needs to run.

### "5 Whys" — depth gate
Ask "Why?" at least 5 times to find the real issue. Stop at the first plausible answer = symptom fixing. Example: crash → null pointer → user object null → API 404 → invalid user ID → **frontend allowed negative IDs** (root cause).

### Architecture escalation (3+ failed fixes)
If three hypotheses failed and each fix reveals new shared state in different places, the architecture is wrong, not your hypothesis. STOP. Discuss with user before more attempts.

---

## Debugging Workflow

### 1. Check Logs

```bash
# Application logs (auto-detect environment)
# Docker:
docker compose logs --tail 100 {service} 2>&1 | grep -i error

# Bare metal / systemd:
journalctl -u {service} --since "1 hour ago" | grep -i error

# Log files:
tail -100 logs/app.log | grep -i error
```

### 2. Check Service Health

```bash
# Docker environment
docker compose ps

# Process check
ps aux | grep -E "(node|python|java|php)" | grep -v grep

# HTTP health endpoints
curl -sf http://localhost:{port}/health
```

### 3. Interactive Debug

```bash
# Python
python3 -c "import module; print(module.function('test'))"

# Node.js
node -e "const m = require('./module'); console.log(m.fn('test'))"

# PHP
php -r "require 'vendor/autoload.php'; echo MyClass::method('test');"
```

### 4. Database Checks

```bash
# PostgreSQL
psql -U postgres -c "SELECT version();"

# MySQL
mysql -e "SELECT VERSION();"

# Redis
redis-cli ping && redis-cli info memory

# MongoDB
mongosh --eval "db.runCommand({ping:1})"
```

## Common Debug Scenarios

### API Returns 500
```bash
# Check server logs for stack traces
grep -A5 "Traceback\|Error\|Exception" logs/app.log
```

### Slow Performance
```bash
# Resource usage
top -bn1 | head -20     # CPU/memory
iostat -x 1 3            # Disk I/O
ss -tlnp                 # Open connections
```

### Connection Issues
```bash
# Test connectivity
curl -I http://localhost:{port}
nc -zv {host} {port}
```

## Parallel Hypothesis Debugging (Agent Teams)

For complex bugs (open >1h, unclear root cause), competing hypotheses suit a team. This skill runs as a subagent, which cannot create a team. Return this prompt to the caller, filled in, with the reason:

```
Create an agent team to debug this issue:
Keep each teammate's configured model and effort unless the user selected an override.
- Teammate 1 (debugger): "Investigate if [bug] is caused by [hypothesis A: database issue].
  Check logs, connection pools, timeouts, query performance."
- Teammate 2 (debugger): "Investigate if [bug] is caused by [hypothesis B: race condition].
  Look for async issues, locking, concurrency, shared state."
- Teammate 3 (debugger): "Investigate if [bug] is caused by [hypothesis C: configuration drift].
  Compare env vars, config files, recent changes, dependency versions."
Have each test its own theory and try to disprove the others.
Report the cause the evidence supports and what speaks against it. Agreement is not evidence.
```

## Common Rationalizations

| Excuse | Why It's Wrong |
|--------|----------------|
| "It works on my machine" | Environment differences are the #1 cause of production bugs — reproduce in prod-like env |
| "It must be a library bug" | 95% of the time it's your code — exhaust local hypotheses first |
| "I'll just add more logging and wait" | Passive debugging wastes hours — form a hypothesis and test it actively |
| "The error message says X, so it must be X" | Error messages often describe symptoms, not root causes — trace the full chain |
| "It only happens sometimes, probably a fluke" | Intermittent bugs are race conditions or state leaks — they get worse, not better |

## Debug Checklist

- [ ] Identified error/symptom
- [ ] Checked relevant logs
- [ ] Verified service health
- [ ] Recorded the original command or user action, fixture and symptom
- [ ] Listed 3–5 ranked hypotheses, each with a falsifiable prediction
- [ ] Temporary log lines removed (grep for the debug prefix returns nothing)
- [ ] Reran the original scenario and the regression test; recorded failures / attempts for intermittent cases

## Rules

- **MUST** form a testable hypothesis before changing code
- **NEVER** apply fixes without first reproducing the symptom
- **CRITICAL**: trace from symptom to root cause — do not stop at the first plausible explanation
- For intermittent cases, preserve a deterministic reproduction when one is available and report the measured failure counts.
- **MUST** finish collecting evidence (logs, health, recent diff, error-parser output) before forming the hypothesis — an investigation that halts at the first error found reports what the user already saw and misses the one they did not

## Gotchas

- `docker compose logs` with no `--since` shows logs from **the current container lifecycle plus anything buffered**. After a restart you may read stale logs that look like the current error. Always filter: `docker compose logs --since 5m`.
- `tail -f` stops emitting after a log rotation unless you pass `-F` (GNU) or `--follow=name` — the file descriptor points at the renamed inode. On rotated logs, always use `-F`.
- `curl -f <url>` exits non-zero on 4xx/5xx but discards the response body — you lose the exact error. Debug with `curl -s -o /tmp/body -w 'HTTP %{http_code}\n'` and then inspect `/tmp/body`.
- Stack traces from uvicorn/gunicorn/WSGI show framework frames first; the first few frames are almost always irrelevant. Scroll past framework internals and find the first frame inside your own package.
- A 500 with "Internal Server Error" and no body usually means the error happened before the logger was initialized — check service start-up logs, not request logs.

## When NOT to Use

- For triaging an unreported bug without a known symptom — use `/triage-issue` instead
- For writing a fix once the cause is already known — use `/fix`
- For performance-specific investigation — use `/performance-profiling` or `/analyze --type=complexity`
- For a live production incident — use `/workflow incident-response` (coordinated response)

## Related Skills
- Bug fixed? → `/review` to verify the fix quality
- Need a regression test? → `/tdd` to write it test-first
- Performance issue? → `/analyze --type=complexity` for hotspot analysis
- Incident in production? → `/workflow incident-response` for full response

## Sources
Ranked falsifiable hypotheses, tagged debug logs and the missing-seam finding
adapt [mattpocock/skills](https://github.com/mattpocock/skills)
`diagnosing-bugs` (MIT; notice in `NOTICE`).
