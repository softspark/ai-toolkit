#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Workstream 2: CLI end-to-end coverage for bin/ai-toolkit.js
# Tests the public CLI surface: help, error handling, file-generating commands,
# and rule management (add-rule / remove-rule).
# Run with: bats tests/test_cli.bats

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"
CLI="node $TOOLKIT_DIR/bin/ai-toolkit.js"
source "$TOOLKIT_DIR/tests/fixtures/doctor-runtime-stubs.bash"

setup() {
    TEST_TMP="$(mktemp -d)"
    export HOME="$TEST_TMP"
}

teardown() {
    rm -rf "$TEST_TMP"
}

# ── Help and version ─────────────────────────────────────────────────────────

@test "cli: help exits 0" {
    run $CLI help
    [ "$status" -eq 0 ]
}

@test "cli: --help exits 0" {
    run $CLI --help
    [ "$status" -eq 0 ]
}

@test "cli: -h exits 0" {
    run $CLI -h
    [ "$status" -eq 0 ]
}

@test "cli: --version exits 0 and prints semver" {
    run $CLI --version
    [ "$status" -eq 0 ]
    echo "$output" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+$'
}

@test "cli: -v exits 0 and prints semver" {
    run $CLI -v
    [ "$status" -eq 0 ]
    echo "$output" | grep -qE '^[0-9]+\.[0-9]+\.[0-9]+$'
}

@test "cli: version exits 0" {
    run $CLI version
    [ "$status" -eq 0 ]
}

@test "cli: no command exits 0 and shows help" {
    run $CLI
    [ "$status" -eq 0 ]
    echo "$output" | grep -q 'ai-toolkit'
}

# ── Python preflight ─────────────────────────────────────────────────────────

@test "cli: rejects python3 older than 3.11 with an actionable message" {
    mkdir -p "$TEST_TMP/shim"
    printf '#!/bin/sh\nprintf 3.9.6\n' > "$TEST_TMP/shim/python3"
    chmod +x "$TEST_TMP/shim/python3"
    run env PATH="$TEST_TMP/shim:$PATH" node "$TOOLKIT_DIR/bin/ai-toolkit.js" validate
    [ "$status" -eq 1 ]
    echo "$output" | grep -q 'requires Python >= 3.11'
    echo "$output" | grep -q '3.9.6'
}

@test "cli: reports a missing python3 instead of crashing" {
    mkdir -p "$TEST_TMP/empty"
    node_bin="$(command -v node)"
    run env PATH="$TEST_TMP/empty" "$node_bin" "$TOOLKIT_DIR/bin/ai-toolkit.js" validate
    [ "$status" -eq 1 ]
    echo "$output" | grep -q 'python3 not found'
}

@test "cli: help does not require python3" {
    mkdir -p "$TEST_TMP/empty"
    node_bin="$(command -v node)"
    run env PATH="$TEST_TMP/empty" "$node_bin" "$TOOLKIT_DIR/bin/ai-toolkit.js" help
    [ "$status" -eq 0 ]
}

@test "cli: help lists install command" {
    run $CLI help
    echo "$output" | grep -q 'install'
}

@test "cli: help lists update command" {
    run $CLI help
    echo "$output" | grep -q 'update'
}

@test "cli: help lists add-rule command" {
    run $CLI help
    echo "$output" | grep -q 'add-rule'
}

@test "cli: help lists remove-rule command" {
    run $CLI help
    echo "$output" | grep -q 'remove-rule'
}

@test "cli: unknown command exits non-zero" {
    run $CLI totally-unknown-command-xyz
    [ "$status" -ne 0 ]
}

@test "cli: unknown command mentions the unknown command name" {
    run $CLI totally-unknown-command-xyz
    echo "$output" | grep -qi 'unknown'
}

# ── validate ─────────────────────────────────────────────────────────────────

@test "cli: validate exits 0 on clean toolkit" {
    run $CLI validate
    [ "$status" -eq 0 ]
}

# ── install --list (dry-run, no changes) ─────────────────────────────────────

@test "cli: install --list exits 0" {
    run $CLI install --list
    [ "$status" -eq 0 ]
}

@test "cli: install --list output mentions agents" {
    run $CLI install --list
    echo "$output" | grep -qi 'agents'
}

# ── update --list (alias, same behavior) ─────────────────────────────────────

@test "cli: update --list exits 0" {
    run $CLI update --list
    [ "$status" -eq 0 ]
}

@test "cli: update --list output matches install --list output" {
    run $CLI install --list
    install_out="$output"
    run $CLI update --list
    update_out="$output"
    [ "$install_out" = "$update_out" ]
}

@test "cli: update --dry-run does not update registered projects or create a lock" {
    project="$TEST_TMP/registered-project"
    mkdir -p "$project" "$HOME/.softspark/ai-toolkit"
    printf '{"projects":[{"path":"%s"}]}' "$project" \
        > "$HOME/.softspark/ai-toolkit/projects.json"

    run $CLI update --dry-run
    [ "$status" -eq 0 ]
    [[ "$output" != *"Updating registered projects"* ]]
    [ ! -e "$HOME/.softspark/ai-toolkit/projects.lock" ]
}

@test "cli: update passes explicit editor override to registered projects" {
    project="$TEST_TMP/registered-project"
    mkdir -p "$project" "$HOME/.softspark/ai-toolkit"
    printf '{"projects":[{"path":"%s","profile":"full","editors":["codex"]}]}' \
        "$project" > "$HOME/.softspark/ai-toolkit/projects.json"

    run $CLI update --editors windsurf --profile minimal
    [ "$status" -eq 0 ]
    [ -f "$project/.windsurfrules" ]
    [ ! -f "$project/.devin/hooks.v1.json" ]
}

# ── agents-md (merged: exits 0 + non-empty) ─────────────────────────────────

@test "cli: agents-md generates non-empty AGENTS.md" {
    cd "$TEST_TMP"
    run $CLI agents-md
    [ "$status" -eq 0 ]
    [ -s "$TEST_TMP/AGENTS.md" ]
}

@test "cli: codex-md generates compact AGENTS.md with inlined coding rules" {
    cd "$TEST_TMP"
    run $CLI codex-md
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/AGENTS.md" ]
    grep -q '^# AI Toolkit Instructions$' "$TEST_TMP/AGENTS.md"
    grep -q '^## Constitution$' "$TEST_TMP/AGENTS.md"
    grep -q '^## Coding Rules$' "$TEST_TMP/AGENTS.md"
    ! grep -q '^## Available Skills$' "$TEST_TMP/AGENTS.md"
}

@test "cli: codex-hooks generates .codex/hooks.json" {
    cd "$TEST_TMP"
    run $CLI codex-hooks
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.codex/hooks.json" ]
}

@test "cli: opencode-skills generates complete native skills without commands" {
    cd "$TEST_TMP"
    run $CLI opencode-skills

    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.opencode/skills/clean-code/SKILL.md" ]
    [ -f "$TEST_TMP/.opencode/skills/clean-code/reference/python.md" ]
    [ ! -d "$TEST_TMP/.opencode/commands" ]
}

# ── llms-txt (merged: generates files + size comparison) ─────────────────────

@test "cli: llms-txt generates llms.txt and llms-full.txt with correct sizes" {
    cd "$TEST_TMP"
    run $CLI llms-txt
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/llms.txt" ]
    [ -f "$TEST_TMP/llms-full.txt" ]
    size_index=$(wc -c < "$TEST_TMP/llms.txt" | xargs)
    size_full=$(wc -c < "$TEST_TMP/llms-full.txt" | xargs)
    [ "$size_full" -gt "$size_index" ]
}

@test "cli: large generated artifacts fit a bounded buffer and overflow reports its cause" {
    large_bytes=$((1024 * 1024 + 128))
    overflow_bytes=$((17 * 1024 * 1024))
    fixture="$TEST_TMP/toolkit"
    mkdir -p "$fixture/bin" "$fixture/scripts" "$TEST_TMP/output"
    cp "$TOOLKIT_DIR/bin/ai-toolkit.js" "$fixture/bin/ai-toolkit.js"
    cp "$TOOLKIT_DIR/package.json" "$fixture/package.json"
    cat > "$fixture/scripts/generate_llms_txt.py" <<'PY'
import os
import sys
sys.stdout.write("A" * int(os.environ["GENERATOR_FIXTURE_BYTES"]) if "--full" in sys.argv else "index\n")
PY
    cd "$TEST_TMP/output"
    run env GENERATOR_FIXTURE_BYTES="$large_bytes" node "$fixture/bin/ai-toolkit.js" llms-txt
    [ "$status" -eq 0 ]
    [ "$(wc -c < llms-full.txt | xargs)" -eq "$large_bytes" ]

    run env GENERATOR_FIXTURE_BYTES="$overflow_bytes" node "$fixture/bin/ai-toolkit.js" llms-txt
    [ "$status" -ne 0 ]
    [[ "$output" == *"ENOBUFS"* ]] || { echo "$output"; return 1; }
    [ "$(wc -c < llms-full.txt | xargs)" -eq "$large_bytes" ]
}

# ── generate-all (merged: exits 0 + creates files) ──────────────────────────

@test "cli: generate-all creates all expected files" {
    cd "$TEST_TMP"
    mkdir -p "$TEST_TMP/.github"
    run $CLI generate-all
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/AGENTS.md" ]
    [ -f "$TEST_TMP/.cursorrules" ]
    [ -f "$TEST_TMP/.windsurfrules" ]
    [ -f "$TEST_TMP/.github/copilot-instructions.md" ]
    [ -f "$TEST_TMP/GEMINI.md" ]
    [ -d "$TEST_TMP/.clinerules" ]
    [ -f "$TEST_TMP/.cline/rules/ai-toolkit-security.md" ]
    [ -x "$TEST_TMP/.cline/hooks/PreToolUse" ]
    [ -f "$TEST_TMP/.roomodes" ]
    [ -f "$TEST_TMP/.aider.conf.yml" ]
    [ -f "$TEST_TMP/llms.txt" ]
    [ -f "$TEST_TMP/llms-full.txt" ]
    [ -f "$TEST_TMP/.agents/hooks.json" ]
    [ -f "$TEST_TMP/.agents/agents/ai-toolkit-debugger/agent.md" ]
    [ -f "$TEST_TMP/.opencode/skills/clean-code/SKILL.md" ]
    [ -f "$TEST_TMP/.opencode/skills/clean-code/reference/python.md" ]
}

@test "cli: antigravity-plugin help and export dispatch" {
    run $CLI antigravity-plugin --help
    [ "$status" -eq 0 ]
    [[ "$output" == *"export"* ]]
    [[ "$output" == *"verify"* ]]
    [[ "$output" == *".gemini/antigravity-cli/plugins"* ]] || return 1
    [[ "$output" == *".gemini/config/plugins"* ]] || return 1

    archive="$TEST_TMP/antigravity-plugin.zip"
    run $CLI antigravity-plugin export --output "$archive"
    [ "$status" -eq 0 ]
    [ -f "$archive" ]
    [[ "$output" == *".gemini/antigravity-cli/plugins/ai-toolkit"* ]] || return 1
    [[ "$output" == *".gemini/config/plugins/ai-toolkit"* ]] || return 1
    run $CLI antigravity-plugin verify "$archive"
    [ "$status" -eq 0 ]
}

# ── platform-specific generators ─────────────────────────────────────────────

@test "cli: cursor-rules generates .cursorrules" {
    cd "$TEST_TMP"
    run $CLI cursor-rules
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.cursorrules" ]
}

@test "cli: windsurf-rules generates .windsurfrules" {
    cd "$TEST_TMP"
    run $CLI windsurf-rules
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.windsurfrules" ]
}

@test "cli: copilot-instructions generates .github/copilot-instructions.md" {
    cd "$TEST_TMP"
    run $CLI copilot-instructions
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.github/copilot-instructions.md" ]
}

@test "cli: gemini-md generates GEMINI.md" {
    cd "$TEST_TMP"
    run $CLI gemini-md
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/GEMINI.md" ]
}

@test "cli: cline-rules generates .clinerules" {
    cd "$TEST_TMP"
    run $CLI cline-rules
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.clinerules" ]
}

@test "cli: cline-hooks generates exact native executable event files" {
    cd "$TEST_TMP"
    run $CLI cline-hooks
    [ "$status" -eq 0 ]
    [ -x "$TEST_TMP/.cline/hooks/PreToolUse" ]
    [ -x "$TEST_TMP/.cline/hooks/PreCompact" ]
    [ "$(find "$TEST_TMP/.cline/hooks" -type f | wc -l | xargs)" -eq 8 ]
}

# ── roo-modes (merged: generates + valid JSON) ──────────────────────────────

@test "cli: roo-modes generates valid JSON .roomodes" {
    cd "$TEST_TMP"
    run $CLI roo-modes
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.roomodes" ]
    python3 -c "import json; json.load(open('$TEST_TMP/.roomodes'))"
}

# ── aider-conf (merged: generates + content check) ──────────────────────────

@test "cli: aider-conf generates .aider.conf.yml with model config" {
    cd "$TEST_TMP"
    run $CLI aider-conf
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.aider.conf.yml" ]
    grep -q 'model:' "$TEST_TMP/.aider.conf.yml"
    echo 'model: my-provider/my-model' > .aider.conf.yml
    run $CLI aider-conf
    [ "$status" -eq 0 ]
    [ "$(cat .aider.conf.yml)" = 'model: my-provider/my-model' ]
}

@test "cli: help lists roo-modes command" {
    run $CLI help
    echo "$output" | grep -q 'roo-modes'
}

@test "cli: help lists aider-conf command" {
    run $CLI help
    echo "$output" | grep -q 'aider-conf'
}

@test "cli: help lists mcp editors subcommand" {
    run $CLI help
    echo "$output" | grep -q 'editors'
}

@test "cli: help lists plugin editor option" {
    run $CLI help
    echo "$output" | grep -q -- '--editor <list> Runtime target: claude, codex, cursor, gemini, or all'
}

@test "cli: mcp editors exits 0" {
    run $CLI mcp editors
    [ "$status" -eq 0 ]
    echo "$output" | grep -q 'codex'
}

# ── add-rule ─────────────────────────────────────────────────────────────────

@test "cli: add-rule registers rule file in ~/.softspark/ai-toolkit/rules/" {
    export HOME="$TEST_TMP"
    printf '# Test rule\nDo something.\n' > "$TEST_TMP/my-rule.md"
    run $CLI add-rule "$TEST_TMP/my-rule.md"
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/my-rule.md" ]
}

@test "cli: add-rule with custom name registers under that name" {
    export HOME="$TEST_TMP"
    printf '# Test rule\nDo something.\n' > "$TEST_TMP/source.md"
    run $CLI add-rule "$TEST_TMP/source.md" custom-name
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/custom-name.md" ]
}

@test "cli: add-rule without arguments exits non-zero" {
    run $CLI add-rule
    [ "$status" -ne 0 ]
}

@test "cli: add-rule rejects HTTP URLs" {
    export HOME="$TEST_TMP"
    run $CLI add-rule "http://example.com/rule.md"
    [ "$status" -ne 0 ]
    echo "$output" | grep -qi 'https'
}

@test "cli: add-rule with URL stores source in sources.json" {
    export HOME="$TEST_TMP"
    fixture_url="https://example.com/ai-toolkit-test-rule.md"
    fixture_file="$TEST_TMP/url-rule-fixture.md"
    printf '# URL fixture rule\n' > "$fixture_file"
    export AI_TOOLKIT_TEST_MODE=1
    export AI_TOOLKIT_TEST_URL_FIXTURE_MAP="{\"$fixture_url\":\"$fixture_file\"}"

    run $CLI add-rule "$fixture_url" license-rule
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/license-rule.md" ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/sources.json" ]
    grep -q 'URL fixture rule' "$TEST_TMP/.softspark/ai-toolkit/rules/license-rule.md"
    python3 -c "
import json
with open('$TEST_TMP/.softspark/ai-toolkit/rules/sources.json') as f:
    data = json.load(f)
assert 'license-rule' in data['rules'], f'Missing entry: {data}'
assert 'url' in data['rules']['license-rule']
assert data['rules']['license-rule']['url'].startswith('https://')
"
}

@test "cli: remove-rule cleans up sources.json" {
    export HOME="$TEST_TMP"
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit/rules"
    printf '# URL rule\n' > "$TEST_TMP/.softspark/ai-toolkit/rules/url-rule.md"
    # Register URL source manually
    python3 -c "
import sys, os
os.environ['HOME'] = '$TEST_TMP'
sys.path.insert(0, '$TOOLKIT_DIR/scripts')
from pathlib import Path
from rule_sources import register_url_source
rules_dir = Path('$TEST_TMP/.softspark/ai-toolkit/rules')
register_url_source(rules_dir, 'url-rule', 'https://example.com/rule.md')
"
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/sources.json" ]

    run $CLI remove-rule url-rule
    [ "$status" -eq 0 ]
    python3 -c "
import json
with open('$TEST_TMP/.softspark/ai-toolkit/rules/sources.json') as f:
    data = json.load(f)
assert 'url-rule' not in data.get('rules', {}), f'Entry still present: {data}'
"
}

@test "cli: add-rule offline fallback uses cached rule" {
    export HOME="$TEST_TMP"
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit/rules"
    # Pre-populate cached rule and sources.json with unreachable URL
    printf '# Cached content\n' > "$TEST_TMP/.softspark/ai-toolkit/rules/offline-rule.md"
    python3 -c "
import sys, os
os.environ['HOME'] = '$TEST_TMP'
sys.path.insert(0, '$TOOLKIT_DIR/scripts')
from pathlib import Path
from rule_sources import register_url_source
rules_dir = Path('$TEST_TMP/.softspark/ai-toolkit/rules')
register_url_source(rules_dir, 'offline-rule', 'https://localhost:1/nonexistent.md')
"
    # _refresh_url_rules should warn but not fail
    python3 -c "
import sys, os
os.environ['HOME'] = '$TEST_TMP'
sys.path.insert(0, '$TOOLKIT_DIR/scripts')
sys.path.insert(0, '$TOOLKIT_DIR/scripts/install_steps')
from pathlib import Path
from markers import _refresh_url_rules
rules_dir = Path('$TEST_TMP/.softspark/ai-toolkit/rules')
_refresh_url_rules(rules_dir)
# Cached file must still exist
assert rules_dir.joinpath('offline-rule.md').read_text().strip() == '# Cached content'
print('OK: cached rule preserved after failed refresh')
"
}

# ── remove-rule ──────────────────────────────────────────────────────────────

@test "cli: remove-rule unregisters rule from ~/.softspark/ai-toolkit/rules/" {
    export HOME="$TEST_TMP"
    mkdir -p "$TEST_TMP/.claude/rules"
    printf '# Test rule\n' > "$TEST_TMP/rm-test.md"
    run $CLI add-rule "$TEST_TMP/rm-test.md"
    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/rm-test.md" ]
    printf '# Generated rule\n' > "$TEST_TMP/.claude/rules/ai-toolkit-registered-rm-test.md"

    run $CLI remove-rule rm-test
    [ "$status" -eq 0 ]
    [ ! -f "$TEST_TMP/.softspark/ai-toolkit/rules/rm-test.md" ]
    [ ! -f "$TEST_TMP/.claude/rules/ai-toolkit-registered-rm-test.md" ]
}

@test "cli: remove-rule also strips injected block from CLAUDE.md" {
    export HOME="$TEST_TMP"
    mkdir -p "$TEST_TMP/.claude"
    printf '# Test rule\nSome content.\n' > "$TEST_TMP/strip-test.md"
    run $CLI add-rule "$TEST_TMP/strip-test.md"

    python3 "$TOOLKIT_DIR/scripts/inject_rule_cli.py" "$TEST_TMP/.softspark/ai-toolkit/rules/strip-test.md" "$TEST_TMP"
    grep -q 'TOOLKIT:strip-test' "$TEST_TMP/.claude/CLAUDE.md"

    run $CLI remove-rule strip-test "$TEST_TMP"
    [ "$status" -eq 0 ]
    if [ -f "$TEST_TMP/.claude/CLAUDE.md" ]; then
        ! grep -q 'TOOLKIT:strip-test' "$TEST_TMP/.claude/CLAUDE.md"
    fi
}

@test "cli: remove-rule without arguments exits non-zero" {
    run $CLI remove-rule
    [ "$status" -ne 0 ]
}

# ── doctor (cached: install once, assert multiple times) ─────────────────────

@test "cli: help lists doctor command" {
    run $CLI help
    echo "$output" | grep -q 'doctor'
}

@test "cli: doctor exits 0 and includes all sections on healthy install" {
    create_doctor_runtime_stubs "$TEST_TMP"
    export HOME="$TEST_TMP"
    run $CLI install
    [ "$status" -eq 0 ]
    # doctor also inspects the current project; keep the checkout out of it.
    cd "$TEST_TMP"
    run $CLI doctor
    [ "$status" -eq 0 ]
    echo "$output" | grep -q '## Environment'
    echo "$output" | grep -q '## Hook Configuration'
    echo "$output" | grep -q 'PreCompact'
    echo "$output" | grep -q '## Benchmark Freshness'
    # The Python helpers run through python3 and ship without the executable bit.
    [ "$(echo "$output" | grep -c 'not executable')" -eq 0 ]
    chmod -x "$HOME/.softspark/ai-toolkit/hooks/guard-path.sh"
    run $CLI doctor
    echo "$output" | grep -q 'WARN: guard-path.sh exists but is not executable'
}

@test "cli: doctor exits non-zero when global install is missing" {
    create_doctor_runtime_stubs "$TEST_TMP"
    export HOME="$TEST_TMP"
    run $CLI doctor
    [ "$status" -ne 0 ]
}

# ── benchmark-ecosystem ─────────────────────────────────────────────────────

@test "cli: help lists benchmark-ecosystem command" {
    run $CLI help
    echo "$output" | grep -q 'benchmark-ecosystem'
}

@test "cli: benchmark-ecosystem offline exits 0" {
    run $CLI benchmark-ecosystem --offline
    [ "$status" -eq 0 ]
}

@test "cli: benchmark-ecosystem offline output contains official Claude Code repo" {
    run $CLI benchmark-ecosystem --offline
    echo "$output" | grep -q 'anthropics/claude-code'
}

@test "cli: benchmark-ecosystem dashboard-json output contains freshness field" {
    run $CLI benchmark-ecosystem --offline --dashboard-json
    [ "$status" -eq 0 ]
    echo "$output" | grep -q '"freshness"'
}

# ── stats ────────────────────────────────────────────────────────────────────

@test "cli: help lists stats command" {
    run $CLI help
    echo "$output" | grep -q 'stats'
}

@test "cli: stats exits 0 with no stats file" {
    run $CLI stats
    [ "$status" -eq 0 ]
    echo "$output" | grep -qi 'no usage stats'
}

@test "cli: stats --reset exits 0" {
    run $CLI stats --reset
    [ "$status" -eq 0 ]
}

# ── create skill ─────────────────────────────────────────────────────────────

@test "cli: help lists create command" {
    run $CLI help
    echo "$output" | grep -q 'create'
}

@test "cli: create skill with linter template" {
    run $CLI create skill test-linter --template=linter --output-dir="$TEST_TMP"
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/test-linter/SKILL.md" ]
    head -1 "$TEST_TMP/test-linter/SKILL.md" | grep -q '^---$'
    grep -q 'name: test-linter' "$TEST_TMP/test-linter/SKILL.md"
}

@test "cli: create skill with knowledge template" {
    run $CLI create skill test-knowledge --template=knowledge --output-dir="$TEST_TMP"
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/test-knowledge/SKILL.md" ]
    grep -q 'user-invocable: false' "$TEST_TMP/test-knowledge/SKILL.md"
}

@test "cli: create skill without template fails" {
    run $CLI create skill test-no-template --output-dir="$TEST_TMP"
    [ "$status" -ne 0 ]
}

@test "cli: create skill with invalid template fails" {
    run $CLI create skill test-bad --template=nonexistent --output-dir="$TEST_TMP"
    [ "$status" -ne 0 ]
}

@test "cli: create skill with duplicate name fails" {
    mkdir -p "$TEST_TMP/test-dup"
    run $CLI create skill test-dup --template=linter --output-dir="$TEST_TMP"
    [ "$status" -ne 0 ]
}

@test "cli: create without subcommand fails" {
    run $CLI create
    [ "$status" -ne 0 ]
}

# ── benchmark --my-config ────────────────────────────────────────────────────

@test "cli: help lists benchmark command" {
    run $CLI help
    echo "$output" | grep -q 'benchmark'
}

@test "cli: benchmark --my-config exits 0" {
    run $CLI benchmark --my-config
    [ "$status" -eq 0 ]
}

@test "cli: benchmark --my-config shows coverage section" {
    run $CLI benchmark --my-config
    echo "$output" | grep -q 'Coverage'
}

@test "cli: benchmark --my-config shows ecosystem comparison" {
    run $CLI benchmark --my-config
    echo "$output" | grep -q 'Ecosystem Comparison'
}

# ── sync ─────────────────────────────────────────────────────────────────────

@test "cli: help lists sync command" {
    run $CLI help
    echo "$output" | grep -q 'sync'
}

@test "cli: sync without flags exits non-zero" {
    run $CLI sync
    [ "$status" -ne 0 ]
}

@test "cli: sync --export exits 0" {
    run $CLI sync --export
    [ "$status" -eq 0 ]
}

@test "cli: sync --export outputs valid JSON" {
    run $CLI sync --export
    echo "$output" | python3 -c "import json,sys; json.load(sys.stdin)"
}

@test "cli: sync --export includes schema_version" {
    run $CLI sync --export
    echo "$output" | grep -q '"schema_version"'
}

# ── CI action ────────────────────────────────────────────────────────────────

@test "action.yml exists and is non-empty" {
    [ -s "$TOOLKIT_DIR/action.yml" ]
}

@test "cli: sync export+import roundtrip preserves rules" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit/rules"
    printf '# Test Rule\nDo something.' > "$TEST_TMP/.softspark/ai-toolkit/rules/test-rule.md"

    run $CLI sync --export
    echo "$output" > "$TEST_TMP/sync-snapshot.json"

    mv "$TEST_TMP/.softspark/ai-toolkit/rules" "$TEST_TMP/.softspark/ai-toolkit/rules-bak"

    run $CLI sync --import "$TEST_TMP/sync-snapshot.json"
    [ "$status" -eq 0 ]

    [ -f "$TEST_TMP/.softspark/ai-toolkit/rules/test-rule.md" ]
    grep -q 'Test Rule' "$TEST_TMP/.softspark/ai-toolkit/rules/test-rule.md"
}

# ── track-usage hook ──────────────────────────────────────────────────────────

@test "track-usage.sh records skill invocation" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
    echo '{"prompt":"/commit some message"}' | HOME="$TEST_TMP" \
        bash "$TOOLKIT_DIR/app/hooks/track-usage.sh"
    [ -f "$TEST_TMP/.softspark/ai-toolkit/stats.json" ]
    grep -q '"commit"' "$TEST_TMP/.softspark/ai-toolkit/stats.json"
}

@test "track-usage.sh ignores non-slash prompts" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
    echo '{"prompt":"just a regular question"}' | HOME="$TEST_TMP" \
        bash "$TOOLKIT_DIR/app/hooks/track-usage.sh"
    [ ! -f "$TEST_TMP/.softspark/ai-toolkit/stats.json" ]
}

@test "cli: stats reads existing stats file" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
    printf '{"commit": {"count": 5, "last_used": "2026-03-29 10:00:00"}}' > "$TEST_TMP/.softspark/ai-toolkit/stats.json"
    run $CLI stats
    [ "$status" -eq 0 ]
    echo "$output" | grep -q 'commit'
    echo "$output" | grep -q '5'
}

@test "cli: stats --summary reports product telemetry" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
    printf '{"commit": {"count": 5, "last_used": "2026-04-23 10:00:00"}, "review": {"count": 2, "last_used": "2026-04-22 10:00:00"}}' > "$TEST_TMP/.softspark/ai-toolkit/stats.json"
    run $CLI stats --summary
    [ "$status" -eq 0 ]
    echo "$output" | grep -q 'Product Telemetry'
    echo "$output" | grep -q 'Total invocations: 7'
    echo "$output" | grep -q 'Unique skills used: 2'
    echo "$output" | grep -q 'Unused catalog skills:'
}

@test "cli: stats --summary --json emits machine-readable telemetry" {
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
    printf '{"commit": {"count": 5, "last_used": "2026-04-23 10:00:00"}}' > "$TEST_TMP/.softspark/ai-toolkit/stats.json"
    run $CLI stats --summary --json
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "import json,sys; d=json.load(sys.stdin); assert d['totalInvocations'] == 5 and d['uniqueSkillsUsed'] == 1"
}

@test "npm generate:all runs every directory-based rule generator (custom-rule propagation)" {
    run python3 -c "
import json, sys
with open('$TOOLKIT_DIR/package.json') as f:
    scripts = json.load(f)['scripts']
gen_all = scripts['generate:all']
required = [
    'generate:cursor-mdc',
    'generate:windsurf-rules',
    'generate:roo-rules',
    'generate:augment-rules',
    'generate:antigravity',
    'generate:cline',
    'generate:cline-hooks',
    'generate:opencode-agents',
    'generate:opencode-commands',
    'generate:opencode-skills',
]
missing = [name for name in required if name not in gen_all]
assert not missing, f'generate:all missing generators: {missing}'
print('ok')
"
    [ "$status" -eq 0 ]
    [ "$output" = "ok" ]
}

@test "npm generate:all refreshes generated language-rules skills before docs" {
    run python3 -c "
import json
with open('$TOOLKIT_DIR/package.json') as f:
    gen_all = json.load(f)['scripts']['generate:all']
assert 'generate:language-rules' in gen_all, gen_all
assert gen_all.index('generate:language-rules') < gen_all.index('generate:llms'), gen_all
print('ok')
"
    [ "$status" -eq 0 ]
    [ "$output" = "ok" ]
}

@test "install refuses a bare word that is not an existing directory" {
    # `ai-toolkit install <pack>` reads like `plugin install <pack>` and used to
    # write a full toolkit tree into ./<pack>.
    d="$(mktemp -d)"
    run bash -c "cd '$d' && HOME='$d' python3 '$TOOLKIT_DIR/scripts/install.py' some-pack-name 2>&1"
    [ "$status" -ne 0 ]
    case "$output" in
        *"Refusing to install into a new directory"*) ;;
        *) echo "expected a refusal, got: $output"; return 1 ;;
    esac
    [ ! -e "$d/some-pack-name" ]
}

@test "install still accepts an explicit relative path and an existing directory" {
    d="$(mktemp -d)"
    mkdir -p "$d/explicit" "$d/existing"
    run bash -c "cd '$d' && HOME='$d' python3 '$TOOLKIT_DIR/scripts/install.py' ./explicit --dry-run 2>&1 | head -1"
    [ "$status" -eq 0 ]
    run bash -c "cd '$d' && HOME='$d' python3 '$TOOLKIT_DIR/scripts/install.py' existing --dry-run 2>&1 | head -1"
    [ "$status" -eq 0 ]
}
