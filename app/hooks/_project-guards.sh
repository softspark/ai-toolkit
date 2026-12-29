#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# _project-guards.sh — apply a project's .claude/guards.json rules.
#
# Sourced by guard-destructive.sh (commands) and guard-path.sh (file tools),
# after _hook-io.sh. Without a rule file only these scripts themselves, Claude
# Code's settings and .ai-toolkit/config.json are protected; nothing else runs or
# changes.

PROJECT_GUARDS_MAX_WORDS=2000
PROJECT_GUARDS_DIR="${BASH_SOURCE[0]%/*}"
case "$PROJECT_GUARDS_DIR" in
    /*) ;;
    *) PROJECT_GUARDS_DIR=$(cd "$PROJECT_GUARDS_DIR" && pwd) ;;
esac

# The last path without rules and the directory where its search ended.
PROJECT_GUARDS_CLEAN="" PROJECT_GUARDS_CLEAN_END=""

# True when a rule file exists between a directory and its git root. A command
# may name thousands of files, so what lies above the last one is not read again.
_project_guards_near() {
    local dir="$1" start
    case "$dir" in
        '') return 1 ;;
        /*) ;;
        *) return 0 ;; # not absolute: let the engine find out
    esac
    [ -d "$dir" ] || dir="${dir%/*}"
    [ -n "$dir" ] || dir="/"
    start="$dir"
    while [ "$dir" != "$HOME" ]; do
        case "$PROJECT_GUARDS_CLEAN/" in
            "$dir"/*) case "$dir/" in "$PROJECT_GUARDS_CLEAN_END"/*) return 1 ;; esac ;;
        esac
        [ -e "$dir/.claude/guards.json" ] || [ -L "$dir/.claude/guards.json" ] && return 0
        [ -e "$dir/.git" ] && break
        [ "$dir" = "/" ] && break
        dir="${dir%/*}"
        [ -n "$dir" ] || dir="/"
    done
    PROJECT_GUARDS_CLEAN="$start" PROJECT_GUARDS_CLEAN_END="${dir%/}"
    return 1
}

# _project_guards_at TARGET CWD — the same for a path as a command or tool names
# it; also true when the path is, lies in or holds the directory of the guards.
_project_guards_at() {
    local path
    # shellcheck disable=SC2088 # the tilde is text to compare here
    case "$1" in
        /*) path="${1%/}" ;;
        '~/'*) path="$HOME/${1#??}" ;;
        *) path="$2/${1%/}" ;;
    esac
    case "$path/" in "$PROJECT_GUARDS_DIR"/*) return 0 ;; esac
    case "$PROJECT_GUARDS_DIR/" in "$path"/*) return 0 ;; esac
    _project_guards_near "$path"
}

# True when the command may reach a project that has rules. Cheap on purpose: it
# runs before every shell command, so it starts no process, and a false alarm
# only starts the engine, which then decides.
_project_guards_named() {
    local text="$1" cwd="$2"
    case "$text" in
        *cd\ *|*pushd\ *|*\ -C*|*--directory*|*--git-dir*|*GIT_DIR*|*--chdir*|*\\\ *|*.softspark*) return 0 ;;
        *.claude/*|*settings*.json*) return 0 ;; # Claude Code settings hold the hooks
        *.[aA][iI]-[tT][oO][oO][lL][kK][iI][tT]*) return 0 ;; # the project's gates
    esac
    case "$cwd/" in "$PROJECT_GUARDS_DIR"/*|*/.ai-toolkit/*) return 0 ;; esac
    _project_guards_words "$text" "$cwd" $' \t\r\n<>|;&()=`"\'' && return 0
    # A quoted path may hold spaces, so the quoted parts count as a whole too.
    case "$text" in
        *[\"\']*/*) _project_guards_words "$text" "$cwd" $'"\'' ;;
        *) return 1 ;;
    esac
}

# _project_guards_words TEXT CWD SEPARATORS — true when one part of the text
# names a place with rules. The shell's own splitting is fast on long texts.
_project_guards_words() {
    local cwd="$2" IFS="$3" word words count=0
    set -f
    # shellcheck disable=SC2206 # splitting is the point; globbing is off
    words=($1)
    set +f
    for word in ${words[@]+"${words[@]}"}; do
        count=$((count + 1))
        [ "$count" -le "$PROJECT_GUARDS_MAX_WORDS" ] || return 0
        # shellcheck disable=SC2016 # literal $HOME as the command spells it
        case "$word" in
            '$HOME/'*) word="$HOME/${word#*/}" ;;
            '${HOME}/'*) word="$HOME/${word#*/}" ;;
        esac
        case "$word" in
            *'$'*/*|-*/*) return 0 ;;
            */*) _project_guards_at "$word" "$cwd" && return 0 ;;
            ?*) [ -d "$cwd/$word" ] && _project_guards_at "$word" "$cwd" && return 0 ;;
        esac
    done
    return 1
}

# project_guards_exit MODE TEXT CWD — end the hook with the project's decision.
# MODE is "command" (TEXT = the command) or "path" (TEXT = target paths, one
# per line). Exit 0 allows or asks (JSON on stdout), exit 2 denies.
project_guards_exit() {
    local mode="$1" text="$2" cwd="$3" needed=0 target
    [ -n "$cwd" ] || cwd="$PWD"

    if _project_guards_near "$cwd" || _project_guards_near "${CLAUDE_PROJECT_DIR:-}"; then
        needed=1
    elif [ "$mode" = "command" ]; then
        _project_guards_named "$text" "$cwd" && needed=1
    else
        while IFS= read -r target; do
            case "$target" in
                .claude/settings*.json|*/.claude/settings*.json) needed=1 ;;
                ?*) _project_guards_at "$target" "$cwd" && needed=1 ;;
            esac
        done <<< "$text"
    fi
    [ "$needed" -eq 1 ] || exit 0

    if ! command -v python3 >/dev/null 2>&1; then
        echo "BLOCKED: .claude/guards.json and the guard scripts are protected, but python3 is not installed to check this." >&2
        exit 2
    fi
    printf '%s' "$INPUT" | python3 -I -S "$PROJECT_GUARDS_DIR/_project-guards.py" "$mode"
    case $? in
        0) exit 0 ;;
        *) exit 2 ;;
    esac
}
