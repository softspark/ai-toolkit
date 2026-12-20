#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Negative tests for validate.py — each test injects a specific defect and verifies detection.
# Uses a minimal fixture (~3 agents, ~3 skills) instead of copying the full toolkit.

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"

_build_minimal_fixture() {
    local dir="$1"
    mkdir -p "$dir"/{app/agents,app/skills/sample-skill,app/hooks,app/plugins,kb/reference,benchmarks,scripts}

    # Minimal agents
    for agent in alpha-agent beta-agent gamma-agent; do
        cat > "$dir/app/agents/$agent.md" <<EOF
---
name: $agent
description: Test agent $agent
tools: Read, Write
model: sonnet
---
A test agent.
EOF
    done

    # Minimal skill
    cat > "$dir/app/skills/sample-skill/SKILL.md" <<'EOF'
---
name: sample-skill
description: A sample skill for testing
---
Sample skill content.
EOF

    # Minimal hooks.json
    cat > "$dir/app/hooks.json" <<'EOF'
{
    "hooks": {
        "SessionStart": [
            {
                "_source": "ai-toolkit",
                "matcher": "startup",
                "hooks": [{ "type": "command", "command": "echo ok" }]
            }
        ]
    }
}
EOF

    mkdir -p "$dir/app/rules/common" "$dir/app/rules/python"
    for rule in coding-style testing security performance git-workflow; do
        cat > "$dir/app/rules/common/$rule.md" <<RULE
---
language: common
category: $rule
version: "1.0.0"
---

# Common $rule

Content.
RULE
    done
    for rule in coding-style testing security patterns frameworks; do
        cat > "$dir/app/rules/python/$rule.md" <<RULE
---
language: python
category: $rule
version: "1.0.0"
---

# Python $rule

Content.
RULE
    done

    # All planned assets required by validate.py
    mkdir -p "$dir/app/.claude-plugin"
    echo '{"name":"test","version":"1.0.0","description":"test"}' > "$dir/app/.claude-plugin/plugin.json"
    touch "$dir/scripts/doctor.py"
    touch "$dir/scripts/benchmark_ecosystem.py"
    touch "$dir/scripts/harvest-ecosystem.sh"
    for hook in pre-compact post-tool-use user-prompt-submit subagent-start subagent-stop session-end track-usage; do
        echo "#!/bin/bash" > "$dir/app/hooks/$hook.sh"
    done
    for skill in hook-creator command-creator agent-creator plugin-creator; do
        mkdir -p "$dir/app/skills/$skill"
        cat > "$dir/app/skills/$skill/SKILL.md" <<SKILL
---
name: $skill
description: Test skill $skill
---
Test.
SKILL
    done
    echo '{}' > "$dir/benchmarks/ecosystem-dashboard.json"
    for doc in claude-ecosystem-benchmark-snapshot plugin-pack-conventions; do
        cat > "$dir/kb/reference/$doc.md" <<DOC
---
title: "Test Doc"
category: reference
service: ai-toolkit
tags: [test]
created: "2026-03-30"
last_updated: "2026-03-30"
description: "Test doc."
---
Content.
DOC
    done

    # Copy validate script
    cp "$TOOLKIT_DIR/scripts/validate.py" "$dir/scripts/validate.py"

    # Minimal README
    echo "# Test" > "$dir/README.md"
}

setup() {
    TEST_DIR="$(mktemp -d)"
    _build_minimal_fixture "$TEST_DIR"
}

teardown() {
    rm -rf "$TEST_DIR"
}

# ── Agent field validation ───────────────────────────────────────────────────

@test "validate.py catches agent missing name field" {
    cat > "$TEST_DIR/app/agents/no-name-agent.md" <<'EOF'
---
description: Agent without name
tools: Read, Write
model: sonnet
---
This agent has no name field.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi "missing.*field.*name\|name.*missing"
}

@test "validate.py catches agent missing description field" {
    cat > "$TEST_DIR/app/agents/no-desc-agent.md" <<'EOF'
---
name: no-desc-agent
tools: Read, Write
model: sonnet
---
This agent has no description.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi "missing.*field.*description\|description.*missing"
}

@test "validate.py catches agent missing tools field" {
    cat > "$TEST_DIR/app/agents/no-tools-agent.md" <<'EOF'
---
name: no-tools-agent
description: Agent without tools
model: sonnet
---
Missing tools field.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi "Missing.*field.*tools\|Missing tools"
}

# ── Skill field validation ───────────────────────────────────────────────────

@test "validate.py catches skill missing name in SKILL.md" {
    mkdir -p "$TEST_DIR/app/skills/broken-skill"
    cat > "$TEST_DIR/app/skills/broken-skill/SKILL.md" <<'EOF'
---
description: A broken skill
---
No name field here.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi "Missing name"
}

_skill_with_script() {
    # $1 = skill dir name, $2 = the invocation line to put in the body
    local d="$TEST_DIR/app/skills/$1"
    mkdir -p "$d/scripts"
    printf 'print("hi")\n' > "$d/scripts/tool.py"
    printf -- '---\nname: %s\ndescription: "d"\nscripts:\n  - scripts/tool.py\n---\n\n```bash\n%s\n```\n' "$1" "$2" \
        > "$d/SKILL.md"
}

@test "validate.py catches a skill running its own script by a cwd-relative path" {
    _skill_with_script relpath-skill 'python3 scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "runs its own 'tool.py' via 'scripts/tool.py'"
    echo "$output" | grep -q 'CLAUDE_SKILL_DIR'
}

@test "validate.py catches a skill running its own script by a repo-relative path" {
    _skill_with_script repopath-skill 'python3 app/skills/repopath-skill/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "runs its own 'tool.py'"
}

@test "validate.py catches a .py script run through bash" {
    _skill_with_script badinterp-skill 'bash ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "wrong interpreter for a .py file"
}

@test "validate.py warns on 'python' instead of 'python3'" {
    _skill_with_script py2-skill 'python ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    echo "$output" | grep -q "prefer 'python3'"
    # A warning, not an error: it degrades on some systems rather than always failing.
    run bash -c "python3 '$TOOLKIT_DIR/scripts/validate.py' '$TEST_DIR' | grep -c \"ERROR.*py2-skill\" || true"
    [ "$output" -eq 0 ]
}

@test "validate.py accepts the correct invocation and ignores repo-level scripts" {
    _skill_with_script good-skill 'python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    # A repo-level script the skill does not own must not be flagged.
    printf -- '---\nname: repo-ref-skill\ndescription: "d"\n---\n\n```bash\npython3 scripts/validate.py --strict\n```\n' \
        > "$TEST_DIR/app/skills/repo-ref-skill/SKILL.md" 2>/dev/null \
        || { mkdir -p "$TEST_DIR/app/skills/repo-ref-skill"; printf -- '---\nname: repo-ref-skill\ndescription: "d"\n---\n\n```bash\npython3 scripts/validate.py --strict\n```\n' > "$TEST_DIR/app/skills/repo-ref-skill/SKILL.md"; }
    run bash -c "python3 '$TOOLKIT_DIR/scripts/validate.py' '$TEST_DIR' | grep -c 'runs its own' || true"
    [ "$output" -eq 0 ]
}

# Writes a forked skill with one bundled script, and the agent it forks into.
# $1 agent tools, $2 skill allowed-tools, $3 body line
_forked_skill() {
    mkdir -p "$TEST_DIR/app/skills/forked-skill/scripts"
    printf '#!/usr/bin/env python3\nprint("x")\n' > "$TEST_DIR/app/skills/forked-skill/scripts/tool.py"
    printf -- '---\nname: worker\ndescription: "d"\ntools: %s\nmodel: sonnet\n---\nBody.\n' "$1" \
        > "$TEST_DIR/app/agents/worker.md"
    printf -- '---\nname: forked-skill\ndescription: "d"\nagent: worker\ncontext: fork\nallowed-tools: %s\n---\n\n%s\n' "$2" "$3" \
        > "$TEST_DIR/app/skills/forked-skill/SKILL.md"
}

@test "validate.py catches a skill whose allowed-tools cannot run its bundled script" {
    _skill_with_script noshell-skill 'python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    for allowed in 'Read, Grep' 'Read, Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/other.py *)'; do
        printf -- '---\nname: noshell-skill\ndescription: "d"\nallowed-tools: %s\n---\n\npython3 ${CLAUDE_SKILL_DIR}/scripts/tool.py\n' "$allowed" \
            > "$TEST_DIR/app/skills/noshell-skill/SKILL.md"
        run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
        [ "$status" -ne 0 ]
        echo "$output" | grep -q "skills/noshell-skill/SKILL.md: runs tool.py but allowed-tools has no Bash for it"
    done
}

@test "validate.py accepts Bash, a scoped Bash rule or no allowed-tools for a bundled script" {
    _skill_with_script shell-skill 'python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "has no Bash for it"
    for allowed in 'Read, Bash' 'Read, Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py *)' 'Bash(python3 ${CLAUDE_SKILL_DIR}/scripts/*)'; do
        printf -- '---\nname: shell-skill\ndescription: "d"\nallowed-tools: %s\n---\n\npython3 ${CLAUDE_SKILL_DIR}/scripts/tool.py\n' "$allowed" \
            > "$TEST_DIR/app/skills/shell-skill/SKILL.md"
        run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
        ! echo "$output" | grep -q "has no Bash for it"
    done
}

@test "validate.py catches a forked skill that needs a tool its agent lacks" {
    _forked_skill 'Read, Grep' 'Read, Write, Bash' 'python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "skills/forked-skill/SKILL.md: needs Bash, but it forks into agent 'worker'"
    echo "$output" | grep -q "skills/forked-skill/SKILL.md: needs Write, but it forks into agent 'worker'"
}

@test "validate.py accepts a forked skill whose agent covers its tools" {
    # Bash in the agent covers Grep and Glob.
    _forked_skill 'Read, Bash' 'Read, Grep, Glob, Bash' 'python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "forks into agent"
    # An injected command runs before the agent starts, so the agent needs no shell.
    _forked_skill 'Read' 'Read, Bash' '!`python3 ${CLAUDE_SKILL_DIR}/scripts/tool.py`'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "forks into agent"
}

@test "validate.py catches an agent told to call KB tools it does not have" {
    _kb_agent() {
        printf -- '---\nname: kb-agent\ndescription: "d"\ntools: %s\nmodel: sonnet\n---\nsmart_query("topic")\n' "$1" \
            > "$TEST_DIR/app/agents/kb-agent.md"
    }
    _kb_agent 'Read'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "agent/kb-agent.md: tells the agent to call smart_query()"
    _kb_agent 'Read, mcp__rag-mcp__*'
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "agent/kb-agent.md"
}

@test "validate.py catches a skill body over the 20000-byte budget" {
    mkdir -p "$TEST_DIR/app/skills/fat-skill"
    {
        printf -- '---\nname: fat-skill\ndescription: "A skill whose body blew the budget"\n---\n'
        # 300 x 87 bytes = 26100, comfortably over the 20000 error threshold.
        for _ in $(seq 1 300); do
            printf 'filler prose line that carries no information whatsoever and only exists to add bytes.\n'
        done
    } > "$TEST_DIR/app/skills/fat-skill/SKILL.md"

    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "skills/fat-skill/SKILL.md: body is"
    echo "$output" | grep -q "limit 20000"
}

@test "validate.py catches an unquoted skill description containing ': '" {
    mkdir -p "$TEST_DIR/app/skills/colon-skill"
    cat > "$TEST_DIR/app/skills/colon-skill/SKILL.md" <<'EOF'
---
name: colon-skill
description: Contracts (B2B, IT: body leasing) reviewed clause by clause
allowed-tools: Read
---
Body.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "skills/colon-skill/SKILL.md: description is an unquoted scalar containing ': ' or ' #'"
}

@test "validate.py accepts the same description as a '>-' block scalar" {
    mkdir -p "$TEST_DIR/app/skills/block-skill"
    cat > "$TEST_DIR/app/skills/block-skill/SKILL.md" <<'EOF'
---
name: block-skill
description: >-
  Contracts (B2B, IT: body leasing) reviewed clause by clause,
  continued on a second folded line.
allowed-tools: Read
---
Body.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "block-skill/SKILL.md: description"
}

@test "validate.py catches a skill description over the 1024-character limit" {
    mkdir -p "$TEST_DIR/app/skills/verbose-skill"
    {
        printf -- '---\nname: verbose-skill\ndescription: "'
        # 60 x 18 chars = 1080 inside the quotes (YAML keeps quoted whitespace), past the 1024 limit.
        for _ in $(seq 1 60); do printf 'padding sentence. '; done
        printf '"\n---\nBody.\n'
    } > "$TEST_DIR/app/skills/verbose-skill/SKILL.md"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "skills/verbose-skill/SKILL.md: description is 1080 characters"
    echo "$output" | grep -q "limit 1024"
}

@test "validate.py applies the description gate to plugin pack skills" {
    mkdir -p "$TEST_DIR/app/plugins/example-pack/skills/pack-skill"
    cat > "$TEST_DIR/app/plugins/example-pack/plugin.json" <<'EOF'
{
  "name": "example-pack",
  "description": "Pack fixture",
  "version": "1.0.0",
  "domain": "testing",
  "type": "plugin-pack",
  "status": "experimental",
  "requires": {"ai-toolkit": ">=1.0.0"},
  "includes": {"agents": [], "skills": ["pack-skill"], "rules": [], "hooks": []}
}
EOF
    cat > "$TEST_DIR/app/plugins/example-pack/skills/pack-skill/SKILL.md" <<'EOF'
---
name: pack-skill
description: Pack skill with a trap: colon inside
---
Body.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/plugins/example-pack/skills/pack-skill/SKILL.md: description is an unquoted scalar"
}

@test "validate.py warns rather than errors between the warn and error budget" {
    mkdir -p "$TEST_DIR/app/skills/chunky-skill"
    {
        printf -- '---\nname: chunky-skill\ndescription: "A skill just over the warn budget"\n---\n'
        # 215 x 87 bytes = 18705: past the 18000 warn line, short of the 20000 error line.
        for _ in $(seq 1 215); do
            printf 'filler prose line that carries no information whatsoever and only exists to add bytes.\n'
        done
    } > "$TEST_DIR/app/skills/chunky-skill/SKILL.md"

    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    # Assert the wording, not the exit code: the shared fixture carries unrelated
    # defects, so a global exit status would not isolate this check.
    echo "$output" | grep -q "skills/chunky-skill/SKILL.md: body is 18705 bytes (budget 18000)"
    run bash -c "python3 '$TOOLKIT_DIR/scripts/validate.py' '$TEST_DIR' | grep 'chunky-skill' | grep -c 'limit 20000' || true"
    [ "$output" -eq 0 ]
}

@test "validate.py catches missing depends-on reference" {
    mkdir -p "$TEST_DIR/app/skills/dep-test"
    cat > "$TEST_DIR/app/skills/dep-test/SKILL.md" <<'EOF'
---
name: dep-test
description: "Skill with broken dependency"
depends-on: nonexistent-skill
---
This skill depends on something that does not exist.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "depends-on 'nonexistent-skill' not found"
}

# ── Hook validation ──────────────────────────────────────────────────────────

@test "validate.py catches unsupported hook event name" {
    python3 -c "
import json
with open('$TEST_DIR/app/hooks.json') as f:
    data = json.load(f)
data['hooks']['BogusEvent'] = [{'_source': 'ai-toolkit', 'matcher': '', 'hooks': [{'type': 'command', 'command': 'echo test'}]}]
with open('$TEST_DIR/app/hooks.json', 'w') as f:
    json.dump(data, f, indent=4)
"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Unknown hook event.*BogusEvent"
}

@test "validate.py catches unsupported hook handler type" {
    python3 -c "
import json
with open('$TEST_DIR/app/hooks.json') as f:
    data = json.load(f)
data['hooks']['Stop'] = [{'_source': 'ai-toolkit', 'matcher': '', 'hooks': [{'type': 'bogus', 'command': 'echo test'}]}]
with open('$TEST_DIR/app/hooks.json', 'w') as f:
    json.dump(data, f, indent=4)
"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Unsupported hook handler type.*bogus"
}

@test "validate.py catches prompt hook on SessionStart" {
    python3 -c "
import json
with open('$TEST_DIR/app/hooks.json') as f:
    data = json.load(f)
data['hooks']['SessionStart'] = [{'_source': 'ai-toolkit', 'matcher': 'startup', 'hooks': [{'type': 'prompt', 'prompt': 'Check startup'}]}]
with open('$TEST_DIR/app/hooks.json', 'w') as f:
    json.dump(data, f, indent=4)
"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Hook type 'prompt' is not supported for event SessionStart"
}

# ── Rule validation ─────────────────────────────────────────────────────────

@test "validate.py catches rule language/category mismatch" {
    cat > "$TEST_DIR/app/rules/python/testing.md" <<'EOF'
---
language: javascript
category: testing
version: "1.0.0"
---

# Broken rule
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/python/testing.md language 'javascript' does not match directory 'python'"
}

@test "validate.py catches missing required rule category" {
    rm -f "$TEST_DIR/app/rules/python/security.md"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/python missing required rule category: security"
}

@test "validate.py catches an unknown rule profile and profiles on a per-language rule" {
    mkdir -p "$TEST_DIR/app/rules/common"
    cat > "$TEST_DIR/app/rules/common/git-team.md" <<'EOF'
---
language: common
category: git-team
version: "1.0.0"
profiles:
  - "team"
---

# Unknown profile
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/common/git-team.md - unknown profile 'team' (valid: full, minimal, standard, strict)"

    cat > "$TEST_DIR/app/rules/python/testing.md" <<'EOF'
---
language: python
category: testing
version: "1.0.0"
profiles:
  - "strict"
---

# Language rules ship as skills; no profile applies
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/python/testing.md - profiles is only meaningful for common rules"
}

@test "validate.py catches inline or unquoted rule paths scope" {
    cat > "$TEST_DIR/app/rules/python/testing.md" <<'EOF'
---
language: python
category: testing
version: "1.0.0"
paths: ["**/tests/**"]
---

# Inline list is not what the installer reads
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/python/testing.md - paths must be a block list, not inline"

    cat > "$TEST_DIR/app/rules/python/testing.md" <<'EOF'
---
language: python
category: testing
version: "1.0.0"
paths:
  - **/tests/**
---

# Unquoted glob
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "app/rules/python/testing.md - paths entry must be a double-quoted glob"
}

# ── Planned assets ───────────────────────────────────────────────────────────

@test "validate.py catches missing planned assets" {
    rm -f "$TEST_DIR/kb/reference/claude-ecosystem-benchmark-snapshot.md"
    rm -f "$TEST_DIR/benchmarks/ecosystem-dashboard.json"
    rm -f "$TEST_DIR/app/hooks/post-tool-use.sh"
    rm -f "$TEST_DIR/app/hooks/session-end.sh"
    mkdir -p "$TEST_DIR/kb/reference" "$TEST_DIR/benchmarks"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Missing or empty"
}

# ── Plugin validation ────────────────────────────────────────────────────────

@test "validate.py catches invalid plugin manifest JSON" {
    mkdir -p "$TEST_DIR/app/.claude-plugin"
    printf '{ invalid json\n' > "$TEST_DIR/app/.claude-plugin/plugin.json"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Invalid plugin manifest JSON"
}

@test "validate.py catches invalid plugin pack manifest JSON" {
    mkdir -p "$TEST_DIR/app/plugins/example-pack"
    printf '{ invalid json\n' > "$TEST_DIR/app/plugins/example-pack/plugin.json"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Invalid plugin pack manifest"
}

# ── KB document validation ───────────────────────────────────────────────────

@test "validate.py catches KB document with missing frontmatter" {
    mkdir -p "$TEST_DIR/kb/reference"
    printf 'No frontmatter here.\nJust content.\n' > "$TEST_DIR/kb/reference/bad-doc.md"
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Missing YAML frontmatter"
}

@test "validate.py catches KB document with invalid category" {
    mkdir -p "$TEST_DIR/kb/reference"
    cat > "$TEST_DIR/kb/reference/bad-category.md" <<'EOF'
---
title: "Bad Category Doc"
category: invalid-category
service: ai-toolkit
tags: [test]
created: "2026-03-30"
last_updated: "2026-03-30"
description: "Test doc."
---
Content here.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Invalid category"
}

@test "validate.py catches KB document missing required field" {
    mkdir -p "$TEST_DIR/kb/reference"
    cat > "$TEST_DIR/kb/reference/missing-field.md" <<'EOF'
---
title: "Missing Service"
category: reference
tags: [test]
created: "2026-03-30"
last_updated: "2026-03-30"
description: "Test doc."
---
No service field.
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "Missing required field: service"
}

# Writes a planning document with the given status ("" omits the field).
write_plan() {
    local path="$1" status="$2"
    mkdir -p "$(dirname "$path")"
    {
        printf -- '---\ntitle: "Plan"\ncategory: planning\n'
        [ -n "$status" ] && printf 'status: %s\n' "$status"
        printf 'service: ai-toolkit\ntags: [test]\ncreated: "2026-12-07"\n'
        printf 'last_updated: "2026-12-07"\ndescription: "Test plan."\n---\nBody.\n'
    } > "$path"
}

@test "validate.py rejects a completed plan left in kb/planning and names the archive path" {
    write_plan "$TEST_DIR/kb/planning/done-plan.md" completed
    run python3 "$TOOLKIT_DIR/scripts/validate.py" --strict "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "kb/planning/done-plan.md - status 'completed' is finished work; move it to kb/history/completed/done-plan.md"
}

@test "validate.py rejects an archived plan without a finished status" {
    write_plan "$TEST_DIR/kb/history/completed/open-plan.md" in_progress
    write_plan "$TEST_DIR/kb/history/completed/no-status.md" ""
    run python3 "$TOOLKIT_DIR/scripts/validate.py" --strict "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "kb/history/completed/open-plan.md - status 'in_progress' is open work"
    echo "$output" | grep -q "kb/history/completed/no-status.md - missing status"
}

@test "validate.py rejects plans with a missing or unknown status in kb/planning" {
    write_plan "$TEST_DIR/kb/planning/no-status.md" ""
    write_plan "$TEST_DIR/kb/planning/typo.md" planed
    run python3 "$TOOLKIT_DIR/scripts/validate.py" --strict "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "kb/planning/no-status.md - missing status"
    echo "$output" | grep -q "kb/planning/typo.md - invalid status 'planed'"
}

@test "validate.py accepts plans whose status matches their lifecycle directory" {
    write_plan "$TEST_DIR/kb/planning/open.md" in_progress
    write_plan "$TEST_DIR/kb/planning/proposed.md" proposed
    write_plan "$TEST_DIR/kb/history/completed/done.md" completed
    write_plan "$TEST_DIR/kb/history/completed/replaced.md" superseded
    run python3 "$TOOLKIT_DIR/scripts/validate.py" --strict "$TEST_DIR"
    ! echo "$output" | grep -q "status"
}

# ── Editor hooks honesty ───────────────────────────────────────────────────

@test "validate.py catches README Hooks column overclaiming enforcement" {
    # Fixture scripts/ has no generate_*_hooks.py, so only Claude + opencode
    # have hooks. Claiming hook enforcement for Copilot is an overclaim.
    cat > "$TEST_DIR/README.md" <<'EOF'
# Test

| Platform | Config Files | Hooks | Scope |
|----------|-------------|:-----:|-------|
| Claude Code | `~/.claude/` | ✅ | global |
| GitHub Copilot | `.github/copilot-instructions.md` | ✅ | project |
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi "overclaim"
}

@test "validate.py maps Grok hook generator to the combined Cursor platform row" {
    touch "$TEST_DIR/scripts/generate_grok_hooks.py"
    cat > "$TEST_DIR/README.md" <<'EOF'
# Test

| Platform | Config Files | Hooks | Scope |
|----------|-------------|:-----:|-------|
| Claude Code | `~/.claude/` | ✅ | global |
| Cursor / Grok Build | `.cursor/` + `.grok/` | ✅ | project + user |
| opencode | `.opencode/` | ✅ | project + user |
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    ! echo "$output" | grep -q "Hooks column understates enforcement"
    ! echo "$output" | grep -q "Hooks column overclaims enforcement"
}

@test "validate.py rejects duplicate keys in the ecosystem registry" {
    cat > "$TEST_DIR/scripts/ecosystem_tools.json" <<'EOF'
{
  "schema_version": 1,
  "tools": [
    {"id": "gemini-cli", "reviewed_version": "old", "reviewed_version": "new"}
  ]
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/validate.py" "$TEST_DIR"
    [ "$status" -ne 0 ]
    echo "$output" | grep -q "duplicate JSON key: reviewed_version"
}
