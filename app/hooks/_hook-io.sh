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

# The longest command the guards check. Only the command counts: JSON spells it
# with up to six bytes for one, and other tools send whole files.
HOOK_MAX_COMMAND_BYTES=1000000
HOOK_MAX_INPUT_BYTES=64000000

# hook_read_input — set INPUT from stdin; false when it is longer than any tool
# call, which without a limit would be read for ever.
hook_read_input() {
    local LC_ALL=C
    # The dot keeps `$(...)` from cutting line ends and tells that all was read.
    INPUT=$(head -c $((HOOK_MAX_INPUT_BYTES + 1)) && printf .)
    [ -n "$INPUT" ] || return 1
    INPUT="${INPUT%.}"
    [ "${#INPUT}" -le "$HOOK_MAX_INPUT_BYTES" ] && return 0
    # Spare the writer a broken pipe, but neither wait for it nor read without end.
    head -c "$HOOK_MAX_INPUT_BYTES" <&0 >/dev/null 2>&1 &
    return 1
}

# hook_load_command — set HOOK_CWD and HOOK_COMMAND with a single jq call, for
# guards that run before every shell command; false when the command is longer
# than HOOK_MAX_COMMAND_BYTES.
# shellcheck disable=SC2034  # both are read by the script that sources this file
hook_load_command() {
    local LC_ALL=C fields
    # The dot keeps the line ends at the end of the command, which count too.
    fields=$(hook_json "(.cwd // \"\"), (($HOOK_COMMAND_FILTER // \"\") | tostring + \".\")")
    HOOK_CWD="${fields%%$'\n'*}" HOOK_COMMAND=""
    case "$fields" in *$'\n'*) HOOK_COMMAND="${fields#*$'\n'}" ;; esac
    HOOK_COMMAND="${HOOK_COMMAND%.}"
    [ "${#HOOK_COMMAND}" -le "$HOOK_MAX_COMMAND_BYTES" ] || return 1
    # `$(...)` cuts any number of line ends at once.
    case "$HOOK_COMMAND" in *$'\n') HOOK_COMMAND=$(printf '%s' "$HOOK_COMMAND") ;; esac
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
