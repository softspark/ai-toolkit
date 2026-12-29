#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# _hook-io.sh — shared JSON input/output helpers for multi-editor hooks.
#
# Source this file from hook scripts. It expects the caller to set INPUT to the
# hook payload JSON before calling helper functions.

hook_json() {
    local filter="$1"
    echo "${INPUT:-}" | jq -r "$filter" 2>/dev/null
}

hook_tool_name() {
    local value
    value=$(hook_json '.tool_name // .toolInfo.name // .tool_info.name // .tool // empty')
    [ -n "$value" ] && [ "$value" != "null" ] && printf '%s\n' "$value"
}

hook_prompt() {
    hook_json '.prompt // .tool_info.user_prompt // .user_prompt // .input // empty'
}

hook_session_id() {
    local sid raw_sid digest
    sid=$(hook_json '.session_id // .conversation_id // .conversationId // empty')
    if [ -z "$sid" ] || [ "$sid" = "null" ]; then
        sid="${CLAUDE_SESSION_ID:-}"
    fi
    if [ -z "$sid" ] || [ "$sid" = "null" ]; then
        local tp
        tp=$(hook_json '.transcript_path // empty')
        if [ -n "$tp" ] && [ "$tp" != "null" ]; then
            sid=$(basename "$tp" .jsonl)
        fi
    fi
    [ -z "$sid" ] && sid="default"
    raw_sid="$sid"
    sid=$(printf '%s' "$sid" | LC_ALL=C tr -c 'a-zA-Z0-9_-' '_')
    if [ "$sid" != "$raw_sid" ] || [ "${#sid}" -gt 160 ]; then
        if command -v shasum >/dev/null 2>&1; then
            digest=$(printf '%s' "$raw_sid" | shasum -a 256 | cut -d ' ' -f 1)
        elif command -v sha256sum >/dev/null 2>&1; then
            digest=$(printf '%s' "$raw_sid" | sha256sum | cut -d ' ' -f 1)
        else
            digest=$(printf '%s' "$raw_sid" | cksum | cut -d ' ' -f 1)
        fi
        sid="${sid:0:135}-${digest:0:24}"
    fi
    printf '%s' "$sid"
}

HOOK_COMMAND_FILTER='.tool_input.command // .tool_input.command_line // .tool_info.command // .tool_info.command_line // .command'

hook_command() {
    hook_json "$HOOK_COMMAND_FILTER // empty"
}

# hook_load_command — set HOOK_CWD and HOOK_COMMAND with a single jq call, for
# guards that run before every shell command.
# shellcheck disable=SC2034  # both are read by the script that sources this file
hook_load_command() {
    local fields
    fields=$(hook_json "(.cwd // \"\"), ($HOOK_COMMAND_FILTER // \"\"), \"end\"")
    HOOK_CWD="" HOOK_COMMAND=""
    # Without the last line jq stopped halfway.
    case "$fields" in *$'\n'end) fields="${fields%end}" ;; *) return ;; esac
    HOOK_CWD="${fields%%$'\n'*}"
    HOOK_COMMAND="${fields#*$'\n'}"
    # Bash takes minutes to find that a long text has no line end to cut, so look first.
    while [ "${HOOK_COMMAND: -1}" = $'\n' ]; do
        HOOK_COMMAND="${HOOK_COMMAND%$'\n'}"
    done
}

hook_file_path() {
    hook_json '
        .tool_input.file_path //
        .tool_input.path //
        .tool_info.file_path //
        .tool_info.path //
        (.file_changes[0].path? // empty) //
        empty
    '
}

hook_old_content() {
    hook_json '(.tool_input.old_string // .tool_input.old_str_1 // .tool_info.old_string // .tool_info.old_str_1 // .tool_info.edits[0].old_string // ([.tool_input.edits[]?.oldText // empty] | join("\n")))'
}

hook_new_content() {
    hook_json '(.tool_input.new_string // .tool_input.new_str_1 // .tool_input.content // .tool_input.file_content // .tool_info.new_string // .tool_info.new_str_1 // .tool_info.content // .tool_info.edits[0].new_string // .file_changes[0].content? // ([.tool_input.edits[]?.newText // empty] | join("\n")))'
}

hook_emit_context() {
    local event="${2:+$1}"
    local message="${2:-$1}"
    if [ "${AI_TOOLKIT_HOOK_FORMAT:-}" = "json" ]; then
        if [ -n "$event" ]; then
            jq -nc --arg event "$event" --arg msg "$message" \
                '{"hookSpecificOutput":{"hookEventName":$event,"additionalContext":$msg},"suppressOutput":true}'
        else
            jq -nc --arg msg "$message" \
                '{"hookSpecificOutput":{"additionalContext":$msg},"suppressOutput":true}'
        fi
    elif [ "${AI_TOOLKIT_HOOK_QUIET:-0}" = "1" ]; then
        return 0
    elif [ "${AI_TOOLKIT_HOOK_VERBOSE:-0}" = "1" ]; then
        printf '%s\n' "$message"
    fi
}

# Print one Claude Code JSON object whose systemMessage the user sees on exit 0.
# Only for Claude-native invocations: adapters that set AI_TOOLKIT_HOOK_FORMAT
# (Augment, Gemini, Devin, Codex) have their own output contracts.
hook_can_emit_system_message() {
    [ -z "${AI_TOOLKIT_HOOK_FORMAT:-}" ]
}

hook_emit_system_message() {
    local message="$1"
    if command -v jq >/dev/null 2>&1; then
        jq -nc --arg msg "$message" '{"systemMessage":$msg}'
    elif command -v python3 >/dev/null 2>&1; then
        python3 -c 'import json, sys; print(json.dumps({"systemMessage": sys.argv[1]}))' "$message"
    fi
}

hook_emit_block() {
    local event="$1"
    local reason="$2"
    if [ "${AI_TOOLKIT_HOOK_FORMAT:-}" = "json" ]; then
        jq -nc --arg event "$event" --arg reason "$reason" \
            '{"hookSpecificOutput":{"hookEventName":$event,"decision":"block","reason":$reason},"decision":"block","reason":$reason,"suppressOutput":false}'
    else
        jq -nc --arg reason "$reason" '{"decision":"block","reason":$reason}'
    fi
}
