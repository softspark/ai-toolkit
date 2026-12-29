#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# session-start.sh — Inject mandatory rules reminder + session context on startup/compact.
#
# Fires on: SessionStart (startup|compact)
# Output goes to Claude's context as plain text.

# shellcheck source=_locate-toolkit.sh
source "$(dirname "$0")/_locate-toolkit.sh"
# shellcheck source=_session-paths.sh
source "$(dirname "$0")/_session-paths.sh"
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
# shellcheck source=_project-settings.sh
source "$(dirname "$0")/_project-settings.sh"

emit_context() {
    [ "${AI_TOOLKIT_HOOK_QUIET:-0}" = "1" ] && return 0
    [ "${AI_TOOLKIT_HOOK_VERBOSE:-0}" != "1" ] && return 0
    printf '%s\n' "$1"
}

# 1. Mandatory rules reminder
emit_context "MANDATORY: Before answering ANY technical question, apply ALL rules from your CLAUDE.md files (global + project). Follow the exact order of operations defined there. Do NOT skip mandatory steps even if you think you already know the answer."
emit_context "REMINDER: When writing features or fixing bugs, ensure tests cover the changes. When modifying API, config, or setup, update relevant documentation. Propose these steps to the user — do not silently skip them."

# 1a. Reset per-session edit state (used by revert-guard, test-cohesion, quality-gate)
INPUT=""
if [ ! -t 0 ]; then
    # shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
    INPUT="$(cat)"
fi
# This small capability hint is useful at normal verbosity. The helper checks
# Claude identity, profile and quiet flags before reading plugin metadata;
# native editor sessions keep their own delegation and model selection.
CODEX_CAPABILITY_SCRIPT="$(dirname "$0")/../scripts/claude_codex_capability.py"
if [ ! -f "$CODEX_CAPABILITY_SCRIPT" ]; then
    CODEX_CAPABILITY_SCRIPT="$TOOLKIT_DIR/scripts/claude_codex_capability.py"
fi
if [ -f "$CODEX_CAPABILITY_SCRIPT" ] && command -v python3 >/dev/null 2>&1; then
    printf '%s' "$INPUT" | python3 "$CODEX_CAPABILITY_SCRIPT" 2>/dev/null || true
fi
unset CODEX_CAPABILITY_SCRIPT
ANTIGRAVITY_CAPABILITY_SCRIPT="$(dirname "$0")/../scripts/claude_antigravity_capability.py"
if [ ! -f "$ANTIGRAVITY_CAPABILITY_SCRIPT" ]; then
    ANTIGRAVITY_CAPABILITY_SCRIPT="$TOOLKIT_DIR/scripts/claude_antigravity_capability.py"
fi
if [ -f "$ANTIGRAVITY_CAPABILITY_SCRIPT" ] && command -v python3 >/dev/null 2>&1; then
    printf '%s' "$INPUT" | python3 "$ANTIGRAVITY_CAPABILITY_SCRIPT" 2>/dev/null || true
fi
unset ANTIGRAVITY_CAPABILITY_SCRIPT
SESSION_ID_INPUT=$(hook_session_id)
SESSION_SOURCE=$(hook_json '.source // empty')
if [ "$SESSION_SOURCE" != "compact" ] &&
   [ -n "$TOOLKIT_DIR" ] &&
   command -v python3 >/dev/null 2>&1; then
    python3 "$TOOLKIT_DIR/scripts/session_state.py" reset \
        --session-id "$SESSION_ID_INPUT" >/dev/null 2>&1 || true
fi

# 1b. GC stale per-session search-required flags (older than 60 min)
find "$HOME/.softspark/ai-toolkit/state" -maxdepth 1 -name 'search-required-*.flag' \
    -type f -mmin +60 -delete 2>/dev/null || true

# 2. Check for updates (cached, max once per 24h, non-blocking)
VERSION_MSG=$(python3 "$TOOLKIT_DIR/scripts/version_check.py" 2>/dev/null)
if [ -n "$VERSION_MSG" ]; then
    emit_context "$VERSION_MSG"
    # Strip shell/AppleScript/PowerShell metacharacters before interpolating into
    # notification commands. VERSION_MSG is version_check.py output which should
    # be plain ASCII, but sanitize anyway as defense in depth.
    VERSION_MSG_SAFE=$(printf '%s' "$VERSION_MSG" | LC_ALL=C tr -d '"'"'"'\\`$')
    # Desktop notification so user sees update before typing
    if command -v osascript >/dev/null 2>&1; then
        osascript -e "display notification \"$VERSION_MSG_SAFE\" with title \"ai-toolkit\"" 2>/dev/null &
    elif command -v notify-send >/dev/null 2>&1; then
        notify-send "ai-toolkit" "$VERSION_MSG_SAFE" 2>/dev/null &
    elif command -v powershell.exe >/dev/null 2>&1; then
        powershell.exe -Command "[void](New-Object -ComObject WScript.Shell).Popup('$VERSION_MSG_SAFE',5,'ai-toolkit',64)" 2>/dev/null &
    fi
fi

# 2a. Another toolkit version than the project pins, or invalid project settings.
# Always shown unless quiet: the gates of this session may not be the project's.
if load_project_settings && [ "${AI_TOOLKIT_HOOK_QUIET:-0}" != "1" ]; then
    for problem in "$PROJECT_SETTINGS_WRONG_VERSION" "$PROJECT_SETTINGS_INVALID"; do
        [ -z "$problem" ] || printf 'AI Toolkit project settings: %s\n' "$problem"
    done
fi

# 3. Load session context (if available)
SESSION_FILE="$SESSION_CONTEXT_FILE"
if [ -f "$SESSION_FILE" ] && [ "${AI_TOOLKIT_HOOK_QUIET:-0}" != "1" ] && [ "${AI_TOOLKIT_HOOK_VERBOSE:-0}" = "1" ]; then
    printf '%s\n' "=== Session Context ==="
    print_session_context
    printf '%s\n' "====================="
fi

# 3. Load active instincts (if any). These are explicit, hand-authored files, so
# they load by default whenever present (unlike auto-saved session context above,
# which stays verbose-gated). No instincts on disk => no output, no token cost.
INSTINCTS_DIR=".claude/instincts"
if [ -d "$INSTINCTS_DIR" ] && [ "${AI_TOOLKIT_HOOK_QUIET:-0}" != "1" ] && ls "$INSTINCTS_DIR"/*.md >/dev/null 2>&1; then
    printf '%s\n' "=== Active Instincts ==="
    for f in "$INSTINCTS_DIR"/*.md; do
        printf '%s\n' "- $(head -1 "$f")"
    done
    printf '%s\n' "========================"
fi

exit 0
