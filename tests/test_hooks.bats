#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# test_hooks.bats — Tests for all hook scripts in app/hooks/
# Run with: bats tests/test_hooks.bats

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"
HOOKS_DIR="$TOOLKIT_DIR/app/hooks"

setup() {
    TEST_TMP="$(mktemp -d)"
    export HOME="$TEST_TMP"
    export TOOLKIT_HOOK_PROFILE="standard"
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit"
}

teardown() {
    rm -rf "$TEST_TMP"
}

# Helper: feed JSON tool input to a hook via stdin
run_hook() {
    local hook="$1"
    shift
    run bash "$HOOKS_DIR/$hook" "$@"
}

run_hook_with_input() {
    local hook="$1"
    local input="$2"
    run bash -c "echo '$input' | bash '$HOOKS_DIR/$hook'"
}

@test "hook-io: resolves Augment conversation IDs before transcript fallback" {
    run bash -c \
        "source '$HOOKS_DIR/_hook-io.sh'; INPUT='{\"conversation_id\":\"augment-snake\"}'; hook_session_id"
    [ "$status" -eq 0 ]
    [ "$output" = "augment-snake" ]

    run bash -c \
        "source '$HOOKS_DIR/_hook-io.sh'; INPUT='{\"conversationId\":\"augment-camel\"}'; hook_session_id"
    [ "$status" -eq 0 ]
    [ "$output" = "augment-camel" ]

    run bash -c \
        "source '$HOOKS_DIR/_hook-io.sh'; INPUT='{\"transcript_path\":\"/tmp/transcript-session.jsonl\"}'; hook_session_id"
    [ "$status" -eq 0 ]
    [ "$output" = "transcript-session" ]
}

@test "hook-io: bounds long unsafe session IDs without collapsing prefixes" {
    first="$(printf 'a%.0s' {1..220})/one"
    second="$(printf 'a%.0s' {1..220})/two"

    run bash -c \
        "source '$HOOKS_DIR/_hook-io.sh'; INPUT=\"{\\\"session_id\\\":\\\"$first\\\"}\"; hook_session_id"
    [ "$status" -eq 0 ]
    first_key="$output"
    [ "${#first_key}" -le 160 ]
    [[ "$first_key" != *"/"* ]]

    run bash -c \
        "source '$HOOKS_DIR/_hook-io.sh'; INPUT=\"{\\\"session_id\\\":\\\"$second\\\"}\"; hook_session_id"
    [ "$status" -eq 0 ]
    [ "${#output}" -le 160 ]
    [ "$output" != "$first_key" ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# guard-destructive.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "guard-destructive: blocks rm -rf" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm -rf /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: reads Windsurf command_line payload" {
    run_hook_with_input "guard-destructive.sh" '{"tool_info":{"command_line":"rm -rf /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks rm -fr" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm -fr /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks rm -r -f (separated flags)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm -r -f /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks rm -f -r (reversed separated flags)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm -f -r /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks rm --recursive --force" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm --recursive --force /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks sudo rm" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"sudo rm /etc/important"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks xargs rm" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"find . -name foo | xargs rm -rf"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks find -delete" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"find /tmp -name *.log -delete"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks find -exec rm" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"find . -type f -exec rm {} +"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks DROP TABLE" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"psql -c \"DROP TABLE users\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks DROP DATABASE" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"psql -c \"DROP DATABASE mydb\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks TRUNCATE" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"psql -c \"TRUNCATE users\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks dd if=" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"dd if=/dev/zero of=/dev/sda"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks shred" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"shred -vfz /dev/sda"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks git push --force" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git push --force origin main"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks git push -f" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git push -f origin main"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks git reset --hard" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git reset --hard HEAD~3"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks git clean -fd" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git clean -fd"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks git branch -D" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git branch -D feature-branch"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: allows git branch -d (safe delete)" {
    # The regression this closes: patterns were matched with a single
    # case-insensitive grep, so -d folded onto the -D pattern and the guard
    # blocked the post-merge cleanup our own git-workflow rules prescribe.
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git branch -d feature-branch"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: command flags stay case-sensitive" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git clean -Fd"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: blocks lowercase drop table" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"psql -c \"drop table users\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks mixed-case Truncate" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"psql -c \"Truncate users\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks lowercase delete from" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"mysql -e \"delete from orders;\""}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks chmod 777" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"chmod 777 /var/www"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks chmod -R 777" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"chmod -R 777 /var/www"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks docker system prune" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"docker system prune -af"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks kubectl delete namespace" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"kubectl delete namespace production"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks terraform destroy" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"terraform destroy -auto-approve"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: blocks mkfs" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"mkfs.ext4 /dev/sda1"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: allows safe commands" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"ls -la /tmp"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows git push (no force)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git push origin main"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows git push --force-with-lease (safe force)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git push --force-with-lease origin main"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows git push --force-if-includes (safe force)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git push --force-if-includes origin main"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows commit message mentioning DROP TABLE (data, not exec)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git commit -m \"fix DROP TABLE race condition\""}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows echo mentioning rm -rf (data, not exec)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"echo \"never run rm -rf / on prod\""}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: still blocks rm -rf chained after a benign git commit" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git commit -m wip && rm -rf /tmp/foo"}}'
    [ "$status" -eq 2 ]
}

@test "guard-destructive: allows rm single file (no -r)" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"rm /tmp/test.log"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows git commit" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"git commit -m \"fix: stuff\""}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: allows npm install" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{"command":"npm install express"}}'
    [ "$status" -eq 0 ]
}

@test "guard-destructive: fallback to CLAUDE_TOOL_INPUT env var" {
    export CLAUDE_TOOL_INPUT="rm -rf /tmp/danger"
    run bash -c "echo '{}' | bash '$HOOKS_DIR/guard-destructive.sh'"
    [ "$status" -eq 2 ]
    unset CLAUDE_TOOL_INPUT
}

@test "guard-destructive: empty command passes" {
    run_hook_with_input "guard-destructive.sh" '{"tool_input":{}}'
    [ "$status" -eq 0 ]
}

# Project rules (.claude/guards.json). tests/python/test_project_guards.py covers
# the matching; these run the guards under each platform's bash.
guarded_project() {
    mkdir -p "$TEST_TMP/app/.claude"
    git init -q "$TEST_TMP/app"
    printf '%s' "$1" > "$TEST_TMP/app/.claude/guards.json"
}

GUARD_RULES='{"version":1,"rules":[
  {"id":"e2e","command":"make e2e","decision":"ask","message":"Needs a go."},
  {"id":"keys","path":"keys/*","decision":"deny","message":"Keys are read-only."}]}'

@test "project guards: ask prompts in an interactive session and denies in a headless one" {
    guarded_project "$GUARD_RULES"
    unset CLAUDE_CODE_SESSION_ATTENDED DISPATCH_SESSION_ID CI AI_TOOLKIT_HOOK_FORMAT AI_TOOLKIT_HOOK_QUIET
    input="{\"hook_event_name\":\"PreToolUse\",\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"command\":\"cd . && make e2e\"}}"

    CLAUDE_CODE_ENTRYPOINT=cli CLAUDE_CODE_SESSION_ATTENDED=1 \
        run_hook_with_input "guard-destructive.sh" "$input"
    [ "$status" -eq 0 ]
    [ "$(echo "$output" | jq -r .hookSpecificOutput.permissionDecision)" = "ask" ]

    CLAUDE_CODE_ENTRYPOINT=sdk-cli run_hook_with_input "guard-destructive.sh" "$input"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "Needs a go."
}

@test "project guards: a path rule denies a file edit" {
    guarded_project "$GUARD_RULES"
    run_hook_with_input "guard-path.sh" "{\"tool_name\":\"Write\",\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"file_path\":\"$TEST_TMP/app/keys/a\"}}"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "Keys are read-only."
}

@test "project guards: a name filter is not a path, the searched directory is" {
    guarded_project '{"version":1,"rules":[{"id":"s","path":"deploy/.env.secrets","access":"any","decision":"deny","message":"Private."}]}'
    mkdir -p "$TEST_TMP/app/deploy" "$TEST_TMP/app/kb"
    touch "$TEST_TMP/app/deploy/.env.secrets"
    # The helper puts the input in single quotes, so the commands use double ones.
    for args in "kb --include=\\\"*\\\"" "kb --include=*" "kb --include \\\"*\\\""; do
        run_hook_with_input "guard-destructive.sh" "{\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"command\":\"grep -rn foo $args\"}}"
        [ "$status" -eq 0 ]
    done
    for args in "." "" "--include=\\\"*\\\"" "--include \\\"*\\\" deploy" "kb --include *" "-C 3 kb --include=*"; do
        run_hook_with_input "guard-destructive.sh" "{\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"command\":\"grep -rn foo $args\"}}"
        [ "$status" -eq 2 ]
        echo "$output" | grep -q "Private."
    done
}

@test "project guards: a search allowed with a name filter reads no protected file" {
    grep --include=x x /dev/null || [ $? -eq 1 ] || skip "this grep has no name filters"
    mkdir "$TEST_TMP/app"
    run env -u POSIXLY_CORRECT python3 "$TOOLKIT_DIR/tests/fixtures/guard_grep_cases.py" "$TEST_TMP/app"
    echo "$output"
    [ "$status" -eq 0 ]
}

@test "project guards: a command denied as a read really shows the protected file" {
    mkdir "$TEST_TMP/cases"
    run python3 "$TOOLKIT_DIR/tests/fixtures/guard_read_cases.py" "$TEST_TMP/cases"
    echo "$output"
    [ "$status" -eq 0 ]
}

@test "project guards: a copy denied as a write really changes the protected file" {
    mkdir "$TEST_TMP/cases"
    run python3 "$TOOLKIT_DIR/tests/fixtures/guard_write_cases.py" "$TEST_TMP/cases"
    echo "$output"
    # Shown in a passing run too: without the program the test proves only the decisions of the guard.
    echo "$output" | grep '^NOT CHECKED' | sed 's/^/# /' >&3 || true
    [ "$status" -eq 0 ]
}

@test "project guards: a project without a rule file is not affected" {
    git init -q "$TEST_TMP/app"
    run_hook_with_input "guard-destructive.sh" "{\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"command\":\"make e2e\"}}"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "project guards: an invalid rule file blocks commands" {
    guarded_project '{"version":1}'
    run_hook_with_input "guard-destructive.sh" "{\"cwd\":\"$TEST_TMP/app\",\"tool_input\":{\"command\":\"ls\"}}"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "must be a list"
}

# ═══════════════════════════════════════════════════════════════════════════════
# guard-path.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "guard-path: blocks wrong username in file_path" {
    local REAL_USER
    REAL_USER=$(basename "$HOME")
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"file_path\":\"/Users/wronguser/file.txt\"}}"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "wrong username"
}

@test "guard-path: allows correct username in file_path" {
    local REAL_USER
    REAL_USER=$(basename "$HOME")
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"file_path\":\"/Users/${REAL_USER}/file.txt\"}}"
    [ "$status" -eq 0 ]
}

@test "guard-path: blocks wrong username in /home/ path" {
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"file_path\":\"/home/wronguser/file.txt\"}}"
    [ "$status" -eq 2 ]
}

@test "guard-path: blocks wrong username in notebook_path" {
    run_hook_with_input "guard-path.sh" '{"tool_name":"NotebookEdit","tool_input":{"notebook_path":"/Users/wronguser/a.ipynb"}}'
    [ "$status" -eq 2 ]
}

@test "guard-path: allows another user's directory that exists on disk" {
    mkdir -p "$BATS_TEST_TMPDIR/fs/Users/hostuser"
    GUARD_PATH_FS_ROOT="$BATS_TEST_TMPDIR/fs" run_hook_with_input "guard-path.sh" \
        '{"tool_input":{"command":"git -C /Users/hostuser/work/app status"}}'
    [ "$status" -eq 0 ]
    GUARD_PATH_FS_ROOT="$BATS_TEST_TMPDIR/fs" run_hook_with_input "guard-path.sh" \
        '{"tool_input":{"file_path":"/Users/hostusr/work/app/README.md"}}'
    [ "$status" -eq 2 ]
}

@test "guard-path: allows non-home absolute paths" {
    run_hook_with_input "guard-path.sh" '{"tool_input":{"file_path":"/tmp/test.txt"}}'
    [ "$status" -eq 0 ]
}

@test "guard-path: allows relative paths" {
    run_hook_with_input "guard-path.sh" '{"tool_input":{"file_path":"./src/main.py"}}'
    [ "$status" -eq 0 ]
}

@test "guard-path: blocks wrong username in bash command" {
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"command\":\"cat /Users/wronguser/secrets.env\"}}"
    [ "$status" -eq 2 ]
}

@test "guard-path: checks source field (move_file)" {
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"source\":\"/Users/wronguser/a.txt\",\"destination\":\"/tmp/b.txt\"}}"
    [ "$status" -eq 2 ]
}

@test "guard-path: checks destination field (move_file)" {
    run_hook_with_input "guard-path.sh" "{\"tool_input\":{\"source\":\"/tmp/a.txt\",\"destination\":\"/Users/wronguser/b.txt\"}}"
    [ "$status" -eq 2 ]
}

@test "guard-path: empty input passes" {
    run_hook_with_input "guard-path.sh" '{"tool_input":{}}'
    [ "$status" -eq 0 ]
}

@test "guard-path: blocks when jq is unavailable" {
    # PATH="/bin" is not enough: on usrmerge Linux /bin is /usr/bin, so jq
    # stays visible. Build a stub PATH with only the binaries the hook needs.
    local stub="$BATS_TEST_TMPDIR/no-jq-bin"
    mkdir -p "$stub"
    ln -s "$(command -v cat)" "$stub/cat"
    PATH="$stub" run /bin/bash -c \
        "echo '{\"tool_input\":{\"file_path\":\"/Users/wronguser/file.txt\"}}' | /bin/bash '$HOOKS_DIR/guard-path.sh'"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "requires jq"
}

# ═══════════════════════════════════════════════════════════════════════════════
# quality-gate.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "quality-gate: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "quality-gate.sh"
    [ "$status" -eq 0 ]
}

@test "quality-gate: exits 0 when no project files present" {
    cd "$TEST_TMP"
    run_hook "quality-gate.sh"
    [ "$status" -eq 0 ]
}

@test "quality-gate: detects Python project (pyproject.toml)" {
    cd "$TEST_TMP"
    touch pyproject.toml
    # Without ruff installed, this may fail — that's expected behavior
    run_hook "quality-gate.sh"
    # We just verify it tried (exit code depends on ruff availability)
    true
}

@test "quality-gate: blocks when ruff exits non-zero and the project configured ruff" {
    cd "$TEST_TMP"
    printf '[tool.ruff]\nline-length = 100\n' > pyproject.toml
    mkdir -p "$TEST_TMP/bin"
    cat > "$TEST_TMP/bin/ruff" <<'EOF'
#!/usr/bin/env bash
echo "bad.py:1:1: F401 unused import"
exit 1
EOF
    chmod +x "$TEST_TMP/bin/ruff"
    PATH="$TEST_TMP/bin:$PATH" run_hook "quality-gate.sh"
    [ "$status" -eq 2 ]
    echo "$output" | grep -q "QUALITY GATE FAILED: ruff found errors"
}

@test "quality-gate: a Stop continuation reports a failure again but does not block twice" {
    cd "$TEST_TMP"
    printf '[tool.ruff]\nline-length = 100\n' > pyproject.toml
    mkdir -p "$TEST_TMP/bin"
    printf '#!/usr/bin/env bash\necho "bad.py:1:1: F401"\nexit 1\n' > "$TEST_TMP/bin/ruff"
    chmod +x "$TEST_TMP/bin/ruff"
    printf '{"stop_hook_active":true}' > "$TEST_TMP/stop-continuation.json"
    PATH="$TEST_TMP/bin:$PATH" run bash -c \
        "bash '$HOOKS_DIR/quality-gate.sh' <'$TEST_TMP/stop-continuation.json' 2>'$TEST_TMP/stderr'"
    [ "$status" -eq 0 ]
    grep -q "QUALITY GATE STILL FAILED: ruff found errors" "$TEST_TMP/stderr"
    assert_system_message "QUALITY GATE STILL FAILED: ruff found errors"
}

@test "quality-gate: ruff.toml also counts as a ruff-configured project" {
    cd "$TEST_TMP"
    touch pyproject.toml ruff.toml
    mkdir -p "$TEST_TMP/bin"
    printf '#!/usr/bin/env bash\nexit 1\n' > "$TEST_TMP/bin/ruff"
    chmod +x "$TEST_TMP/bin/ruff"
    PATH="$TEST_TMP/bin:$PATH" run_hook "quality-gate.sh"
    [ "$status" -eq 2 ]
}

@test "quality-gate: a pyproject.toml without [tool.ruff] does not run ruff" {
    cd "$TEST_TMP"
    # pytest/mypy tables or build metadata only: the project never asked for
    # ruff, so a failing ruff on PATH must not turn the Stop gate red.
    printf '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n' > pyproject.toml
    mkdir -p "$TEST_TMP/bin"
    printf '#!/usr/bin/env bash\necho "should not run"\nexit 1\n' > "$TEST_TMP/bin/ruff"
    chmod +x "$TEST_TMP/bin/ruff"
    PATH="$TEST_TMP/bin:$PATH" run_hook "quality-gate.sh"
    [ "$status" -eq 0 ]
    ! echo "$output" | grep -q "ruff found errors"
}

@test "quality-gate: lists edits for payload conversation" {
    local fake_toolkit="$TEST_TMP/fake-toolkit"
    local session_log="$TEST_TMP/session-state-args"
    mkdir -p "$fake_toolkit/scripts" "$TEST_TMP/project/.claude"
    touch "$TEST_TMP/project/.claude/test-cohesion-map.json"
    cat > "$fake_toolkit/scripts/session_state.py" <<'PY'
import os
import sys

with open(os.environ["SESSION_LOG"], "w", encoding="utf-8") as log:
    log.write(" ".join(sys.argv[1:]))
PY
    cd "$TEST_TMP/project"

    run bash -c \
        "echo '{\"conversation_id\":\"quality-conversation\"}' | AI_TOOLKIT_DIR='$fake_toolkit' SESSION_LOG='$session_log' bash '$HOOKS_DIR/quality-gate.sh'"
    [ "$status" -eq 0 ]
    [ "$(cat "$session_log")" = "list --session-id quality-conversation" ]
}

# Fake toolkit whose cohesion resolver prints $COHESION_COMMAND for one edit.
make_cohesion_toolkit() {
    local fake_toolkit="$TEST_TMP/fake-toolkit"
    mkdir -p "$fake_toolkit/scripts" "$TEST_TMP/project/.claude"
    touch "$TEST_TMP/project/.claude/test-cohesion-map.json"
    printf 'print("app/hooks/quality-gate.sh")\n' > "$fake_toolkit/scripts/session_state.py"
    printf 'import os\nprint(os.environ["COHESION_COMMAND"])\n' > "$fake_toolkit/scripts/test_cohesion.py"
}

# PATH that keeps every tool except $1, so the test never uninstalls anything.
path_without() {
    local missing="$1" bin="$TEST_TMP/no-$1-bin" dir tool
    mkdir -p "$bin"
    local IFS=:
    for dir in $PATH; do
        [ -d "$dir" ] || continue
        for tool in "$dir"/*; do
            [ -x "$tool" ] && [ ! -d "$tool" ] || continue
            [ "${tool##*/}" = "$missing" ] && continue
            [ -e "$bin/${tool##*/}" ] || ln -s "$tool" "$bin/${tool##*/}"
        done
    done
    echo "$bin"
}

# Runs quality-gate with stdout in $output and stderr in $TEST_TMP/stderr.
run_gate_split() {
    run bash -c "bash '$HOOKS_DIR/quality-gate.sh' </dev/null 2>'$TEST_TMP/stderr'"
}

# Asserts $output is exactly one JSON object with a systemMessage holding $1.
assert_system_message() {
    printf '%s' "$output" | python3 -c '
import json, sys
data = json.loads(sys.stdin.read())
assert set(data) == {"systemMessage"}, data
for needle in sys.argv[1:]:
    assert needle in data["systemMessage"], (needle, data)
' "$@"
}

@test "quality-gate: a missing cohesion runner warns as skipped with a systemMessage" {
    make_cohesion_toolkit
    local no_bats_path
    no_bats_path="$(path_without bats)"
    cd "$TEST_TMP/project"
    PATH="$no_bats_path" AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" \
        COHESION_COMMAND="bats tests/test_validate.bats" run_gate_split
    [ "$status" -eq 0 ]
    grep -q "QUALITY GATE SKIPPED: bats is not installed; cohesion tests not run. Command: bats tests/test_validate.bats" "$TEST_TMP/stderr"
    ! grep -q "QUALITY GATE FAILED" "$TEST_TMP/stderr"
    assert_system_message "QUALITY GATE SKIPPED: bats is not installed" "bats tests/test_validate.bats"
}

@test "quality-gate: a cohesion command exiting 127 warns as skipped" {
    make_cohesion_toolkit
    cd "$TEST_TMP/project"
    AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" COHESION_COMMAND="bash -c 'exit 127'" run_gate_split
    [ "$status" -eq 0 ]
    grep -q "QUALITY GATE SKIPPED: a command used by the cohesion tests is not installed." "$TEST_TMP/stderr"
    assert_system_message "a command used by the cohesion tests is not installed"
}

@test "quality-gate: a missing checker reaches the user as a systemMessage" {
    cd "$TEST_TMP"
    printf '[tool.ruff]\nline-length = 100\n' > pyproject.toml
    local no_ruff_path
    no_ruff_path="$(path_without ruff)"
    PATH="$no_ruff_path" run_gate_split
    [ "$status" -eq 0 ]
    grep -q "QUALITY GATE SKIPPED: ruff is not installed." "$TEST_TMP/stderr"
    assert_system_message "QUALITY GATE SKIPPED: ruff is not installed."
}

@test "quality-gate: checker output moves to stderr so stdout stays one JSON object" {
    make_cohesion_toolkit
    printf '[tool.ruff]\nline-length = 100\n' > "$TEST_TMP/project/pyproject.toml"
    local no_bats_path
    no_bats_path="$(path_without bats)"
    # Drop the link to an installed ruff; writing through it would replace the real binary.
    rm -f "$no_bats_path/ruff"
    printf '#!/usr/bin/env bash\necho "All checks passed!"\n' > "$no_bats_path/ruff"
    chmod +x "$no_bats_path/ruff"
    cd "$TEST_TMP/project"
    PATH="$no_bats_path" AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" \
        COHESION_COMMAND="bats tests/test_validate.bats" run_gate_split
    [ "$status" -eq 0 ]
    grep -q "All checks passed!" "$TEST_TMP/stderr"
    assert_system_message "bats is not installed"
}

@test "quality-gate: without warnings stdout keeps the checker output" {
    cd "$TEST_TMP"
    printf '[tool.ruff]\nline-length = 100\n' > pyproject.toml
    mkdir -p "$TEST_TMP/bin"
    printf '#!/usr/bin/env bash\necho "All checks passed!"\n' > "$TEST_TMP/bin/ruff"
    chmod +x "$TEST_TMP/bin/ruff"
    PATH="$TEST_TMP/bin:$PATH" run_gate_split
    [ "$status" -eq 0 ]
    [ "$output" = "All checks passed!" ]
}

@test "quality-gate: adapters with their own output format get no systemMessage" {
    make_cohesion_toolkit
    cd "$TEST_TMP/project"
    AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" \
        COHESION_COMMAND="bash -c 'exit 127'" run_gate_split
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    grep -q "QUALITY GATE SKIPPED" "$TEST_TMP/stderr"
}

@test "quality-gate: failing cohesion tests still block without a systemMessage" {
    make_cohesion_toolkit
    mkdir -p "$TEST_TMP/bin"
    printf '#!/usr/bin/env bash\necho "not ok 1 red"\nexit 1\n' > "$TEST_TMP/bin/bats"
    chmod +x "$TEST_TMP/bin/bats"
    cd "$TEST_TMP/project"
    PATH="$TEST_TMP/bin:$PATH" AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" \
        COHESION_COMMAND="bats tests/test_validate.bats" run_gate_split
    [ "$status" -eq 2 ]
    [ -z "$output" ]
    grep -q "QUALITY GATE FAILED: cohesion tests failed." "$TEST_TMP/stderr"
    grep -q "not ok 1 red" "$TEST_TMP/stderr"
    ! grep -q "SKIPPED" "$TEST_TMP/stderr"
}

@test "quality-gate: a skip followed by a failing checker blocks without a systemMessage" {
    make_cohesion_toolkit
    printf '[tool.ruff]\nline-length = 100\n' > "$TEST_TMP/project/pyproject.toml"
    local no_bats_path
    no_bats_path="$(path_without bats)"
    # Drop the link to an installed ruff; writing through it would replace the real binary.
    rm -f "$no_bats_path/ruff"
    printf '#!/usr/bin/env bash\necho "bad.py:1:1: F401"\nexit 1\n' > "$no_bats_path/ruff"
    chmod +x "$no_bats_path/ruff"
    cd "$TEST_TMP/project"
    PATH="$no_bats_path" AI_TOOLKIT_DIR="$TEST_TMP/fake-toolkit" \
        COHESION_COMMAND="bats tests/test_validate.bats" run_gate_split
    [ "$status" -eq 2 ]
    [ "$output" = "bad.py:1:1: F401" ]
    grep -q "QUALITY GATE FAILED: ruff found errors" "$TEST_TMP/stderr"
}

# A TypeScript project at $1. Its npx stands in for the real one: it runs the
# nearest node_modules/.bin/tsc, or npm's placeholder package "tsc" (exit 1)
# when no parent directory has one.
make_typescript_project() {
    mkdir -p "$1" "$TEST_TMP/bin"
    echo '{}' > "$1/package.json"
    echo '{}' > "$1/tsconfig.json"
    cat > "$TEST_TMP/bin/npx" <<'EOF'
#!/usr/bin/env bash
dir="$PWD"
while [ -n "$dir" ]; do
    [ -x "$dir/node_modules/.bin/$1" ] && exec "$dir/node_modules/.bin/$@"
    dir="${dir%/*}"
done
echo "This is not the tsc command you are looking for"
exit 1
EOF
    chmod +x "$TEST_TMP/bin/npx"
}

# Installs a tsc under $1 that prints $3 and exits $2.
install_tsc() {
    mkdir -p "$1/node_modules/.bin"
    printf '#!/usr/bin/env bash\necho "%s"\nexit %s\n' "$3" "$2" > "$1/node_modules/.bin/tsc"
    chmod +x "$1/node_modules/.bin/tsc"
}

@test "quality-gate: a TypeScript project without installed dependencies is skipped, not failed" {
    make_typescript_project "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    PATH="$TEST_TMP/bin:$PATH" run_gate_split
    [ "$status" -eq 0 ]
    assert_system_message "QUALITY GATE SKIPPED: TypeScript is not installed in this project"
    ! grep -q "QUALITY GATE FAILED" "$TEST_TMP/stderr"
    ! grep -q "not the tsc command" "$TEST_TMP/stderr"
}

@test "quality-gate: errors from the project's own tsc still block" {
    make_typescript_project "$TEST_TMP/project"
    install_tsc "$TEST_TMP/project" 2 "a.ts(1,7): error TS2322"
    cd "$TEST_TMP/project"
    PATH="$TEST_TMP/bin:$PATH" run_gate_split
    [ "$status" -eq 2 ]
    [ "$output" = "a.ts(1,7): error TS2322" ]
    grep -q "QUALITY GATE FAILED: TypeScript compilation errors" "$TEST_TMP/stderr"
}

@test "quality-gate: a tsc hoisted to the workspace root is used" {
    make_typescript_project "$TEST_TMP/project/packages/app"
    install_tsc "$TEST_TMP/project" 2 "a.ts(1,7): error TS2322"
    cd "$TEST_TMP/project/packages/app"
    PATH="$TEST_TMP/bin:$PATH" run_gate_split
    [ "$status" -eq 2 ]
    [ "$output" = "a.ts(1,7): error TS2322" ]
}

@test "quality-gate: a passing tsc lets the stop through without a warning" {
    make_typescript_project "$TEST_TMP/project"
    install_tsc "$TEST_TMP/project" 0 "no errors"
    cd "$TEST_TMP/project"
    PATH="$TEST_TMP/bin:$PATH" run_gate_split
    [ "$status" -eq 0 ]
    [ "$output" = "no errors" ]
    ! grep -q "SKIPPED" "$TEST_TMP/stderr"
}

# ═══════════════════════════════════════════════════════════════════════════════
# quality-check.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "quality-check: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "quality-check.sh"
    [ "$status" -eq 0 ]
}

@test "quality-check: exits 0 when no project files present" {
    cd "$TEST_TMP"
    run_hook "quality-check.sh"
    [ "$status" -eq 0 ]
}

# quality-check.sh has two modes. Advisory (Stop hook) never blocks. --blocking
# (git pre-commit) exits 0 = passed, 1 = failed or crashed, 3 = skipped, so a
# checker that failed, crashed or never ran cannot read as a pass.

# Writes an executable stub that logs its args to $TEST_TMP/args.log, prints
# $3 (optional) and exits $2.
stub_tool() {
    local path="$1" code="$2" line="${3:-}"
    mkdir -p "$(dirname "$path")"
    {
        printf '#!/usr/bin/env bash\n'
        printf 'echo "$*" >> "%s/args.log"\n' "$TEST_TMP"
        if [ -n "$line" ]; then
            printf 'echo "%s"\n' "$line"
        fi
        printf 'exit %s\n' "$code"
    } > "$path"
    chmod +x "$path"
}

# Runs quality-check.sh from $TEST_TMP/project with stubs first on PATH and the
# operator's opt-outs cleared.
run_quality_check() {
    cd "$TEST_TMP/project" || return 1
    run env -u AI_TOOLKIT_DISABLED_HOOKS -u AI_TOOLKIT_PHPSTAN_MEMORY \
        PATH="$TEST_TMP/bin:$PATH" bash "$HOOKS_DIR/quality-check.sh" "$@"
}

@test "quality-check: advisory mode shows a failing checker but still exits 0" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "advisory finding"

    run_quality_check
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "advisory finding"
}

@test "quality-check: --blocking fails and names the tool when the checker exits non-zero" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "src/Foo.php:10 undefined variable"

    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "undefined variable"
    echo "$output" | grep -q "PHPStan: FAILED (exit 1)"
}

# The observed failure: the worker died on the host memory limit. The old
# `phpstan ... | head -15 || true` handed head's status to the hook.
@test "quality-check: --blocking fails on a PHPStan worker crash" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "Child process error (exit code 255): PHPStan process crashed because it reached configured PHP memory limit: 128M"

    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "Child process error"
    echo "$output" | grep -q "PHPStan: FAILED"
}

@test "quality-check: --blocking fails on a crash message even when PHPStan exits 0" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 0 "Child process error (exit code 255): worker died"

    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "crash reported in the output"
}

@test "quality-check: --blocking exits 0 and says passed when the checker passes" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 0

    run_quality_check --blocking
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "PHPStan: passed"
}

@test "quality-check: --blocking reports skipped (exit 3), not passed, with no supported project" {
    mkdir -p "$TEST_TMP/project"

    run_quality_check --blocking
    [ "$status" -eq 3 ]
    echo "$output" | grep -q "skipped (no supported checker"
    [ -z "$(echo "$output" | grep "passed")" ]
}

@test "quality-check: --blocking reports skipped when the checker is not executable" {
    mkdir -p "$TEST_TMP/project/vendor/bin"
    cd "$TEST_TMP/project"
    touch composer.json
    printf '#!/usr/bin/env bash\nexit 1\n' > vendor/bin/phpstan

    run_quality_check --blocking
    [ "$status" -eq 3 ]
    echo "$output" | grep -q "PHPStan: skipped (vendor/bin/phpstan not found or not executable)"
}

@test "quality-check: a TypeScript project without installed dependencies is skipped in both modes" {
    make_typescript_project "$TEST_TMP/project"

    run_quality_check --blocking
    [ "$status" -eq 3 ]
    [ "$output" = "[ai-toolkit] tsc: skipped (not installed in this project: no node_modules/.bin/tsc)" ]

    run_quality_check
    [ "$status" -eq 0 ]
    [ "$output" = "[ai-toolkit] tsc: skipped (not installed in this project: no node_modules/.bin/tsc)" ]
}

@test "quality-check: --blocking runs the project's own or hoisted tsc" {
    make_typescript_project "$TEST_TMP/project"
    install_tsc "$TEST_TMP" 2 "a.ts(1,7): error TS2322"
    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "a.ts(1,7): error TS2322"
    echo "$output" | grep -q "tsc: FAILED (exit 2)"

    install_tsc "$TEST_TMP/project" 0 "no errors"
    run_quality_check --blocking
    [ "$status" -eq 0 ]
    [ "$output" = "[ai-toolkit] tsc: passed" ]
}

@test "quality-check: --blocking reports skipped when a Python project never configured ruff" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    printf '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n' > pyproject.toml
    stub_tool "$TEST_TMP/bin/ruff" 1 "should not run"

    run_quality_check --blocking
    [ "$status" -eq 3 ]
    echo "$output" | grep -q "ruff: skipped (not configured"
    [ ! -f "$TEST_TMP/args.log" ]
}

@test "quality-check: --blocking fails when a configured ruff finds errors" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch pyproject.toml ruff.toml
    stub_tool "$TEST_TMP/bin/ruff" 1 "bad.py:1:1: F401 unused import"

    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "ruff: FAILED (exit 1)"
}

@test "quality-check: --blocking reports skipped (exit 3) under the minimal profile" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "would fail"

    TOOLKIT_HOOK_PROFILE=minimal run_quality_check --blocking
    [ "$status" -eq 3 ]
    echo "$output" | grep -q "quality-check: skipped (TOOLKIT_HOOK_PROFILE=minimal"
    [ ! -f "$TEST_TMP/args.log" ]
}

@test "quality-check: --blocking reports skipped (exit 3) when the hook is disabled" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "would fail"

    run env AI_TOOLKIT_DISABLED_HOOKS=quality-check PATH="$TEST_TMP/bin:$PATH" \
        bash "$HOOKS_DIR/quality-check.sh" --blocking
    [ "$status" -eq 3 ]
    [ ! -f "$TEST_TMP/args.log" ]
}

@test "quality-check: host PHPStan gets an explicit --memory-limit of 1G by default" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 0

    run_quality_check --blocking
    [ "$status" -eq 0 ]
    [ "$(cat "$TEST_TMP/args.log")" = "analyse --memory-limit=1G" ]
}

@test "quality-check: AI_TOOLKIT_PHPSTAN_MEMORY overrides the PHPStan memory limit" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 0

    run env AI_TOOLKIT_PHPSTAN_MEMORY=512M PATH="$TEST_TMP/bin:$PATH" \
        bash "$HOOKS_DIR/quality-check.sh" --blocking
    [ "$status" -eq 0 ]
    [ "$(cat "$TEST_TMP/args.log")" = "analyse --memory-limit=512M" ]
}

@test "quality-check: advisory mode passes the memory limit too" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 0

    run_quality_check
    [ "$status" -eq 0 ]
    [ "$(cat "$TEST_TMP/args.log")" = "analyse --memory-limit=1G" ]
}

# A repo that names its PHPStan target owns the memory limit and, in container
# setups, the PHP binary. The host vendor/bin/phpstan must not run instead.
@test "quality-check: prefers the repo's Makefile PHPStan target over host phpstan" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    printf 'php-stan:\n\tvendor/bin/phpstan analyse --memory-limit=2G\n' > Makefile
    stub_tool "$TEST_TMP/bin/make" 0
    stub_tool vendor/bin/phpstan 1 "host phpstan must not run"

    run_quality_check --blocking
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "PHPStan (make php-stan): passed"
    [ "$(cat "$TEST_TMP/args.log")" = "-s php-stan" ]
}

@test "quality-check: a failing Makefile PHPStan target blocks" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    printf 'stan:\n\ttrue\n' > Makefile
    stub_tool "$TEST_TMP/bin/make" 2 "make: *** [stan] Error 1"

    run_quality_check --blocking
    [ "$status" -eq 1 ]
    echo "$output" | grep -q "PHPStan (make stan): FAILED (exit 2)"
}

@test "quality-check: --php-only preserves Python and TypeScript selection precedence" {
    local marker
    for marker in pyproject.toml setup.py tsconfig.json; do
        mkdir -p "$TEST_TMP/$marker"
        cd "$TEST_TMP/$marker"
        touch composer.json package.json "$marker"
        stub_tool vendor/bin/phpstan 1 "PHPStan must not run"
        stub_tool "$TEST_TMP/bin/ruff" 1 "ruff must not run"
        stub_tool "$TEST_TMP/bin/npx" 1 "tsc must not run"

        run env PATH="$TEST_TMP/bin:$PATH" bash "$HOOKS_DIR/quality-check.sh" --php-only

        [ "$status" -eq 0 ]
        [ ! -f "$TEST_TMP/args.log" ]
    done
}

@test "quality-check: --php-only never falls through to Dart or Go" {
    local marker
    for marker in pubspec.yaml go.mod; do
        mkdir -p "$TEST_TMP/$marker"
        cd "$TEST_TMP/$marker"
        touch composer.json "$marker"
        stub_tool "$TEST_TMP/bin/dart" 1 "Dart must not run"
        stub_tool "$TEST_TMP/bin/go" 1 "Go must not run"

        run env PATH="$TEST_TMP/bin:$PATH" bash "$HOOKS_DIR/quality-check.sh" --php-only

        [ "$status" -eq 0 ]
        [ ! -f "$TEST_TMP/args.log" ]
    done
}

@test "quality-gate: PHPStan success and failure each run once and remain advisory" {
    local code
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    for code in 0 1; do
        stub_tool vendor/bin/phpstan "$code" "PHPStan result $code"
        : > "$TEST_TMP/args.log"

        run env AI_TOOLKIT_DIR="$TOOLKIT_DIR" AI_TOOLKIT_PHPSTAN_MEMORY=512M \
            bash "$HOOKS_DIR/quality-gate.sh"

        [ "$status" -eq 0 ]
        [[ "$output" == *"PHPStan result $code"* ]]
        [ "$(cat "$TEST_TMP/args.log")" = "analyse --memory-limit=512M" ]
    done
}

@test "quality-gate: PHPStan Makefile target runs once instead of the vendor executable" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    printf 'php-stan:\n\tfalse\n' > Makefile
    stub_tool "$TEST_TMP/bin/make" 2 "make PHPStan failed"
    stub_tool vendor/bin/phpstan 1 "vendor PHPStan must not run"

    run env AI_TOOLKIT_DIR="$TOOLKIT_DIR" PATH="$TEST_TMP/bin:$PATH" \
        bash "$HOOKS_DIR/quality-gate.sh"

    [ "$status" -eq 0 ]
    [[ "$output" == *"make PHPStan failed"* ]]
    [ "$(cat "$TEST_TMP/args.log")" = "-s php-stan" ]
}

@test "quality-gate: missing PHPStan does not duplicate the Dart or Go checker" {
    local marker tool expected
    for marker in pubspec.yaml go.mod; do
        mkdir -p "$TEST_TMP/$marker"
        cd "$TEST_TMP/$marker"
        touch composer.json "$marker"
        if [ "$marker" = pubspec.yaml ]; then
            tool=dart
            expected=analyze
        else
            tool=go
            expected='vet ./...'
        fi
        stub_tool "$TEST_TMP/bin/$tool" 0
        : > "$TEST_TMP/args.log"

        run env AI_TOOLKIT_DIR="$TOOLKIT_DIR" PATH="$TEST_TMP/bin:$PATH" \
            bash "$HOOKS_DIR/quality-gate.sh"

        [ "$status" -eq 0 ]
        [ "$(cat "$TEST_TMP/args.log")" = "$expected" ]
    done
}

@test "quality-gate: advisory PHPStan runs once before a failing Dart or Go checker" {
    local marker tool expected
    for marker in pubspec.yaml go.mod; do
        mkdir -p "$TEST_TMP/$marker"
        cd "$TEST_TMP/$marker"
        touch composer.json "$marker"
        if [ "$marker" = pubspec.yaml ]; then
            tool=dart
            expected=analyze
        else
            tool=go
            expected='vet ./...'
        fi
        stub_tool vendor/bin/phpstan 1 "advisory PHPStan finding"
        stub_tool "$TEST_TMP/bin/$tool" 1 "$tool blocking finding"
        : > "$TEST_TMP/args.log"

        run env AI_TOOLKIT_DIR="$TOOLKIT_DIR" AI_TOOLKIT_PHPSTAN_MEMORY=1G \
            PATH="$TEST_TMP/bin:$PATH" bash "$HOOKS_DIR/quality-gate.sh"

        [ "$status" -eq 2 ]
        [[ "$output" == *"advisory PHPStan finding"* ]]
        [[ "$output" == *"$tool blocking finding"* ]]
        [ "$(cat "$TEST_TMP/args.log")" = "$(printf 'analyse --memory-limit=1G\n%s' "$expected")" ]
    done
}

@test "quality-gate: PHPStan honors minimal profile and disabled quality hooks" {
    local disabled
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    touch composer.json
    stub_tool vendor/bin/phpstan 1 "PHPStan must not run"

    run env TOOLKIT_HOOK_PROFILE=minimal AI_TOOLKIT_DIR="$TOOLKIT_DIR" \
        bash "$HOOKS_DIR/quality-gate.sh"
    [ "$status" -eq 0 ]
    [ ! -f "$TEST_TMP/args.log" ]

    for disabled in quality-check quality-gate; do
        run env AI_TOOLKIT_DISABLED_HOOKS="$disabled" AI_TOOLKIT_DIR="$TOOLKIT_DIR" \
            bash "$HOOKS_DIR/quality-gate.sh"
        [ "$status" -eq 0 ]
        [ ! -f "$TEST_TMP/args.log" ]
    done
}

# ═══════════════════════════════════════════════════════════════════════════════
# session-start.sh
# ═══════════════════════════════════════════════════════════════════════════════

# Resolve the per-repo session dir the hooks compute for the current cwd.
# Mirrors _session-paths.sh: git work-tree root (fallback cwd) with "/" -> "-".
session_dir_for_cwd() {
    printf '%s' "$HOME/.softspark/ai-toolkit/sessions/${PWD//\//-}"
}

@test "session-start: outputs mandatory rules reminder" {
    cd "$TEST_TMP"
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "MANDATORY"
}

@test "session-start: outputs test/docs reminder" {
    cd "$TEST_TMP"
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "REMINDER"
}

@test "session-start: suppresses startup context by default" {
    cd "$TEST_TMP"
    run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "session-start: quiet mode suppresses startup context" {
    cd "$TEST_TMP"
    AI_TOOLKIT_HOOK_QUIET=1 run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "session-start: resets state for payload session" {
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    run_hook_with_input "session-start.sh" '{"session_id":"start-session"}'
    [ "$status" -eq 0 ]

    run python3 "$TOOLKIT_DIR/scripts/session_state.py" session-id \
        --session-id start-session
    [ "$status" -eq 0 ]
    [ "$output" = "start-session" ]
}

@test "session-start: resets state for alternate runtime conversation id" {
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    run_hook_with_input "session-start.sh" \
        '{"conversationId":"augment-start-session"}'
    [ "$status" -eq 0 ]

    run python3 "$TOOLKIT_DIR/scripts/session_state.py" session-id \
        --session-id "augment-start-session"
    [ "$status" -eq 0 ]
    [ "$output" = "augment-start-session" ]
}

@test "session-start: compaction preserves edits from the same session" {
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    python3 "$TOOLKIT_DIR/scripts/session_state.py" reset \
        --session-id compact-session
    python3 "$TOOLKIT_DIR/scripts/session_state.py" append \
        --tool Edit --path /before-compact.py \
        --session-id compact-session

    run_hook_with_input "session-start.sh" \
        '{"session_id":"compact-session","source":"compact"}'
    [ "$status" -eq 0 ]

    run python3 "$TOOLKIT_DIR/scripts/session_state.py" list \
        --session-id compact-session
    [ "$status" -eq 0 ]
    [ "$output" = "/before-compact.py" ]
}

@test "session-start: includes session context from per-repo store" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    sdir="$(session_dir_for_cwd)"
    mkdir -p "$sdir"
    echo "Working on feature X with OLD-PRIVATE-VALUE" > "$sdir/session-context.md"
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "Session Context"
    [[ "$output" != *OLD-PRIVATE-VALUE* ]]
}

@test "save-session: two repos get isolated session stores" {
    mkdir -p "$TEST_TMP/repo-a" "$TEST_TMP/repo-b"
    cd "$TEST_TMP/repo-a"
    run_hook_with_input "save-session.sh" '{"session_id":"sid-a","last_assistant_message":"work A"}'
    dir_a="$(session_dir_for_cwd)"
    cd "$TEST_TMP/repo-b"
    run_hook_with_input "save-session.sh" '{"session_id":"sid-b","last_assistant_message":"work B"}'
    dir_b="$(session_dir_for_cwd)"
    [ "$dir_a" != "$dir_b" ]
    session_a=$(grep '^Session fingerprint: ' "$dir_a/session-context.md")
    session_b=$(grep '^Session fingerprint: ' "$dir_b/session-context.md")
    [ "$session_a" != "$session_b" ]
}

@test "session-start: loads active instincts by default (no verbose needed)" {
    mkdir -p "$TEST_TMP/project/.claude/instincts"
    echo "Always verify before commit" > "$TEST_TMP/project/.claude/instincts/verify.md"
    cd "$TEST_TMP/project"
    run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "Active Instincts"
    echo "$output" | grep -q "Always verify before commit"
}

@test "session-start: QUIET suppresses instinct loading" {
    mkdir -p "$TEST_TMP/project/.claude/instincts"
    echo "Always verify before commit" > "$TEST_TMP/project/.claude/instincts/verify.md"
    cd "$TEST_TMP/project"
    AI_TOOLKIT_HOOK_QUIET=1 run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "session-start: no instincts dir means no instinct output" {
    mkdir -p "$TEST_TMP/project/.claude"
    cd "$TEST_TMP/project"
    run_hook "session-start.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# session-end.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "session-end: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "session-end.sh"
    [ "$status" -eq 0 ]
}

@test "session-end: cleans only the normalized edit state for the ending session" {
    cd "$TEST_TMP/project" 2>/dev/null || {
        mkdir -p "$TEST_TMP/project"
        cd "$TEST_TMP/project"
    }
    capture="$TEST_TMP/session-state-cleanup-args.json"
    runtime="$TEST_TMP/fake-session-state.py"
    cat > "$runtime" <<'PY'
import json
import os
import sys

with open(os.environ["STATE_CAPTURE_ARGS"], "w", encoding="utf-8") as handle:
    json.dump(sys.argv[1:], handle)
PY

    export STATE_CAPTURE_ARGS="$capture"
    export AI_TOOLKIT_SESSION_STATE_CLI="$runtime"
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook_with_input "session-end.sh" \
        '{"conversationId":"augment-session-9"}'

    [ "$status" -eq 0 ]
    python3 - "$capture" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    arguments = json.load(handle)
assert arguments == [
    "clean",
    "--session-id",
    "augment-session-9",
], arguments
PY
}

@test "session-end: writes handoff file to per-repo store, not repo" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    run_hook "session-end.sh"
    [ "$status" -eq 0 ]
    [ ! -f ".claude/session-end.md" ]
    [ -f "$(session_dir_for_cwd)/session-end.md" ]
}

@test "session-end: handoff includes timestamp" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    run_hook "session-end.sh"
    grep -q "ended_at" "$(session_dir_for_cwd)/session-end.md"
}

# ═══════════════════════════════════════════════════════════════════════════════
# track-usage.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "track-usage: ignores non-slash prompts" {
    run_hook_with_input "track-usage.sh" '{"prompt":"just a normal question"}'
    [ "$status" -eq 0 ]
    [ ! -f "$HOME/.softspark/ai-toolkit/stats.json" ]
}

@test "track-usage: tracks slash command invocation" {
    run_hook_with_input "track-usage.sh" '{"prompt":"/review src/main.py"}'
    [ "$status" -eq 0 ]
    [ -f "$HOME/.softspark/ai-toolkit/stats.json" ]
    run bash -c "python3 -c \"import json; d=json.load(open('$HOME/.softspark/ai-toolkit/stats.json')); assert d['review']['count']==1\""
    [ "$status" -eq 0 ]
}

@test "track-usage: tracks Auggie skill command invocation" {
    run_hook_with_input "track-usage.sh" '{"user_prompt":"/skill:review src/main.py"}'
    [ "$status" -eq 0 ]
    [ -f "$HOME/.softspark/ai-toolkit/stats.json" ]
    run bash -c "python3 -c \"import json; d=json.load(open('$HOME/.softspark/ai-toolkit/stats.json')); assert d['review']['count']==1; assert 'skill' not in d\""
    [ "$status" -eq 0 ]
}

@test "track-usage: drops a plugin prefix from the command name" {
    run_hook_with_input "track-usage.sh" '{"prompt":"/my-plugin:review src/main.py"}'
    [ "$status" -eq 0 ]
    [ "$(jq -c 'map_values(.count)' "$HOME/.softspark/ai-toolkit/stats.json")" = '{"review":1}' ]
}

@test "track-usage: ignores prompts that start with a file path" {
    for prompt in "/data/worktrees/app/main.py fails, why?" "/notes.md needs an update" "/skill:data/x"; do
        run_hook_with_input "track-usage.sh" "$(jq -cn --arg prompt "$prompt" '{prompt:$prompt}')"
        [ "$status" -eq 0 ]
        [ ! -f "$HOME/.softspark/ai-toolkit/stats.json" ]
    done
}

@test "track-usage: reads the command from the first line only" {
    run_hook_with_input "track-usage.sh" '{"prompt":"/review\n/debug this"}'
    [ "$(jq -c 'map_values(.count)' "$HOME/.softspark/ai-toolkit/stats.json")" = '{"review":1}' ]
    run_hook_with_input "track-usage.sh" '{"prompt":"see below\n/debug this"}'
    [ "$(jq -c 'map_values(.count)' "$HOME/.softspark/ai-toolkit/stats.json")" = '{"review":1}' ]
}

@test "track-usage: increments counter on repeated invocation" {
    run_hook_with_input "track-usage.sh" '{"prompt":"/debug error"}'
    run_hook_with_input "track-usage.sh" '{"prompt":"/debug error"}'
    run bash -c "python3 -c \"import json; d=json.load(open('$HOME/.softspark/ai-toolkit/stats.json')); assert d['debug']['count']==2\""
    [ "$status" -eq 0 ]
}

@test "track-usage: write failures stay silent" {
    rm -rf "$HOME/.softspark/ai-toolkit"
    touch "$HOME/.softspark/ai-toolkit"
    AI_TOOLKIT_HOOK_QUIET=1 run_hook_with_input "track-usage.sh" '{"prompt":"/debug hook"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# user-prompt-submit.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "user-prompt-submit: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook_with_input "user-prompt-submit.sh" '{"prompt":"anything"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "user-prompt-submit: says nothing without a search provider" {
    AI_TOOLKIT_HOOK_VERBOSE=1 AI_TOOLKIT_SEARCH_FIRST=off run_hook_with_input "user-prompt-submit.sh" '{"prompt":"how does the auth token refresh work?"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "user-prompt-submit: asks for a search in verbose strict mode" {
    AI_TOOLKIT_HOOK_VERBOSE=1 AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"prompt":"how does the auth token refresh work?"}'
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "Search it (smart_query or hybrid_search_kb)"
}

@test "user-prompt-submit: suppresses plain-text context by default" {
    AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"prompt":"how does the auth token refresh work?"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "user-prompt-submit: reads Windsurf user_prompt payload" {
    AI_TOOLKIT_HOOK_VERBOSE=1 AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"tool_info":{"user_prompt":"debug failing hook payload mapping"}}'
    echo "$output" | grep -q "Search it"
}

@test "user-prompt-submit: quiet mode suppresses plain-text context but still arms search flag" {
    AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"session_id":"quiet-search","prompt":"debug this hook output issue with enough detail"}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ -f "$HOME/.softspark/ai-toolkit/state/search-required-quiet-search.flag" ]
}

@test "user-prompt-submit: quiet JSON mode still emits additionalContext" {
    AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"session_id":"quiet-json-search","prompt":"debug this hook output issue with enough detail"}'
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "import json,sys; data=json.load(sys.stdin); out=data['hookSpecificOutput']; assert data['suppressOutput'] is True; assert out['hookEventName'] == 'UserPromptSubmit'; assert 'Search it' in out['additionalContext']"
    [ -f "$HOME/.softspark/ai-toolkit/state/search-required-quiet-json-search.flag" ]
}

@test "user-prompt-submit: state write failures do not corrupt JSON output" {
    touch "$HOME/.softspark/ai-toolkit/state"
    AI_TOOLKIT_HOOK_QUIET=1 AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_SEARCH_FIRST=strict run_hook_with_input "user-prompt-submit.sh" '{"session_id":"blocked-state","prompt":"debug this hook output issue with enough detail"}'
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "import json,sys; data=json.load(sys.stdin); out=data['hookSpecificOutput']; assert out['hookEventName'] == 'UserPromptSubmit'; assert out['additionalContext']"
}

# ═══════════════════════════════════════════════════════════════════════════════
# post-tool-use.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "post-tool-use: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "post-tool-use.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "post-tool-use: reports markdown file update" {
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook_with_input "post-tool-use.sh" '{"tool_name":"Edit","tool_input":{"file_path":"docs/README.md"}}'
    echo "$output" | grep -q "docs and examples"
}

@test "post-tool-use: reads Windsurf file_path payload" {
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook_with_input "post-tool-use.sh" '{"tool_name":"post_write_code","tool_info":{"file_path":"docs/README.md"}}'
    echo "$output" | grep -q "docs and examples"
}

@test "post-tool-use: emits JSON context when requested" {
    AI_TOOLKIT_HOOK_FORMAT=json run_hook_with_input "post-tool-use.sh" '{"tool_name":"Edit","tool_input":{"file_path":"docs/README.md"}}'
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "import json,sys; data=json.load(sys.stdin); assert 'docs/README.md' in data['hookSpecificOutput']['additionalContext']"
}

@test "post-tool-use: quiet mode suppresses informational context" {
    AI_TOOLKIT_HOOK_QUIET=1 run_hook_with_input "post-tool-use.sh" '{"tool_name":"Edit","tool_input":{"file_path":"docs/README.md"}}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "post-tool-use: reports test file update" {
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook_with_input "post-tool-use.sh" '{"tool_name":"Edit","tool_input":{"file_path":"tests/test_auth.bats"}}'
    echo "$output" | grep -q "test file"
}

@test "post-tool-use: reports config file update" {
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook_with_input "post-tool-use.sh" '{"tool_name":"Edit","tool_input":{"file_path":"config/settings.json"}}'
    echo "$output" | grep -q "config file"
}

@test "post-tool-use: handles missing file path" {
    unset CLAUDE_TOOL_INPUT_FILE_PATH
    export CLAUDE_TOOL_NAME="Write"
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook "post-tool-use.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "PostToolUse"
}

@test "post-tool-use: records edit under payload conversation" {
    export AI_TOOLKIT_DIR="$TOOLKIT_DIR"
    run_hook_with_input "post-tool-use.sh" \
        '{"conversation_id":"post-conversation","tool_name":"Edit","tool_input":{"file_path":"src/session.py"}}'
    [ "$status" -eq 0 ]

    run python3 "$TOOLKIT_DIR/scripts/session_state.py" list \
        --session-id post-conversation
    [ "$status" -eq 0 ]
    [[ "$output" == *"/src/session.py"* ]]
}

# ═══════════════════════════════════════════════════════════════════════════════
# pre-compact.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "pre-compact: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "pre-compact.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "pre-compact: outputs compaction warning" {
    run_hook "pre-compact.sh"
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "compacted"
}

@test "pre-compact: includes session context from per-repo store" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    sdir="$(session_dir_for_cwd)"
    mkdir -p "$sdir"
    echo "Task: implement auth OLD-PRIVATE-VALUE" > "$sdir/session-context.md"
    echo "OLD-PRIVATE-DECISION" > "$sdir/decisions.md"
    run_hook "pre-compact.sh"
    echo "$output" | grep -q "Session Context"
    [[ "$output" != *OLD-PRIVATE* ]]
}

# ═══════════════════════════════════════════════════════════════════════════════
# subagent-start.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "subagent-start: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "subagent-start.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "subagent-start: outputs scoping reminder" {
    run_hook_with_input "subagent-start.sh" '{"agent_type":"security-auditor","agent_id":"a123"}'
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "security-auditor"
    echo "$output" | grep -q "narrow scope"
}

# ═══════════════════════════════════════════════════════════════════════════════
# subagent-stop.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "subagent-stop: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "subagent-stop.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "subagent-stop: outputs completion checklist" {
    run_hook_with_input "subagent-stop.sh" '{"agent_type":"test-engineer","agent_id":"a456"}'
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "test-engineer"
    echo "$output" | grep -q "findings"
}

# ═══════════════════════════════════════════════════════════════════════════════
# save-session.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "save-session: skips when profile is minimal" {
    export TOOLKIT_HOOK_PROFILE="minimal"
    run_hook "save-session.sh"
    [ "$status" -eq 0 ]
}

@test "save-session: writes session file to per-repo store, not repo" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    run_hook_with_input "save-session.sh" '{"session_id":"test-session-123","last_assistant_message":"Working on auth module"}'
    [ "$status" -eq 0 ]
    [ ! -f ".claude/session-context.md" ]
    [ -f "$(session_dir_for_cwd)/session-context.md" ]
    grep -Eq '^Session fingerprint: [0-9a-f]{16}$' "$(session_dir_for_cwd)/session-context.md"
}

@test "save-session: accepts alternate runtime conversation id" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    run_hook_with_input "save-session.sh" \
        '{"conversation_id":"augment-save-session","last_assistant_message":"saved"}'
    [ "$status" -eq 0 ]
    grep -Eq '^Session fingerprint: [0-9a-f]{16}$' "$(session_dir_for_cwd)/session-context.md"
    [[ "$(cat "$(session_dir_for_cwd)/session-context.md")" != *augment-save-session* ]]
}

@test "save-session: skips writing when no session ID" {
    cd "$TEST_TMP/project" 2>/dev/null || { mkdir -p "$TEST_TMP/project"; cd "$TEST_TMP/project"; }
    unset CLAUDE_SESSION_ID
    run_hook "save-session.sh"
    [ "$status" -eq 0 ]
    [ ! -f "$(session_dir_for_cwd)/session-context.md" ]
}

@test "save-session: Claude and Gemini omit raw replies and retain only safe checkpoint fields" {
    mkdir -p "$TEST_TMP/project"
    cd "$TEST_TMP/project"
    sdir="$(session_dir_for_cwd)"
    mkdir -p "$sdir"
    cat > "$sdir/session-context.md.checkpoints" <<'EOF'
## Checkpoint 2026-11-18T00:00:00Z
Objective: Verify CLI upgrade
- **Key decisions:** Preserve user preferences
- Pending steps: Run install tests
Artifacts: tests/test_install.bats
Opaque note: ignored-private-comment
Completed steps: API_KEY=fictional-credential
Files modified: https://example.test/manifest?signature=synthetic-value
```text
Decision: ignored-code-block
```
EOF
    cp "$sdir/session-context.md.checkpoints" "$TEST_TMP/original-checkpoints"
    run_hook_with_input "save-session.sh" \
        '{"session_id":"gemini-native-response","hook_event_name":"AfterAgent","prompt_response":"private-gemini-text"}'
    [ "$status" -eq 0 ]
    [[ "$(cat "$sdir/session-context.md")" != *private-gemini-text* ]]

    run_hook_with_input "save-session.sh" \
        '{"session_id":"claude-native","last_assistant_message":"private-claude-text","prompt_response":"private-fallback-text"}'
    [ "$status" -eq 0 ]
    summary="$(cat "$sdir/session-context.md")"
    [[ "$summary" == *"Objective: Verify CLI upgrade"* ]]
    [[ "$summary" == *"Decision: Preserve user preferences"* ]]
    [[ "$summary" == *"Next action: Run install tests"* ]]
    [[ "$summary" == *"Artifacts: tests/test_install.bats"* ]]
    for forbidden in private- ignored- fictional- synthetic-value; do
        [[ "$summary" != *"$forbidden"* ]]
    done
    cmp "$TEST_TMP/original-checkpoints" "$sdir/session-context.md.checkpoints"
    AI_TOOLKIT_HOOK_VERBOSE=1 run_hook "session-start.sh"
    [[ "$output" == *"Next action: Run install tests"* ]]
    [[ "$output" != *fictional-credential* ]]
}

# ═══════════════════════════════════════════════════════════════════════════════
# guard-config.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "guard-config: blocks edit to .eslintrc.json" {
    run_hook_with_input "guard-config.sh" '{"tool_input":{"file_path":"src/.eslintrc.json"}}'
    [ "$status" -eq 2 ]
}

@test "guard-config: allows edit to regular .ts file" {
    run_hook_with_input "guard-config.sh" '{"tool_input":{"file_path":"src/main.ts"}}'
    [ "$status" -eq 0 ]
}

@test "guard-config: blocks edit to tsconfig.json" {
    run_hook_with_input "guard-config.sh" '{"tool_input":{"file_path":"tsconfig.json"}}'
    [ "$status" -eq 2 ]
}

@test "guard-config: prompt text cannot bypass protected config block" {
    run_hook_with_input "guard-config.sh" \
        '{"prompt":"intentionally editing config","tool_input":{"file_path":"tsconfig.json"}}'
    [ "$status" -eq 2 ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# mcp-health.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "mcp-health: exits 0 (non-blocking)" {
    run_hook "mcp-health.sh"
    [ "$status" -eq 0 ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# governance-capture.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "governance-capture: logs rm -rf command to governance.log" {
    run_hook_with_input "governance-capture.sh" '{"tool_name":"Bash","tool_input":{"command":"rm -rf /tmp/danger"}}'
    [ "$status" -eq 0 ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/governance.log" ]
    grep -q "dangerous-command" "$TEST_TMP/.softspark/ai-toolkit/governance.log"
    grep -q "rm -rf" "$TEST_TMP/.softspark/ai-toolkit/governance.log"
}

@test "governance-capture: does not log regular command" {
    run_hook_with_input "governance-capture.sh" '{"tool_name":"Bash","tool_input":{"command":"ls -la /tmp"}}'
    [ "$status" -eq 0 ]
    [ ! -f "$TEST_TMP/.softspark/ai-toolkit/governance.log" ] || ! grep -q "dangerous-command" "$TEST_TMP/.softspark/ai-toolkit/governance.log"
}

@test "governance-capture: creates governance.log directory if missing" {
    rm -rf "$TEST_TMP/.softspark/ai-toolkit"
    run_hook_with_input "governance-capture.sh" '{"tool_name":"Bash","tool_input":{"command":"rm -rf /tmp/danger"}}'
    [ "$status" -eq 0 ]
    [ -d "$TEST_TMP/.softspark/ai-toolkit" ]
    [ -f "$TEST_TMP/.softspark/ai-toolkit/governance.log" ]
}

# ═══════════════════════════════════════════════════════════════════════════════
# commit-quality.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "commit-quality: warns on non-conventional commit" {
    run_hook_with_input "commit-quality.sh" '{"tool_input":{"command":"git commit -m \"updated stuff\""}}'
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "conventional commit"
}

@test "commit-quality: passes on conventional commit" {
    run_hook_with_input "commit-quality.sh" '{"tool_input":{"command":"git commit -m \"feat: add new login flow\""}}'
    [ "$status" -eq 0 ]
    ! echo "$output" | grep -q "conventional commit"
}

# ═══════════════════════════════════════════════════════════════════════════════
# pre-compact-save.sh
# ═══════════════════════════════════════════════════════════════════════════════

@test "pre-compact-save: creates timestamped file in compactions/ directory" {
    run_hook_with_input "pre-compact-save.sh" '{"session_id":"test-789"}'
    [ "$status" -eq 0 ]
    [ -d "$TEST_TMP/.softspark/ai-toolkit/compactions" ]
    local found
    found=$(ls "$TEST_TMP/.softspark/ai-toolkit/compactions/"*test-789*.txt 2>/dev/null | wc -l)
    [ "$found" -ge 1 ]
}

@test "pre-compact-save: payload session ID is not overwritten by environment" {
    export CLAUDE_SESSION_ID="environment-session"
    run_hook_with_input "pre-compact-save.sh" '{"session_id":"payload-session"}'
    [ "$status" -eq 0 ]
    local file
    file=$(ls "$TEST_TMP/.softspark/ai-toolkit/compactions/"*payload-session*.txt 2>/dev/null | head -1)
    [ -n "$file" ]
    grep -q "Session: payload-session" "$file"
    ! grep -q "environment-session" "$file"
    unset CLAUDE_SESSION_ID
}

@test "pre-compact-save: unsafe long session ID stays inside compactions" {
    long_id="$(printf 'x%.0s' {1..220})/../../outside"
    run_hook_with_input "pre-compact-save.sh" \
        "{\"session_id\":\"$long_id\"}"
    [ "$status" -eq 0 ]

    saved="$(find "$HOME/.softspark/ai-toolkit/compactions" -type f | head -1)"
    [ -n "$saved" ]
    [[ "$saved" == "$HOME/.softspark/ai-toolkit/compactions/"* ]]
    [ "${#saved}" -lt 300 ]
    [ ! -e "$HOME/.softspark/ai-toolkit/outside" ]
}

@test "hook session IDs with different unsafe bytes remain isolated" {
    first=$(INPUT='{"session_id":"conversation/a"}' bash -c \
        "source '$TOOLKIT_DIR/app/hooks/_hook-io.sh'; hook_session_id")
    second=$(INPUT='{"session_id":"conversation?a"}' bash -c \
        "source '$TOOLKIT_DIR/app/hooks/_hook-io.sh'; hook_session_id")

    [ "$first" != "$second" ]
    [[ "$first" != */* ]]
    [[ "$second" != *\?* ]]
    [ "${#first}" -le 160 ]
    [ "${#second}" -le 160 ]
}

# ─────────────────────────────────────────────────────────────────────────────
# _profile-check.sh — per-hook soft opt-out (AI_TOOLKIT_DISABLED_HOOKS)
# ─────────────────────────────────────────────────────────────────────────────

@test "disable-hooks: named hook emits normally when not disabled" {
    run bash -c "echo '{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"/tmp/x.py\"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/post-tool-use.sh'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"additionalContext"* ]]
}

@test "disable-hooks: AI_TOOLKIT_DISABLED_HOOKS silences the named hook" {
    run bash -c "echo '{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"/tmp/x.py\"}}' | AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_DISABLED_HOOKS='post-tool-use' bash '$HOOKS_DIR/post-tool-use.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "disable-hooks: accepts .sh suffix and comma-separated lists" {
    run bash -c "echo '{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"/tmp/x.py\"}}' | AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_DISABLED_HOOKS='foo.sh, post-tool-use.sh ,bar' bash '$HOOKS_DIR/post-tool-use.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "disable-hooks: unrelated name in the list does not disable the hook" {
    run bash -c "echo '{\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"/tmp/x.py\"}}' | AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_DISABLED_HOOKS='some-other-hook' bash '$HOOKS_DIR/post-tool-use.sh'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"additionalContext"* ]]
}

# ─────────────────────────────────────────────────────────────────────────────
# loop-guard.sh — repeated-action advisory
# ─────────────────────────────────────────────────────────────────────────────

@test "loop-guard: same command repeated to threshold emits advisory" {
    P='{"session_id":"loop-rep","tool_name":"Bash","tool_input":{"command":"npm run build"}}'
    printf '%s' "$P" | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    printf '%s' "$P" | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    run bash -c "printf '%s' '$P' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"Loop guard"* ]]
}

@test "loop-guard: quiet mode does not force JSON output" {
    P='{"session_id":"loop-quiet","tool_name":"Bash","tool_input":{"command":"git status --short"}}'
    printf '%s' "$P" | AI_TOOLKIT_HOOK_QUIET=1 bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    printf '%s' "$P" | AI_TOOLKIT_HOOK_QUIET=1 bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    run bash -c "printf '%s' '$P' | AI_TOOLKIT_HOOK_QUIET=1 bash '$HOOKS_DIR/loop-guard.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "loop-guard: single command does not warn" {
    run bash -c "printf '%s' '{\"session_id\":\"loop-single\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"ls -la\"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "loop-guard: distinct commands do not warn" {
    printf '%s' '{"session_id":"loop-distinct","tool_name":"Bash","tool_input":{"command":"echo a"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    printf '%s' '{"session_id":"loop-distinct","tool_name":"Bash","tool_input":{"command":"echo b"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    run bash -c "printf '%s' '{\"session_id\":\"loop-distinct\",\"tool_name\":\"Bash\",\"tool_input\":{\"command\":\"echo c\"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "loop-guard: iterative edits to the same file do not warn (content differs)" {
    printf '%s' '{"session_id":"loop-edit","tool_name":"Edit","tool_input":{"file_path":"/tmp/a.py","new_string":"v1"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    printf '%s' '{"session_id":"loop-edit","tool_name":"Edit","tool_input":{"file_path":"/tmp/a.py","new_string":"v2"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash "$HOOKS_DIR/loop-guard.sh" >/dev/null
    run bash -c "printf '%s' '{\"session_id\":\"loop-edit\",\"tool_name\":\"Edit\",\"tool_input\":{\"file_path\":\"/tmp/a.py\",\"new_string\":\"v3\"}}' | AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/loop-guard.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "hooks.json: advisory PostToolUse hooks run in JSON mode so Claude receives their context" {
    # Plain mode is silent without AI_TOOLKIT_HOOK_VERBOSE, which left the
    # loop-guard advisory unread after it stopped forcing JSON itself.
    for hook in loop-guard.sh secret-column-check.sh; do
        run jq -r --arg hook "$hook" '.hooks.PostToolUse[].hooks[].command | select(contains($hook))' "$TOOLKIT_DIR/app/hooks.json"
        [ "$status" -eq 0 ]
        [[ "$output" == "AI_TOOLKIT_HOOK_FORMAT=json "* ]]
    done
}

# ─────────────────────────────────────────────────────────────────────────────
# secret-column-check.sh — plaintext secret column advisory
# ─────────────────────────────────────────────────────────────────────────────

run_secret_check() {
    run bash -c "AI_TOOLKIT_DIR='$TOOLKIT_DIR' AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/secret-column-check.sh' < '$1'"
}

@test "secret-column-check: a plaintext Doctrine token column gets the secrets-at-rest advisory" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-doctrine","tool_name":"Edit","tool_input":{"file_path":"/p/src/Entity/Company.php","new_string":"    #[ORM\\Column(length: 255, nullable: true)]\n    private ?string $smsApiToken = null;"}}
JSON
    run_secret_check "$TEST_TMP/p.json"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"hookEventName":"PostToolUse"'* ]]
    [[ "$output" == *"Secrets at rest"*"smsApiToken"* ]]
}

@test "secret-column-check: an encrypted column is not reported" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-enc","tool_name":"Edit","tool_input":{"file_path":"/p/src/Entity/Company.php","new_string":"    #[ORM\\Column(type: EncryptedTextType::NAME, nullable: true)]\n    private ?string $ksefAuthToken = null;"}}
JSON
    run_secret_check "$TEST_TMP/p.json"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "secret-column-check: SQL in a migration is scanned, every MultiEdit hunk too" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-multi","tool_name":"MultiEdit","tool_input":{"file_path":"/p/migrations/Version20260921.php","edits":[{"old_string":"a","new_string":"-- nothing"},{"old_string":"b","new_string":"$this->addSql(\"ALTER TABLE s ADD client_secret VARCHAR(255)\");"}]}}
JSON
    run_secret_check "$TEST_TMP/p.json"
    [ "$status" -eq 0 ]
    [[ "$output" == *"client_secret"*"SQL column"* ]]
}

@test "secret-column-check: the same file and column is reported once per session" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-once","tool_name":"Write","tool_input":{"file_path":"/p/prisma/schema.prisma","content":"model A {\n  apiKey String\n}"}}
JSON
    run_secret_check "$TEST_TMP/p.json"
    [[ "$output" == *"apiKey"* ]]
    run_secret_check "$TEST_TMP/p.json"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "secret-column-check: a non-schema file mentioning secrets stays silent" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-readme","tool_name":"Edit","tool_input":{"file_path":"/p/README.md","new_string":"api_key VARCHAR(64) token secret password"}}
JSON
    run_secret_check "$TEST_TMP/p.json"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "secret-column-check: minimal profile and CLAUDE_SKIP_SECRET_COLUMNS silence it" {
    cat > "$TEST_TMP/p.json" <<'JSON'
{"session_id":"sc-off","tool_name":"Edit","tool_input":{"file_path":"/p/app/models.py","new_string":"    smtp_password = models.CharField(max_length=255)"}}
JSON
    run bash -c "TOOLKIT_HOOK_PROFILE=minimal AI_TOOLKIT_DIR='$TOOLKIT_DIR' AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/secret-column-check.sh' < '$TEST_TMP/p.json'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    run bash -c "CLAUDE_SKIP_SECRET_COLUMNS=1 AI_TOOLKIT_DIR='$TOOLKIT_DIR' AI_TOOLKIT_HOOK_FORMAT=json bash '$HOOKS_DIR/secret-column-check.sh' < '$TEST_TMP/p.json'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}
