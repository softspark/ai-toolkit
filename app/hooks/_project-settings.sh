#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# _project-settings.sh — values a project overrides in .ai-toolkit/config.json.
#
# Source this file, call load_project_settings once, then read values with
# project_setting. Without a config file no process is started and every value is
# the default the caller passes. Validation lives in scripts/project_settings.py.

PROJECT_SETTINGS_VALUES=""
PROJECT_SETTINGS_PROBLEMS=""
PROJECT_SETTINGS_SCRIPTS=""

# True when a config exists between the working directory and its git root. Walks
# like find_config in scripts/project_settings.py.
_project_settings_near() {
    local dir="$PWD"
    while [ "$dir" != "$HOME" ]; do
        [ -e "$dir/.ai-toolkit/config.json" ] || [ -L "$dir/.ai-toolkit/config.json" ] && return 0
        [ -e "$dir/.git" ] && return 1
        [ "$dir" = "/" ] && return 1
        dir="${dir%/*}"
        [ -n "$dir" ] || dir="/"
    done
    return 1
}

# Sets PROJECT_SETTINGS_SCRIPTS: next to the deployed hooks, in the repository or
# package, or the global runtime for hooks another editor copied elsewhere.
_project_settings_locate() {
    local hooks dir
    hooks=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
    for dir in "$hooks/../scripts" "$hooks/../../scripts" "$HOME/.softspark/ai-toolkit/scripts"; do
        if [ -f "$dir/project_settings.py" ]; then
            PROJECT_SETTINGS_SCRIPTS="$dir"
            return 0
        fi
    done
    return 1
}

# Fails when the project has no config file. PROJECT_SETTINGS_PROBLEMS then holds
# one line for each thing wrong with a file that exists.
load_project_settings() {
    local line lines
    _project_settings_near || return 1
    if ! command -v python3 >/dev/null 2>&1 || ! _project_settings_locate ||
        ! lines=$(python3 "$PROJECT_SETTINGS_SCRIPTS/project_settings.py" hook-values 2>/dev/null); then
        PROJECT_SETTINGS_PROBLEMS=".ai-toolkit/config.json could not be read, so the toolkit defaults apply. Run: ai-toolkit config show"
        return 0
    fi
    while IFS= read -r line; do
        case "$line" in
            '') ;;
            '!'*) PROJECT_SETTINGS_PROBLEMS="${PROJECT_SETTINGS_PROBLEMS:+$PROJECT_SETTINGS_PROBLEMS$'\n'}${line#!}" ;;
            *) PROJECT_SETTINGS_VALUES="$PROJECT_SETTINGS_VALUES$line"$'\n' ;;
        esac
    done <<< "$lines"
    return 0
}

# project_setting KEY DEFAULT — the project's value, else DEFAULT.
project_setting() {
    local line
    while IFS= read -r line; do
        if [ "${line%%=*}" = "$1" ]; then
            printf '%s' "${line#*=}"
            return 0
        fi
    done <<< "$PROJECT_SETTINGS_VALUES"
    printf '%s' "$2"
}
