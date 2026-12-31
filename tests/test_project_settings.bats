#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# .ai-toolkit/config.json seen from outside: CLI, install, update and hooks.
# Rules of the file itself: tests/python/test_project_settings.py and test_project_gate.py.

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"
HOOKS_DIR="$TOOLKIT_DIR/app/hooks"
CLI="$TOOLKIT_DIR/bin/ai-toolkit.js"
VERSION="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$TOOLKIT_DIR/package.json")"

setup() {
    TEST_TMP="$(mktemp -d)"
    export HOME="$TEST_TMP/home"
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    unset AI_TOOLKIT_HOME AI_TOOLKIT_DISABLED_HOOKS AI_TOOLKIT_LOOP_WINDOW AI_TOOLKIT_LOOP_THRESHOLD
    unset AI_TOOLKIT_PHPSTAN_MEMORY AI_TOOLKIT_HOOK_FORMAT AI_TOOLKIT_HOOK_QUIET AI_TOOLKIT_HOOK_VERBOSE
    export TOOLKIT_HOOK_PROFILE="standard"
    PROJECT="$TEST_TMP/project"
    mkdir -p "$HOME/.softspark/ai-toolkit" "$HOME/.claude" "$PROJECT/.ai-toolkit" "$TEST_TMP/bin"
    cd "$PROJECT"
    git init -q
}

teardown() {
    cd /
    rm -rf "$TEST_TMP"
}

configure() {
    printf '%s\n' "$1" > "$PROJECT/.ai-toolkit/config.json"
}

# An executable $1 that logs its arguments and exits $2.
stub() {
    printf '#!/usr/bin/env bash\necho "$*" >> "%s/args.log"\nexit %s\n' "$TEST_TMP" "$2" > "$TEST_TMP/bin/$1"
    chmod +x "$TEST_TMP/bin/$1"
}

lines() {
    local i
    for ((i = 0; i < $2; i++)); do echo "x = $i"; done > "$PROJECT/$1"
}

edited() {
    python3 "$TOOLKIT_DIR/scripts/session_state.py" append --tool Edit --path "$PROJECT/$1" --session-id s1
}

# stdout in $output, stderr in $TEST_TMP/stderr
stop_gate() {
    run bash -c "echo '{\"session_id\":\"s1\"}' | PATH='$TEST_TMP/bin:$PATH' bash '$HOOKS_DIR/quality-gate.sh' 2>'$TEST_TMP/stderr'"
}

guard_config() {
    run bash -c "echo '{\"tool_input\":{\"file_path\":\"$1\"}}' | bash '$HOOKS_DIR/guard-config.sh'"
}

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

@test "config show: lists values with their source and reason" {
    configure '{"version":1,"settings":{"files.maxLines":1200},"reasons":{"files.maxLines":"Generated forms stay together."}}'
    AI_TOOLKIT_LOOP_WINDOW=9 run node "$CLI" config show
    [ "$status" -eq 0 ]
    [[ "$output" == *"1200  (project, default 1000)"* ]]
    [[ "$output" == *"loosened: Generated forms stay together."* ]]
    [[ "$output" == *"9  (environment AI_TOOLKIT_LOOP_WINDOW, default 6)"* ]]
    [[ "$output" == *"120  (default)"* ]]
}

@test "config show --json: is machine-readable and reports problems with exit 2" {
    configure '{"version":1,"toolkit":"0.0.1"}'
    run node "$CLI" config show --json
    [ "$status" -eq 2 ]
    printf '%s' "$output" | python3 -c '
import json, sys
data = json.load(sys.stdin)
assert data["toolkit"]["pinned"] == "0.0.1" and len(data["problems"]) == 1
assert {"key", "value", "source", "default", "loosened", "reason", "description"} == set(data["settings"][0])
'
}

@test "config get: prints one value, and fails on an invalid file or an unknown key" {
    run node "$CLI" config get files.maxLines
    [ "$status" -eq 0 ]
    [ "$output" = "1000" ]
    run node "$CLI" config get files.nothing
    [ "$status" -eq 2 ]
    configure '{"version":1,"settings":{"files.maxLines":0}}'
    run node "$CLI" config get files.maxLines
    [ "$status" -eq 2 ]
}

@test "config check and validate: cover the settings file without .softspark-toolkit.json" {
    run node "$CLI" config check
    [ "$status" -eq 2 ]
    configure "{\"version\":1,\"toolkit\":\"$VERSION\"}"
    run node "$CLI" config check
    [ "$status" -eq 0 ]
    run node "$CLI" config validate
    [ "$status" -eq 0 ]
    configure '{"version":1,"toolkit":"0.0.1"}'
    run node "$CLI" config check
    [ "$status" -eq 1 ]
    [[ "$output" == *"pins ai-toolkit 0.0.1"* ]]
    run node "$CLI" config validate
    [ "$status" -eq 1 ]
}

@test "config validate: names fields of .softspark-toolkit.json that have no effect" {
    echo '{"agents":{"disabled":["data-analyst"]}}' > .softspark-toolkit.json
    run node "$CLI" config validate
    [ "$status" -eq 0 ]
    [[ "$output" == *"'agents' has no effect"* ]]
    [[ "$output" != *"'overrides' has no effect"* ]]
}

@test "gate run: exit code reaches the shell through the CLI" {
    lines big.py 11
    configure '{"version":1,"settings":{"files.maxLines":10,"gates.fileSize.mode":"block"}}'
    run node "$CLI" gate run
    [ "$status" -eq 1 ]
    [[ "$output" == *"big.py: 11 lines, limit 10"* ]]
    configure '{"version":1,"settings":{"nope":1}}'
    run node "$CLI" gate run
    [ "$status" -eq 2 ]
}

# ---------------------------------------------------------------------------
# Install and update
# ---------------------------------------------------------------------------

@test "install --local: another pinned version stops before anything is written" {
    configure '{"version":1,"toolkit":"0.0.1"}'
    run python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global
    [ "$status" -eq 1 ]
    [[ "$output" == *"Nothing installed in this project"* ]]
    [ ! -e .claude ]
    [ ! -e "$HOME/.softspark/ai-toolkit/projects.json" ]
}

@test "install --local: the pinned version installs and leaves the settings file alone" {
    configure "{\"version\":1,\"toolkit\":\"$VERSION\"}"
    cp .ai-toolkit/config.json "$TEST_TMP/before.json"
    run python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global
    [ "$status" -eq 0 ]
    [ -d .claude ]
    cmp .ai-toolkit/config.json "$TEST_TMP/before.json"
}

@test "update_projects: skips a project that pins another version without failing" {
    python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global >/dev/null
    configure '{"version":1,"toolkit":"0.0.1"}'
    mv .claude "$TEST_TMP/claude-before"
    run python3 "$TOOLKIT_DIR/scripts/update_projects.py"
    [ "$status" -eq 0 ]
    [[ "$output" == *"Skipped: This project pins ai-toolkit 0.0.1"* ]]
    [[ "$output" == *"Updated: 0/1 projects (1 skipped, other version pinned)"* ]]
    [ ! -e .claude ]
}

@test "install: a wrong pin stops before the legacy data directory is migrated" {
    local flags
    configure '{"version":1,"toolkit":"0.0.1"}'
    rmdir "$HOME/.softspark/ai-toolkit" "$HOME/.softspark"
    mkdir -p "$HOME/.ai-toolkit/rules"
    echo "mine" > "$HOME/.ai-toolkit/rules/mine.md"
    for flags in "--local" "--lang python" "--auto-detect"; do
        # shellcheck disable=SC2086
        run python3 "$TOOLKIT_DIR/scripts/install.py" $flags --no-global
        [ "$status" -eq 1 ] || { echo "installed: $flags"; return 1; }
        [ ! -e "$HOME/.softspark" ] || { echo "migrated: $flags"; return 1; }
        [ -f "$HOME/.ai-toolkit/rules/mine.md" ]
    done
}

@test "update_projects: an invalid file fails that project and not the others" {
    mkdir "$TEST_TMP/healthy"
    python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global >/dev/null
    (cd "$TEST_TMP/healthy" && git init -q && python3 "$TOOLKIT_DIR/scripts/install.py" --local --no-global >/dev/null)
    local content
    for content in '{"version":1,"toolkit":"v6.11.0"}' "$(python3 -c 'print("[" * 100000)')"; do
        configure "$content"
        run python3 "$TOOLKIT_DIR/scripts/update_projects.py"
        [ "$status" -eq 1 ]
        [[ "$output" == *"Updated: 1/2 projects"* ]]
        [[ "$output" != *Traceback* ]]
    done
}

# ---------------------------------------------------------------------------
# Hooks
# ---------------------------------------------------------------------------

@test "quality-gate: an oversized file edited in the session blocks the stop" {
    lines big.py 11
    lines other.py 11
    edited big.py
    configure '{"version":1,"settings":{"files.maxLines":10,"gates.fileSize.mode":"block"}}'
    stop_gate
    [ "$status" -eq 2 ]
    grep -q "big.py: 11 lines, limit 10" "$TEST_TMP/stderr"
    run grep -q "other.py" "$TEST_TMP/stderr"
    [ "$status" -eq 1 ]
}

@test "quality-gate: a wrong version does not switch the size gates off" {
    lines big.py 11
    edited big.py
    configure '{"version":1,"toolkit":"0.0.1","settings":{"files.maxLines":10,"gates.fileSize.mode":"block"}}'
    stop_gate
    [ "$status" -eq 2 ]
    grep -q "big.py: 11 lines, limit 10" "$TEST_TMP/stderr"
    grep -q "PROJECT SETTINGS: This project pins ai-toolkit 0.0.1" "$TEST_TMP/stderr"
}

@test "quality-gate: a size gate set to warn reaches the user and does not block" {
    lines big.py 11
    edited big.py
    configure '{"version":1,"settings":{"files.maxLines":10,"gates.fileSize.mode":"warn"}}'
    stop_gate
    [ "$status" -eq 0 ]
    [[ "$output" == *systemMessage*"big.py: 11 lines"* ]]
}

@test "quality-gate: without a settings file a huge file passes in silence" {
    lines big.py 2000
    edited big.py
    stop_gate
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -s "$TEST_TMP/stderr" ]
}

@test "quality-gate: ruff follows its mode" {
    stub ruff 1
    touch ruff.toml setup.py
    stop_gate
    [ "$status" -eq 2 ]
    configure '{"version":1,"settings":{"gates.ruff.mode":"warn"},"reasons":{"gates.ruff.mode":"Old findings are cleaned up first."}}'
    stop_gate
    [ "$status" -eq 0 ]
    [[ "$output" == *"QUALITY GATE WARNING: ruff found errors"* ]]
    rm "$TEST_TMP/args.log"
    configure '{"version":1,"settings":{"gates.ruff.mode":"off"},"reasons":{"gates.ruff.mode":"Ruff runs in its own CI job here."}}'
    stop_gate
    [ "$status" -eq 0 ]
    [ ! -e "$TEST_TMP/args.log" ]
}

@test "quality-gate: mypy can block outside the strict profile" {
    stub mypy 1
    touch setup.py
    mkdir src
    stop_gate
    [ "$status" -eq 0 ]
    [ ! -e "$TEST_TMP/args.log" ]
    configure '{"version":1,"settings":{"gates.mypy.mode":"block"}}'
    stop_gate
    [ "$status" -eq 2 ]
}

@test "quality-gate: PHPStan blocks only when the project says so, with its memory limit" {
    touch composer.json
    mkdir -p vendor/bin
    stub phpstan 1
    cp "$TEST_TMP/bin/phpstan" vendor/bin/phpstan
    stop_gate
    [ "$status" -eq 0 ]
    configure '{"version":1,"settings":{"gates.phpstan.mode":"block","phpstan.memory":"2G"}}'
    stop_gate
    [ "$status" -eq 2 ]
    grep -q "PHPStan found errors" "$TEST_TMP/stderr"
    tail -1 "$TEST_TMP/args.log" | grep -q -- "--memory-limit=2G"
}

@test "quality-gate: PHPStan set to block runs next to tsc and ruff" {
    local marker
    mkdir -p vendor/bin node_modules/.bin
    touch composer.json package.json ruff.toml
    stub phpstan 1
    cp "$TEST_TMP/bin/phpstan" vendor/bin/phpstan
    stub npx 0
    stub ruff 0
    cp "$TEST_TMP/bin/npx" node_modules/.bin/tsc
    for marker in tsconfig.json setup.py; do
        rm -f tsconfig.json setup.py "$TEST_TMP/args.log"
        touch "$marker"
        configure '{"version":1,"settings":{"gates.phpstan.mode":"warn"}}'
        stop_gate
        [ "$status" -eq 0 ]
        run grep -q analyse "$TEST_TMP/args.log"
        [ "$status" -eq 1 ]
        configure '{"version":1,"settings":{"gates.phpstan.mode":"block"}}'
        stop_gate
        [ "$status" -eq 2 ] || { echo "not blocked: $marker"; return 1; }
        grep -q "PHPStan found errors" "$TEST_TMP/stderr"
    done
}

@test "quality-check --blocking: PHPStan set to block runs next to tsc and ruff" {
    mkdir -p vendor/bin
    touch composer.json setup.py ruff.toml
    configure '{"version":1,"settings":{"gates.phpstan.mode":"block"}}'
    commit_check() { PATH="$TEST_TMP/bin:$PATH" run bash "$HOOKS_DIR/quality-check.sh" --blocking; }
    tools() { stub ruff "$1"; stub phpstan "$2"; cp "$TEST_TMP/bin/phpstan" vendor/bin/phpstan; }

    tools 0 1; commit_check
    [ "$status" -eq 1 ]
    [[ "$output" == *"ruff: passed"*"PHPStan: FAILED"* ]]
    tools 1 0; commit_check
    [ "$status" -eq 1 ]
    [[ "$output" == *"ruff: FAILED"*"PHPStan: passed"* ]]
    tools 0 0; commit_check
    [ "$status" -eq 0 ]
    # The one that did not run is a skip, never a pass.
    rm vendor/bin/phpstan; commit_check
    [ "$status" -eq 3 ]
    [[ "$output" == *"ruff: passed"*"PHPStan: skipped"* ]]
    tools 0 1; rm .ai-toolkit/config.json; commit_check
    [ "$status" -eq 0 ]
    [[ "$output" != *PHPStan* ]]
}

# The gate for one hook payload.
gate_payload() {
    run bash -c "echo '$1' | PATH='$TEST_TMP/bin:$PATH' bash '$HOOKS_DIR/quality-gate.sh' 2>'$TEST_TMP/stderr'"
}

# The gate for one hook event, given as extra JSON fields.
gate_event() {
    gate_payload "{\"session_id\":\"s1\",$1}"
}

FIRST_STOP='"hook_event_name":"Stop","stop_hook_active":false'

@test "quality-gate: an invalid file blocks the stop once and says what is wrong" {
    local content
    for content in '{"version":1,"settings":{"files.maxLine":700}}' '{' '{"version":1,"toolkit":"v6.11.0"}'; do
        configure "$content"
        gate_event "$FIRST_STOP"
        [ "$status" -eq 2 ] || { echo "not blocked: $content"; return 1; }
        [ -z "$output" ]
        grep -q "QUALITY GATE FAILED: .ai-toolkit/config.json is invalid" "$TEST_TMP/stderr"
        grep -q "PROJECT SETTINGS: .ai-toolkit/config.json is invalid, so the toolkit defaults apply" "$TEST_TMP/stderr"
        gate_event '"hook_event_name":"Stop","stop_hook_active":true'
        [ "$status" -eq 0 ] || { echo "loops: $content"; return 1; }
        [[ "$output" == *systemMessage*"is invalid"* ]]
    done
    configure '{"version":1,"settings":{"files.maxLine":700}}'
    gate_event "$FIRST_STOP"
    grep -q "did you mean 'files.maxLines'" "$TEST_TMP/stderr"
}

@test "quality-gate: an invalid file blocks only a payload that is surely a first stop" {
    local payload
    configure '{'
    for payload in '{' '[]' '' "{$FIRST_STOP} garbage" "{$FIRST_STOP}{" "{$FIRST_STOP}{$FIRST_STOP}" \
        "[{$FIRST_STOP}]" '{"stop_hook_active":false}' '{"hook_event_name":"Stop"}' \
        '{"hook_event_name":"Stop","stop_hook_active":null}' \
        '{"hook_event_name":"Stop","stop_hook_active":1}' \
        '{"hook_event_name":"Stop","stop_hook_active":"false"}' \
        '{"hook_event_name":"Stop","stop_hook_active":"true"}' \
        '{"hook_event_name":["Stop"],"stop_hook_active":false}'; do
        gate_payload "$payload"
        [ "$status" -eq 0 ] || { echo "blocked: $payload"; return 1; }
        [[ "$output" == *systemMessage*"config.json is invalid"* ]]
    done
}

@test "quality-gate: an invalid file only warns on a machine without jq" {
    local dir folders
    configure '{'
    mkdir "$TEST_TMP/nojq"
    IFS=: read -ra folders <<< "$PATH"
    for dir in "${folders[@]}"; do
        ln -s "$dir"/* "$TEST_TMP/nojq/" 2>/dev/null || true
    done
    rm -f "$TEST_TMP/nojq/jq"
    run bash -c "echo '{$FIRST_STOP}' | PATH='$TEST_TMP/nojq' bash '$HOOKS_DIR/quality-gate.sh' 2>'$TEST_TMP/stderr'"
    [ "$status" -eq 0 ]
    [[ "$output" == *systemMessage*"config.json is invalid"* ]]
}

@test "quality-gate: a config that is a folder or a broken link blocks the stop" {
    mkdir .ai-toolkit/config.json
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep -q "not a regular file" "$TEST_TMP/stderr"
    rmdir .ai-toolkit/config.json
    ln -s nowhere .ai-toolkit/config.json
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep -q "not a regular file" "$TEST_TMP/stderr"
}

@test "quality-gate: a key no terminal can print still blocks the stop" {
    configure '{"version":1,"settings":{"\ud800":1}}'
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    configure '{"version":1,"settings":{"zażółć":1}}'
    PYTHONIOENCODING=ascii gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep -q "unknown setting" "$TEST_TMP/stderr"
}

@test "quality-gate: the message shows no full path, value or control character" {
    configure '{"version":1,"settings":{"a\u001b[2Jb":"s3cret-value","files.maxLines":"s3cret-value"}}'
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep -q "PROJECT SETTINGS: .ai-toolkit/config.json" "$TEST_TMP/stderr"
    [ "$(grep -cF "$TEST_TMP" "$TEST_TMP/stderr")" -eq 0 ]
    [ "$(grep -c "s3cret-value" "$TEST_TMP/stderr")" -eq 0 ]
    [ "$(grep -c $'\x1b' "$TEST_TMP/stderr")" -eq 0 ]
}

@test "quality-gate: with another version pinned the last advice is to install it" {
    configure '{"version":1,"toolkit":"99.0.0","settings":{"files.fromTheFuture":1}}'
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep "PROJECT SETTINGS: .*is invalid" "$TEST_TMP/stderr" |
        grep -q "First install the pinned version 99.0.0; do not remove settings\.$"
}

@test "quality-gate: stricter modes in an invalid file do not run and the message says so" {
    mkdir -p src vendor/bin
    touch setup.py composer.json
    stub mypy 1
    stub phpstan 1
    cp "$TEST_TMP/bin/phpstan" vendor/bin/phpstan
    configure '{"version":1,"settings":{"gates.mypy.mode":"block","gates.phpstan.mode":"block"}}'
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    grep -q "PHPStan found errors" "$TEST_TMP/stderr"
    configure '{"version":1,"settings":{"gates.mypy.mode":"block","gates.phpstan.mode":"block","nope":1}}'
    gate_event "$FIRST_STOP"
    [ "$status" -eq 2 ]
    [ "$(grep -c "PHPStan found errors\|mypy found type errors" "$TEST_TMP/stderr")" -eq 0 ]
    grep -q "PROJECT SETTINGS: .*stricter modes this project sets are off too" "$TEST_TMP/stderr"
}

@test "quality-gate: a valid file, no file and a wrong version do not block the stop" {
    configure "{\"version\":1,\"toolkit\":\"$VERSION\"}"
    gate_event '"hook_event_name":"Stop"'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    rm .ai-toolkit/config.json
    gate_event '"hook_event_name":"Stop"'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    configure '{"version":1,"toolkit":"0.0.1"}'
    gate_event '"hook_event_name":"Stop"'
    [ "$status" -eq 0 ]
    [[ "$output" == *"pins ai-toolkit 0.0.1"* ]]
}

@test "quality-gate: an invalid file does not shield the default gates on the second stop" {
    stub ruff 1
    touch ruff.toml setup.py
    configure '{"version":1,"settings":{"gates.ruff.mode":"off"}}'
    gate_event '"hook_event_name":"Stop"'
    [ "$status" -eq 2 ]
    grep -q "PROJECT SETTINGS: .*loosens the toolkit default" "$TEST_TMP/stderr"
    grep -q "ruff found errors" "$TEST_TMP/stderr"
    gate_event '"hook_event_name":"Stop","stop_hook_active":true'
    [ "$status" -eq 0 ]
    [[ "$output" == *"STILL FAILED: ruff found errors"* ]]
}

@test "quality-gate: an invalid file only warns when a task completes" {
    configure '{'
    gate_event '"hook_event_name":"TaskCompleted"'
    [ "$status" -eq 0 ]
    [[ "$output" == *systemMessage*"is invalid"* ]]
    # The failure of a checker still blocks the task.
    stub ruff 1
    touch ruff.toml setup.py
    gate_event '"hook_event_name":"TaskCompleted"'
    [ "$status" -eq 2 ]
    grep -q "ruff found errors" "$TEST_TMP/stderr"
}

@test "quality-gate: a file that cannot be checked here is a warning" {
    configure '{"version":1}'
    printf '#!/usr/bin/env bash\nexit 1\n' > "$TEST_TMP/bin/python3"
    chmod +x "$TEST_TMP/bin/python3"
    gate_event '"hook_event_name":"Stop"'
    [ "$status" -eq 0 ]
    [[ "$output" == *"could not be read"* ]]
}

@test "quality-check --blocking: warn lets a commit through and off is a skip" {
    stub ruff 1
    touch ruff.toml setup.py
    configure '{"version":1,"settings":{"gates.ruff.mode":"warn"},"reasons":{"gates.ruff.mode":"Old findings are cleaned up first."}}'
    PATH="$TEST_TMP/bin:$PATH" run bash "$HOOKS_DIR/quality-check.sh" --blocking
    [ "$status" -eq 0 ]
    [[ "$output" == *"ruff: FAILED"*"not blocking"* ]]
    configure '{"version":1,"settings":{"gates.ruff.mode":"off"},"reasons":{"gates.ruff.mode":"Ruff runs in its own CI job here."}}'
    PATH="$TEST_TMP/bin:$PATH" run bash "$HOOKS_DIR/quality-check.sh" --blocking
    [ "$status" -eq 3 ]
}

@test "quality-check --blocking: PHPStan's default mode written out does not free commits" {
    touch composer.json
    mkdir -p vendor/bin
    stub phpstan 1
    cp "$TEST_TMP/bin/phpstan" vendor/bin/phpstan
    configure '{"version":1,"settings":{"gates.phpstan.mode":"warn"}}'
    run bash "$HOOKS_DIR/quality-check.sh" --blocking
    [ "$status" -eq 1 ]
}

@test "loop-guard: takes the threshold of the project" {
    configure '{"version":1,"settings":{"loopGuard.threshold":2}}'
    local input='{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"make same"}}'
    for _ in 1 2; do
        run bash -c "echo '$input' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh'"
    done
    [[ "$output" == *"repeated 2x"* ]]
}

@test "loop-guard: an invalid environment value counts as none" {
    configure '{"version":1,"settings":{"loopGuard.threshold":2}}'
    local input='{"session_id":"s1","tool_name":"Bash","tool_input":{"command":"make same"}}' value
    for value in many 0 1 101 -3; do
        rm -f "$HOME/.softspark/ai-toolkit/sessions/s1-actions.log"
        for _ in 1 2; do
            run bash -c "echo '$input' | AI_TOOLKIT_LOOP_THRESHOLD=$value AI_TOOLKIT_LOOP_WINDOW=$value AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh' 2>&1"
        done
        [[ "$output" == *"repeated 2x within the last 6 steps"* ]] || { echo "$value: $output"; return 1; }
        [[ "$output" != *"integer expression"* ]]
    done
}

@test "hooks: find the settings when the session starts in a linked folder" {
    configure '{"version":1,"toolkit":"0.0.1"}'
    mkdir -p "$PROJECT/src/deep"
    ln -s "$PROJECT/src/deep" "$TEST_TMP/shortcut"
    cd "$TEST_TMP/shortcut"
    run bash -c "echo '{}' | bash '$HOOKS_DIR/session-start.sh'"
    [[ "$output" == *"This project pins ai-toolkit 0.0.1"* ]]
}

@test "session-start: names another pinned version, and is silent when it matches" {
    configure '{"version":1,"toolkit":"0.0.1"}'
    run bash -c "echo '{}' | bash '$HOOKS_DIR/session-start.sh'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"This project pins ai-toolkit 0.0.1"* ]]
    configure "{\"version\":1,\"toolkit\":\"$VERSION\"}"
    run bash -c "echo '{}' | bash '$HOOKS_DIR/session-start.sh'"
    [[ "$output" != *"pins ai-toolkit"* ]]
}

@test "deployed hooks: read the settings and the installed version without the package" {
    local runtime="$HOME/.softspark/ai-toolkit"
    mkdir -p "$runtime/hooks" "$runtime/scripts"
    cp "$HOOKS_DIR"/*.sh "$runtime/hooks/"
    python3 -c '
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/scripts")
from install_steps.hooks import _copy_hook_runtime_scripts
_copy_hook_runtime_scripts(Path(sys.argv[2]))' "$TOOLKIT_DIR" "$runtime/scripts"
    echo '{"installed_version":"1.2.3"}' > "$runtime/state.json"
    configure '{"version":1,"toolkit":"1.2.3","settings":{"files.maxLines":10,"gates.fileSize.mode":"block"}}'
    lines big.py 11
    edited big.py
    HOOKS_DIR="$runtime/hooks"
    stop_gate
    [ "$status" -eq 2 ]
    grep -q "big.py: 11 lines, limit 10" "$TEST_TMP/stderr"
    run grep -q "pins ai-toolkit" "$TEST_TMP/stderr"
    [ "$status" -eq 1 ]
}

@test "guard-config: blocks the settings file, also by other spellings, and nothing else" {
    ln -s .ai-toolkit "$PROJECT/linked"
    local path
    for path in "$PROJECT/.ai-toolkit/config.json" ".ai-toolkit/config.json" "$PROJECT/.AI-Toolkit/Config.json" \
        "$PROJECT/linked/config.json" "$PROJECT/.ai-toolkit/./config.json"; do
        guard_config "$path"
        [ "$status" -eq 2 ] || { echo "not blocked: $path"; return 1; }
    done
    for path in "$PROJECT/.ai-toolkit/autonomous.json" "$PROJECT/config.json"; do
        guard_config "$path"
        [ "$status" -eq 0 ] || { echo "blocked: $path"; return 1; }
    done
}

@test "guard-config: follows links and .. to the settings file, from the session's folder" {
    configure '{"version":1}'
    ln -s .ai-toolkit/config.json notes.json
    ln -s notes.json twice.json
    ln "$PROJECT/.ai-toolkit/config.json" hard.json
    ln -s .ai-toolkit/later/config.json fine.json
    local path
    for path in "$PROJECT/notes.json" "$PROJECT/twice.json" "$PROJECT/hard.json" \
        "$PROJECT/.ai-toolkit/missing/../config.json" "$PROJECT/src/../.ai-toolkit/config.json"; do
        guard_config "$path"
        [ "$status" -eq 2 ] || { echo "not blocked: $path"; return 1; }
    done
    guard_config "$PROJECT/fine.json"
    [ "$status" -eq 0 ]
    cd /
    run bash -c "echo '{\"cwd\":\"$PROJECT/.ai-toolkit\",\"tool_input\":{\"file_path\":\"config.json\"}}' | bash '$HOOKS_DIR/guard-config.sh'"
    [ "$status" -eq 2 ]
    # Not there yet: creating it through a link is a change too.
    rm "$PROJECT/.ai-toolkit/config.json"
    guard_config "$PROJECT/notes.json"
    [ "$status" -eq 2 ]
}

# An MCP call, given as "tool|input object".
mcp_tool() {
    printf '{"cwd":"%s","tool_name":"mcp__files__%s","tool_input":%s}' "$PROJECT" "${1%%|*}" "${1#*|}" > "$TEST_TMP/payload"
    run bash "$HOOKS_DIR/guard-config.sh" < "$TEST_TMP/payload"
}

# expect_calls STATUS CALL... names every call that ends otherwise.
expect_calls() {
    local expected="$1" call wrong=0
    shift
    for call in "$@"; do
        mcp_tool "$call"
        [ "$status" -eq "$expected" ] || { echo "exit $status, not $expected: $call"; wrong=1; }
    done
    return "$wrong"
}

@test "guard-config: a path with a line end is blocked, not skipped" {
    configure '{"version":1}'
    ln -s .ai-toolkit $'line\nend'
    expect_calls 2 'write_file|{"path":"line\nend/config.json"}' \
        'write_file|{"path":".ai-toolkit/config.json\n"}' \
        'write_files|{"paths":["a.txt","line\nend/config.json"]}' \
        'create_file|{"pathInProject":"line\nend/config.json"}' \
        'move_file|{"source":"new.json","destination":"line\nend/config.json"}' \
        'move_file|{"source":"line\nend/config.json","destination":"old.json"}'
    run bash "$HOOKS_DIR/guard-config.sh" <<< '{"tool_name":"Write","tool_input":{"file_path":"line\nend/config.json"}}'
    [ "$status" -eq 2 ]
    [[ "$output" == *"line break"* ]]
    # The text of a change is no path.
    expect_calls 0 'edit_cell|{"path":"a.ipynb","source":"x = 1\ny = 2"}' \
        'replace_text|{"path":"a.md","from":"a\nb","to":"c\nd"}' \
        'write_file|{"path":"a.md","content":"a\nb"}'
}

@test "guard-config: a link to a name with a line end leads to the settings file" {
    ln -s $'last\n' first.json
    ln -s .ai-toolkit/config.json $'last\n'
    guard_config "$PROJECT/first.json"
    [ "$status" -eq 2 ]
}

@test "guard-config: blocks MCP tools that change the folder of the settings file or one above" {
    configure '{"version":1}'
    mkdir -p src
    ln -s .ai-toolkit linked
    expect_calls 2 'delete_directory|{"path":".ai-toolkit"}' \
        'delete_directory|{"path":".ai-toolkit/"}' \
        'delete_file|{"file_path":".ai-toolkit"}' \
        'remove_directory|{"dir":"linked"}' \
        'remove_directory|{"directory":"src/../.ai-toolkit"}' \
        'delete_folders|{"folders":["src",".ai-toolkit"]}' \
        'delete_files|{"paths":["src",".ai-toolkit"]}' \
        'find_and_delete|{"path":".ai-toolkit"}' \
        'rename_directory|{"from":".ai-toolkit","to":"old"}' \
        'create_new_file|{"directory":".ai-toolkit","name":"config.json"}' \
        'delete_directory|{"path":"."}' \
        "delete_directory|{\"path\":\"$PROJECT\"}" \
        "delete_directory|{\"target\":\"$TEST_TMP\"}" \
        "move_directory|{\"source\":\"$PROJECT\",\"destination\":\"$TEST_TMP/old\"}" \
        'replace_in_files|{"directory":"."}'
}

@test "guard-config: other folders and calls that only name the project stay free" {
    configure '{"version":1}'
    mkdir -p src
    expect_calls 0 'delete_directory|{"path":"src"}' \
        'create_directory|{"path":".ai-toolkit"}' \
        'create_new_file|{"directory":".","name":"a.txt"}' \
        "create_new_file|{\"projectPath\":\"$PROJECT\",\"pathInProject\":\"a.txt\"}" \
        "delete_branch|{\"repo_path\":\"$PROJECT\",\"branch\":\"old\"}" \
        "rename_symbol|{\"projectPath\":\"$PROJECT\",\"pathInProject\":\"src/a.py\"}" \
        "move_file|{\"source\":\"src/a.txt\",\"destination\":\"$PROJECT\"}" \
        'delete_file|{"path":".ai-toolkit/autonomous.json"}'
    rm .ai-toolkit/config.json
    expect_calls 0 'delete_directory|{"path":"."}'
}

@test "guard-config: blocks MCP tools that write the settings file and lets them read it" {
    configure '{"version":1}'
    local settings="$PROJECT/.ai-toolkit/config.json" case
    for case in "write_file|{\"path\":\"$settings\",\"content\":\"{}\"}" \
        "edit_file|{\"path\":\"$settings\",\"edits\":[]}" \
        "move_file|{\"source\":\"$PROJECT/new.json\",\"destination\":\"$settings\"}" \
        "move_file|{\"source\":\"$settings\",\"destination\":\"$PROJECT/old.json\"}" \
        "move_file|{\"source\":\"$PROJECT/.ai-toolkit\",\"destination\":\"$PROJECT/old\"}" \
        "write_files|{\"files\":[{\"path\":\"a.txt\"},{\"path\":\"$settings\"}]}" \
        "find_and_replace|{\"filePath\":\"$settings\"}" \
        "replace_content|{\"relative_path\":\".ai-toolkit/config.json\"}"; do
        mcp_tool "$case"
        [ "$status" -eq 2 ] || { echo "not blocked: $case"; return 1; }
    done
    for case in "read_text_file|{\"path\":\"$settings\"}" "read_multiple_files|{\"paths\":[\"$settings\"]}" \
        "create_directory|{\"path\":\"$PROJECT/.ai-toolkit\"}" \
        "edit_cell|{\"path\":\"a.ipynb\",\"source\":\"x = 1\\n.ai-toolkit/config.json\\n\"}" \
        "write_file|{\"path\":\"a.md\",\"content\":\".ai-toolkit/config.json\"}"; do
        mcp_tool "$case"
        [ "$status" -eq 0 ] || { echo "blocked: $case"; return 1; }
    done
}

@test "guard-config: its matcher covers MCP tools that write and not those that read" {
    python3 - "$TOOLKIT_DIR/app/hooks.json" "$TOOLKIT_DIR/app/claude-app/hooks/hooks.json" <<'PY'
import json
import re
import sys

for name in sys.argv[1:]:
    with open(name, encoding="utf-8") as handle:
        groups = json.load(handle)["hooks"]["PreToolUse"]
    matcher = next(g["matcher"] for g in groups if "guard-config.sh" in g["hooks"][0]["command"])
    for tool in ("Edit", "Write", "MultiEdit", "mcp__filesystem__write_file", "mcp__filesystem__edit_file",
                 "mcp__filesystem__move_file", "mcp__ide__create_new_file", "mcp__code__replace_content"):
        assert re.fullmatch(matcher, tool), tool
    for tool in ("Read", "Bash", "mcp__filesystem__read_text_file", "mcp__filesystem__list_directory"):
        assert not re.fullmatch(matcher, tool), tool
PY
}
