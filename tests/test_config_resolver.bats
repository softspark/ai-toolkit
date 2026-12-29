#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Tests for config resolver — local path resolution, cache, cycle detection

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"

setup() {
    TEST_DIR="$(mktemp -d)"
    TMP_HOME="$(mktemp -d)"
    export AI_TOOLKIT_HOME="$TMP_HOME/.softspark/ai-toolkit"
    mkdir -p "$AI_TOOLKIT_HOME"
}

teardown() {
    rm -rf "$TEST_DIR" "$TMP_HOME"
}

# ---------------------------------------------------------------------------
# Local path resolution
# ---------------------------------------------------------------------------

@test "resolver: resolves local path extends" {
    mkdir -p "$TEST_DIR/base-config" "$TEST_DIR/project"
    cat > "$TEST_DIR/base-config/ai-toolkit.config.json" << 'EOF'
{
  "name": "@test/base",
  "version": "1.0.0",
  "profile": "strict"
}
EOF
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "extends": "../base-config"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "
import sys, json
data = json.load(sys.stdin)
assert len(data['configs']) == 1
assert data['configs'][0]['name'] == '@test/base'
assert data['configs'][0]['version'] == '1.0.0'
"
}

@test "resolver: local path not found gives error" {
    mkdir -p "$TEST_DIR/project"
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "extends": "../nonexistent"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 1 ]
    [[ "$output" == *"error"* ]]
    [[ "$output" == *"not found"* ]]
}

@test "resolver: missing config file in extends dir gives error" {
    mkdir -p "$TEST_DIR/empty-base" "$TEST_DIR/project"
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "extends": "../empty-base"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 1 ]
    [[ "$output" == *"error"* ]]
    [[ "$output" == *"not found"* ]]
}

# ---------------------------------------------------------------------------
# Chain resolution
# ---------------------------------------------------------------------------

@test "resolver: resolves extends chain (grandparent -> parent -> project)" {
    mkdir -p "$TEST_DIR/grandparent" "$TEST_DIR/parent" "$TEST_DIR/project"

    cat > "$TEST_DIR/grandparent/ai-toolkit.config.json" << 'EOF'
{
  "name": "@test/grandparent",
  "version": "0.1.0",
  "profile": "minimal"
}
EOF
    cat > "$TEST_DIR/parent/ai-toolkit.config.json" << 'EOF'
{
  "name": "@test/parent",
  "version": "1.0.0",
  "extends": "../grandparent",
  "profile": "standard"
}
EOF
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "extends": "../parent"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "
import sys, json
data = json.load(sys.stdin)
assert len(data['configs']) == 2, f'expected 2 configs, got {len(data[\"configs\"])}'
# Deepest ancestor first
assert data['configs'][0]['name'] == '@test/grandparent'
assert data['configs'][1]['name'] == '@test/parent'
"
}

# ---------------------------------------------------------------------------
# Cycle detection
# ---------------------------------------------------------------------------

@test "resolver: detects circular extends" {
    mkdir -p "$TEST_DIR/config-a" "$TEST_DIR/config-b" "$TEST_DIR/project"

    cat > "$TEST_DIR/config-a/ai-toolkit.config.json" << 'EOF'
{
  "name": "@test/config-a",
  "version": "1.0.0",
  "extends": "../config-b"
}
EOF
    cat > "$TEST_DIR/config-b/ai-toolkit.config.json" << 'EOF'
{
  "name": "@test/config-b",
  "version": "1.0.0",
  "extends": "../config-a"
}
EOF
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "extends": "../config-a"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 1 ]
    [[ "$output" == *"Circular"* ]]
}

# ---------------------------------------------------------------------------
# No extends field
# ---------------------------------------------------------------------------

@test "resolver: config without extends returns empty" {
    mkdir -p "$TEST_DIR/project"
    cat > "$TEST_DIR/project/.softspark-toolkit.json" << 'EOF'
{
  "profile": "standard"
}
EOF
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 0 ]
    echo "$output" | python3 -c "
import sys, json
data = json.load(sys.stdin)
assert data['configs'] == []
"
}

@test "resolver: no .softspark-toolkit.json returns error" {
    mkdir -p "$TEST_DIR/project"
    run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
    [ "$status" -eq 1 ]
    [[ "$output" == *"No .softspark-toolkit.json"* ]]
}

# ---------------------------------------------------------------------------
# npm cache: the requested version decides, not whatever was cached first
# ---------------------------------------------------------------------------

cache_npm_version() {
    local dir="$AI_TOOLKIT_HOME/config-cache/@test/base/$1"
    mkdir -p "$dir"
    printf '{"name":"@test/base","version":"%s"}\n' "$1" > "$dir/ai-toolkit.config.json"
}

# An npm that packs version $1 and logs each call; "fail" stands for offline.
stub_npm() {
    mkdir -p "$TEST_DIR/bin" "$TEST_DIR/package"
    cat > "$TEST_DIR/bin/npm" << STUB
#!/usr/bin/env bash
echo "\$*" >> "$TEST_DIR/npm.log"
[ "$1" = "fail" ] && exit 1
printf '{"name":"@test/base","version":"$1"}' > "$TEST_DIR/package/ai-toolkit.config.json"
tar -czf "\$4/test-base-$1.tgz" -C "$TEST_DIR" package
STUB
    chmod +x "$TEST_DIR/bin/npm"
}

resolve_extends_of() {
    mkdir -p "$TEST_DIR/project"
    printf '{"extends":"%s"}\n' "$1" > "$TEST_DIR/project/.softspark-toolkit.json"
    PATH="$TEST_DIR/bin:$PATH" run python3 "$TOOLKIT_DIR/scripts/config_resolver.py" "$TEST_DIR/project"
}

@test "resolver: an exact npm version comes from its own cache directory" {
    cache_npm_version 1.0.0
    cache_npm_version 2.0.0
    stub_npm fail
    resolve_extends_of "@test/base@1.0.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "1.0.0"'* ]]
    [ ! -e "$TEST_DIR/npm.log" ]
}

@test "resolver: another cached version does not stand in for an exact one" {
    cache_npm_version 2.0.0
    stub_npm fail
    resolve_extends_of "@test/base@1.0.0"
    [ "$status" -eq 1 ]
    stub_npm 1.0.0
    resolve_extends_of "@test/base@1.0.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "1.0.0"'* ]]
}

@test "resolver: an npm range asks npm, and offline uses the version it got, by name" {
    cache_npm_version 1.0.0
    stub_npm 2.1.0
    resolve_extends_of "@test/base@^2.0.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "2.1.0"'* ]]
    stub_npm fail
    cache_npm_version 3.0.0
    resolve_extends_of "@test/base@^2.0.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "2.1.0"'* ]]
    [[ "$output" == *"Using cached version 2.1.0"*"offline"* ]]
}

@test "resolver: offline, a range never gets a cached version npm did not choose for it" {
    cache_npm_version 1.0.0
    stub_npm fail
    resolve_extends_of "@test/base@^2.0.0"
    [ "$status" -eq 1 ]
    [[ "$output" == *"No cached version"* ]]
    # Resolved for one range only, so it says nothing about another one.
    stub_npm 2.1.0
    resolve_extends_of "@test/base@^2.0.0"
    [ "$status" -eq 0 ]
    stub_npm fail
    resolve_extends_of "@test/base@^3.0.0"
    [ "$status" -eq 1 ]
    # A damaged record counts as none.
    echo '[' > "$AI_TOOLKIT_HOME/config-cache/@test/base/resolved.json"
    resolve_extends_of "@test/base@^2.0.0"
    [ "$status" -eq 1 ]
    [[ "$output" != *Traceback* ]]
}

@test "resolver: v1.0.0 is the exact version 1.0.0" {
    cache_npm_version 1.0.0
    cache_npm_version 2.0.0
    stub_npm fail
    resolve_extends_of "@test/base@v1.0.0"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "1.0.0"'* ]]
    [ ! -e "$TEST_DIR/npm.log" ]
}

@test "resolver: without a version the newest cached one wins by number" {
    cache_npm_version 9.0.0
    cache_npm_version 10.0.0
    stub_npm fail
    resolve_extends_of "@test/base"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "10.0.0"'* ]]
}

@test "resolver: without a version the newest cached prerelease wins by number" {
    cache_npm_version 1.0.0-beta.9
    cache_npm_version 1.0.0-beta.10
    stub_npm fail
    resolve_extends_of "@test/base"
    [ "$status" -eq 0 ]
    [[ "$output" == *'"version": "1.0.0-beta.10"'* ]]
}

# ---------------------------------------------------------------------------
# git cache: replaced only by a complete clone with a usable config
# ---------------------------------------------------------------------------

# A git whose clone writes a config with version $1; "fail" leaves half a clone,
# "empty" a repository without the config, "broken" an unreadable config.
stub_git() {
    mkdir -p "$TEST_DIR/bin"
    cat > "$TEST_DIR/bin/git" << STUB
#!/usr/bin/env bash
target="\${@: -1}"
mkdir -p "\$target/.git"
case "$1" in
    fail) echo "could not resolve host" >&2; exit 128 ;;
    empty) ;;
    broken) echo '{' > "\$target/ai-toolkit.config.json" ;;
    *) printf '{"name":"@test/base","version":"$1"}' > "\$target/ai-toolkit.config.json" ;;
esac
STUB
    chmod +x "$TEST_DIR/bin/git"
}

refresh_git_base() {
    PATH="$TEST_DIR/bin:$PATH" run python3 -c '
import sys
sys.path.insert(0, sys.argv[1])
import config_resolver as resolver
try:
    result = resolver.resolve_extends("git+https://example.com/base.git", sys.argv[2], refresh=True)
except resolver.ConfigResolverError as error:
    sys.exit(f"error: {error}")
print([config.version for config in result.configs], result.warnings)
' "$TOOLKIT_DIR/scripts" "$TEST_DIR"
}

@test "resolver: refreshing a git base replaces the cached clone" {
    stub_git 1.0.0
    refresh_git_base
    [[ "$output" == *"['1.0.0'] []"* ]]
    stub_git 2.0.0
    refresh_git_base
    [ "$status" -eq 0 ]
    [[ "$output" == *"['2.0.0'] []"* ]]
    [ "$(ls -A "$AI_TOOLKIT_HOME/config-cache/git" | wc -l)" -eq 1 ]
}

@test "resolver: a failed refresh keeps the cached git base and uses it" {
    stub_git 1.0.0
    refresh_git_base
    stub_git fail
    refresh_git_base
    [ "$status" -eq 0 ]
    [[ "$output" == *"['1.0.0']"*"Using cached version 1.0.0"* ]]
    [ "$(ls -A "$AI_TOOLKIT_HOME/config-cache/git" | wc -l)" -eq 1 ]
}

@test "resolver: a clone without a usable config is an error and keeps the cached one" {
    local kind
    stub_git 1.0.0
    refresh_git_base
    for kind in empty broken; do
        stub_git "$kind"
        refresh_git_base
        [ "$status" -eq 1 ]
        [[ "$output" == *"error: "* && "$output" != *Traceback* ]]
        grep -q '"1.0.0"' "$AI_TOOLKIT_HOME"/config-cache/git/*/ai-toolkit.config.json
    done
}
