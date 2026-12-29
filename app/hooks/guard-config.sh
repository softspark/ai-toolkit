#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# guard-config.sh — Block edits to linter/formatter config files unless explicitly requested,
# and to the project's toolkit settings, which only the owner changes.
#
# Fires on: PreToolUse (Edit|Write|MultiEdit)
# Exit 2 = block the tool call. Stderr message goes to Claude as feedback.

# shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
INPUT=$(cat)
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
FILE_PATH=$(hook_file_path)

if [ -z "$FILE_PATH" ]; then
    exit 0
fi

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
# Compared without case, as macOS opens the file, and through a linked folder.
is_project_settings() {
    local folder
    [ "$(printf '%s' "$BASENAME" | tr '[:upper:]' '[:lower:]')" = "config.json" ] || return 1
    for folder in "$(dirname "$FILE_PATH")" "$(cd "$(dirname "$FILE_PATH")" 2>/dev/null && pwd -P)"; do
        [ "$(basename "$folder" | tr '[:upper:]' '[:lower:]')" = ".ai-toolkit" ] && return 0
    done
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
