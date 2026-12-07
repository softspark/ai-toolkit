#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# test_test_cohesion_hook.bats — Tests for app/hooks/test-cohesion.sh
# Run with: bats tests/test_test_cohesion_hook.bats

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"
HOOK="$TOOLKIT_DIR/app/hooks/test-cohesion.sh"

setup() {
    TEST_TMP="$(mktemp -d)"
    REPO="$TEST_TMP/repo"
    mkdir -p "$REPO/.claude" "$REPO/src" "$REPO/tests"
    cd "$REPO"
    git init -q . 2>/dev/null
    export HOME="$TEST_TMP"
    export TOOLKIT_HOOK_PROFILE="standard"
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    unset CLAUDE_HOOK_BOOTSTRAP CLAUDE_SKIP_COHESION
}

teardown() {
    rm -rf "$TEST_TMP"
}

write_map() {
    cat > "$REPO/.claude/test-cohesion-map.json"
}

call_hook() {
    local path="$1"
    run bash -c "cd '$REPO' && echo '{\"tool_input\":{\"file_path\":\"$path\"}}' | bash '$HOOK'"
}

@test "test-cohesion: no map → no-op (exit 0)" {
    rm -f "$REPO/.claude/test-cohesion-map.json"
    AI_TOOLKIT_DIR="$REPO" call_hook "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: changed path not matching map → exit 0" {
    write_map <<'EOF'
[{"match":"app/*.sh","tests":["tests/none.bats"],"runner":"bats","command":"true"}]
EOF
    call_hook "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: passing related command → exit 0" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"true"}]
EOF
    call_hook "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: failing related command → exit 2 (BLOCK)" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    call_hook "$REPO/src/foo.py"
    [ "$status" -eq 2 ]
}

# PATH that keeps every tool except bats, so the test never uninstalls anything.
path_without_bats() {
    local bin="$TEST_TMP/no-bats-bin" dir tool
    mkdir -p "$bin"
    local IFS=:
    for dir in $PATH; do
        [ -d "$dir" ] || continue
        for tool in "$dir"/*; do
            [ -x "$tool" ] && [ ! -d "$tool" ] || continue
            [ "${tool##*/}" = "bats" ] && continue
            [ -e "$bin/${tool##*/}" ] || ln -s "$tool" "$bin/${tool##*/}"
        done
    done
    echo "$bin"
}

# Runs the hook with stdout in $output and stderr in $TEST_TMP/stderr.
call_hook_split() {
    local path="$1"
    run bash -c "cd '$REPO' && echo '{\"tool_input\":{\"file_path\":\"$path\"}}' | bash '$HOOK' 2>'$TEST_TMP/stderr'"
}

@test "test-cohesion: a missing runner warns as skipped with a systemMessage instead of blocking" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":["tests/test_foo.bats"],"runner":"bats"}]
EOF
    local no_bats_path
    no_bats_path="$(path_without_bats)"
    PATH="$no_bats_path" call_hook_split "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
    grep -q "test-cohesion: SKIPPED — bats is not installed" "$TEST_TMP/stderr"
    ! grep -q "BLOCKED" "$TEST_TMP/stderr"
    printf '%s' "$output" | python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
assert set(data) == {"systemMessage"}, data
assert "SKIPPED" in data["systemMessage"] and "bats tests/test_foo.bats" in data["systemMessage"], data
'
}

@test "test-cohesion: a command exiting 127 warns as skipped" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"bash -c 'exit 127'"}]
EOF
    call_hook_split "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
    grep -q "is not installed" "$TEST_TMP/stderr"
    printf '%s' "$output" | python3 -c 'import json, sys; assert "SKIPPED" in json.loads(sys.stdin.read())["systemMessage"]'
}

@test "test-cohesion: adapters with their own output format get no systemMessage" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"bash -c 'exit 127'"}]
EOF
    AI_TOOLKIT_HOOK_FORMAT=json call_hook_split "$REPO/src/foo.py"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    grep -q "SKIPPED" "$TEST_TMP/stderr"
}

@test "test-cohesion: failing tests still block without a systemMessage" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    call_hook_split "$REPO/src/foo.py"
    [ "$status" -eq 2 ]
    [ -z "$output" ]
    grep -q "test-cohesion: BLOCKED" "$TEST_TMP/stderr"
    ! grep -q "SKIPPED" "$TEST_TMP/stderr"
}

@test "test-cohesion: CLAUDE_SKIP_COHESION=1 bypasses" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    CLAUDE_SKIP_COHESION=1 run bash -c "cd '$REPO' && echo '{\"tool_input\":{\"file_path\":\"$REPO/src/foo.py\"}}' | bash '$HOOK'"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: CLAUDE_HOOK_BOOTSTRAP=1 bypasses (for hook self-edits)" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    CLAUDE_HOOK_BOOTSTRAP=1 run bash -c "cd '$REPO' && echo '{\"tool_input\":{\"file_path\":\"$REPO/src/foo.py\"}}' | bash '$HOOK'"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: minimal profile skips entirely" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    TOOLKIT_HOOK_PROFILE=minimal run bash -c "cd '$REPO' && echo '{\"tool_input\":{\"file_path\":\"$REPO/src/foo.py\"}}' | bash '$HOOK'"
    [ "$status" -eq 0 ]
}

@test "test-cohesion: paths outside repo root are ignored" {
    write_map <<'EOF'
[{"match":"src/*.py","tests":[],"runner":"custom","command":"false"}]
EOF
    call_hook "/tmp/outside/foo.py"
    [ "$status" -eq 0 ]
}
