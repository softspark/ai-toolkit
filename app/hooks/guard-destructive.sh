#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# guard-destructive.sh — Block destructive bash commands, then apply the
# command rules of the project's .claude/guards.json when it has one.
#
# Fires on: PreToolUse (Bash)
# Exit 2 = block the command. Stderr message goes to Claude as feedback.
# Exit 0 with permissionDecision "ask" = a project rule wants the user's go.

# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
if ! hook_read_input; then
    echo "BLOCKED: the tool call is longer than $HOOK_MAX_INPUT_BYTES bytes, too long to check." >&2
    exit 2
fi
# shellcheck source=_project-guards.sh
source "$(dirname "$0")/_project-guards.sh"
if ! hook_load_command; then
    echo "BLOCKED: the command is longer than $HOOK_MAX_COMMAND_BYTES bytes, too long to check. Write the data to a file first." >&2
    exit 2
fi
COMMAND="$HOOK_COMMAND"

if [ -z "$COMMAND" ]; then
    # Fallback: try CLAUDE_TOOL_INPUT env var
    COMMAND="$CLAUDE_TOOL_INPUT"
fi

# Normalize command for matching: collapse whitespace, strip backslash escapes
NORMALIZED=$(printf '%s' "$COMMAND" | tr -s '[:space:]' ' ' | sed 's/\\//g')

# Benign data contexts: a single, non-chained command whose program only PRINTS
# or RECORDS text (echo/printf) or writes a commit/tag message (git commit/tag)
# cannot itself execute a destructive op — the dangerous tokens are data, not
# actions. Skip matching so "git commit -m 'fix DROP TABLE race'" is not blocked.
# Bail out of the allowlist when a command separator is present (&&, ||, ;, |) so
# chained commands like `git commit -m x && rm -rf /tmp` are still inspected.
if ! printf '%s' "$NORMALIZED" | grep -qE '(&&|\|\||;|\|)'; then
    if printf '%s' "$NORMALIZED" | grep -qE '^[[:space:]]*(echo|printf|git[[:space:]]+(commit|tag))([[:space:]]|$)'; then
        project_guards_exit command "$COMMAND" "$HOOK_CWD"
    fi
fi

# Safe git force variants (--force-with-lease / --force-if-includes) are the
# recommended way to force-push without clobbering others' work. Strip them
# before matching so they do not trip the broad --force patterns; a bare
# --force or -f left behind still blocks.
SAFE_STRIPPED=$(printf '%s' "$NORMALIZED" | sed -E 's/--force-with-lease(=[^ ]*)?//g; s/--force-if-includes//g')

# Destructive patterns — word-boundary aware where possible.
#
# Two buckets, matched by two greps, because case sensitivity is not a uniform
# property of these patterns. POSIX command names and flags are case-SIGNIFICANT:
# `-d` and `-D` are different flags, and folding them together made the guard
# block `git branch -d` — the safe delete that refuses unmerged branches — as if
# it were `-D`. SQL keywords carry no such distinction and are written in every
# casing in the wild, so they need folding. One case-insensitive grep over both
# sets cannot express that, and the flag bucket is the one that loses.
DESTRUCTIVE_PATTERNS=(
    # rm variants (short flags, long flags, separated flags, sudo, xargs/find piped)
    'rm\s+(-[rRf]{2,}|-r\s+-f|-f\s+-r)'
    'rm\s+--recursive'
    'rm\s+--force'
    'sudo\s+rm\b'
    'xargs\s+rm\b'
    '\|\s*xargs\s+rm\b'

    # find with destructive actions
    'find\s+.*-delete'
    'find\s+.*-exec\s+rm\b'

    # Disk/filesystem destructive
    'dd\s+if='
    'mkfs\b'
    'shred\b'

    # Git destructive operations. `-D` only: `git branch -d` refuses to delete an
    # unmerged branch and is the documented post-merge cleanup, not a hazard.
    'git\s+push\s+(--force|-f)\b'
    'git\s+push\s+.*--force'
    'git\s+reset\s+--hard'
    'git\s+clean\s+-[a-zA-Z]*f'
    'git\s+branch\s+-D\b'

    # Permission nuking
    'chmod\s+(-R\s+)?777'
    'chmod\s+-R\s+000'

    # Container/infra destructive
    'docker\s+system\s+prune'
    'docker\s+rm\s+-f'
    'docker\s+rmi\s+-f'
    'kubectl\s+delete\s+(namespace|ns|all|node)'
    'terraform\s+destroy'

    # System-level destructive
    'systemctl\s+(stop|disable)\s+'
    '>\s*/dev/sd[a-z]'
)

# Case-insensitive bucket: patterns whose real-world casing genuinely varies.
# SQL is written DROP TABLE, drop table, and Drop Table with equal frequency;
# `format` is a Windows command and Windows command names are case-insensitive.
DESTRUCTIVE_PATTERNS_NOCASE=(
    # SQL destructive operations
    'DROP\s+(TABLE|DATABASE|SCHEMA|INDEX)'
    'TRUNCATE\s+'
    'DELETE\s+FROM\s+\S+\s*(;|$|WHERE\s+1)'

    # Disk/filesystem destructive
    'format\s+/'
)

# Build combined regexes
REGEX=$(IFS='|'; echo "${DESTRUCTIVE_PATTERNS[*]}")
REGEX_NOCASE=$(IFS='|'; echo "${DESTRUCTIVE_PATTERNS_NOCASE[*]}")

if echo "$SAFE_STRIPPED" | grep -qE "($REGEX)" \
    || echo "$SAFE_STRIPPED" | grep -qEi "($REGEX_NOCASE)"; then
    echo "WARNING: Potentially destructive command detected. Please verify." >&2
    exit 2
fi

project_guards_exit command "$COMMAND" "$HOOK_CWD"
