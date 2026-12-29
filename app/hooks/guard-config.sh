#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# guard-config.sh — Block edits to linter/formatter config files unless explicitly requested,
# and to the project's toolkit settings, which only the owner changes.
#
# Fires on: PreToolUse (Edit|Write|MultiEdit and MCP tools whose name says they write)
# Exit 2 = block the tool call. Stderr message goes to Claude as feedback.

# shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
INPUT=$(cat)
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
# shellcheck source=_project-settings.sh
source "$(dirname "$0")/_project-settings.sh"

# Editors that send every MCP call here also send the ones that only read.
TOOL_NAME=$(hook_tool_name)
case "$TOOL_NAME" in
    mcp__*)
        case "${TOOL_NAME##*__}" in
            *write*|*edit*|*replace*) ;;
            read*|get*|list*|search*|find*) exit 0 ;;
        esac ;;
esac

FILE_PATH=$(hook_file_path)

BASENAME=$(basename "$FILE_PATH")

# Protected config file patterns
BLOCKED=0
case "$BASENAME" in
    .eslintrc|.eslintrc.*|eslint.config.*)
        BLOCKED=1 ;;
    .prettierrc|.prettierrc.*|prettier.config.*)
        BLOCKED=1 ;;
    tsconfig.json|tsconfig.*.json)
        BLOCKED=1 ;;
    .stylelintrc|.stylelintrc.*)
        BLOCKED=1 ;;
    biome.json|biome.jsonc)
        BLOCKED=1 ;;
    ruff.toml)
        BLOCKED=1 ;;
    pyproject.toml)
        # Only block if editing [tool.ruff] section — check new_string/content for ruff markers
        CONTENT=$(hook_new_content)
        OLD=$(hook_old_content)
        if printf '%s\n%s' "$OLD" "$CONTENT" | grep -qi '\[tool\.ruff'; then
            BLOCKED=1
        fi
        ;;
esac

# .ai-toolkit/config.json can loosen the gates that judge the agent's own work.

# Every path the call names, one per line: MCP tools have keys of their own (path,
# source, destination, relative_path, files[].path). Several lines are file content,
# such as the source of a notebook cell. A move is also a change of what
# the folder holds, so its paths are repeated with the file name appended.
named_paths() {
    hook_json '
        [.tool_input, .tool_info, .file_changes] | [.. | objects | to_entries[]
            | select(.key | test("path|file|source|destination|target"; "i") and (test("content|text"; "i") | not))
            | .key as $key | .value | (strings, (arrays | .[] | strings))
            | select(contains("\n") | not)
            | ., (select($key | test("source|destination|target"; "i")) + "/config.json")]
        | unique[]'
}

# normalize PATH: without "." and "..", on the text alone, as a missing folder has no real path.
normalize() {
    local part rest="$1/" result=""
    while [ -n "$rest" ]; do
        part="${rest%%/*}" rest="${rest#*/}"
        case "$part" in
            ''|.) ;;
            ..) result="${result%/*}" ;;
            *) result="$result/$part" ;;
        esac
    done
    printf '%s' "$result"
}

# Compared without case, as macOS opens the file.
has_settings_name() {
    case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
        */.ai-toolkit/config.json) return 0 ;;
    esac
    return 1
}

# leads_to_settings PATH: by name, through a linked folder, or as a link or a
# second name of the project's file.
leads_to_settings() {
    local path="$1" folder hops=0
    [ -z "$PROJECT_SETTINGS_FILE" ] || ! [ "$path" -ef "$PROJECT_SETTINGS_FILE" ] || return 0
    while :; do
        case "$path" in /*) ;; *) path="$PWD/$path" ;; esac
        has_settings_name "$(normalize "$path")" && return 0
        folder=$(cd -P "$(dirname "$path")" 2>/dev/null && pwd -P)
        [ -n "$folder" ] || return 1
        path="$folder/$(basename "$path")"
        has_settings_name "$path" && return 0
        # A link whose target is not there yet still decides what gets created.
        [ -L "$path" ] && [ "$hops" -lt 20 ] || return 1
        hops=$((hops + 1))
        path=$(readlink "$path")
        case "$path" in /*) ;; *) path="$folder/$path" ;; esac
    done
}

is_project_settings() {
    local path cwd
    cwd=$(hook_json '.cwd // empty')
    [ -z "$cwd" ] || cd "$cwd" 2>/dev/null || true
    find_project_settings || true
    while IFS= read -r path; do
        # shellcheck disable=SC2088  # some MCP servers expand the tilde themselves
        case "$path" in "~/"*) path="$HOME/${path#??}" ;; esac
        [ -n "$path" ] && leads_to_settings "$path" && return 0
    done <<< "$(named_paths)"
    return 1
}

if is_project_settings; then
    echo "Config file protection: .ai-toolkit/config.json sets the project's gates and toolkit version. Only the owner edits it: show them the change you propose and why." >&2
    exit 2
fi

if [ "$BLOCKED" -eq 1 ]; then
    echo "Config file protection: ${BASENAME} is protected. Use explicit instruction to modify config files." >&2
    exit 2
fi

exit 0
