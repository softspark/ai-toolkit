#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# guard-path.sh — Prevent Claude from guessing/hallucinating user home directory paths,
# and apply the path rules of the project's .claude/guards.json when it has one.
#
# Fires on: PreToolUse (Bash|Read|Edit|Write|MultiEdit|Glob|Grep|NotebookEdit|mcp__filesystem__.*)
# Exit 2 = block the tool call. Stderr message goes to Claude as feedback.
#
# Problem: Claude sometimes confuses similar usernames (e.g. "bartlomiejsz" vs
# "bartlomszsz") when constructing absolute paths, especially with non-ASCII names.
# This hook detects when a path contains /Users/ or /home/ but does NOT match
# the actual $HOME, and blocks the call before it fails or hits the wrong location.
# A path whose user directory exists on disk is not a guess and passes: containers
# that mount host projects at the host path (/Users/<host user>/...) while running
# as another user would otherwise have every project path blocked.
# GUARD_PATH_FS_ROOT prefixes that existence check; tests point it at a temp dir.

INPUT=$(cat)
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
# shellcheck source=_project-guards.sh
source "$(dirname "$0")/_project-guards.sh"
REAL_HOME="$HOME"
FS_ROOT="${GUARD_PATH_FS_ROOT:-}"

# Verify jq is available — required for JSON parsing
if ! command -v jq >/dev/null 2>&1; then
    echo "BLOCKED: guard-path.sh requires jq but it is not installed. Path validation cannot run safely." >&2
    exit 2
fi

# Collect ALL path values from tool input into a single list (one per line).
# Covers: Read/Edit/Write (file_path), NotebookEdit (notebook_path), Glob/Grep/mcp__filesystem (path),
#         mcp__filesystem__move_file (source, destination),
#         mcp__filesystem__read_multiple_files (paths[]), Bash (command)
# The first two lines are the session directory and "shell" or "file":
# one jq call, because this runs before every tool call it matches.
ALL_PATHS=$(echo "$INPUT" | jq -r '
    (.cwd // ""),
    (if ('"$HOOK_COMMAND_FILTER"' // "") == "" then "file" else "shell" end),
    ([
        .tool_input.file_path,
        .tool_input.path,
        .tool_input.notebook_path,
        .tool_input.source,
        .tool_input.destination,
        .tool_input.command,
        .tool_input.command_line,
        (.tool_input.paths[]? // empty),
        .tool_info.file_path,
        .tool_info.path,
        .tool_info.command,
        .tool_info.command_line,
        (.tool_info.paths[]? // empty),
        (.file_changes[]?.path // empty)
    ] | map(select(. != null and . != "")) | .[])
' 2>/dev/null)
PAYLOAD_CWD="${ALL_PATHS%%$'\n'*}"
ALL_PATHS="${ALL_PATHS#*$'\n'}"
PAYLOAD_KIND="${ALL_PATHS%%$'\n'*}"
case "$ALL_PATHS" in
    *$'\n'*) ALL_PATHS="${ALL_PATHS#*$'\n'}" ;;
    *) ALL_PATHS="" ;;
esac

if [ -z "$ALL_PATHS" ]; then
    exit 0
fi

REAL_USER=$(basename "$REAL_HOME")

# block_wrong_user — print error to stderr and exit 2 (blocks the tool call)
block_wrong_user() {
    echo "BLOCKED: Path contains wrong username '${1}' — actual user is '${REAL_USER}'." >&2
    echo "Use \$HOME or ~ prefix, or the correct username '${REAL_USER}' in absolute paths." >&2
    echo "Do NOT guess usernames. Run 'echo \$HOME' if unsure." >&2
    exit 2
}

# check_single_path — validate one absolute path
check_single_path() {
    local P="$1"
    echo "$P" | grep -qE '^/(Users|home)/' || return 0
    local PATH_USER
    PATH_USER=$(echo "$P" | sed 's|^/Users/||;s|^/home/||' | cut -d'/' -f1)
    [ "$PATH_USER" = "$REAL_USER" ] && return 0
    [ -n "$PATH_USER" ] && [ -d "${FS_ROOT}$(echo "$P" | cut -d'/' -f1-3)" ] && return 0
    block_wrong_user "$PATH_USER"
}

# Iterate without subshell (process substitution keeps exit in main shell)
while IFS= read -r P; do
    # Only these are checked; a long command has thousands of other lines.
    case "$P" in */Users/*|*/home/*) ;; *) continue ;; esac

    # Bash commands start with a lowercase letter — extract embedded paths
    if echo "$P" | grep -qE '^[a-z]'; then
        for EMBEDDED in $(echo "$P" | grep -oE '/(Users|home)/[^ "'"'"']+'); do
            check_single_path "$EMBEDDED"
        done
    else
        check_single_path "$P"
    fi
done <<< "$ALL_PATHS"

# guard-destructive.sh checks shell commands, including the files they write.
[ "$PAYLOAD_KIND" = "shell" ] && exit 0
project_guards_exit path "$ALL_PATHS" "$PAYLOAD_CWD"
