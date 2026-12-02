#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Tests for scripts/install.py — optimized: grouped assertions reduce install.py runs

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"

setup() {
    TEST_PROJECT="$(mktemp -d)"
    TMP_HOME="$(mktemp -d)"
    export HOME="$TMP_HOME"
}

teardown() {
    rm -rf "$TEST_PROJECT" "$TMP_HOME"
}

# ── Clean install: all basic structure checks in one install ─────────────────

@test "install.py creates correct directory structure with agents, skills, hooks" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1

    # .claude/ dir
    [ -d "$TEST_PROJECT/.claude" ]

    # Agents: real dir with per-file symlinks
    [ -d "$TEST_PROJECT/.claude/agents" ]
    [ ! -L "$TEST_PROJECT/.claude/agents" ]
    agent_found=0
    for f in "$TEST_PROJECT/.claude/agents"/*.md; do
        [ -L "$f" ] && agent_found=$((agent_found + 1))
    done
    [ "$agent_found" -gt 0 ]

    # Skills: real dir with per-directory symlinks
    [ -d "$TEST_PROJECT/.claude/skills" ]
    [ ! -L "$TEST_PROJECT/.claude/skills" ]
    skill_found=0
    for d in "$TEST_PROJECT/.claude/skills"/*/; do
        [ -d "$d" ] || continue
        link="${d%/}"
        [ -L "$link" ] && skill_found=$((skill_found + 1))
    done
    [ "$skill_found" -gt 0 ]

    # Hooks in settings.json (not hooks.json)
    [ -f "$TEST_PROJECT/.claude/settings.json" ]
    grep -q '"_source".*"ai-toolkit"' "$TEST_PROJECT/.claude/settings.json"
    [ ! -f "$TEST_PROJECT/.claude/hooks.json" ]

    # Constitution is a user-level rule; nothing imports a bare constitution.md
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-constitution.md" ]
    grep -q '^# .*The Constitution' "$TEST_PROJECT/.claude/rules/ai-toolkit-constitution.md"
    ! grep -q '^title:' "$TEST_PROJECT/.claude/rules/ai-toolkit-constitution.md"
    [ ! -e "$TEST_PROJECT/.claude/constitution.md" ]
    # Common rules are user-level too, with their paths scoping
    grep -q '  - "\*\*/tests/\*\*"' "$TEST_PROJECT/.claude/rules/ai-toolkit-testing.md"
    grep -q '  - "\*\*/\*"$' "$TEST_PROJECT/.claude/rules/ai-toolkit-security.md"
    [ ! -f "$TEST_PROJECT/.claude/rules/ai-toolkit-git-team.md" ]
    # ARCHITECTURE injected (not symlinked)
    [ -f "$TEST_PROJECT/.claude/ARCHITECTURE.md" ]
    [ ! -L "$TEST_PROJECT/.claude/ARCHITECTURE.md" ]
    grep -q "<!-- TOOLKIT:architecture START -->" "$TEST_PROJECT/.claude/ARCHITECTURE.md"

    # CLAUDE.md compact global rules index + file-based user rules
    [ -f "$TEST_PROJECT/.claude/CLAUDE.md" ]
    grep -q "<!-- TOOLKIT:global-rules START -->" "$TEST_PROJECT/.claude/CLAUDE.md"
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-quality-gates.md" ]
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-claude-toolkit-rules.md" ]
    grep -q '^# Quality Gates' "$TEST_PROJECT/.claude/rules/ai-toolkit-quality-gates.md"
    ! grep -q '^# Quality Gates' "$TEST_PROJECT/.claude/CLAUDE.md"

    # No legacy commands symlink
    [ ! -L "$TEST_PROJECT/.claude/commands" ]
}

# ── Hook events and scripts: one install, all checks ────────────────────────

@test "install.py installs all hook events and scripts" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    settings="$TEST_PROJECT/.claude/settings.json"

    # Hook events in settings.json
    for event in PreCompact PostToolUse UserPromptSubmit SubagentStart SubagentStop SessionEnd; do
        grep -q "\"$event\"" "$settings" || { echo "MISSING hook event: $event"; return 1; }
    done
    grep -q 'AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json.*user-prompt-submit.sh' "$settings" || {
        echo "UserPromptSubmit hook should run quietly while injecting JSON context"
        return 1
    }

    # Hook scripts installed and executable
    for script in pre-compact.sh post-tool-use.sh user-prompt-submit.sh subagent-start.sh subagent-stop.sh session-end.sh; do
        [ -x "$HOME/.softspark/ai-toolkit/hooks/$script" ] || { echo "MISSING/non-executable: $script"; return 1; }
    done

    # Hook runtime Python scripts deployed alongside (so hooks work without npm-global)
    for runtime in antigravity_harness.py claude_antigravity_capability.py claude_codex_capability.py paths.py session_state.py session_token_stats.py test_cohesion.py version_check.py; do
        [ -f "$HOME/.softspark/ai-toolkit/scripts/$runtime" ] || { echo "MISSING runtime script: $runtime"; return 1; }
    done
    [ ! -f "$HOME/.softspark/ai-toolkit/scripts/claude_usage.py" ]
    [ ! -e "$HOME/.softspark/ai-toolkit/claude-usage" ]
    [ ! -e "$HOME/.softspark/ai-toolkit/codex-usage" ]
    [ -f "$HOME/.softspark/ai-toolkit/hooks/test-cohesion-map.json" ] || {
        echo "MISSING runtime cohesion map"
        return 1
    }
}

# ── Merge behavior: user content preservation ────────────────────────────────

@test "install.py merges hooks with existing user settings" {
    mkdir -p "$TEST_PROJECT/.claude"
    cat > "$TEST_PROJECT/.claude/settings.json" << 'SETTINGS'
{
    "hooks": {
        "PreToolUse": [
            {
                "matcher": "Bash",
                "command": "echo 'my custom hook'",
                "description": "User custom hook"
            }
        ]
    }
}
SETTINGS
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    grep -q "User custom hook" "$TEST_PROJECT/.claude/settings.json"
    grep -q '"_source".*"ai-toolkit"' "$TEST_PROJECT/.claude/settings.json"
}

@test "install.py removes legacy hooks.json symlink and uses settings.json" {
    mkdir -p "$TEST_PROJECT/.claude"
    ln -s "$TOOLKIT_DIR/app/hooks.json" "$TEST_PROJECT/.claude/hooks.json"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.claude/hooks.json" ]
    [ ! -L "$TEST_PROJECT/.claude/hooks.json" ]
    grep -q '"_source".*"ai-toolkit"' "$TEST_PROJECT/.claude/settings.json"
}

@test "install.py moves the toolkit constitution out of constitution.md, keeping user content" {
    mkdir -p "$TEST_PROJECT/.claude"
    printf '%s\n' '# My custom rules' \
        '<!-- TOOLKIT:constitution START -->' '# old toolkit copy' \
        '<!-- TOOLKIT:constitution END -->' > "$TEST_PROJECT/.claude/constitution.md"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    grep -q "My custom rules" "$TEST_PROJECT/.claude/constitution.md"
    ! grep -q "<!-- TOOLKIT:constitution START -->" "$TEST_PROJECT/.claude/constitution.md"
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-constitution.md" ]
}

@test "install.py removes a constitution.md that held only the toolkit copy" {
    mkdir -p "$TEST_PROJECT/.claude"
    printf '%s\n' '<!-- TOOLKIT:constitution START -->' '# old toolkit copy' \
        '<!-- TOOLKIT:constitution END -->' > "$TEST_PROJECT/.claude/constitution.md"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    [ ! -e "$TEST_PROJECT/.claude/constitution.md" ]
}

@test "install --local under a global install: nested projects load each rule once" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" >/dev/null 2>&1
    [ -f "$TMP_HOME/.claude/rules/ai-toolkit-coding-style.md" ]
    mkdir -p "$TEST_PROJECT/child/.claude/rules"
    echo 'x = 1' > "$TEST_PROJECT/child/app.py"
    # Copies a local install wrote before the move, plus a user rule
    echo old > "$TEST_PROJECT/child/.claude/rules/ai-toolkit-security.md"
    echo mine > "$TEST_PROJECT/child/.claude/rules/team.md"
    (cd "$TEST_PROJECT" && python3 "$TOOLKIT_DIR/scripts/install.py" --local --skip-register >/dev/null 2>&1)
    (cd "$TEST_PROJECT/child" && python3 "$TOOLKIT_DIR/scripts/install.py" --local --skip-register >/dev/null 2>&1)

    # Claude Code loads ~/.claude/rules and every parent .claude/rules:
    # no project may carry a toolkit rule or the toolkit constitution
    run find "$TEST_PROJECT" -name 'ai-toolkit-*.md'
    [ -z "$output" ]
    [ ! -e "$TEST_PROJECT/.claude/constitution.md" ]
    [ ! -e "$TEST_PROJECT/child/.claude/constitution.md" ]
    ! grep -q '@.claude/constitution.md' "$TEST_PROJECT/child/CLAUDE.md"
    [ -f "$TEST_PROJECT/child/.claude/rules/team.md" ]
}

@test "install --local drops the constitution heading with its import, and one left orphaned" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" >/dev/null 2>&1
    # Import a blank line below its heading (as older installs wrote it).
    printf '%s\n' '# Real project' '' 'Run make test.' '' '## Project Constitution' '' \
        '@.claude/constitution.md' > "$TEST_PROJECT/CLAUDE.md"
    (cd "$TEST_PROJECT" && python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global --skip-register >/dev/null 2>&1)
    ! grep -q 'constitution' "$TEST_PROJECT/CLAUDE.md"
    ! grep -q 'Project Constitution' "$TEST_PROJECT/CLAUDE.md"
    grep -qx 'Run make test.' "$TEST_PROJECT/CLAUDE.md"

    # Heading already orphaned by an older release.
    printf '%s\n' '# Real project' '' 'Run make test.' '' '## Project Constitution' '' > "$TEST_PROJECT/CLAUDE.md"
    run bash -c "cd '$TEST_PROJECT' && python3 '$TOOLKIT_DIR/scripts/install.py' --local --no-global --skip-register"
    [ "$status" -eq 0 ]
    [[ "$output" == *"Removed: CLAUDE.md heading left from the constitution import"* ]]
    ! grep -q 'Project Constitution' "$TEST_PROJECT/CLAUDE.md"
    grep -qx 'Run make test.' "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local --no-global without a global install keeps the project self-contained" {
    echo 'x = 1' > "$TEST_PROJECT/app.py"
    (cd "$TEST_PROJECT" && python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global --skip-register >/dev/null 2>&1)
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-coding-style.md" ]
    grep -q '<!-- TOOLKIT:constitution START -->' "$TEST_PROJECT/.claude/constitution.md"
    grep -q '^@.claude/constitution.md$' "$TEST_PROJECT/CLAUDE.md"
}

@test "install.py writes the strict-only git-team rule under the strict profile" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" --profile strict >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-git-team.md" ]
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" --profile standard >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.claude/rules/ai-toolkit-git-team.md" ]
}

@test "install.py writes registered global rules as Claude user-level rule files" {
    mkdir -p "$TMP_HOME/.softspark/ai-toolkit/rules" "$TEST_PROJECT/.claude/rules"
    cat > "$TMP_HOME/.softspark/ai-toolkit/rules/team-standards.md" <<'RULE'
# Team Standards

Use the team's current release SOP.
RULE
    echo "# User Rule" > "$TEST_PROJECT/.claude/rules/team-rule.md"
    printf '%s\n' \
        '<!-- TOOLKIT:team-standards START -->' \
        '# Legacy inline rule' \
        '<!-- TOOLKIT:team-standards END -->' \
        > "$TEST_PROJECT/.claude/CLAUDE.md"

    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-registered-team-standards.md" ]
    grep -q '^# Team Standards' "$TEST_PROJECT/.claude/rules/ai-toolkit-registered-team-standards.md"
    [ -f "$TEST_PROJECT/.claude/rules/team-rule.md" ]
    ! grep -q '<!-- TOOLKIT:team-standards START -->' "$TEST_PROJECT/.claude/CLAUDE.md"
    grep -q '<!-- TOOLKIT:global-rules START -->' "$TEST_PROJECT/.claude/CLAUDE.md"
}

@test "install.py --skip rules does not remove existing toolkit rule files" {
    mkdir -p "$TEST_PROJECT/.claude/rules"
    printf '# Existing toolkit rule\n' > "$TEST_PROJECT/.claude/rules/ai-toolkit-quality-gates.md"

    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" --skip rules >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-quality-gates.md" ]
    [ ! -f "$TEST_PROJECT/.claude/CLAUDE.md" ] || ! grep -q '<!-- TOOLKIT:global-rules START -->' "$TEST_PROJECT/.claude/CLAUDE.md"
}

@test "install.py replaces an old constitution.md symlink with the user-level rule" {
    mkdir -p "$TEST_PROJECT/.claude"
    ln -s "$TOOLKIT_DIR/app/constitution.md" "$TEST_PROJECT/.claude/constitution.md"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    [ ! -e "$TEST_PROJECT/.claude/constitution.md" ]
    [ ! -L "$TEST_PROJECT/.claude/constitution.md" ]
    [ -f "$TEST_PROJECT/.claude/rules/ai-toolkit-constitution.md" ]
}

@test "install.py merges with existing agents and skills directories" {
    mkdir -p "$TEST_PROJECT/.claude/agents" "$TEST_PROJECT/.claude/skills/my-custom-skill"
    echo "# My custom agent" > "$TEST_PROJECT/.claude/agents/my-custom.md"
    echo "# My skill" > "$TEST_PROJECT/.claude/skills/my-custom-skill/SKILL.md"

    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1

    # User agent preserved
    [ -f "$TEST_PROJECT/.claude/agents/my-custom.md" ]
    [ ! -L "$TEST_PROJECT/.claude/agents/my-custom.md" ]
    grep -q "My custom agent" "$TEST_PROJECT/.claude/agents/my-custom.md"
    # User skill preserved
    [ -d "$TEST_PROJECT/.claude/skills/my-custom-skill" ]
    [ ! -L "$TEST_PROJECT/.claude/skills/my-custom-skill" ]
    # Toolkit agents also present
    found=0
    for f in "$TEST_PROJECT/.claude/agents"/*.md; do [ -L "$f" ] && found=$((found + 1)); done
    [ "$found" -gt 0 ]
}

@test "install.py skips user agent with same name as toolkit agent" {
    mkdir -p "$TEST_PROJECT/.claude/agents"
    echo "# My custom backend" > "$TEST_PROJECT/.claude/agents/backend-specialist.md"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.claude/agents/backend-specialist.md" ]
    [ ! -L "$TEST_PROJECT/.claude/agents/backend-specialist.md" ]
    grep -q "My custom backend" "$TEST_PROJECT/.claude/agents/backend-specialist.md"
}

@test "install.py upgrades old directory symlink to per-file" {
    mkdir -p "$TEST_PROJECT/.claude"
    ln -s "$TOOLKIT_DIR/app/agents" "$TEST_PROJECT/.claude/agents"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    [ -d "$TEST_PROJECT/.claude/agents" ]
    [ ! -L "$TEST_PROJECT/.claude/agents" ]
    found=0
    for f in "$TEST_PROJECT/.claude/agents"/*.md; do [ -L "$f" ] && found=$((found + 1)); done
    [ "$found" -gt 0 ]
}

@test "install.py sets CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS env var in settings.json" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    grep -q '"CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS"' "$TEST_PROJECT/.claude/settings.json"
    # Verify it's inside an "env" block with value "1"
    python3 -c "
import json, sys
with open('$TEST_PROJECT/.claude/settings.json') as f:
    d = json.load(f)
assert d.get('env', {}).get('CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS') == '1', 'env var not set'
"
}

@test "install.py preserves existing env vars when adding AGENT_TEAMS" {
    mkdir -p "$TEST_PROJECT/.claude"
    cat > "$TEST_PROJECT/.claude/settings.json" << 'SETTINGS'
{
    "env": {
        "MY_CUSTOM_VAR": "hello"
    }
}
SETTINGS
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    python3 -c "
import json
with open('$TEST_PROJECT/.claude/settings.json') as f:
    d = json.load(f)
assert d['env']['MY_CUSTOM_VAR'] == 'hello', 'user env var lost'
assert d['env']['CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS'] == '1', 'toolkit env var not set'
"
}

@test "install.py sets skillListingBudgetFraction default in settings.json" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    python3 -c "
import json
with open('$TEST_PROJECT/.claude/settings.json') as f:
    d = json.load(f)
assert d.get('skillListingBudgetFraction') == 0.02, f'expected 0.02, got {d.get(\"skillListingBudgetFraction\")}'
"
}

@test "install.py preserves user-set skillListingBudgetFraction" {
    mkdir -p "$TEST_PROJECT/.claude"
    cat > "$TEST_PROJECT/.claude/settings.json" << 'SETTINGS'
{
    "skillListingBudgetFraction": 0.05
}
SETTINGS
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    python3 -c "
import json
with open('$TEST_PROJECT/.claude/settings.json') as f:
    d = json.load(f)
assert d['skillListingBudgetFraction'] == 0.05, f'user override lost, got {d[\"skillListingBudgetFraction\"]}'
"
}

@test "install.py is idempotent (re-running is safe)" {
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT" >/dev/null 2>&1
    run python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT"
    [ "$status" -eq 0 ]
}

# ── Local install: all checks in grouped tests ───────────────────────────────

@test "Aider install and local reset preserve project and home model choices" {
    cd "$TEST_PROJECT"
    printf '%s\n' 'model: my-home-model' > "$HOME/.aider.conf.yml"
    run python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors aider --skip-register
    [ "$status" -eq 0 ]
    grep -q '^model: claude-sonnet-5-5$' .aider.conf.yml
    printf '%s\n' '# Aider configuration generated by ai-toolkit' 'model: my-project-model' > expected.yml
    cp expected.yml .aider.conf.yml
    run python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors aider --skip-register
    [ "$status" -eq 0 ]
    cmp expected.yml .aider.conf.yml
    run python3 "$TOOLKIT_DIR/scripts/install.py" --local --reset --editors aider --skip-register
    [ "$status" -eq 0 ]
    cmp expected.yml .aider.conf.yml
    [ "$(cat "$HOME/.aider.conf.yml")" = 'model: my-home-model' ]
}

@test "install --local --no-global creates project configs and constitution" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global) >/dev/null 2>&1
    [ -f "$TEST_PROJECT/CLAUDE.md" ]
    [ -f "$TEST_PROJECT/.claude/settings.local.json" ]
    [ ! -f "$TEST_PROJECT/.claude/hooks.json" ]
    [ -f "$TEST_PROJECT/.claude/constitution.md" ]
    grep -q "<!-- TOOLKIT:constitution START -->" "$TEST_PROJECT/.claude/constitution.md"
    grep -q '^@\.claude/constitution\.md$' "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local removes legacy hooks.json if present" {
    mkdir -p "$TEST_PROJECT/.claude"
    printf '{"hooks":{}}' > "$TEST_PROJECT/.claude/hooks.json"
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local) >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.claude/hooks.json" ]
}

@test "install --local preserves user content in existing constitution.md" {
    mkdir -p "$TEST_PROJECT/.claude"
    echo "# My project safety rules" > "$TEST_PROJECT/.claude/constitution.md"
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global) >/dev/null 2>&1
    grep -q "My project safety rules" "$TEST_PROJECT/.claude/constitution.md"
    grep -q "<!-- TOOLKIT:constitution START -->" "$TEST_PROJECT/.claude/constitution.md"
}

@test "install --local is idempotent" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local) >/dev/null 2>&1
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local"
    [ "$status" -eq 0 ]
}

@test "install --local --editors codex installs translated Codex skills" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors codex) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.codex/hooks.json" ]
    [ -f "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md" ]
    [ -f "$TEST_PROJECT/.agents/skills/workflow/SKILL.md" ]
    [ -f "$TEST_PROJECT/.agents/skills/tdd/SKILL.md" ]
    [ -L "$TEST_PROJECT/.agents/skills/tdd/reference" ]

    grep -q 'Codex Translation Layer' "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md"
    grep -q 'Codex-native subagents' "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md"
    grep -q 'planning mechanism available in the current client' \
        "$TEST_PROJECT/.agents/skills/workflow/SKILL.md"
    ! grep -q 'allowed-tools:.*Agent' "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md"

    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --editors codex >/dev/null 2>&1
    [ -f "$TMP_HOME/.agents/skills/orchestrate/SKILL.md" ]
    grep -q 'Codex-native subagents' "$TMP_HOME/.agents/skills/orchestrate/SKILL.md"

    expected_skills=$(find "$TOOLKIT_DIR/app/skills" -mindepth 1 -maxdepth 1 -type d ! -name '_*' | wc -l | xargs)
    actual_skills=$(find "$TEST_PROJECT/.agents/skills" -mindepth 1 -maxdepth 1 | wc -l | xargs)
    [ "$actual_skills" -eq "$expected_skills" ]
}

@test "Codex installs native custom agents at local and global scopes" {
    local expected_agents
    expected_agents=$(find "$TOOLKIT_DIR/app/agents" -maxdepth 1 -type f -name '*.md' | wc -l | xargs)

    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local --editors codex"
    [ "$status" -eq 0 ]
    [ "$(find "$TEST_PROJECT/.codex/agents" -type f -name 'ai-toolkit-*.toml' | wc -l | xargs)" -eq "$expected_agents" ]

    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --editors codex
    [ "$status" -eq 0 ]
    [ "$(find "$TMP_HOME/.codex/agents" -type f -name 'ai-toolkit-*.toml' | wc -l | xargs)" -eq "$expected_agents" ]

    run python3 - "$TEST_PROJECT/.codex/agents" "$TMP_HOME/.codex/agents" <<'PY'
import sys
import tomllib
from pathlib import Path

required = {"name", "description", "developer_instructions"}
for root_arg in sys.argv[1:]:
    for path in Path(root_arg).glob("ai-toolkit-*.toml"):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        assert set(data) == required, (path, data.keys())
        assert all(data[key] for key in required), path
PY
    [ "$status" -eq 0 ]
}

@test "install --editors codex (global) writes ~/.codex/AGENTS.md, not ~/AGENTS.md" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --editors codex >/dev/null 2>&1

    # Global instructions must land in the documented ~/.codex/AGENTS.md path.
    [ -f "$TMP_HOME/.codex/AGENTS.md" ]
    grep -q 'AI Toolkit Instructions' "$TMP_HOME/.codex/AGENTS.md"
    grep -q '<!-- TOOLKIT:' "$TMP_HOME/.codex/AGENTS.md"
    # ~/AGENTS.md is NOT a global-instruction surface — it must not be written.
    [ ! -f "$TMP_HOME/AGENTS.md" ]
    [ -f "$TMP_HOME/.codex/hooks.json" ]
}

@test "install --editors codex honors CODEX_HOME and preserves user files" {
    custom_home="$TMP_HOME/custom-codex-home"
    mkdir -p "$custom_home/agents"
    cat > "$custom_home/AGENTS.md" <<'MD'
User-authored global Codex guidance.
MD
    cat > "$custom_home/agents/user-reviewer.toml" <<'TOML'
name = "user_reviewer"
description = "User-owned reviewer"
developer_instructions = "Preserve this agent."
TOML
    cat > "$custom_home/hooks.json" <<'JSON'
{
  "hooks": {
    "Stop": [
      {"hooks": [{"type": "command", "command": "echo user-stop"}]}
    ]
  }
}
JSON

    HOME="$TMP_HOME" CODEX_HOME="$custom_home" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --editors codex >/dev/null 2>&1

    grep -q 'User-authored global Codex guidance.' "$custom_home/AGENTS.md"
    grep -q 'AI Toolkit Instructions' "$custom_home/AGENTS.md"
    grep -q 'echo user-stop' "$custom_home/hooks.json"
    [ -f "$custom_home/agents/user-reviewer.toml" ]
    [ -f "$custom_home/agents/ai-toolkit-debugger.toml" ]
    [ -x "$custom_home/ai-toolkit-hooks/guard-destructive.sh" ]

    # User skills are intentionally shared through the documented HOME path.
    [ -f "$TMP_HOME/.agents/skills/orchestrate/SKILL.md" ]
    [ ! -e "$custom_home/skills/orchestrate/SKILL.md" ]
    [ ! -e "$TMP_HOME/.codex/AGENTS.md" ]
    [ ! -e "$TMP_HOME/.codex/hooks.json" ]
}

@test "install --local --no-global --editors codex keeps project surfaces local with CODEX_HOME" {
    custom_home="$TMP_HOME/custom-codex-home"
    mkdir -p "$custom_home"
    printf '%s\n' 'User-owned CODEX_HOME sentinel.' > "$custom_home/AGENTS.md"

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" CODEX_HOME="$custom_home" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global \
        --editors codex) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.codex/hooks.json" ]
    [ -f "$TEST_PROJECT/.codex/agents/ai-toolkit-debugger.toml" ]
    [ -f "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md" ]
    grep -q '^User-owned CODEX_HOME sentinel\.$' "$custom_home/AGENTS.md"
    [ ! -e "$custom_home/hooks.json" ]
    [ ! -e "$custom_home/agents" ]
}

@test "install --editors codex (global) raises project_doc_max_bytes so AGENTS.md is read in full" {
    mkdir -p "$TMP_HOME/.codex"
    printf '%s\n' 'model = "gpt-5.5"' '' '[mcp_servers.kb]' 'command = "kb"' > "$TMP_HOME/.codex/config.toml"
    run python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" --editors codex
    [ "$status" -eq 0 ]
    [ "$(head -1 "$TMP_HOME/.codex/config.toml" | cut -d' ' -f1-3)" = "project_doc_max_bytes = 65536" ]
    grep -q '^\[mcp_servers.kb\]$' "$TMP_HOME/.codex/config.toml"
    python3 -c 'import sys,tomllib; d=tomllib.load(open(sys.argv[1],"rb")); assert d["project_doc_max_bytes"]==65536 and d["model"]=="gpt-5.5"' "$TMP_HOME/.codex/config.toml"

    printf '%s\n' 'project_doc_max_bytes = 1024' > "$TMP_HOME/.codex/config.toml"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" --editors codex >/dev/null 2>&1
    [ "$(grep -c '^project_doc_max_bytes' "$TMP_HOME/.codex/config.toml")" -eq 1 ]
    grep -q '^project_doc_max_bytes = 65536' "$TMP_HOME/.codex/config.toml"

    printf '%s\n' 'project_doc_max_bytes = 131072' > "$TMP_HOME/.codex/config.toml"
    python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" --editors codex >/dev/null 2>&1
    [ "$(cat "$TMP_HOME/.codex/config.toml")" = "project_doc_max_bytes = 131072" ]
}

@test "install --editors codex (global) migrates a stale ~/AGENTS.md toolkit section" {
    cat > "$TMP_HOME/AGENTS.md" <<'MD'
User-authored home instructions.

<!-- TOOLKIT:ai-toolkit START -->
Stale global codex section from an old install.
<!-- TOOLKIT:ai-toolkit END -->
MD

    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --editors codex >/dev/null 2>&1

    # Stale toolkit section is stripped; user content is preserved.
    [ -f "$TMP_HOME/AGENTS.md" ]
    ! grep -q 'Stale global codex section' "$TMP_HOME/AGENTS.md"
    grep -q 'User-authored home instructions.' "$TMP_HOME/AGENTS.md"
    grep -q 'AI Toolkit Instructions' "$TMP_HOME/.codex/AGENTS.md"
}

@test "install --editors ... --profile full wires documented global native surfaces" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors gemini,augment,roo,windsurf --profile full >/dev/null 2>&1

    # Gemini: hooks + commands + skills pointer at the ~/.gemini user tier
    [ -f "$TMP_HOME/.gemini/GEMINI.md" ]
    [ -f "$TMP_HOME/.gemini/settings.json" ]
    [ -d "$TMP_HOME/.gemini/commands" ]
    [ -d "$TMP_HOME/.gemini/skills" ]
    [ -f "$TMP_HOME/.gemini/agents/ai-toolkit-debugger.md" ]

    # Augment: hooks + sub-agents + commands under ~/.augment
    [ -f "$TMP_HOME/.augment/settings.json" ]
    [ -d "$TMP_HOME/.augment/agents" ]
    [ -d "$TMP_HOME/.augment/commands" ]

    # Roo/Zoo: skills via the shared ~/.agents/skills discovery dir
    [ -d "$TMP_HOME/.agents/skills" ]
    [ -f "$TMP_HOME/.agents/skills/orchestrate/SKILL.md" ]

    # Devin CLI global rules (windsurf editor)
    [ -f "$TMP_HOME/.config/devin/AGENTS.md" ]
}

@test "install --editors opencode --profile full writes global native skills" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors opencode --profile full >/dev/null 2>&1

    [ -f "$TMP_HOME/.config/opencode/skills/clean-code/SKILL.md" ]
    [ -f "$TMP_HOME/.config/opencode/skills/clean-code/reference/python.md" ]
    [ -f "$TMP_HOME/.config/opencode/commands/ai-toolkit-debug.md" ]
}

@test "install opencode global downgrade removes managed skills and keeps user files" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors opencode --profile full >/dev/null 2>&1
    echo user-extra \
        > "$TMP_HOME/.config/opencode/skills/clean-code/user-notes.md"
    mkdir -p "$TMP_HOME/.config/opencode/skills/custom"
    cat > "$TMP_HOME/.config/opencode/skills/custom/SKILL.md" <<'EOF'
---
name: custom
description: User skill
---
user skill
EOF

    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors opencode --profile standard >/dev/null 2>&1

    [ ! -e "$TMP_HOME/.config/opencode/skills/clean-code/SKILL.md" ]
    [ "$(cat "$TMP_HOME/.config/opencode/skills/clean-code/user-notes.md")" = user-extra ]
    grep -q 'user skill' "$TMP_HOME/.config/opencode/skills/custom/SKILL.md"
    [ -f "$TMP_HOME/.config/opencode/commands/ai-toolkit-debug.md" ]
}

@test "install --editors cursor,copilot,antigravity (global) writes documented HOME surfaces, keeps rules local" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors cursor,copilot,antigravity --profile full >/dev/null 2>&1

    # Cursor/Grok Build: global hooks plus Terminal UI agents; RULES stay local.
    [ -f "$TMP_HOME/.cursor/hooks.json" ]
    [ -f "$TMP_HOME/.grok/hooks/ai-toolkit.json" ]
    [ -x "$TMP_HOME/.grok/hooks/ai-toolkit/grok_hook.py" ]
    [ -f "$TMP_HOME/.grok/agents/ai-toolkit-debugger.md" ]
    ! grep -q '^model:' "$TMP_HOME/.grok/agents/ai-toolkit-debugger.md"
    [ ! -f "$TMP_HOME/.cursorrules" ]

    # Copilot CLI: complete user-level native customization surface.
    [ -f "$TMP_HOME/.copilot/copilot-instructions.md" ]
    [ -d "$TMP_HOME/.copilot/instructions" ]
    [ -f "$TMP_HOME/.copilot/agents/ai-toolkit-debugger.agent.md" ]
    [ -f "$TMP_HOME/.copilot/skills/ai-toolkit-debug/SKILL.md" ]
    [ -f "$TMP_HOME/.copilot/skills/ai-toolkit-debug/scripts/error-parser.py" ]
    [ -f "$TMP_HOME/.copilot/hooks/ai-toolkit.json" ]
    [ -x "$TMP_HOME/.copilot/hooks/ai-toolkit/copilot_hook.py" ]
    grep -q '"AI_TOOLKIT_HOOK_OWNER": "ai-toolkit"' \
        "$TMP_HOME/.copilot/hooks/ai-toolkit.json"

    # Antigravity: current canonical CLI and IDE/shared-product skill roots.
    [ -f "$TMP_HOME/.gemini/config/skills/ai-toolkit-skill-catalogue/SKILL.md" ]
    [ -f "$TMP_HOME/.gemini/antigravity-cli/skills/ai-toolkit-skill-catalogue/SKILL.md" ]
    [ -f "$TMP_HOME/.gemini/config/hooks.json" ]
    [ -x "$TMP_HOME/.gemini/config/hooks/ai-toolkit-antigravity-hook.py" ]
    [ -f "$TMP_HOME/.gemini/config/agents/ai-toolkit-debugger/agent.md" ]
    # Antigravity RULES stay project-local.
    [ ! -d "$TMP_HOME/.agents/rules" ]
}

@test "install --editors antigravity global standard emits canonical hooks without agents" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors antigravity --profile standard >/dev/null 2>&1

    [ -f "$TMP_HOME/.gemini/config/skills/ai-toolkit-skill-catalogue/SKILL.md" ]
    [ -f "$TMP_HOME/.gemini/config/hooks.json" ]
    [ ! -d "$TMP_HOME/.gemini/config/agents" ]
}

@test "install --editors copilot honors COPILOT_HOME for every user customization" {
    custom_home="$TMP_HOME/custom-copilot-home"
    HOME="$TMP_HOME" COPILOT_HOME="$custom_home" \
        python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors copilot --profile standard >/dev/null 2>&1

    [ -f "$custom_home/copilot-instructions.md" ]
    [ -f "$custom_home/instructions/ai-toolkit-security.instructions.md" ]
    [ -f "$custom_home/agents/ai-toolkit-debugger.agent.md" ]
    [ -f "$custom_home/skills/ai-toolkit-debug/SKILL.md" ]
    [ -f "$custom_home/hooks/ai-toolkit.json" ]
    [ -x "$custom_home/hooks/ai-toolkit/copilot_hook.py" ]
    [ ! -e "$TMP_HOME/.copilot/copilot-instructions.md" ]
}

@test "install --editors gemini (global, default profile) writes hooks but not full surfaces" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --editors gemini >/dev/null 2>&1

    [ -f "$TMP_HOME/.gemini/GEMINI.md" ]
    [ -f "$TMP_HOME/.gemini/settings.json" ]
    # commands/skills are full-profile only
    [ ! -d "$TMP_HOME/.gemini/commands" ]
}

@test "install --editors cline dry-run reports Claude skill reuse when available" {
    mkdir -p "$TMP_HOME/.claude/skills/example"
    printf '%s\n' '# Example skill' > "$TMP_HOME/.claude/skills/example/SKILL.md"

    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors cline --dry-run
    [ "$status" -eq 0 ]
    echo "$output" | grep -q 'Would reuse: ~/.claude/skills/'
    ! echo "$output" | grep -q 'Would generate: ~/.cline/skills/'
}

@test "install --local --editors copilot leaves the project AGENTS.md to the project" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
User-authored preface.

<!-- TOOLKIT:ai-toolkit START -->
Existing Codex section.
<!-- TOOLKIT:ai-toolkit END -->
MD

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors copilot) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/AGENTS.md" ]
    [ "$(cat "$TEST_PROJECT/AGENTS.md")" = "User-authored preface." ]
    ls "$TMP_HOME"/.softspark/ai-toolkit/backups/*AGENTS.md.*.bak >/dev/null
    head -3 "$TEST_PROJECT/CLAUDE.md" | grep -qx '@AGENTS.md'
    grep -q 'GitHub Copilot Instructions' "$TEST_PROJECT/.github/copilot-instructions.md"
    [ -f "$TEST_PROJECT/.github/agents/ai-toolkit-debugger.agent.md" ]
    [ -f "$TEST_PROJECT/.github/skills/ai-toolkit-debug/SKILL.md" ]
    [ -f "$TEST_PROJECT/.github/skills/ai-toolkit-debug/scripts/error-parser.py" ]
    [ -f "$TEST_PROJECT/.github/hooks/ai-toolkit.json" ]
    [ -x "$TEST_PROJECT/.github/hooks/ai-toolkit/copilot_hook.py" ]
    grep -q '"postToolUseFailure"' \
        "$TEST_PROJECT/.github/hooks/ai-toolkit.json"
}

@test "install --local --editors copilot --profile minimal emits agents and skills only" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile minimal) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.github/agents/ai-toolkit-debugger.agent.md" ]
    [ -f "$TEST_PROJECT/.github/skills/ai-toolkit-debug/SKILL.md" ]
    [ ! -d "$TEST_PROJECT/.github/instructions" ]
    [ ! -d "$TEST_PROJECT/.github/prompts" ]
    [ ! -d "$TEST_PROJECT/.github/hooks" ]
}

@test "Copilot profile downgrade removes managed standard surfaces only" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile standard) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.github/instructions/ai-toolkit-security.instructions.md" ]
    [ -f "$TEST_PROJECT/.github/prompts/ai-toolkit-debug.prompt.md" ]
    [ -f "$TEST_PROJECT/.github/hooks/ai-toolkit.json" ]

    printf '%s\n' 'user instruction' > \
        "$TEST_PROJECT/.github/instructions/team.instructions.md"
    printf '%s\n' 'user prompt' > \
        "$TEST_PROJECT/.github/prompts/team.prompt.md"

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile minimal) >/dev/null 2>&1

    [ ! -f "$TEST_PROJECT/.github/instructions/ai-toolkit-security.instructions.md" ]
    [ ! -f "$TEST_PROJECT/.github/prompts/ai-toolkit-debug.prompt.md" ]
    [ ! -f "$TEST_PROJECT/.github/hooks/ai-toolkit.json" ]
    [ ! -f "$TEST_PROJECT/.github/hooks/ai-toolkit/copilot_hook.py" ]
    grep -q '^user instruction$' \
        "$TEST_PROJECT/.github/instructions/team.instructions.md"
    grep -q '^user prompt$' "$TEST_PROJECT/.github/prompts/team.prompt.md"
}

@test "Copilot minimal preflights hook-only cleanup before any mutation" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile standard) >/dev/null 2>&1
    rm -rf "$TEST_PROJECT/.github/instructions" \
        "$TEST_PROJECT/.github/prompts"
    printf '%s\n' '<!-- ai-toolkit-managed: github-copilot -->' changed > \
        "$TEST_PROJECT/.github/agents/ai-toolkit-debugger.agent.md"

    run python3 - "$TOOLKIT_DIR" "$TEST_PROJECT" <<'PY'
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import secure_fs
import install_steps.ai_tools as ai_tools


def snapshot(path):
    return {
        item.relative_to(path).as_posix(): item.read_bytes()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


before = snapshot(target)
secure_fs.SECURE_DIR_FD = False
ai_tools.inject_with_rules = lambda *_args, **_kwargs: (_ for _ in ()).throw(
    AssertionError("Copilot mutation started before cleanup preflight")
)
try:
    ai_tools._create_local_ai_tool_configs(
        target,
        toolkit / "app" / "rules",
        ["copilot"],
        profile="minimal",
    )
except RuntimeError as error:
    assert "No files were changed" in str(error), str(error)
else:
    raise AssertionError("expected secure hook cleanup failure")

assert snapshot(target) == before
assert not list(target.rglob("*.tmp"))
PY
    [ "$status" -eq 0 ]
}

@test "Copilot minimal preflights pre-hook surfaces before any mutation" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile standard) >/dev/null 2>&1
    rm -rf "$TEST_PROJECT/.github/hooks"
    printf '%s\n' '<!-- ai-toolkit-managed: github-copilot -->' changed > \
        "$TEST_PROJECT/.github/agents/ai-toolkit-debugger.agent.md"

    run python3 - "$TOOLKIT_DIR" "$TEST_PROJECT" <<'PY'
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import secure_fs
import install_steps.ai_tools as ai_tools


def snapshot(path):
    return {
        item.relative_to(path).as_posix(): item.read_bytes()
        for item in sorted(path.rglob("*"))
        if item.is_file()
    }


before = snapshot(target)
secure_fs.SECURE_DIR_FD = False
ai_tools.inject_with_rules = lambda *_args, **_kwargs: (_ for _ in ()).throw(
    AssertionError("Copilot mutation started before surface cleanup preflight")
)
try:
    ai_tools._create_local_ai_tool_configs(
        target,
        toolkit / "app" / "rules",
        ["copilot"],
        profile="minimal",
    )
except RuntimeError as error:
    assert "No files were changed" in str(error), str(error)
else:
    raise AssertionError("expected secure surface cleanup failure")

assert snapshot(target) == before
assert not list(target.rglob("*.tmp"))
PY
    [ "$status" -eq 0 ]
}

@test "Copilot minimal preflights stale agents before any mutation" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" \
        python3 "$TOOLKIT_DIR/scripts/install.py" --local \
        --editors copilot --profile standard) >/dev/null 2>&1
    rm -rf "$TEST_PROJECT/.github/instructions" \
        "$TEST_PROJECT/.github/prompts" "$TEST_PROJECT/.github/hooks"
    printf '%s\n' '<!-- ai-toolkit-managed: github-copilot -->' stale > \
        "$TEST_PROJECT/.github/agents/ai-toolkit-retired.agent.md"

    run python3 - "$TOOLKIT_DIR" "$TEST_PROJECT" <<'PY'
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import secure_fs
import install_steps.ai_tools as ai_tools

secure_fs.SECURE_DIR_FD = False
ai_tools.inject_with_rules = lambda *_args, **_kwargs: (_ for _ in ()).throw(
    AssertionError("Copilot mutation started before agent cleanup preflight")
)
try:
    ai_tools._create_local_ai_tool_configs(
        target,
        toolkit / "app" / "rules",
        ["copilot"],
        profile="minimal",
    )
except RuntimeError as error:
    assert "No files were changed" in str(error), str(error)
else:
    raise AssertionError("expected secure agent cleanup failure")
PY
    [ "$status" -eq 0 ]
}

@test "fresh install --local creates the AGENTS.md template and CLAUDE.md imports it" {
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot,codex) >/dev/null 2>&1

    cmp "$TOOLKIT_DIR/app/AGENTS.md.template" "$TEST_PROJECT/AGENTS.md"
    head -4 "$TEST_PROJECT/CLAUDE.md" | grep -qx '@AGENTS.md'
    ! grep -q '\[Project Name\]' "$TEST_PROJECT/CLAUDE.md"
    cp "$TEST_PROJECT/CLAUDE.md" "$TEST_PROJECT/CLAUDE.md.first"
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot,codex) >/dev/null 2>&1
    cmp "$TEST_PROJECT/CLAUDE.md.first" "$TEST_PROJECT/CLAUDE.md"
    cmp "$TOOLKIT_DIR/app/AGENTS.md.template" "$TEST_PROJECT/AGENTS.md"
}

@test "install --local moves an untouched older CLAUDE.md template into AGENTS.md" {
    tail -n +2 "$TOOLKIT_DIR/app/AGENTS.md.template" > "$TEST_PROJECT/CLAUDE.md"
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1
    cmp "$TOOLKIT_DIR/app/AGENTS.md.template" "$TEST_PROJECT/AGENTS.md"
    head -4 "$TEST_PROJECT/CLAUDE.md" | grep -qx '@AGENTS.md'
    ! grep -q '\[Project Name\]' "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local recognizes an older template with extra blank lines left by a removed section" {
    # Older installs removed a section and left a blank-line run behind.
    tail -n +2 "$TOOLKIT_DIR/app/AGENTS.md.template" \
        | sed 's/^## MCP Servers$/\n## MCP Servers/' > "$TEST_PROJECT/CLAUDE.md"
    grep -B2 '^## MCP Servers$' "$TEST_PROJECT/CLAUDE.md" | head -2 | grep -qvx '.\+'
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --no-global --editors codex) >/dev/null 2>&1
    cmp "$TOOLKIT_DIR/app/AGENTS.md.template" "$TEST_PROJECT/AGENTS.md"
    ! grep -q '\[Project Name\]' "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local warns when AGENTS.md exceeds Antigravity's 24,000-byte limit" {
    python3 -c 'print("# Big\n" + "x" * 24100)' > "$TEST_PROJECT/AGENTS.md"
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local --editors codex"
    [ "$status" -eq 0 ]
    [[ "$output" == *"WARNING: AGENTS.md is 24107 bytes; Antigravity truncates"* ]]
}

@test "install --local keeps CLAUDE.md instructions until adopt-agents-md moves them" {
    printf '%s\n' '# Real project' '' 'Run make test before pushing.' > "$TEST_PROJECT/CLAUDE.md"
    printf '%s\n' '/AGENTS.md' > "$TEST_PROJECT/.gitignore"

    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local --no-global --editors codex"
    [ "$status" -eq 0 ]
    [[ "$output" == *"ai-toolkit adopt-agents-md"* ]]
    [ ! -e "$TEST_PROJECT/AGENTS.md" ]
    ! grep -q '@AGENTS.md' "$TEST_PROJECT/CLAUDE.md"

    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' env -u AI_TOOLKIT_USER_CWD node '$TOOLKIT_DIR/bin/ai-toolkit.js' adopt-agents-md"
    [ "$status" -eq 0 ]
    [ "$(cat "$TEST_PROJECT/AGENTS.md")" = "$(printf '%s\n' '# Real project' '' 'Run make test before pushing.')" ]
    head -4 "$TEST_PROJECT/CLAUDE.md" | grep -qx '@AGENTS.md'
    ! grep -q 'Run make test' "$TEST_PROJECT/CLAUDE.md"
    grep -q '^@.claude/constitution.md$' "$TEST_PROJECT/CLAUDE.md"
    ! grep -q 'AGENTS.md' "$TEST_PROJECT/.gitignore"

    cp "$TEST_PROJECT/CLAUDE.md" "$TEST_PROJECT/CLAUDE.md.adopted"
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' env -u AI_TOOLKIT_USER_CWD node '$TOOLKIT_DIR/bin/ai-toolkit.js' adopt-agents-md"
    [ "$status" -eq 0 ]
    [[ "$output" == *"No change"* ]]
    cmp "$TEST_PROJECT/CLAUDE.md.adopted" "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local removes a toolkit-only AGENTS.md left by an older release" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
<!-- TOOLKIT:ai-toolkit START -->
Old generated block.
<!-- TOOLKIT:ai-toolkit END -->

<!-- TOOLKIT:jira-mcp START -->
Old registered rule.
<!-- TOOLKIT:jira-mcp END -->
MD
    printf '%s\n' '# Real project' > "$TEST_PROJECT/CLAUDE.md"

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors antigravity) >/dev/null 2>&1

    [ ! -e "$TEST_PROJECT/AGENTS.md" ]
    grep -q 'Old registered rule.' "$TMP_HOME"/.softspark/ai-toolkit/backups/*AGENTS.md.*.bak
    [ "$(head -1 "$TEST_PROJECT/CLAUDE.md")" = "# Real project" ]
    ! grep -q '@AGENTS.md' "$TEST_PROJECT/CLAUDE.md"
}

@test "install --local never imports a generated toolkit AGENTS.md into CLAUDE.md" {
    AI_TOOLKIT_NO_CUSTOM_RULES=1 python3 "$TOOLKIT_DIR/scripts/generate_agents_md.py" > "$TEST_PROJECT/AGENTS.md"
    printf '%s\n' '<!-- TOOLKIT:agents-md START -->' '@AGENTS.md' '<!-- TOOLKIT:agents-md END -->' \
        '' '# Toolkit repo' > "$TEST_PROJECT/CLAUDE.md"
    cp "$TEST_PROJECT/AGENTS.md" "$TEST_PROJECT/AGENTS.md.generated"

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    ! grep -q '@AGENTS.md' "$TEST_PROJECT/CLAUDE.md"
    [ "$(head -1 "$TEST_PROJECT/CLAUDE.md")" = "# Toolkit repo" ]
    cmp "$TEST_PROJECT/AGENTS.md.generated" "$TEST_PROJECT/AGENTS.md"

    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' env -u AI_TOOLKIT_USER_CWD node '$TOOLKIT_DIR/bin/ai-toolkit.js' adopt-agents-md"
    [ "$status" -ne 0 ]
    [[ "$output" == *"generated ai-toolkit instruction core"* ]]
    cmp "$TEST_PROJECT/AGENTS.md.generated" "$TEST_PROJECT/AGENTS.md"
}

@test "codex-md refuses to overwrite a project AGENTS.md" {
    printf '%s\n' 'Project rules.' > "$TEST_PROJECT/AGENTS.md"
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' node '$TOOLKIT_DIR/bin/ai-toolkit.js' codex-md"
    [ "$status" -ne 0 ]
    [[ "$output" == *"Refusing to overwrite AGENTS.md"* ]]
    [ "$(cat "$TEST_PROJECT/AGENTS.md")" = "Project rules." ]
}

@test "sequential Codex and Copilot installs converge on the same AGENTS.md" {
    local copilot_first codex_first
    copilot_first="$(mktemp -d)"
    codex_first="$(mktemp -d)"
    printf '%s\n' 'User-authored instructions.' > "$copilot_first/AGENTS.md"
    printf '%s\n' 'User-authored instructions.' > "$codex_first/AGENTS.md"

    (cd "$copilot_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot) >/dev/null 2>&1
    (cd "$copilot_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    (cd "$codex_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1
    (cd "$codex_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot) >/dev/null 2>&1

    cmp "$copilot_first/AGENTS.md" "$codex_first/AGENTS.md"
    [ "$(cat "$copilot_first/AGENTS.md")" = "User-authored instructions." ]

    rm -rf "$copilot_first" "$codex_first"
}

@test "registered rules never enter the project AGENTS.md in either install order" {
    local copilot_first codex_first
    copilot_first="$(mktemp -d)"
    codex_first="$(mktemp -d)"
    mkdir -p "$TMP_HOME/.softspark/ai-toolkit/rules"
    cat > "$TMP_HOME/.softspark/ai-toolkit/rules/team-standard.md" <<'MD'
# Team Standard

Keep the registered rule effective.
MD
    printf '%s\n' 'User-authored instructions.' > "$copilot_first/AGENTS.md"
    printf '%s\n' 'User-authored instructions.' > "$codex_first/AGENTS.md"

    (cd "$copilot_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot) >/dev/null 2>&1
    (cd "$copilot_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    (cd "$codex_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1
    (cd "$codex_first" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot) >/dev/null 2>&1

    cmp "$copilot_first/AGENTS.md" "$codex_first/AGENTS.md"
    [ "$(cat "$codex_first/AGENTS.md")" = "User-authored instructions." ]
    # Copilot still gets the registered rule through its own surface.
    grep -q '^Keep the registered rule effective\.$' "$codex_first/.github/copilot-instructions.md"

    rm -rf "$copilot_first" "$codex_first"
}

@test "Codex install removes nested legacy toolkit markers from AGENTS.md" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
User instructions before the managed block.

<!-- TOOLKIT:copilot-agents START -->
Legacy Copilot wrapper.
<!-- TOOLKIT:ai-toolkit START -->
Legacy nested Codex content.
<!-- TOOLKIT:ai-toolkit END -->
<!-- TOOLKIT:copilot-agents END -->

User instructions after the managed block.
MD

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    grep -q '^User instructions before the managed block\.$' "$TEST_PROJECT/AGENTS.md"
    grep -q '^User instructions after the managed block\.$' "$TEST_PROJECT/AGENTS.md"
    if grep -q '<!-- TOOLKIT:' "$TEST_PROJECT/AGENTS.md"; then
        echo "legacy toolkit marker remains after nested repair"
        return 1
    fi
}

@test "Codex install preserves user content around crossed toolkit markers" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
User instructions before crossed markers.

<!-- TOOLKIT:section-a START -->
Ambiguous managed text A.
<!-- TOOLKIT:section-b START -->
Ambiguous managed text B.
<!-- TOOLKIT:section-a END -->

User instructions between crossed marker ends.

<!-- TOOLKIT:section-b END -->

User instructions after crossed markers.
MD

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    grep -q '^User instructions before crossed markers\.$' "$TEST_PROJECT/AGENTS.md"
    grep -q '^User instructions between crossed marker ends\.$' "$TEST_PROJECT/AGENTS.md"
    grep -q '^User instructions after crossed markers\.$' "$TEST_PROJECT/AGENTS.md"
    if grep -q '<!-- TOOLKIT:section-[ab] ' "$TEST_PROJECT/AGENTS.md"; then
        echo "crossed marker remains"
        return 1
    fi
}

@test "registered rule with Unicode marker name is removed from AGENTS.md and kept for Copilot" {
    python3 - "$TOOLKIT_DIR/scripts" <<'PY'
import sys

sys.path.insert(0, sys.argv[1])
from injection import markers_end, markers_start, strip_all_sections

name = "zażółć-gęślą"
marked = "User before.\n" + markers_start(name) + "Managed.\n" + markers_end(name) + "\nUser after.\n"
assert strip_all_sections(marked) == "User before.\nUser after.\n"
PY

    mkdir -p "$TMP_HOME/.softspark/ai-toolkit/rules"
    cat > "$TMP_HOME/.softspark/ai-toolkit/rules/zażółć-gęślą.md" <<'MD'
# Reguła zespołu

Treść reguły Unicode pozostaje aktywna.
MD
    printf '%s\n' 'User-authored instructions.' '' '<!-- TOOLKIT:zażółć-gęślą START -->' \
        'Stara kopia.' '<!-- TOOLKIT:zażółć-gęślą END -->' > "$TEST_PROJECT/AGENTS.md"

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1
    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors copilot) >/dev/null 2>&1

    [ "$(cat "$TEST_PROJECT/AGENTS.md")" = "User-authored instructions." ]
    [ "$(grep -c '<!-- TOOLKIT:zażółć-gęślą START -->' "$TEST_PROJECT/.github/copilot-instructions.md")" -eq 1 ]
    [ "$(grep -c '^Treść reguły Unicode pozostaje aktywna\.$' "$TEST_PROJECT/.github/copilot-instructions.md")" -eq 1 ]
}

@test "Codex install removes an orphan START marker from AGENTS.md" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
User instructions before the orphan.

<!-- TOOLKIT:legacy.rule START -->
Legacy managed text from an interrupted write.
MD

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    grep -q '^User instructions before the orphan\.$' "$TEST_PROJECT/AGENTS.md"
    if grep -q '<!-- TOOLKIT:' "$TEST_PROJECT/AGENTS.md"; then
        echo "orphan START marker remains"
        return 1
    fi
}

@test "Codex install removes an orphan END marker from AGENTS.md" {
    cat > "$TEST_PROJECT/AGENTS.md" <<'MD'
<!-- TOOLKIT:legacy.rule END -->

User instructions after the orphan.
MD

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex) >/dev/null 2>&1

    grep -q '^User instructions after the orphan\.$' "$TEST_PROJECT/AGENTS.md"
    if grep -q '<!-- TOOLKIT:' "$TEST_PROJECT/AGENTS.md"; then
        echo "orphan END marker remains"
        return 1
    fi
}

@test "install --local syncs .mcp.json into Claude and selected project editors" {
    cat > "$TEST_PROJECT/.mcp.json" <<'JSON'
{
  "mcpServers": {
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"]
    }
  }
}
JSON

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors cursor,copilot,roo) >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.claude/settings.local.json" ]
    [ -f "$TEST_PROJECT/.cursor/mcp.json" ]
    [ -f "$TEST_PROJECT/.github/mcp.json" ]
    [ -f "$TEST_PROJECT/.roo/mcp.json" ]

    python3 -c "
import json
assert 'github' in json.load(open('$TEST_PROJECT/.claude/settings.local.json'))['mcpServers']
assert 'github' in json.load(open('$TEST_PROJECT/.cursor/mcp.json'))['mcpServers']
assert 'github' in json.load(open('$TEST_PROJECT/.github/mcp.json'))['mcpServers']
assert 'github' in json.load(open('$TEST_PROJECT/.roo/mcp.json'))['mcpServers']
"
}

# ── Orphan cleanup ─────────────────────────────────────────────────────────────

@test "install cleans orphaned agent symlinks" {
    mkdir -p "$TEST_PROJECT/.claude/agents"
    ln -s "/nonexistent/deleted-agent.md" "$TEST_PROJECT/.claude/agents/deleted-agent.md"
    [ -L "$TEST_PROJECT/.claude/agents/deleted-agent.md" ]

    run python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT"
    [ "$status" -eq 0 ]

    # Broken symlink should be removed
    [ ! -L "$TEST_PROJECT/.claude/agents/deleted-agent.md" ]
}

@test "install cleans orphaned skill symlinks" {
    mkdir -p "$TEST_PROJECT/.claude/skills"
    ln -s "/nonexistent/deleted-skill" "$TEST_PROJECT/.claude/skills/deleted-skill"
    [ -L "$TEST_PROJECT/.claude/skills/deleted-skill" ]

    run python3 "$TOOLKIT_DIR/scripts/install.py" "$TEST_PROJECT"
    [ "$status" -eq 0 ]

    # Broken symlink should be removed
    [ ! -L "$TEST_PROJECT/.claude/skills/deleted-skill" ]
}

# ── Global layer first ───────────────────────────────────────────────────────

@test "install --local in a fresh HOME installs the global layer before the project" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local --editors codex,antigravity"
    [ "$status" -eq 0 ]
    global_at=$(printf '%s\n' "$output" | grep -n '^## Global layer' | cut -d: -f1)
    local_at=$(printf '%s\n' "$output" | grep -n '^## Project-local' | cut -d: -f1)
    [ -n "$global_at" ] && [ -n "$local_at" ] && [ "$global_at" -lt "$local_at" ]
    [ -f "$TMP_HOME/.claude/settings.json" ]
    grep -q '<!-- TOOLKIT:ai-toolkit START -->' "$TMP_HOME/.codex/AGENTS.md"
    [ -f "$TMP_HOME/.gemini/config/hooks.json" ]
    python3 - "$TMP_HOME/.softspark/ai-toolkit/state.json" <<'PY'
import json, sys
state = json.load(open(sys.argv[1]))
assert state["global_editors"] == ["antigravity", "codex"], state["global_editors"]
assert state["profile"] == "standard"
PY
    # Codex gets toolkit rules from the global layer, not the project AGENTS.md.
    [[ "$output" == *"Codex: ai-toolkit rules come from $TMP_HOME/.codex/AGENTS.md"* ]]
    ! grep -q '<!-- TOOLKIT:' "$TEST_PROJECT/AGENTS.md"
}

@test "install --local keeps the recorded global profile and adds the project's editors" {
    HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" "$TMP_HOME" --profile minimal --editors gemini >/dev/null 2>&1

    (cd "$TEST_PROJECT" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --local --editors codex,cursor --profile full --lang python) >/dev/null 2>&1

    python3 - "$TMP_HOME/.softspark/ai-toolkit/state.json" <<'PY'
import json, sys
state = json.load(open(sys.argv[1]))
assert state["profile"] == "minimal", state["profile"]
assert "rules-python" not in state["installed_modules"], state["installed_modules"]
assert state["global_editors"] == ["codex", "cursor", "gemini"], state["global_editors"]
PY
}

@test "install --local --no-global installs only the project" {
    run bash -c "cd '$TEST_PROJECT' && HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/install.py' --local --editors codex --no-global"
    [ "$status" -eq 0 ]
    [[ "$output" != *"## Global layer"* ]]
    [ ! -e "$TMP_HOME/.codex/AGENTS.md" ]
    # Only the global layer links agents and merges hooks into ~/.claude.
    [ ! -e "$TMP_HOME/.claude/agents" ]
    ! grep -q '"hooks"' "$TMP_HOME/.claude/settings.json" 2>/dev/null
    [[ "$output" == *"NOTE: Codex reads ai-toolkit rules from"* ]]
    [ -f "$TEST_PROJECT/CLAUDE.md" ]
}

@test "update propagation lists projects whose instructions are still only in CLAUDE.md" {
    adopted="$(mktemp -d)"
    (cd "$adopted" && git init -q)
    printf '%s\n' '# Real project' '' 'Run make test.' > "$TEST_PROJECT/CLAUDE.md"
    for project in "$TEST_PROJECT" "$adopted"; do
        (cd "$project" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global) >/dev/null 2>&1
    done
    [ ! -e "$TEST_PROJECT/AGENTS.md" ] && [ -f "$adopted/AGENTS.md" ]

    run bash -c "HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/update_projects.py'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"Instructions still only in CLAUDE.md (1)"* ]]
    [[ "$output" == *"ai-toolkit adopt-agents-md"* ]]
    summary="${output#*Instructions still only in CLAUDE.md}"
    [[ "$summary" == *"$(basename "$TEST_PROJECT")"* ]]
    [[ "$summary" != *"$(basename "$adopted")"* ]]

    run bash -c "HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/update_projects.py' --json"
    python3 - "$output" "$TEST_PROJECT" <<'PY'
import json, os, sys
listed = json.loads(sys.argv[1])["claude_md_instructions"]
assert [os.path.realpath(p) for p in listed] == [os.path.realpath(sys.argv[2])], listed
PY
    rm -rf "$adopted"
}

@test "update propagation does not repeat the global layer per registered project" {
    second="$(mktemp -d)"
    (cd "$second" && git init -q)
    for project in "$TEST_PROJECT" "$second"; do
        (cd "$project" && HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" --local --editors codex) >/dev/null 2>&1
    done
    # What `ai-toolkit update` runs after its own single global pass.
    run bash -c "HOME='$TMP_HOME' python3 '$TOOLKIT_DIR/scripts/update_projects.py' --verbose"
    [ "$status" -eq 0 ]
    [ "$(printf '%s\n' "$output" | grep -c '## Project-local')" -eq 2 ]
    [ "$(printf '%s\n' "$output" | grep -c '## Global layer')" -eq 0 ]
    rm -rf "$second"
}
