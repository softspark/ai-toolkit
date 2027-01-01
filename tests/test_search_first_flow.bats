#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# test_search_first_flow.bats — End-to-end test of the search-first enforcement
# trio: user-prompt-submit.sh (set flag) + search-tracker.sh (clear flag)
# + stop-search-check.sh (block Stop when flag is set).

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"
HOOKS="$TOOLKIT_DIR/app/hooks"

setup() {
    exec < /dev/null  # a hook run without input must not wait for the caller's stdin
    TEST_TMP="$(mktemp -d)"
    export HOME="$TEST_TMP"
    export TOOLKIT_HOOK_PROFILE="standard"
    mkdir -p "$TEST_TMP/.softspark/ai-toolkit/state"
    unset CODEX_HOME CLAUDE_SKIP_SEARCH_FIRST AI_TOOLKIT_SEARCH_FIRST AI_TOOLKIT_SEARCH_PROVIDER CLAUDE_SEARCH_PROVIDER
}

teardown() {
    rm -rf "$TEST_TMP"
}

FLAG_PATH() {
    local sid="${1:-default}"
    echo "$HOME/.softspark/ai-toolkit/state/search-required-${sid}.flag"
}

@test "search-first: long technical prompt without provider does NOT set flag" {
    run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: hook matcher and permissions alone do NOT count as provider" {
    mkdir -p "$TEST_TMP/.claude"
    cat > "$TEST_TMP/.claude/settings.json" <<'JSON'
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "mcp__rag-mcp__smart_query|WebSearch|WebFetch",
        "hooks": [{"type": "command", "command": "search-tracker.sh"}]
      }
    ]
  },
  "permissions": {
    "allow": ["mcp__customer-rag__smart_query", "WebSearch"]
  }
}
JSON
    cd "$TEST_TMP"
    run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: long technical prompt with strict mode sets flag" {
    AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: long technical prompt with rag mcp config sets flag" {
    printf '{"mcpServers":{"rag-mcp":{"command":"rag-mcp"}}}\n' > "$TEST_TMP/.mcp.json"
    cd "$TEST_TMP"
    run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: project settings.local mcpServers provider sets flag" {
    mkdir -p "$TEST_TMP/.claude"
    printf '{"mcpServers":{"customer-rag":{"command":"customer-rag"}}}\n' > "$TEST_TMP/.claude/settings.local.json"
    cd "$TEST_TMP"
    run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: global mcp config provider sets flag" {
    printf '{"mcpServers":{"rag-mcp":{"command":"rag-mcp"}}}\n' > "$TEST_TMP/.mcp.json"
    run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: custom CODEX_HOME config provider sets flag" {
    local codex_home="$TEST_TMP/custom-codex-home"
    mkdir -p "$codex_home"
    cat > "$codex_home/config.toml" <<'TOML'
[mcp_servers.rag-mcp]
command = "rag-mcp"
TOML
    cd "$TEST_TMP"
    CODEX_HOME="$codex_home" run bash -c "echo '{\"prompt\":\"how does the merge-hooks dedup logic work and is it tested?\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: short prompt does NOT set flag" {
    run bash -c "echo '{\"prompt\":\"thanks\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: background task notification does NOT set flag" {
    run bash -c "echo '{\"prompt\":\"<task-notification>\\n<task-id>bthepjcb2</task-id>\\n<status>failed</status>\\n</task-notification>\"}' | AI_TOOLKIT_SEARCH_FIRST=strict bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: replayed slash-command output does NOT set flag" {
    run bash -c "echo '{\"prompt\":\"<command-name>/compact</command-name> ran and produced a long summary of the session\"}' | AI_TOOLKIT_SEARCH_FIRST=strict bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

# A pasted credential is over the length gate and has no question in it.
# Flagging it demands a KB search whose query is the secret itself.
@test "search-first: a bare pasted token does NOT set flag" {
    run bash -c "echo '{\"prompt\":\"ctx7sk-00000000-0000-0000-0000-000000000000\"}' | AI_TOOLKIT_SEARCH_FIRST=strict bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: prose that merely mentions a task still sets flag" {
    run bash -c "echo '{\"prompt\":\"the task notification said the build failed, where is that handled?\"}' | AI_TOOLKIT_SEARCH_FIRST=strict bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: CLAUDE_SKIP_SEARCH_FIRST=1 prevents flag" {
    CLAUDE_SKIP_SEARCH_FIRST=1 AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "echo '{\"prompt\":\"long technical prompt about hooks dedup logic and tests\"}' | bash '$HOOKS/user-prompt-submit.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: search-tracker clears flag" {
    touch "$(FLAG_PATH)"
    run bash "$HOOKS/search-tracker.sh"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check clears stale flag without provider" {
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check blocks when flag set and provider exists" {
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [[ "$output" == *"decision"* ]]
    [[ "$output" == *"block"* ]]
    [[ "$output" == *"smart_query"* ]]
    [ ! -f "$(FLAG_PATH)" ]
}

# Put `mv` and `rm` wrappers first in PATH; `$1` is the body both of them run.
stub_file_commands() {
    local name
    mkdir -p "$TEST_TMP/stubs"
    for name in mv rm; do
        printf '#!/bin/sh\nreal=%s\n%s\n' "$(command -v "$name")" "$1" > "$TEST_TMP/stubs/$name"
        chmod +x "$TEST_TMP/stubs/$name"
    done
}

@test "search-first: Stop check still blocks when the flag cannot be removed" {
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    stub_file_commands 'exit 1'
    AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" run bash "$HOOKS/stop-search-check.sh" < /dev/null
    [ "$status" -eq 0 ]
    [[ "$output" == *'"decision":"block"'* ]]
    [[ "$output" == *"what is the merge-hooks dedup logic"* ]]
    [ -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check interrupted while it takes the flag keeps the reminder" {
    local signal
    for signal in HUP INT TERM; do
        printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
        stub_file_commands "\"\$real\" \"\$@\"; code=\$?; kill -$signal \$PPID; exit \$code"
        AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" run bash "$HOOKS/stop-search-check.sh" < /dev/null
        [ "$status" -eq 0 ]
        [[ "$output" == *'"decision":"block"'* ]]
        [[ "$output" == *"what is the merge-hooks dedup logic"* ]]
        # Nothing that holds the prompt may stay behind, under any name.
        [ -z "$(find "$TEST_TMP/.softspark/ai-toolkit/state" -name 'search-required-*')" ]
    done
}

@test "search-first: Stop check stays silent when another hook took the flag first" {
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    stub_file_commands "/bin/rm -f '$(FLAG_PATH)'; \"\$real\" \"\$@\""
    AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" run bash "$HOOKS/stop-search-check.sh" < /dev/null
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

# Put one wrapper first in PATH; `$2` is its body.
stub_command() {
    mkdir -p "$TEST_TMP/stubs"
    printf '#!/bin/sh\n%s\n' "$2" > "$TEST_TMP/stubs/$1"
    chmod +x "$TEST_TMP/stubs/$1"
}

@test "search-first: Stop check blocks when access is lost while it takes the flag" {
    [ "$(id -u)" -ne 0 ] || skip "root ignores directory permissions"
    local state="$TEST_TMP/.softspark/ai-toolkit/state"
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    stub_command mv "chmod 000 '$state'; exit 1"
    AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" run bash "$HOOKS/stop-search-check.sh" < /dev/null
    chmod 700 "$state"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"decision":"block"'* ]]
    [[ "$output" == *"what is the merge-hooks dedup logic"* ]]
}

# `mv` fails and the flag is gone in every case, so only the answer of `ls` decides.
# `ls` answers in the BSD (macOS) wording first, then in the GNU one.
@test "search-first: Stop check tells a missing flag from a failed check, on macOS and GNU" {
    local flag form reason
    flag="$(FLAG_PATH)"
    for form in "ls: $flag" "ls: cannot access '$flag'"; do
        for reason in "No such file or directory" "Input/output error" "Permission denied" "Stale file handle"; do
            printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$flag"
            stub_command mv "/bin/rm -f '$flag'; exit 1"
            stub_command ls "echo \"$form: $reason\" >&2; exit 1"
            AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" run bash "$HOOKS/stop-search-check.sh" < /dev/null
            [ "$status" -eq 0 ]
            if [ "$reason" = "No such file or directory" ]; then
                [ -z "$output" ]
            else
                [[ "$output" == *'"decision":"block"'* ]]
            fi
        done
    done
}

@test "search-first: Stop check asks once per turn when it cannot reach its state" {
    [ "$(id -u)" -ne 0 ] || skip "root ignores directory permissions"
    local state="$TEST_TMP/.softspark/ai-toolkit/state" first again unguarded offline
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    chmod 000 "$state"
    first=$(printf '{"stop_hook_active":false}' | AI_TOOLKIT_SEARCH_FIRST=strict bash "$HOOKS/stop-search-check.sh")
    again=$(printf '{"stop_hook_active":true}' | AI_TOOLKIT_SEARCH_FIRST=strict bash "$HOOKS/stop-search-check.sh")
    # An editor that does not report its continuations would be asked for ever.
    unguarded=$(printf '{}' | AI_TOOLKIT_SEARCH_FIRST=strict bash "$HOOKS/stop-search-check.sh")
    offline=$(printf '{"stop_hook_active":false}' | bash "$HOOKS/stop-search-check.sh")
    chmod 700 "$state"
    [[ "$first" == *'"decision":"block"'* ]]
    [[ "$first" == *"cannot be read"* ]]
    [ -z "$again" ]
    [ -z "$unguarded" ]
    [ -z "$offline" ]
}

@test "search-first: Stop check goes on when only the first look at the flag fails" {
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    # `[ -f` is a shell builtin, so a function stands for the error. `ls` still sees the flag.
    cat > "$TEST_TMP/first-look-fails.sh" <<'SH'
function [ {
    case "$*" in
        "-f "*search-required-*) return 1 ;;
        "! -f "*search-required-*) return 0 ;;
    esac
    builtin [ "$@"
}
SH
    BASH_ENV="$TEST_TMP/first-look-fails.sh" AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh" < /dev/null
    [ "$status" -eq 0 ]
    [[ "$output" == *'"decision":"block"'* ]]
    [[ "$output" == *"what is the merge-hooks dedup logic"* ]]
    [ ! -f "$(FLAG_PATH)" ]
}

# On macOS (APFS) two processes can unlink one file at once and both are told it worked.
# This `rm` waits for its partner and reports success to both, as that file system does.
@test "search-first: one of two parallel Stop checks asks also when both could remove the flag" {
    local copy
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    stub_command rm "touch '$TEST_TMP/rm.'\$\$
for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    [ \"\$(ls '$TEST_TMP' | grep -c '^rm\\.')\" -ge 2 ] && break
    sleep 0.1
done
/bin/rm -f \"\$@\"
exit 0"
    for copy in global project; do
        AI_TOOLKIT_SEARCH_FIRST=strict PATH="$TEST_TMP/stubs:$PATH" bash "$HOOKS/stop-search-check.sh" \
            <<< '{"stop_hook_active":false}' > "$TEST_TMP/$copy.out" &
    done
    wait
    [ "$(cat "$TEST_TMP/global.out" "$TEST_TMP/project.out" | grep -c '"decision":"block"')" -eq 1 ]
    [ -z "$(find "$TEST_TMP/.softspark/ai-toolkit/state" -name 'search-required-*')" ]
}

# Neither hook can take a flag it cannot reach: a repeated reminder is better than none.
@test "search-first: two parallel Stop checks both ask when neither can reach the state" {
    [ "$(id -u)" -ne 0 ] || skip "root ignores directory permissions"
    local state="$TEST_TMP/.softspark/ai-toolkit/state" copy
    printf '%s\n%s\n' "$(date +%s)" "what is the merge-hooks dedup logic" > "$(FLAG_PATH)"
    chmod 000 "$state"
    for copy in global project; do
        AI_TOOLKIT_SEARCH_FIRST=strict bash "$HOOKS/stop-search-check.sh" \
            <<< '{"stop_hook_active":false}' > "$TEST_TMP/$copy.out" &
    done
    wait
    chmod 700 "$state"
    grep -q '"decision":"block"' "$TEST_TMP/global.out"
    grep -q '"decision":"block"' "$TEST_TMP/project.out"
}

@test "search-first: Stop check stays silent when its state directory does not exist" {
    rmdir "$TEST_TMP/.softspark/ai-toolkit/state"
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh" <<< '{"stop_hook_active":false}'
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "search-first: Stop check allows when Codex log shows search after flag" {
    mkdir -p "$TEST_TMP/.codex/log"
    printf '%s\n%s\n' "100" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    cat > "$TEST_TMP/.codex/log/codex-tui.log" <<'LOG'
1970-01-01T00:02:00Z INFO ToolCall: mcp__rag_mcp__smart_query {"query":"hooks"}
LOG
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check reads log from custom CODEX_HOME" {
    local codex_home="$TEST_TMP/custom-codex-home"
    mkdir -p "$codex_home/log"
    printf '%s\n%s\n' "100" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    cat > "$codex_home/log/codex-tui.log" <<'LOG'
1970-01-01T00:02:00Z INFO ToolCall: mcp__rag_mcp__smart_query {"query":"hooks"}
LOG
    CODEX_HOME="$codex_home" AI_TOOLKIT_SEARCH_FIRST=strict run \
        bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check scans enough Codex log to survive noisy output" {
    mkdir -p "$TEST_TMP/.codex/log"
    printf '%s\n%s\n' "100" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    {
        printf '%s\n' '1970-01-01T00:02:00Z INFO ToolCall: mcp__rag_mcp__smart_query {"query":"hooks"}'
        python3 - <<'PY'
print("x" * 3_000_000)
PY
    } > "$TEST_TMP/.codex/log/codex-tui.log"
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check recognizes Codex mcp tool.name log shape" {
    mkdir -p "$TEST_TMP/.codex/log"
    printf '%s\n%s\n' "100" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    cat > "$TEST_TMP/.codex/log/codex-tui.log" <<'LOG'
1970-01-01T00:02:00Z INFO mcp.tools.call{tool.name="smart_query" tool.call_id="call_123"}: codex_core::mcp_tool_call: new
LOG
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check ignores Codex searches older than flag" {
    mkdir -p "$TEST_TMP/.codex/log"
    printf '%s\n%s\n' "200" "what is the merge-hooks dedup logic and tests around it" > "$(FLAG_PATH)"
    cat > "$TEST_TMP/.codex/log/codex-tui.log" <<'LOG'
1970-01-01T00:02:00Z INFO ToolCall: mcp__rag_mcp__smart_query {"query":"old hooks"}
LOG
    AI_TOOLKIT_SEARCH_FIRST=strict run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [[ "$output" == *"block"* ]]
    [ ! -f "$(FLAG_PATH)" ]
}

@test "search-first: Stop check no-op when flag absent" {
    run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "search-first: CLAUDE_SKIP_SEARCH_FIRST=1 bypasses Stop check" {
    touch "$(FLAG_PATH)"
    CLAUDE_SKIP_SEARCH_FIRST=1 run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "search-first: full cycle prompt → search → stop allows" {
    # 1. Submit long prompt → flag set
    AI_TOOLKIT_SEARCH_FIRST=strict bash -c "echo '{\"prompt\":\"long question about hooks dedup behavior and the tests around it\"}' | bash '$HOOKS/user-prompt-submit.sh'" >/dev/null
    [ -f "$(FLAG_PATH)" ]
    # 2. Run search → flag cleared
    bash "$HOOKS/search-tracker.sh"
    [ ! -f "$(FLAG_PATH)" ]
    # 3. Stop check passes
    run bash "$HOOKS/stop-search-check.sh"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
}

@test "search-first: per-session flags isolated between sessions" {
    # Session A submits a long prompt → flag set for session A only.
    AI_TOOLKIT_SEARCH_FIRST=strict bash -c "echo '{\"session_id\":\"sessA\",\"prompt\":\"long question about hooks dedup behavior and tests\"}' | bash '$HOOKS/user-prompt-submit.sh'" >/dev/null
    [ -f "$(FLAG_PATH sessA)" ]
    [ ! -f "$(FLAG_PATH sessB)" ]

    # Session B Stop check must NOT find a flag and must NOT block.
    AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "echo '{\"session_id\":\"sessB\"}' | bash '$HOOKS/stop-search-check.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]

    # Session A flag still present (B did not consume it).
    [ -f "$(FLAG_PATH sessA)" ]

    # Session A Stop check (still no search) blocks A using A's prompt.
    AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "echo '{\"session_id\":\"sessA\"}' | bash '$HOOKS/stop-search-check.sh'"
    [ "$status" -eq 0 ]
    [[ "$output" == *"block"* ]]
    [[ "$output" == *"hooks dedup behavior"* ]]
    [ ! -f "$(FLAG_PATH sessA)" ]
}

@test "search-first: search-tracker clears only the calling session's flag" {
    touch "$(FLAG_PATH sessA)" "$(FLAG_PATH sessB)"
    run bash -c "echo '{\"session_id\":\"sessA\"}' | bash '$HOOKS/search-tracker.sh'"
    [ "$status" -eq 0 ]
    [ ! -f "$(FLAG_PATH sessA)" ]
    [ -f "$(FLAG_PATH sessB)" ]
}

@test "search-first: conversational handoffs and hook continuations do not arm the guard" {
    run python3 - "$HOOKS" "$HOME" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

hooks, home = map(Path, sys.argv[1:])
environment = {**os.environ, "AI_TOOLKIT_SEARCH_FIRST": "strict"}
prompts = [
    "jak zrobisz merge to jeszcze jedna rzecz do sprawdzenia bedzie",
    "Once you finish, I have another thing for you to check.",
    "tak masz zgode na merge z --admin",
    '<hook_prompt hook_run_id="stop:20">Step 0 violated: call smart_query first.</hook_prompt>',
    'Step 0 violated: you responded to a technical prompt without calling smart_query() first.',
]
for prompt in prompts:
    subprocess.run(["bash", str(hooks / "user-prompt-submit.sh")],
                   input=json.dumps({"session_id": "conversation", "prompt": prompt}),
                   env=environment, text=True, capture_output=True, check=True)
    assert not (home / ".softspark/ai-toolkit/state/search-required-conversation.flag").exists(), prompt
PY
    [ "$status" -eq 0 ]
}

@test "search-first: an active Stop continuation clears its flag without blocking again" {
    printf '0\nInvestigate a technical bug in the hook lifecycle\n' > "$(FLAG_PATH active)"
    AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "printf '%s' '{\"session_id\":\"active\",\"stop_hook_active\":true}' | bash '$HOOKS/stop-search-check.sh'"
    [ "$status" -eq 0 ]
    [ -z "$output" ]
    [ ! -f "$(FLAG_PATH active)" ]
}

@test "search-first: a handoff containing a concrete technical task still requires search" {
    run python3 - "$HOOKS" "$HOME" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

hooks, home = map(Path, sys.argv[1:])
environment = {**os.environ, "AI_TOOLKIT_SEARCH_FIRST": "strict"}
prompts = [
    "Once you finish, I have another task: investigate the failing OAuth callback tests",
    "jak skonczysz merge kolejna rzecz to napraw błędną walidację tokenów",
    "Once you finish, I have another thing for you to check: our access-control bug",
    "jak zrobisz merge to jeszcze jedna rzecz do sprawdzenia: napraw błąd API",
    "tak masz zgodę na merge i napraw błędną walidację tokenów",
]
for prompt in prompts:
    subprocess.run(["bash", str(hooks / "user-prompt-submit.sh")],
                   input=json.dumps({"session_id": "mixed-task", "prompt": prompt}),
                   env=environment, text=True, capture_output=True, check=True)
    assert (home / ".softspark/ai-toolkit/state/search-required-mixed-task.flag").exists(), prompt
PY
    [ "$status" -eq 0 ]
}

# Both hooks together: what the prompt hook asks for is what the Stop hook checks.
submit_prompt() {
    AI_TOOLKIT_HOOK_FORMAT=json AI_TOOLKIT_SEARCH_FIRST=strict run bash -c \
        'jq -cn --arg p "$1" "{session_id:\"flow\",prompt:\$p}" | bash "$2/user-prompt-submit.sh"' _ "$1" "$HOOKS"
    [ "$status" -eq 0 ]
}

stop_turn() {
    AI_TOOLKIT_SEARCH_FIRST=strict run bash -c "echo '{\"session_id\":\"flow\"}' | bash '$HOOKS/stop-search-check.sh'"
    [ "$status" -eq 0 ]
}

@test "search-first: a question that needs a search is asked for, then checked at Stop" {
    submit_prompt "how does the hooks dedup logic treat two identical entries?"
    [[ "$output" == *"Search it (smart_query or hybrid_search_kb)"* ]]
    stop_turn
    [[ "$output" == *'"block"'* ]]
    # Blocks once, then lets the turn end.
    stop_turn
    [ -z "$output" ]
}

@test "search-first: a prompt that needs no search passes both hooks silently" {
    submit_prompt "tak masz zgode na merge z --admin"
    [ -z "$output" ]
    stop_turn
    [ -z "$output" ]
}

@test "search-first: after a search, a follow-up without a question is not asked again" {
    submit_prompt "how does the hooks dedup logic treat two identical entries?"
    bash -c "echo '{\"session_id\":\"flow\"}' | bash '$HOOKS/search-tracker.sh'"
    stop_turn
    [ -z "$output" ]
    submit_prompt "Once you finish, I have another thing for you to check."
    [ -z "$output" ]
    stop_turn
    [ -z "$output" ]
}

@test "search-first: an earlier search does not cover a new question" {
    submit_prompt "how does the hooks dedup logic treat two identical entries?"
    bash -c "echo '{\"session_id\":\"flow\"}' | bash '$HOOKS/search-tracker.sh'"
    stop_turn
    [ -z "$output" ]
    submit_prompt "and where does the hooks dedup logic handle a missing matcher?"
    [[ "$output" == *"Search it"* ]]
    stop_turn
    [[ "$output" == *'"block"'* ]]
}
