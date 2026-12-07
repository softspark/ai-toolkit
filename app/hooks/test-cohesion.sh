#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# test-cohesion.sh — Run related tests after edits, block if they fail.
#
# Fires on: PostToolUse
# Matcher: Edit|MultiEdit|Write
# Skipped when TOOLKIT_HOOK_PROFILE=minimal or CLAUDE_HOOK_BOOTSTRAP=1.
#
# Constitution Art. VI.3 ("Tests and Docs Follow Behavior"): when source code
# changes, the matching tests must pass before the agent can continue. This
# hook resolves a per-project test-cohesion map and runs only the related
# test files (NOT the full suite).
#
# Map lookup (first found wins):
#   1. $PWD/.claude/test-cohesion-map.json (project-local)
#   2. $TOOLKIT_DIR/app/hooks/test-cohesion-map.json (toolkit default)
#
# Escape hatches:
#   CLAUDE_HOOK_BOOTSTRAP=1   bypass (used when editing the hook itself)
#   CLAUDE_SKIP_COHESION=1    one-off bypass
#
# Exit codes:
#   0  no map / no match / tests passed / test runner not installed (warned)
#   2  related test command failed

# shellcheck source=_profile-check.sh
source "$(dirname "$0")/_profile-check.sh"
# shellcheck source=_locate-toolkit.sh
source "$(dirname "$0")/_locate-toolkit.sh"
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"

[ "${CLAUDE_HOOK_BOOTSTRAP:-0}" = "1" ] && exit 0
[ "${CLAUDE_SKIP_COHESION:-0}" = "1" ] && exit 0

# shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
INPUT=$(cat)
FILE_PATH=$(hook_file_path)

[ -z "$FILE_PATH" ] && exit 0
[ -z "$TOOLKIT_DIR" ] && exit 0
command -v python3 >/dev/null 2>&1 || exit 0

REPO_ROOT="$PWD"
# Prefer git repo root when available; fall back to PWD.
if command -v git >/dev/null 2>&1; then
    git_root=$(git rev-parse --show-toplevel 2>/dev/null)
    [ -n "$git_root" ] && REPO_ROOT="$git_root"
fi

# Resolve symlinks on both sides so the cohesion-map glob can match files
# under symlinked roots (e.g. /tmp -> /private/tmp on macOS).
REAL_FILE=$(python3 -c "import os,sys; print(os.path.realpath(sys.argv[1]))" "$FILE_PATH" 2>/dev/null)
REAL_REPO=$(python3 -c "import os,sys; print(os.path.realpath(sys.argv[1]))" "$REPO_ROOT" 2>/dev/null)
[ -z "$REAL_FILE" ] && REAL_FILE="$FILE_PATH"
[ -z "$REAL_REPO" ] && REAL_REPO="$REPO_ROOT"

COMMANDS=$(python3 "$TOOLKIT_DIR/scripts/test_cohesion.py" resolve \
    --changed-paths "$REAL_FILE" --repo-root "$REAL_REPO" 2>/dev/null)
[ -z "$COMMANDS" ] && exit 0

# Run each resolved command. Block on first failure.
LOG_DIR="$HOME/.softspark/ai-toolkit/state"
mkdir -p "$LOG_DIR" 2>/dev/null
LOG_FILE="$LOG_DIR/test-cohesion-last.log"

cd "$REAL_REPO" || exit 0
FAILED=""
RAN=0
SKIP_WARNINGS=()
warn_skipped() {
    echo "$1" >&2
    SKIP_WARNINGS+=("$1")
}
while IFS= read -r cmd; do
    [ -z "$cmd" ] && continue
    # A missing runner is an environment gap, not red tests: warn and keep
    # the edit instead of blocking every edit of a mapped file.
    runner="${cmd%% *}"
    if ! command -v "$runner" >/dev/null 2>&1; then
        warn_skipped "test-cohesion: SKIPPED — ${runner} is not installed; tests for ${FILE_PATH} not run. Command: $cmd"
        continue
    fi
    bash -c "$cmd" >"$LOG_FILE" 2>&1
    exit_code=$?
    if [ "$exit_code" -eq 127 ]; then
        warn_skipped "test-cohesion: SKIPPED — a command used by the tests for ${FILE_PATH} is not installed. Command: $cmd"
        tail -5 "$LOG_FILE" >&2
        continue
    fi
    if [ "$exit_code" -ne 0 ]; then
        FAILED="$cmd"
        break
    fi
    RAN=$((RAN + 1))
done <<<"$COMMANDS"

if [ -n "$FAILED" ]; then
    cat >&2 <<EOF
test-cohesion: BLOCKED — tests for ${FILE_PATH} failed.
Constitution Art. VI.3: tests must pass before continuing.

Command:
    $FAILED

Last log (truncated):
$(tail -20 "$LOG_FILE")

Fix the failing test OR update it to match the new behavior (Art. VI.3).
Override (one-off): CLAUDE_SKIP_COHESION=1
EOF
    exit 2
fi

if [ "${#SKIP_WARNINGS[@]}" -gt 0 ]; then
    # Claude Code reads stdout as JSON only when it holds nothing else, so the
    # warnings replace the plain "passed" line rather than follow it.
    if hook_can_emit_system_message; then
        hook_emit_system_message "$(printf '%s\n' "${SKIP_WARNINGS[@]}")"
    fi
    exit 0
fi

[ "$RAN" -gt 0 ] || exit 0
[ "${AI_TOOLKIT_HOOK_FORMAT:-}" = "json" ] || echo "test-cohesion: related tests passed for ${FILE_PATH}"
exit 0
