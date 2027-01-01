#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0

setup() {
    tree="$BATS_TEST_TMPDIR/tree"
    mkdir -p "$tree/tests"
    cp "$BATS_TEST_DIRNAME/../setup_suite.bash" "$tree/"
    cp "$BATS_TEST_DIRNAME/setup_suite.bash" "$BATS_TEST_DIRNAME/home-overrides.txt" "$tree/tests/"
    printf '%s\n' '@test "profile lifecycle" {' \
        '    [ "$HOME" = "$BATS_SUITE_TMPDIR/home" ]' \
        '    python3 "$HOME_PROBE" "$HOME"' '}' > "$tree/tests/probe.bats"
}

check_profile_isolation() {
    local inherited="$BATS_TEST_TMPDIR/inherited" probe="$BATS_TEST_DIRNAME/fixtures/home_probe.py"
    local variable keys
    local -a profiles=() variables
    keys=$(python3 "$probe" --prepare "$inherited")
    read -r -a variables <<< "${keys%$'\r'}"
    for variable in "${variables[@]}"; do
        profiles+=("$variable=$inherited/$variable")
    done
    cp -R "$inherited" "$BATS_TEST_TMPDIR/before"

    cd "$tree" || return 1
    run env HOME_PROBE="$probe" "${profiles[@]}" bats --formatter tap "$@"
    diff -r "$BATS_TEST_TMPDIR/before" "$inherited"
    [ "$status" -eq 0 ] || { printf '%s\n' "$output"; return 1; }
    [[ "$output" == *"ok 1 profile lifecycle"* ]]
}

@test "recursive Bats from the root leaves inherited profiles unchanged" {
    check_profile_isolation -r .
}

@test "Bats from tests/ leaves inherited profiles unchanged" {
    check_profile_isolation tests/
}

@test "Bats clears overrides with CRLF and an unterminated last line" {
    python3 - "$tree/tests/home-overrides.txt" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
path.write_bytes(b"\r\n".join(path.read_bytes().splitlines()))
PY
    check_profile_isolation tests/
}

@test "MSYS keeps POSIX HOME and exports a Windows USERPROFILE" {
    source "$tree/tests/setup_suite.bash"
    BATS_SUITE_TMPDIR="$BATS_TEST_TMPDIR/suite with spaces"
    OSTYPE=msys
    cygpath() {
        [[ "$1" == -w && "$2" == "$BATS_SUITE_TMPDIR/home" ]] || return 1
        printf '%s\n' 'C:\suite with spaces\home'
    }
    setup_suite
    [ "$HOME" = "$BATS_SUITE_TMPDIR/home" ]
    [ "$USERPROFILE" = 'C:\suite with spaces\home' ]
}
