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
TOOL_NAME=$(hook_tool_name | tr '[:upper:]' '[:lower:]')
TOOL_VERB="${TOOL_NAME##*__}"
case "$TOOL_NAME" in
    mcp__*)
        case "$TOOL_VERB" in
            *write*|*edit*|*replace*|*move*|*rename*|*delete*) ;;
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

# Every path the call names, one per line as FLAGS:PATH. MCP tools have keys of
# their own (path, source, destination, relative_path, directory, files[].path).
# Flags of the key: t = may hold text instead (the source of a notebook cell),
# d = where something goes to, c = the project a call belongs to, not what it
# changes, n = a line break in the value, which is left out.
named_paths() {
    hook_json '
        [.tool_input, .tool_info, .file_changes] | [.. | objects | to_entries[]
            | select(.key | (test("path|file|dir|folder|source|src|destination|dest|dst|target"; "i")
                or test("^(from|to)$"; "i")) and (test("content|text"; "i") | not))
            | (.key | (if test("(source|target)$|^(from|to)$"; "i") then "t" else "" end)
                + (if test("destination|dest|dst|target|^to$"; "i") then "d" else "" end)
                + (if test("^(project|repo|workspace|root|base|git|work)"; "i") then "c" else "" end)) as $flags
            | .value | (strings, (arrays | .[] | strings))
            | if contains("\n") then $flags + "n:" else $flags + ":" + . end]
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
        path="${path%"${path##*[!/]}"}" # without slashes at the end
        path="$folder/${path##*/}"
        has_settings_name "$path" && return 0
        # A link whose target is not there yet still decides what gets created.
        [ -L "$path" ] && [ "$hops" -lt 20 ] || return 1
        hops=$((hops + 1))
        path=$(readlink "$path"; printf .) # the dot keeps line ends in the name
        path="${path%$'\n'.}"
        case "$path" in /*) ;; *) path="$folder/$path" ;; esac
    done
}

# holds_settings FOLDER: the project's file is somewhere below it.
holds_settings() {
    local dir="$PROJECT_SETTINGS_FILE"
    [ -d "$1" ] || return 1
    [ ! -e "$1/.ai-toolkit/config.json" ] || return 0
    while [ -n "$dir" ]; do
        dir="${dir%/*}"
        [ "$1" -ef "${dir:-/}" ] && return 0
    done
    return 1
}

# changes_settings FLAGS PATH: the call would change the file itself, its folder
# or, for a tool that takes a folder with all it holds, a folder above.
changes_settings() {
    local flags="$1" path="$2" is_file_tool=0 # *move* is also remove
    leads_to_settings "$path" && return 0
    case "$TOOL_VERB" in *move*|*rename*|*copy*|*delete*) is_file_tool=1 ;; esac
    case "$flags" in *t*) [ "$is_file_tool" -eq 1 ] || return 1 ;; esac
    case "$TOOL_VERB" in
        *create*dir*|*create*folder*) return 1 ;; # leaves a folder that exists as it is
    esac
    leads_to_settings "$path/config.json" && return 0
    case "$flags" in *c*) return 1 ;; esac
    case "$TOOL_VERB" in
        *delete*|*remove*) ;;
        *move*|*rename*|*replace*) case "$flags" in *d*) return 1 ;; esac ;;
        *) return 1 ;;
    esac
    holds_settings "$path"
}

# Sets REASON when the call must be blocked.
check_project_settings() {
    local line flags path cwd
    cwd=$(hook_json '.cwd // empty')
    [ -z "$cwd" ] || cd "$cwd" 2>/dev/null || true
    find_project_settings || true
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        flags="${line%%:*}" path="${line#*:}"
        case "$flags" in
            *n)
                # Text of a change, unless the tool only takes files.
                case "$flags:$TOOL_VERB" in
                    *t*:*move*|*t*:*rename*|*t*:*copy*|*t*:*delete*) ;;
                    *t*:*) continue ;;
                esac
                REASON="a path in this call has a line break, so it cannot be checked. Use a path without one."
                return ;;
        esac
        # shellcheck disable=SC2088  # some MCP servers expand the tilde themselves
        case "$path" in "~/"*) path="$HOME/${path#??}" ;; esac
        if [ -n "$path" ] && changes_settings "$flags" "$path"; then
            REASON=".ai-toolkit/config.json sets the project's gates and toolkit version, and this call would change it or a folder that holds it. Only the owner edits it: show them the change you propose and why."
            return
        fi
    done <<< "$(named_paths)"
}

REASON=""
check_project_settings
if [ -n "$REASON" ]; then
    echo "Config file protection: $REASON" >&2
    exit 2
fi

if [ "$BLOCKED" -eq 1 ]; then
    echo "Config file protection: ${BASENAME} is protected. Use explicit instruction to modify config files." >&2
    exit 2
fi

exit 0
