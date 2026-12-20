#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# _project-guards.sh — apply a project's .claude/guards.json rules.
#
# Sourced by guard-destructive.sh (commands) and guard-path.sh (file tools),
# after _hook-io.sh. Without a rule file nothing runs and nothing changes.

# True when a rule file exists between a directory and its git root.
_project_guards_near() {
    local dir="$1"
    while [ -n "$dir" ] && [ "$dir" != "$HOME" ]; do
        [ -e "$dir/.claude/guards.json" ] || [ -L "$dir/.claude/guards.json" ] && return 0
        [ -e "$dir/.git" ] && return 1
        [ "$dir" = "/" ] && return 1
        dir=$(dirname "$dir")
    done
    return 1
}

# project_guards_exit MODE [TEXT] — end the hook with the project's decision.
# MODE is "command" (TEXT = the command) or "path" (TEXT = target paths, one
# per line). Exit 0 allows or asks (JSON on stdout), exit 2 denies.
project_guards_exit() {
    local mode="$1" text="$2" cwd needed=0 target
    cwd=$(hook_json '.cwd // empty')
    [ -n "$cwd" ] || cwd="$PWD"

    if _project_guards_near "$cwd" || _project_guards_near "${CLAUDE_PROJECT_DIR:-}"; then
        needed=1
    elif [ "$mode" = "command" ]; then
        # The command may move into a project that has rules.
        case "$text" in
            *cd\ *|*pushd\ *|*\ -C*|*--directory*|*--git-dir*|*GIT_DIR*|*--chdir*) needed=1 ;;
        esac
    else
        while IFS= read -r target; do
            case "$target" in
                /*) _project_guards_near "$(dirname "$target")" && needed=1 ;;
            esac
        done <<< "$text"
    fi
    [ "$needed" -eq 1 ] || exit 0

    if ! command -v python3 >/dev/null 2>&1; then
        echo "BLOCKED: this project has .claude/guards.json, but python3 is not installed to check it." >&2
        exit 2
    fi
    printf '%s' "$INPUT" | python3 -I -S "$(dirname "${BASH_SOURCE[0]}")/_project-guards.py" "$mode"
    case $? in
        0) exit 0 ;;
        *) exit 2 ;;
    esac
}
