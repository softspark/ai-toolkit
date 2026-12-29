#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# quality-check.sh — Multi-language lint check.
#
# Fires on: Stop (advisory) and the git pre-commit fallback (--blocking).
# Skipped when TOOLKIT_HOOK_PROFILE=minimal.
#
# Modes:
#   (default)   Advisory, for the Stop hook. Surfaces the first 15 lines of the
#               checker output and always exits 0: it must not block Claude from
#               returning a response. The checker's status is dropped on purpose.
#   --php-only  PHP pass delegated by quality-gate, advisory unless --blocking is
#               given too. Python/TypeScript come first unless the project sets
#               gates.phpstan.mode to block. Never falls back to Dart/Go.
#   --blocking  Gate, for the git pre-commit hook. Exit codes:
#                 0  the checker ran and passed
#                 1  the checker failed or crashed (its name and exit code are printed)
#                 3  nothing ran: no supported project, tool missing, checker not
#                    configured, or hook disabled. The reason is printed as
#                    "skipped (reason)". A skip is never a pass.
#
# A project's .ai-toolkit/config.json may set the mode of a check: "off" skips it,
# and "warn" lets the commit through after a failure (for PHPStan only "off" does).
#
# Env:
#   AI_TOOLKIT_PHPSTAN_MEMORY  --memory-limit for host PHPStan (default 1G). The
#                              host php.ini default (128M) crashes parallel workers.
#                              Overrides phpstan.memory of the project.

BLOCKING=0
PHP_ONLY=0
for arg in "$@"; do
    case "$arg" in
        --blocking) BLOCKING=1 ;;
        --php-only) PHP_ONLY=1 ;;
    esac
done

if [ "$BLOCKING" -eq 1 ]; then
    # _profile-check.sh ends the shell to skip. Probe it in a subshell so a
    # skipped gate is reported as skipped instead of exiting 0 without a word.
    # shellcheck source=_profile-check.sh
    if [ "$(source "$(dirname "$0")/_profile-check.sh" && echo run)" != "run" ]; then
        echo "[ai-toolkit] quality-check: skipped (TOOLKIT_HOOK_PROFILE=minimal or quality-check listed in AI_TOOLKIT_DISABLED_HOOKS)"
        exit 3
    fi
fi

# shellcheck source=_profile-check.sh
source "$(dirname "$0")/_profile-check.sh"
# shellcheck source=_project-settings.sh
source "$(dirname "$0")/_project-settings.sh"

load_project_settings || true

has_python() { [ -f pyproject.toml ] || [ -f setup.py ]; }
has_typescript() { [ -f package.json ] && [ -f tsconfig.json ]; }

# One checker runs per project, and Python or TypeScript comes before PHP. A
# project that sets PHPStan to "block" asked for it by name, so it runs as well.
is_phpstan_required() {
    [ -f composer.json ] && [ "$(project_setting gates.phpstan.mode warn)" = "block" ]
}

# The gate already owns Python/TypeScript checks. Preserve their precedence
# over PHP, including bare Python projects that did not configure Ruff.
if [ "$PHP_ONLY" -eq 1 ] && { has_python || has_typescript; } && ! is_phpstan_required; then
    exit 0
fi

# PHPStan prints these when a parallel worker dies (memory limit, fatal error).
# Safety net for a crash that still ends with exit 0.
PHPSTAN_CRASH_RE='Child process error|PHPStan process crashed|reached configured PHP memory limit'

say() {
    echo "[ai-toolkit] $*"
}

# First of php-stan / phpstan / stan that the Makefile defines. A repo that names
# its PHPStan target owns the memory limit and, in container setups, the PHP
# binary; the host's php.ini is the wrong authority.
phpstan_make_target() {
    local target
    [ -f Makefile ] || return 1
    for target in php-stan phpstan stan; do
        if grep -q "^${target}:" Makefile; then
            echo "$target"
            return 0
        fi
    done
    return 1
}

# Without a local tsc, npx downloads npm's placeholder package "tsc", which
# exits 1 and reads as a type error (same rule as quality-gate.sh). Searches
# parent directories like npx does.
has_local_tsc() {
    local dir="$PWD"
    while [ ! -x "$dir/node_modules/.bin/tsc" ]; do
        [ -n "$dir" ] || return 1
        dir="${dir%/*}"
    done
}

# Prints the whole file when short, otherwise its head and tail: a crash
# message is at the end of the output as often as at the start.
show_output() {
    local file="$1" total
    total="$(wc -l <"$file" | tr -d ' ')"
    if [ "$total" -le 30 ]; then
        cat "$file"
    else
        head -20 "$file"
        echo "... ($((total - 30)) lines omitted)"
        tail -10 "$file"
    fi
}

checker_failed() {
    [ "$1" = "warn" ] || exit 1
    say "not blocking: this project set the check to warn"
    exit 0
}

# run_checker <setting> <label> <crash-regex|""> <command> [args...]
# Advisory: prints the first 15 lines and returns. Blocking: exits the script
# with 0 (passed), 1 (failed or crashed) or 3 (could not run).
run_checker() {
    local setting="$1" label="$2" crash_re="$3" mode
    shift 3

    mode=$(project_setting "$setting" block)
    # "warn" is PHPStan's default and is about the end of a turn: commits stay blocked.
    [ "$setting:$mode" = "gates.phpstan.mode:warn" ] && mode="block"
    if [ "$mode" = "off" ]; then
        [ "$BLOCKING" -eq 1 ] || return 0
        say "$label: skipped ($setting is off in .ai-toolkit/config.json)"
        exit 3
    fi

    if [ "$BLOCKING" -eq 0 ]; then
        "$@" 2>&1 | head -15
        return 0
    fi

    if ! command -v "$1" >/dev/null 2>&1; then
        say "$label: skipped ($1 not found or not executable)"
        exit 3
    fi

    local out rc
    out="$(mktemp "${TMPDIR:-/tmp}/ai-toolkit-quality-check.XXXXXX")" || {
        say "$label: FAILED (cannot create a temp file)"
        exit 1
    }
    "$@" >"$out" 2>&1
    rc=$?

    if [ "$rc" -ne 0 ]; then
        show_output "$out"
        rm -f "$out"
        say "$label: FAILED (exit $rc)"
        checker_failed "$mode"
    fi
    if [ -n "$crash_re" ] && grep -Eq "$crash_re" "$out"; then
        show_output "$out"
        rm -f "$out"
        say "$label: FAILED (crash reported in the output, although the exit code was 0)"
        checker_failed "$mode"
    fi
    rm -f "$out"
    say "$label: passed"
    exit 0
}

check_python() {
    # Gate only on what the project configured: a bare pyproject.toml says
    # nothing about ruff, and `ruff check .` under whatever config the machine
    # resolves would block commits on findings the project never signed up for
    # (same rule as quality-gate.sh, v4.32.0 postmortem).
    if [ "$BLOCKING" -eq 1 ] && ! { [ -f ruff.toml ] || [ -f .ruff.toml ] || grep -qs '^\[tool\.ruff' pyproject.toml; }; then
        say "ruff: skipped (not configured: no ruff.toml, .ruff.toml or [tool.ruff] in pyproject.toml)"
        exit 3
    fi
    run_checker gates.ruff.mode "ruff" "" ruff check .
}

check_typescript() {
    if ! has_local_tsc; then
        say "tsc: skipped (not installed in this project: no node_modules/.bin/tsc)"
        [ "$BLOCKING" -eq 1 ] && exit 3
        exit 0
    fi
    run_checker gates.typescript.mode "tsc" "" npx tsc --noEmit
}

has_phpstan() { [ -f composer.json ] && { phpstan_make_target >/dev/null || [ -f vendor/bin/phpstan ]; }; }

check_php() {
    local target
    if target="$(phpstan_make_target)"; then
        run_checker gates.phpstan.mode "PHPStan (make $target)" "$PHPSTAN_CRASH_RE" make -s "$target"
    else
        run_checker gates.phpstan.mode "PHPStan" "$PHPSTAN_CRASH_RE" \
            vendor/bin/phpstan analyse "--memory-limit=${AI_TOOLKIT_PHPSTAN_MEMORY:-$(project_setting phpstan.memory 1G)}"
    fi
}

check_main() {
    if has_python; then check_python; else check_typescript; fi
}

# The project's own checker and PHPStan. A failure of either one counts before a
# skip, and a skip of either one before a pass.
check_main_and_php() {
    local main php
    (check_main)
    main=$?
    (check_php)
    php=$?
    case "$main$php" in
        00) exit 0 ;;
        03|30|33) exit 3 ;;
        *) exit 1 ;;
    esac
}

if [ "$BLOCKING" -eq 1 ]; then
    for problem in "$PROJECT_SETTINGS_WRONG_VERSION" "$PROJECT_SETTINGS_INVALID"; do
        [ -z "$problem" ] || say "$problem"
    done
fi

if has_python || has_typescript; then
    if [ "$PHP_ONLY" -eq 1 ]; then
        check_php
    elif is_phpstan_required; then
        check_main_and_php
    else
        check_main
    fi
elif has_phpstan; then
    check_php
elif [ "$PHP_ONLY" -eq 0 ] && [ -f pubspec.yaml ]; then
    run_checker gates.dart.mode "dart analyze" "" dart analyze
elif [ "$PHP_ONLY" -eq 0 ] && [ -f go.mod ]; then
    run_checker gates.go.mode "go vet" "" go vet ./...
fi

if [ "$BLOCKING" -eq 1 ]; then
    say "quality-check: skipped (no supported checker: needs pyproject.toml/setup.py, package.json + tsconfig.json, composer.json + PHPStan, pubspec.yaml or go.mod)"
    exit 3
fi

exit 0
