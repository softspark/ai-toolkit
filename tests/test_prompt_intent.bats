#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

setup() {
    TEST_TMP="$(mktemp -d)"
    export HOME="$TEST_TMP"
    export TOOLKIT_HOOK_PROFILE=standard
    export AI_TOOLKIT_HOOK_FORMAT=json
    export AI_TOOLKIT_SEARCH_FIRST=strict
    unset AI_TOOLKIT_DISABLED_HOOKS AI_TOOLKIT_HOOK_QUIET CLAUDE_SKIP_SEARCH_FIRST
    FLAG="$HOME/.softspark/ai-toolkit/state/search-required-intent-test.flag"
    HOOKS="${HOOKS_DIR_OVERRIDE:-$BATS_TEST_DIRNAME/../app/hooks}"
}

teardown() {
    rm -rf "$TEST_TMP"
}

submit() {
    local input
    input="$(jq -cn --arg prompt "$1" '{prompt:$prompt,session_id:"intent-test"}')"
    run bash -c 'printf "%s" "$1" | bash "$2/user-prompt-submit.sh"' _ "$input" "$HOOKS"
    [ "$status" -eq 0 ]
}

# The request and the flag that the Stop hook reads always go together.
assert_search_requested() {
    submit "$1"
    [ "$(printf '%s' "$output" | jq -r '.hookSpecificOutput.additionalContext')" = \
        "This project has a knowledge base. Search it (smart_query or hybrid_search_kb) before you answer." ]
    [ -f "$FLAG" ]
}

assert_silent() {
    submit "$1"
    [ -z "$output" ]
    [ ! -f "$FLAG" ]
}

@test "prompt intent: a project question asks for a search" {
    assert_search_requested "how does the merge-hooks dedup logic work?"
    assert_search_requested "Zaprojektuj architekturę nowej usługi płatności"
}

@test "prompt intent: a question about a notification asks for a search" {
    assert_search_requested "the task notification said the build failed, where is that handled?"
}

@test "prompt intent: an instruction outside quoted code asks for a search" {
    assert_search_requested $'debug the error shown here:\n```text\nmigration deploy refactor\n```'
}

@test "prompt intent: an instruction before an unclosed fence asks for a search" {
    assert_search_requested $'debug this output:\n```text\ndeploy migration of the billing service'
}

@test "prompt intent: short prompts and single tokens stay silent" {
    assert_silent "debug"
    assert_silent "/tmp/debug-report-from-the-nightly-build.txt"
}

@test "prompt intent: a notification block stays silent" {
    assert_silent '<task-notification>error in background task</task-notification>'
}

@test "prompt intent: only quoted or fenced text stays silent" {
    assert_silent $'> design error debug in the quoted message\n> and one more quoted line'
    assert_silent $'```text\ndesign error debug in the pasted output\n```'
    assert_silent $'~~~text\narchitecture migration error, fence never closed'
}

@test "prompt intent: a silent prompt clears the flag of the previous one" {
    assert_search_requested "how does the merge-hooks dedup logic work?"
    assert_silent "tak masz zgode na merge z --admin"
}

@test "prompt intent: no search provider means no output" {
    export AI_TOOLKIT_SEARCH_FIRST=off
    assert_silent "how does the merge-hooks dedup logic work?"
}

@test "prompt intent: the opt-out variable means no output" {
    export CLAUDE_SKIP_SEARCH_FIRST=1
    assert_silent "how does the merge-hooks dedup logic work?"
}

@test "prompt intent: minimal profile stays silent" {
    export TOOLKIT_HOOK_PROFILE=minimal
    assert_silent "how does the merge-hooks dedup logic work?"
}

@test "prompt intent: ignores injected Python search paths" {
    mkdir -p "$TEST_TMP/python-path"
    printf '%s\n' 'raise RuntimeError("poisoned stdlib shadow")' > "$TEST_TMP/python-path/re.py"
    export PYTHONPATH="$TEST_TMP/python-path"
    assert_silent "tak masz zgode na merge z --admin"
}

@test "prompt intent: a failing helper still asks for the search" {
    mkdir -p "$TEST_TMP/bin"
    printf '%s\n' '#!/usr/bin/env bash' 'exit 1' > "$TEST_TMP/bin/python3"
    chmod +x "$TEST_TMP/bin/python3"
    export PATH="$TEST_TMP/bin:$PATH"
    assert_search_requested "how does the merge-hooks dedup logic work?"
}
