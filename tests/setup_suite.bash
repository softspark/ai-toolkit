# SPDX-License-Identifier: Apache-2.0
# Bats runs this before loading test files. Individual tests can set their own profiles.
setup_suite() {
    local variable
    while IFS= read -r variable || [[ -n "$variable" ]]; do
        variable=${variable%$'\r'}
        [[ "$variable" =~ ^[A-Z_][A-Z0-9_]*$ ]] || return 1
        unset "$variable"
    done < "$(dirname "${BASH_SOURCE[0]}")/home-overrides.txt"
    export HOME="$BATS_SUITE_TMPDIR/home"
    mkdir -p "$HOME"
    case "$OSTYPE" in
        msys*|cygwin*) USERPROFILE=$(cygpath -w "$HOME") || return 1 ;;
        *) USERPROFILE="$HOME" ;;
    esac
    export USERPROFILE
}
