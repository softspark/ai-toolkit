#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# _project-guards.sh — apply a project's .claude/guards.json rules.
#
# Sourced by guard-destructive.sh (commands) and guard-path.sh (file tools),
# after _hook-io.sh. Without a rule file nothing runs and nothing changes.

PROJECT_GUARDS_MAX_WORDS=2000

# True when a rule file exists between a directory and its git root.
_project_guards_near() {
    local dir="$1"
    case "$dir" in
        '') return 1 ;;
        /*) ;;
        *) return 0 ;; # not absolute: let the engine find out
    esac
    while [ "$dir" != "$HOME" ]; do
        [ -e "$dir/.claude/guards.json" ] || [ -L "$dir/.claude/guards.json" ] && return 0
        [ -e "$dir/.git" ] && return 1
        [ "$dir" = "/" ] && return 1
        dir="${dir%/*}"
        [ -n "$dir" ] || dir="/"
    done
    return 1
}

# _project_guards_at TARGET CWD — the same for a path as a command or tool names it.
_project_guards_at() {
    # shellcheck disable=SC2088 # the tilde is text to compare here
    case "$1" in
        /*) _project_guards_near "$1" ;;
        '~/'*) _project_guards_near "$HOME/${1#??}" ;;
        *) _project_guards_near "$2/$1" ;;
    esac
}

# True when the command may reach a project that has rules. Cheap on purpose: a
# false alarm only starts the engine, which then decides.
_project_guards_named() {
    local text="$1" cwd="$2" word count=0
    case "$text" in
        *cd\ *|*pushd\ *|*\ -C*|*--directory*|*--git-dir*|*GIT_DIR*|*--chdir*|*\\\ *) return 0 ;;
    esac
    while IFS= read -r word; do
        count=$((count + 1))
        [ "$count" -le "$PROJECT_GUARDS_MAX_WORDS" ] || return 0
        word="${word#[\"\']}"
        word="${word%[\"\']}"
        # shellcheck disable=SC2016 # literal $HOME as the command spells it
        case "$word" in
            '$HOME/'*) word="$HOME/${word#*/}" ;;
            '${HOME}/'*) word="$HOME/${word#*/}" ;;
        esac
        case "$word" in
            *'$'*/*|-*/*) return 0 ;;
            */*) _project_guards_at "$word" "$cwd" && return 0 ;;
            ?*) [ -d "$cwd/$word" ] && _project_guards_near "$cwd/$word" && return 0 ;;
        esac
    done < <(printf '%s\n' "$text" | grep -oE "'[^']*/[^']*'|\"[^\"]*/[^\"]*\""
             printf '%s\n' "$text" | grep -oE "[^][:space:]\"'<>|;&()=\`]+")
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
        _project_guards_named "$text" "$cwd" && needed=1
    else
        while IFS= read -r target; do
            [ -n "$target" ] && _project_guards_at "$target" "$cwd" && needed=1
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
