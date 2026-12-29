#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# quality-gate.sh — Block task completion if lint/type errors found.
#
# Fires on: Stop, TaskCompleted
# Exit 2 = block completion/stop, once: a Stop continuation (stop_hook_active)
# only reports the failure. Skipped when TOOLKIT_HOOK_PROFILE=minimal.
# A missing checker or test runner is a warning (stderr, plus a Claude Code
# systemMessage on exit 0), never a block.
# Strict profile also runs mypy. PHPStan remains advisory by default.
# A project sets the mode of each check (off, warn, block) and turns on the
# toolkit's size gates in .ai-toolkit/config.json. An invalid one blocks a stop once.

# shellcheck source=_profile-check.sh
source "$(dirname "$0")/_profile-check.sh"
# shellcheck source=_locate-toolkit.sh
source "$(dirname "$0")/_locate-toolkit.sh"
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
# shellcheck source=_project-settings.sh
source "$(dirname "$0")/_project-settings.sh"

INPUT=""
if [ ! -t 0 ]; then
    # shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
    INPUT=$(cat)
fi
SESSION_ID=$(hook_session_id)
SESSION_ARGS=(--session-id "$SESSION_ID")

# Skip warnings also reach the user as one systemMessage JSON object, which
# Claude Code parses only when stdout holds nothing else. Buffer every stdout
# write (checker previews, delegated PHPStan) and decide at exit: on a clean
# exit with warnings the buffer moves to stderr; otherwise it is replayed.
SKIP_WARNINGS=()
STDOUT_BUFFER="$(mktemp "${TMPDIR:-/tmp}/ai-toolkit-quality-out.XXXXXX")"
exec 3>&1 1>"$STDOUT_BUFFER"

finish_quality_gate() {
    local status="$1"
    exec 1>&3
    if [ "$status" -eq 0 ] && [ "${#SKIP_WARNINGS[@]}" -gt 0 ] && hook_can_emit_system_message; then
        cat "$STDOUT_BUFFER" >&2
        local message
        message="$(printf '%s\n' "${SKIP_WARNINGS[@]}")"
        hook_emit_system_message "$message"
    else
        cat "$STDOUT_BUFFER"
    fi
    rm -f "$STDOUT_BUFFER"
}
trap 'finish_quality_gate $?' EXIT

warn_skipped() {
    echo "$1" >&2
    SKIP_WARNINGS+=("$1")
}

# Block a stop once. On the continuation that block caused (stop_hook_active),
# report the failure again, to the user as well, but let the stop through: an
# agent whose tools cannot run the checker (a read-only reviewer has no shell)
# would otherwise loop.
gate_fail() {
    local label="$1"
    if [ "$(hook_json '.stop_hook_active // false')" = "true" ]; then
        warn_skipped "QUALITY GATE STILL FAILED: ${label}. Not blocking again; report it."
        exit 0
    fi
    echo "QUALITY GATE FAILED: ${label}. Fix it before completing." >&2
    exit 2
}

# True only when all of the input is one JSON object that says so. jq prints the
# value of a valid object before it fails on what follows, so its status counts.
is_first_stop() {
    printf '%s' "$INPUT" | jq -es '
        length == 1 and (.[0] | .hook_event_name? == "Stop" and .stop_hook_active? == false)' >/dev/null 2>&1
}

# run_checked MODE LABEL PREVIEW COMMAND... — MODE is warn or block.
run_checked() {
    local mode="$1"
    local label="$2"
    local preview_cmd="$3"
    shift 3

    local tmp
    tmp="$(mktemp "${TMPDIR:-/tmp}/ai-toolkit-quality.XXXXXX")"
    "$@" >"$tmp" 2>&1
    local exit_code=$?
    eval "$preview_cmd" <"$tmp"
    rm -f "$tmp"

    [ $exit_code -eq 0 ] || gate_result "$mode" "$label"
}

gate_result() {
    if [ "$1" = "warn" ]; then
        warn_skipped "QUALITY GATE WARNING: $2. Not blocking: this project set the check to warn."
    else
        gate_fail "$2"
    fi
}

require_command() {
    local command_name="$1"
    if command -v "$command_name" >/dev/null 2>&1; then
        return 0
    fi
    warn_skipped "QUALITY GATE SKIPPED: ${command_name} is not installed."
    return 1
}

# Without a local tsc, npx downloads npm's placeholder package "tsc", which
# exits 1 and reads as a type error. Searches parent directories like npx does.
require_local_tsc() {
    local dir="$PWD"
    while [ ! -x "$dir/node_modules/.bin/tsc" ]; do
        if [ -z "$dir" ]; then
            warn_skipped "QUALITY GATE SKIPPED: TypeScript is not installed in this project (no node_modules/.bin/tsc); types not checked."
            return 1
        fi
        dir="${dir%/*}"
    done
}

# Paths edited in this session, one per line.
session_edits() {
    [ -n "$TOOLKIT_DIR" ] && command -v python3 >/dev/null 2>&1 || return 0
    python3 "$TOOLKIT_DIR/scripts/session_state.py" list "${SESSION_ARGS[@]}" 2>/dev/null
}

# The toolkit's file size and line length gates, for files edited in this session.
# Both are off by default, so a project without a config file never gets here.
size_gates_for_session_edits() {
    local edits output status
    [ -f "$PROJECT_SETTINGS_SCRIPTS/project_gate.py" ] || return 0
    [ "$(project_setting gates.fileSize.mode off)$(project_setting gates.lineLength.mode off)" != "offoff" ] || return 0
    edits=$(session_edits)
    [ -n "$edits" ] || return 0
    output=$(printf '%s\n' "$edits" | python3 "$PROJECT_SETTINGS_SCRIPTS/project_gate.py" run --files-from - 2>&1)
    status=$?
    case "$status" in
        0) case "$output" in *": warning, "*) warn_skipped "QUALITY GATE WARNING: $output" ;; esac ;;
        1) echo "$output" >&2; gate_fail "size limits exceeded" ;;
        # 2: an invalid file, which has its own block at the end.
        2) ;;
        *) warn_skipped "QUALITY GATE SKIPPED: the size gates could not run: $output" ;;
    esac
}

cohesion_for_session_edits() {
    # Run cohesion-mapped tests for every path touched this session.
    # Used by projects that ship a test-cohesion-map.json (e.g. ai-toolkit).
    [ -z "$TOOLKIT_DIR" ] && return 0
    command -v python3 >/dev/null 2>&1 || return 0

    local edits
    edits=$(session_edits)
    [ -z "$edits" ] && return 0

    # shellcheck disable=SC2206  # word-splitting is intentional, paths have no spaces
    local edits_array=()
    while IFS= read -r line; do
        [ -n "$line" ] && edits_array+=("$line")
    done <<<"$edits"
    [ "${#edits_array[@]}" -eq 0 ] && return 0

    local commands
    commands=$(python3 "$TOOLKIT_DIR/scripts/test_cohesion.py" resolve \
        --changed-paths "${edits_array[@]}" --repo-root "$PWD" 2>/dev/null)
    [ -z "$commands" ] && return 0

    local tmp runner exit_code
    tmp="$(mktemp "${TMPDIR:-/tmp}/ai-toolkit-cohesion.XXXXXX")"
    while IFS= read -r cmd; do
        [ -z "$cmd" ] && continue
        # A missing runner is an environment gap, not red tests: warn like
        # require_command instead of blocking every Stop in a loop.
        runner="${cmd%% *}"
        if ! command -v "$runner" >/dev/null 2>&1; then
            warn_skipped "QUALITY GATE SKIPPED: ${runner} is not installed; cohesion tests not run. Command: $cmd"
            continue
        fi
        bash -c "$cmd" >"$tmp" 2>&1
        exit_code=$?
        if [ "$exit_code" -eq 127 ]; then
            warn_skipped "QUALITY GATE SKIPPED: a command used by the cohesion tests is not installed. Command: $cmd"
            tail -5 "$tmp" >&2
            continue
        fi
        if [ "$exit_code" -ne 0 ]; then
            echo "Command: $cmd" >&2
            tail -25 "$tmp" >&2
            rm -f "$tmp"
            gate_fail "cohesion tests failed"
        fi
    done <<<"$commands"
    rm -f "$tmp"
}

if load_project_settings; then
    [ -z "$PROJECT_SETTINGS_WARNING" ] || warn_skipped "PROJECT SETTINGS: $PROJECT_SETTINGS_WARNING"
    [ -z "$PROJECT_SETTINGS_INVALID" ] || warn_skipped "PROJECT SETTINGS: $PROJECT_SETTINGS_INVALID"
fi

# Cohesion-driven branch (ai-toolkit-style repos): runs ONLY tests mapped to
# files edited in this session via .claude/test-cohesion-map.json (or the
# toolkit default at app/hooks/test-cohesion-map.json).
if [ -f .claude/test-cohesion-map.json ] || \
   { [ -f app/hooks.json ] && [ -d tests ] && [ -f scripts/validate.py ]; }; then
    cohesion_for_session_edits
fi

# Claude no longer has a separate advisory quality-check Stop handler. Reuse
# its PHP dispatch without rerunning the checkers owned by this gate. Keep
# this before the blocking checks so mixed PHP/Dart or PHP/Go projects retain
# their advisory PHP pass even when the other checker fails.
if [ -f composer.json ]; then
    if [ "$(project_setting gates.phpstan.mode warn)" = "block" ]; then
        bash "$(dirname "$0")/quality-check.sh" --php-only --blocking
        case $? in
            1) gate_fail "PHPStan found errors" ;;
            3) warn_skipped "QUALITY GATE SKIPPED: PHPStan did not run." ;;
        esac
    else
        bash "$(dirname "$0")/quality-check.sh" --php-only
    fi
fi

size_gates_for_session_edits

if [ -f pyproject.toml ] || [ -f setup.py ]; then
    # Lint only what the project itself configured. A bare pyproject.toml
    # (build metadata, pytest/mypy tables) says nothing about ruff, and running
    # `ruff check .` under whatever config the machine resolves turns the Stop
    # gate red on findings the project never signed up for (v4.32.0 postmortem:
    # 348 findings in a repo whose ruff rule set lives in a package.json script).
    if [ -f ruff.toml ] || [ -f .ruff.toml ] || grep -qs '^\[tool\.ruff' pyproject.toml; then
        mode=$(project_setting gates.ruff.mode block)
        if [ "$mode" != "off" ] && require_command ruff; then
            run_checked "$mode" "ruff found errors" "head -30" ruff check .
        fi
    fi
    mode=$(project_setting gates.mypy.mode profile)
    if [ "$mode" = "profile" ]; then
        [ "$PROFILE" = "strict" ] && mode="block" || mode="off"
    fi
    if [ -d src ] && [ "$mode" != "off" ]; then
        if require_command mypy; then
            run_checked "$mode" "mypy found type errors" "tail -5" mypy --strict src/
        fi
    fi
elif [ -f package.json ] && [ -f tsconfig.json ]; then
    mode=$(project_setting gates.typescript.mode block)
    if [ "$mode" != "off" ] && require_command npx && require_local_tsc; then
        run_checked "$mode" "TypeScript compilation errors" "tail -10" npx tsc --noEmit
    fi
elif [ -f pubspec.yaml ]; then
    mode=$(project_setting gates.dart.mode block)
    if [ "$mode" != "off" ] && require_command dart; then
        run_checked "$mode" "Dart analysis issues" "tail -10" dart analyze
    fi
elif [ -f go.mod ]; then
    mode=$(project_setting gates.go.mode block)
    if [ "$mode" != "off" ] && require_command go; then
        run_checked "$mode" "Go vet issues" "tail -10" go vet ./...
    fi
fi

# Last, because a failed checker is something the agent can fix. Blocks only on a
# payload that is surely the first attempt to stop. The agent must not edit the
# file, so a block that may repeat (a completed task, no jq, unreadable input, a
# signal of another type) would never end. There the warning above is all.
if [ -n "$PROJECT_SETTINGS_INVALID" ] && is_first_stop; then
    echo "QUALITY GATE FAILED: .ai-toolkit/config.json is invalid. See PROJECT SETTINGS above." >&2
    exit 2
fi

exit 0
