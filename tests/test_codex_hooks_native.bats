#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Native Codex hooks generator contract and safety tests.

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"

setup() {
    TEST_ROOT="$(mktemp -d)"
}

teardown() {
    rm -rf "$TEST_ROOT"
}

file_mode() {
    python3 - "$1" <<'PY'
import stat
import sys
from pathlib import Path

print(format(stat.S_IMODE(Path(sys.argv[1]).stat().st_mode), "o"))
PY
}

@test "codex-hooks-native: SubagentStop returns supported JSON" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null
    git init -q "$TEST_ROOT"
    run python3 - "$TEST_ROOT" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1])
hook = json.loads((project / ".codex/hooks.json").read_text())["hooks"]["SubagentStop"][0]["hooks"][0]
result = subprocess.run(hook["command"], shell=True, cwd=project,
                        input=json.dumps({"agent_type": "reviewer"}),
                        env={**os.environ, "TOOLKIT_HOOK_PROFILE": "standard"},
                        text=True, capture_output=True, check=True)
output = json.loads(result.stdout)
assert "reviewer" in output["systemMessage"], output
assert "decision" not in output, output
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: duplicate layers execute identical advisory hooks once per invocation" {
    run python3 "$TOOLKIT_DIR/tests/fixtures/codex_hook_dedup_cases.py" "$TEST_ROOT" "$TOOLKIT_DIR"
    echo "$output"  # bats shows it only when the test fails
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: the unmodified pairing helper keeps one reminder under contention" {
    run python3 "$TOOLKIT_DIR/tests/fixtures/codex_hook_contention_cases.py" "$TEST_ROOT" "$TOOLKIT_DIR"
    echo "$output"  # bats shows it only when the test fails
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: refresh preserves user model request diagnostics" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import json
import sys
from pathlib import Path

toolkit, root = map(Path, sys.argv[1:])
sys.path.insert(0, str(toolkit / "scripts"))
from generate_codex_hooks import generate

for global_scope in (False, True):
    target = root / ("global" if global_scope else "project")
    config = target if global_scope else target / ".codex"
    config.mkdir(parents=True)
    path = config / "hooks.json"
    user_hooks = {
        "PreModelRequest": [{"hooks": [{"type": "command", "command": "echo diagnostic"}]}],
        "PostModelRequest": [{"hooks": [{"type": "mcp_tool", "server": "audit",
                                          "tool": "record", "input": {"turn": "${turn_id}"}}]}],
    }
    path.write_text(json.dumps({"hooks": user_hooks}))
    for _ in range(2):
        generate(target, global_install=global_scope, codex_home=target if global_scope else None)
        actual = json.loads(path.read_text())["hooks"]
        assert {event: actual[event] for event in user_hooks} == user_hooks
        assert "Stop" in actual
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: project hooks are self-contained and schema-valid" {
    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT"
    [ "$status" -eq 0 ]
    [[ "$output" == *"/hooks"* ]]
    [[ "$output" == *"trust"* ]]
    [ -f "$TEST_ROOT/.codex/hooks.json" ]
    [ -x "$TEST_ROOT/.codex/hooks/guard-destructive.sh" ]
    [ -f "$TEST_ROOT/.codex/hooks/_hook-io.sh" ]

    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT/.codex/hooks.json" <<'PY'
import json
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
sys.path.insert(0, str(toolkit / "scripts"))
from generate_codex_hooks import SUPPORTED_EVENTS

supported = {
    "PreToolUse", "PostToolUse", "PermissionRequest", "PreCompact",
    "PostCompact", "SessionStart", "UserPromptSubmit", "SubagentStart",
    "SubagentStop", "Stop", "SessionEnd", "Interrupt", "PreModelRequest", "PostModelRequest",
}
assert SUPPORTED_EVENTS == supported, SUPPORTED_EVENTS
data = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
assert set(data) == {"hooks"}
assert set(data["hooks"]) <= supported
assert "PostCompact" not in data["hooks"]
for event, groups in data["hooks"].items():
    for group in groups:
        assert set(group) in ({"hooks"}, {"matcher", "hooks"}), (event, group)
        if event in {"PreToolUse", "PermissionRequest"}:
            assert group.get("matcher") == "Bash", (event, group)
        if event in {"UserPromptSubmit", "Stop"}:
            assert "matcher" not in group, (event, group)
        for handler in group["hooks"]:
            command = handler["command"]
            fail_closed = event == "PreToolUse" and (
                "/guard-destructive.sh" in command or "/guard-path.sh" in command
            )
            expected = {"type", "command"}
            if event == "SessionEnd":
                expected.add("timeout")
            if fail_closed:
                expected.add("onFailure")
                assert handler["onFailure"] == "block", handler
            assert set(handler) == expected, handler
            assert handler["type"] == "command"
            assert "AI_TOOLKIT_HOOK_OWNER=ai-toolkit" in command
            assert "$(git rev-parse --show-toplevel" in command
            assert "/.codex/hooks/" in command
            assert ".softspark/ai-toolkit/hooks" not in command
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: generates advisory SessionEnd with the documented timeout ceiling" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null

    run python3 - "$TEST_ROOT/.codex/hooks.json" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
groups = data["hooks"]["SessionEnd"]
assert len(groups) == 1, groups
assert "matcher" not in groups[0], groups[0]
handler = groups[0]["hooks"][0]
assert handler["type"] == "command", handler
assert handler["timeout"] == 3, handler
assert handler["command"].endswith('/session-end.sh"'), handler
PY
    [ "$status" -eq 0 ]
    [ -x "$TEST_ROOT/.codex/hooks/session-end.sh" ]
}

@test "codex-hooks-native: SessionEnd writes a Codex handoff without steering output" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null
    git init -q "$TEST_ROOT"

    run python3 - "$TEST_ROOT" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1]).resolve()
home = project / "test-home"
home.mkdir()
data = json.loads((project / ".codex/hooks.json").read_text(encoding="utf-8"))
handler = data["hooks"]["SessionEnd"][0]["hooks"][0]
assert handler["command"].endswith('/session-end.sh"'), handler

result = subprocess.run(
    handler["command"],
    shell=True,
    cwd=project,
    input=json.dumps({
        "session_id": "codex-session-end",
        "cwd": str(project),
        "hook_event_name": "SessionEnd",
        "reason": "other",
    }),
    text=True,
    capture_output=True,
    env={**os.environ, "HOME": str(home)},
    timeout=15,
)
assert result.returncode == 0, result
assert result.stdout == "", result.stdout
session_key = str(project).replace("/", "-")
handoff = home / ".softspark/ai-toolkit/sessions" / session_key / "session-end.md"
content = handoff.read_text(encoding="utf-8")
assert "AGENTS.md" in content, content
assert "CLAUDE.md" not in content, content
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: global hooks use stable Codex home assets" {
    run env HOME="$TEST_ROOT" python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
from generate_codex_hooks import generate

generate(target, global_install=True)
PY
    [ "$status" -eq 0 ]
    [[ "$output" == *"/hooks"* ]]
    [ -x "$TEST_ROOT/.codex/ai-toolkit-hooks/guard-destructive.sh" ]
    [ ! -e "$TEST_ROOT/.codex/hooks/guard-destructive.sh" ]
    grep -q '\${CODEX_HOME:-\$HOME/.codex}/ai-toolkit-hooks/' \
        "$TEST_ROOT/.codex/hooks.json"
    ! grep -q 'git rev-parse' "$TEST_ROOT/.codex/hooks.json"
}

@test "codex-hooks-native: merge preserves user handlers and replaces managed legacy entries" {
    mkdir -p "$TEST_ROOT/.codex/hooks"
    cat > "$TEST_ROOT/.codex/hooks.json" <<'JSON'
{
  "description": "User lifecycle hooks",
  "hooks": {
    "PreToolUse": [
      {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo user-pre", "additionalContextLimit": 0}]},
      {"matcher": "Bash", "hooks": [{"type": "command", "command": "AI_TOOLKIT_HOOK_QUIET=1 \"$HOME/.softspark/ai-toolkit/hooks/guard-destructive.sh\""}]}
    ],
    "Stop": [
      {"hooks": [{"type": "command", "command": "echo user-stop"}]}
    ]
  }
}
JSON
    printf '%s\n' '#!/usr/bin/env bash' '# ai-toolkit-managed: codex-hook-script' \
        'exit 0' > "$TEST_ROOT/.codex/hooks/retired-managed.sh"
    printf '%s\n' '#!/usr/bin/env bash' 'echo user' \
        > "$TEST_ROOT/.codex/hooks/user-owned.sh"

    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT"
    [ "$status" -eq 0 ]
    run python3 -c "import json; assert json.load(open('$TEST_ROOT/.codex/hooks.json'))['description'] == 'User lifecycle hooks'"
    [ "$status" -eq 0 ]
    run python3 -c "import json; data=json.load(open('$TEST_ROOT/.codex/hooks.json')); assert data['hooks']['PreToolUse'][0]['hooks'][0]['additionalContextLimit'] == 0"
    [ "$status" -eq 0 ]
    grep -q 'echo user-pre' "$TEST_ROOT/.codex/hooks.json"
    grep -q 'echo user-stop' "$TEST_ROOT/.codex/hooks.json"
    ! grep -q '.softspark/ai-toolkit/hooks' "$TEST_ROOT/.codex/hooks.json"
    [ ! -e "$TEST_ROOT/.codex/hooks/retired-managed.sh" ]
    [ -f "$TEST_ROOT/.codex/hooks/user-owned.sh" ]

    find "$TEST_ROOT/.codex" -type f -exec shasum {} \; | sort > "$TEST_ROOT/first.sha"
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null
    find "$TEST_ROOT/.codex" -type f ! -name 'first.sha' -exec shasum {} \; | sort \
        > "$TEST_ROOT/second.sha"
    cmp "$TEST_ROOT/first.sha" "$TEST_ROOT/second.sha"
}

@test "codex-hooks-native: user script collisions fail without overwrite" {
    mkdir -p "$TEST_ROOT/.codex/hooks"
    printf '%s\n' '#!/usr/bin/env bash' 'echo user guard' \
        > "$TEST_ROOT/.codex/hooks/guard-destructive.sh"
    cp "$TEST_ROOT/.codex/hooks/guard-destructive.sh" "$TEST_ROOT/user-guard.before"

    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT"
    [ "$status" -ne 0 ]
    cmp "$TEST_ROOT/user-guard.before" "$TEST_ROOT/.codex/hooks/guard-destructive.sh"
    [ ! -e "$TEST_ROOT/.codex/hooks.json" ]
}

@test "codex-hooks-native: symlinked roots and files never write externally" {
    external="$TEST_ROOT/external"
    mkdir -p "$external"
    printf '%s\n' 'external sentinel' > "$external/sentinel.txt"
    shasum "$external/sentinel.txt" > "$TEST_ROOT/external.before"

    target="$TEST_ROOT/target"
    mkdir -p "$target"
    ln -s "$external" "$target/.codex"
    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$target"
    [ "$status" -ne 0 ]
    shasum "$external/sentinel.txt" > "$TEST_ROOT/external.after"
    cmp "$TEST_ROOT/external.before" "$TEST_ROOT/external.after"
    [ ! -e "$external/hooks.json" ]

    file_target="$TEST_ROOT/file-target"
    mkdir -p "$file_target/.codex"
    ln -s "$external/sentinel.txt" "$file_target/.codex/hooks.json"
    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$file_target"
    [ "$status" -ne 0 ]
    grep -q 'external sentinel' "$external/sentinel.txt"
}

@test "codex-hooks-native: failed atomic replacement preserves prior artifacts" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null

    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import generate_codex_hooks as module

hooks_json = target / ".codex" / "hooks.json"
guard = target / ".codex" / "hooks" / "guard-destructive.sh"
before = {
    path.relative_to(target): path.read_bytes()
    for path in (target / ".codex").rglob("*")
    if path.is_file()
}
real_replace = os.replace
calls = 0

def fail_after_two_replacements(source, destination, **kwargs):
    global calls
    calls += 1
    if calls == 3:
        raise OSError("injected late hooks replace failure")
    return real_replace(source, destination, **kwargs)

with mock.patch("os.replace", side_effect=fail_after_two_replacements):
    try:
        module.generate(target)
    except OSError as error:
        assert "injected late hooks replace failure" in str(error)
    else:
        raise AssertionError("expected replacement failure")

after = {
    path.relative_to(target): path.read_bytes()
    for path in (target / ".codex").rglob("*")
    if path.is_file() and not path.name.endswith(".tmp")
}
assert after == before, (before.keys(), after.keys())
assert not list((target / ".codex").rglob("*.tmp"))
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: public writer pins parent across ancestor swap and rollback" {
    local target="$TEST_ROOT/target"
    local external="$TEST_ROOT/external"
    mkdir -p "$target/.codex" "$external"
    cat > "$target/.codex/hooks.json" <<'JSON'
{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo original"}]}]}}
JSON
    printf '%s\n' 'external hooks sentinel' > "$external/hooks.json"
    printf '%s\n' 'external sibling sentinel' > "$external/sibling.txt"

    run python3 - "$TOOLKIT_DIR" "$target" "$external" <<'PY'
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
external = Path(sys.argv[3])
sys.path.insert(0, str(toolkit / "scripts"))
import generate_codex_hooks as module

codex_dir = target / ".codex"
real_codex_dir = target / ".codex-real"
hooks_path = codex_dir / "hooks.json"
original = hooks_path.read_bytes()
external_before = {
    path.name: path.read_bytes() for path in external.iterdir() if path.is_file()
}
replacement = {
    "hooks": {
        "Stop": [
            {"hooks": [{"type": "command", "command": "echo replacement"}]}
        ]
    }
}
real_replace = os.replace
swapped = False

def swap_then_fail(source, destination, **kwargs):
    global swapped
    if not swapped:
        swapped = True
        real_replace(codex_dir, real_codex_dir)
        os.symlink(external, codex_dir)
        real_replace(source, destination, **kwargs)
        raise OSError("injected ancestor swap failure")
    return real_replace(source, destination, **kwargs)

with mock.patch("os.replace", side_effect=swap_then_fail):
    try:
        module.write_hooks_json(hooks_path, replacement)
    except OSError as error:
        assert "ancestor swap failure" in str(error)
    else:
        raise AssertionError("expected ancestor swap failure")

assert codex_dir.is_symlink()
assert (real_codex_dir / "hooks.json").read_bytes() == original
assert {
    path.name: path.read_bytes() for path in external.iterdir() if path.is_file()
} == external_before
assert not list(real_codex_dir.rglob("*.tmp"))
assert not list(external.rglob("*.tmp"))
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: preserves existing mode and creates secure config with executable assets" {
    local existing="$TEST_ROOT/existing"
    local fresh="$TEST_ROOT/fresh"
    mkdir -p "$existing/.codex" "$fresh"
    cat > "$existing/.codex/hooks.json" <<'JSON'
{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo user"}]}]}}
JSON
    chmod 0600 "$existing/.codex/hooks.json"

    run bash -c "umask 077; python3 '$TOOLKIT_DIR/scripts/generate_codex_hooks.py' '$existing' >/dev/null"
    [ "$status" -eq 0 ]
    [ "$(file_mode "$existing/.codex/hooks.json")" = "600" ]

    run bash -c "umask 077; python3 '$TOOLKIT_DIR/scripts/generate_codex_hooks.py' '$fresh' >/dev/null"
    [ "$status" -eq 0 ]
    [ "$(file_mode "$fresh/.codex/hooks.json")" = "600" ]
    [ "$(file_mode "$fresh/.codex/hooks/guard-destructive.sh")" = "755" ]
}

@test "codex-hooks-native: root traversal pins every intermediate ancestor" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import json
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
root = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import generate_codex_hooks as module

stable = root / "stable"
real_stable = root / "stable-real"
external = root / "external"
relative = Path("inner/project/.codex")
real_codex = stable / relative
external_codex = external / relative
real_codex.mkdir(parents=True)
external_codex.mkdir(parents=True)
hooks_path = real_codex / "hooks.json"
external_hooks = external_codex / "hooks.json"
hooks_path.write_text('{"hooks":{}}\n', encoding="utf-8")
external_hooks.write_text("external sentinel\n", encoding="utf-8")
external_before = external_hooks.read_bytes()
document = {
    "hooks": {
        "Stop": [{"hooks": [{"type": "command", "command": "echo pinned"}]}]
    }
}
trusted_root = real_codex
real_open = os.open
swapped = False

def swap_during_root_traversal(path, flags, mode=0o777, *, dir_fd=None):
    global swapped
    raw = os.fspath(path)
    old_absolute_open = os.path.abspath(raw) == os.path.abspath(trusted_root)
    new_component_open = raw == "inner" and dir_fd is not None
    if not swapped and (old_absolute_open or new_component_open):
        swapped = True
        os.replace(stable, real_stable)
        os.symlink(external, stable)
    if dir_fd is None:
        return real_open(path, flags, mode)
    return real_open(path, flags, mode, dir_fd=dir_fd)

with mock.patch("os.open", side_effect=swap_during_root_traversal):
    module.write_hooks_json(
        hooks_path,
        document,
        trusted_root=trusted_root,
    )

assert stable.is_symlink()
updated = json.loads((real_stable / relative / "hooks.json").read_text())
assert updated == document
assert external_hooks.read_bytes() == external_before
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: one trusted-root pin is reused for every destination" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
root = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
from secure_fs import SecureDestination, SecureTransaction, run_secure_transaction

stable = root / "stable"
real_stable = root / "stable-real"
external = root / "external"
relative = Path("inner/project/.codex")
trusted_root = stable / relative
external_root = external / relative
trusted_root.mkdir(parents=True)
external_root.mkdir(parents=True)
(external_root / "first.json").write_text("external first\n", encoding="utf-8")
(external_root / "second.json").write_text("external second\n", encoding="utf-8")
external_before = {
    path.name: path.read_bytes() for path in external_root.iterdir()
}
first = SecureDestination(trusted_root / "first.json", trusted_root, "first")
second = SecureDestination(trusted_root / "second.json", trusted_root, "second")
real_prepare = SecureTransaction._prepare
prepared = 0

def swap_after_first_prepare(self, destination):
    global prepared
    result = real_prepare(self, destination)
    prepared += 1
    if prepared == 1:
        os.replace(stable, real_stable)
        os.symlink(external, stable)
    return result

def write_both(transaction):
    transaction.atomic_write(first, b"pinned first\n")
    transaction.atomic_write(second, b"pinned second\n")

with mock.patch.object(
    SecureTransaction,
    "_prepare",
    autospec=True,
    side_effect=swap_after_first_prepare,
):
    run_secure_transaction([first, second], write_both)

assert stable.is_symlink()
real_root = real_stable / relative
assert (real_root / "first.json").read_bytes() == b"pinned first\n"
assert (real_root / "second.json").read_bytes() == b"pinned second\n"
assert {
    path.name: path.read_bytes() for path in external_root.iterdir()
} == external_before
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: merges bytes changed immediately before transaction" {
    mkdir -p "$TEST_ROOT/.codex"
    printf '%s\n' '{"hooks":{}}' > "$TEST_ROOT/.codex/hooks.json"

    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import json
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import generate_codex_hooks as module

hooks_path = target / ".codex/hooks.json"
concurrent = {
    "hooks": {
        "Stop": [
            {"hooks": [{"type": "command", "command": "echo concurrent-user"}]}
        ]
    }
}
real_run = module.run_secure_transaction
changed = False

def change_then_start(destinations, mutation):
    global changed
    if not changed:
        changed = True
        hooks_path.write_text(json.dumps(concurrent) + "\n", encoding="utf-8")
    return real_run(destinations, mutation)

with mock.patch.object(
    module,
    "run_secure_transaction",
    side_effect=change_then_start,
):
    module.generate(target)

data = json.loads(hooks_path.read_text(encoding="utf-8"))
commands = [
    handler["command"]
    for group in data["hooks"]["Stop"]
    for handler in group["hooks"]
]
assert "echo concurrent-user" in commands, commands
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: stale cleanup failure rolls back the whole upgrade" {
    mkdir -p "$TEST_ROOT/.codex/hooks"
    printf '%s\n' '{"hooks":{}}' > "$TEST_ROOT/.codex/hooks.json"
    printf '%s\n' '#!/usr/bin/env bash' '# ai-toolkit-managed: codex-hook-script' \
        'echo old expected' > "$TEST_ROOT/.codex/hooks/guard-destructive.sh"
    printf '%s\n' '#!/usr/bin/env bash' '# ai-toolkit-managed: codex-hook-script' \
        'echo retired' > "$TEST_ROOT/.codex/hooks/retired-managed.sh"

    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
import generate_codex_hooks as module
from secure_fs import SecureTransaction

before = {
    path.relative_to(target): path.read_bytes()
    for path in (target / ".codex").rglob("*")
    if path.is_file()
}
real_unlink = SecureTransaction.unlink

def fail_stale_cleanup(self, destination):
    if destination.path.name == "retired-managed.sh":
        raise OSError("injected stale cleanup failure")
    return real_unlink(self, destination)

with mock.patch.object(
    SecureTransaction,
    "unlink",
    autospec=True,
    side_effect=fail_stale_cleanup,
):
    try:
        module.generate(target)
    except OSError as error:
        assert "stale cleanup failure" in str(error)
    else:
        raise AssertionError("expected stale cleanup failure")

after = {
    path.relative_to(target): path.read_bytes()
    for path in (target / ".codex").rglob("*")
    if path.is_file()
}
assert after == before, (before.keys(), after.keys())
assert not list((target / ".codex").rglob("*.tmp"))
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: temporary cleanup never masks primary write failure" {
    mkdir -p "$TEST_ROOT/.codex"
    printf '%s\n' '{"hooks":{}}' > "$TEST_ROOT/.codex/hooks.json"

    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
target = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
from secure_fs import SecureDestination, SecureTransaction

path = target / ".codex/hooks.json"
destination = SecureDestination(path, target, "test hooks")
transaction = SecureTransaction([destination])
transaction.materialize_parents()

def primary_failure(*_args, **_kwargs):
    raise OSError("primary replace failure")

def cleanup_failure(*_args, **_kwargs):
    raise OSError("secondary cleanup failure")

try:
    with mock.patch("os.replace", side_effect=primary_failure), mock.patch(
        "os.unlink", side_effect=cleanup_failure
    ):
        try:
            transaction.atomic_write(destination, b'{"hooks":{}}\n')
        except OSError as error:
            assert "primary replace failure" in str(error), error
        else:
            raise AssertionError("expected primary failure")
finally:
    transaction.close()
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: directory create and rollback removal fsync their parents" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import os
import sys
from pathlib import Path
from unittest import mock

toolkit = Path(sys.argv[1])
root = Path(sys.argv[2])
sys.path.insert(0, str(toolkit / "scripts"))
from secure_fs import SecureDestination, run_secure_transaction

destination = SecureDestination(root / "one/two/hooks.json", root, "test hooks")
real_mkdir = os.mkdir
real_rmdir = os.rmdir
real_fsync = os.fsync
events = []

def record_mkdir(path, mode=0o777, *, dir_fd=None):
    result = real_mkdir(path, mode=mode, dir_fd=dir_fd)
    events.append(("mkdir", dir_fd, os.fspath(path)))
    return result

def record_rmdir(path, *, dir_fd=None):
    result = real_rmdir(path, dir_fd=dir_fd)
    events.append(("rmdir", dir_fd, os.fspath(path)))
    return result

def record_fsync(fd):
    events.append(("fsync", fd, ""))
    return real_fsync(fd)

def fail_after_materialize(_transaction):
    raise OSError("force rollback")

with mock.patch("os.mkdir", side_effect=record_mkdir), mock.patch(
    "os.rmdir", side_effect=record_rmdir
), mock.patch("os.fsync", side_effect=record_fsync):
    try:
        run_secure_transaction([destination], fail_after_materialize)
    except OSError as error:
        assert "force rollback" in str(error)
    else:
        raise AssertionError("expected rollback")

for index, event in enumerate(events):
    if event[0] in {"mkdir", "rmdir"}:
        assert events[index + 1][:2] == ("fsync", event[1]), events
assert not (root / "one").exists()
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: context adapters reference Codex instruction surfaces" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null

    session="$TEST_ROOT/.codex/hooks/codex-session-start.sh"
    compact="$TEST_ROOT/.codex/hooks/codex-pre-compact.sh"
    health="$TEST_ROOT/.codex/hooks/codex-mcp-health.sh"
    [ -x "$session" ]
    [ -x "$compact" ]
    [ -x "$health" ]
    grep -q 'AGENTS.md' "$session"
    grep -q 'AGENTS.md' "$compact"
    ! grep -q 'CLAUDE.md' "$session"
    ! grep -q 'CLAUDE.md' "$compact"
    grep -q 'mcp_servers' "$health"
    ! grep -q '\.claude/settings' "$health"
}

@test "codex-hooks-native: representative Codex payloads execute from nested cwd" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null

    run python3 - "$TEST_ROOT" <<'PY'
import json
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1])
subprocess.run(["git", "init", "-q", str(project)], check=True)
nested = project / "nested" / "cwd"
nested.mkdir(parents=True)
data = json.loads((project / ".codex" / "hooks.json").read_text())

def command(event, suffix):
    for group in data["hooks"][event]:
        for handler in group["hooks"]:
            if handler["command"].endswith(f'/{suffix}"'):
                return handler["command"]
    raise AssertionError((event, suffix))

dangerous = json.dumps({
    "session_id": "codex-test",
    "cwd": str(nested),
    "hook_event_name": "PreToolUse",
    "tool_name": "Bash",
    "tool_input": {"command": "rm -rf /tmp/forbidden"},
})
blocked = subprocess.run(
    command("PreToolUse", "guard-destructive.sh"),
    shell=True,
    cwd=nested,
    input=dangerous,
    text=True,
    capture_output=True,
)
assert blocked.returncode == 2, blocked
assert "destructive" in blocked.stderr.lower(), blocked.stderr

quality = json.dumps({
    "session_id": "codex-test",
    "cwd": str(nested),
    "hook_event_name": "PreToolUse",
    "tool_name": "Bash",
    "tool_input": {"command": "git commit -m 'bad'"},
})
advisory = subprocess.run(
    command("PreToolUse", "commit-quality.sh"),
    shell=True,
    cwd=nested,
    input=quality,
    text=True,
    capture_output=True,
)
assert advisory.returncode == 0, advisory
assert "Commit quality advisory" in advisory.stdout, advisory.stdout

stop = subprocess.run(
    command("Stop", "quality-check.sh"),
    shell=True,
    cwd=nested,
    input=json.dumps({"hook_event_name": "Stop", "cwd": str(nested)}),
    text=True,
    capture_output=True,
)
assert stop.returncode == 0, stop
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: invalid existing handler schema is rejected unchanged" {
    mkdir -p "$TEST_ROOT/.codex"
    cat > "$TEST_ROOT/.codex/hooks.json" <<'JSON'
{"hooks":{"Stop":[{"hooks":[{"type":"command","command":"echo user","unknown":true}]}]}}
JSON
    cp "$TEST_ROOT/.codex/hooks.json" "$TEST_ROOT/hooks.before"

    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT"
    [ "$status" -ne 0 ]
    cmp "$TEST_ROOT/hooks.before" "$TEST_ROOT/.codex/hooks.json"
    [ ! -e "$TEST_ROOT/.codex/hooks" ]
}

@test "codex-hooks-native: global CLI honors an existing custom CODEX_HOME" {
    custom_home="$TEST_ROOT/custom-codex-home"
    mkdir -p "$custom_home"

    run env HOME="$TEST_ROOT" CODEX_HOME="$custom_home" \
        python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" --global
    [ "$status" -eq 0 ]
    [ -f "$custom_home/hooks.json" ]
    [ -x "$custom_home/ai-toolkit-hooks/guard-destructive.sh" ]
    [ ! -e "$TEST_ROOT/.codex/hooks.json" ]
    grep -q '\${CODEX_HOME:-\$HOME/.codex}/ai-toolkit-hooks/' \
        "$custom_home/hooks.json"
}

@test "codex-hooks-native: legacy plugin ownership migrates without losing its handler" {
    mkdir -p "$TEST_ROOT/.codex"
    cat > "$TEST_ROOT/.codex/hooks.json" <<'JSON'
{
  "hooks": {
    "Stop": [
      {
        "_source": "ai-toolkit-plugin-memory-pack",
        "hooks": [
          {
            "type": "command",
            "command": "\"$HOME/.softspark/ai-toolkit/hooks/plugin-memory-pack-session-summary.sh\""
          }
        ]
      }
    ]
  }
}
JSON

    run python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT"
    [ "$status" -eq 0 ]

    run python3 - "$TEST_ROOT/.codex/hooks.json" <<'PY'
import json
import sys
from pathlib import Path

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert "_source" not in json.dumps(data)
commands = [
    handler["command"]
    for groups in data["hooks"].values()
    for group in groups
    for handler in group["hooks"]
]
legacy = [
    command
    for command in commands
    if "AI_TOOLKIT_HOOK_OWNER=ai-toolkit-plugin-memory-pack" in command
]
assert len(legacy) == 1, commands
assert ".softspark/ai-toolkit/hooks/plugin-memory-pack-session-summary.sh" in legacy[0]
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: generation preserves MCP handlers, wildcard matchers, and Interrupt hooks" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from generate_codex_hooks import generate

project = Path(sys.argv[2])
hooks_path = project / ".codex/hooks.json"
hooks_path.parent.mkdir()
mcp_group = {"matcher": "*", "hooks": [{
    "type": "mcp_tool", "server": "scanner", "tool": "scan_patch",
    "input": {"patch": "${tool_input.command}", "nested": [True, {"count": 3}]},
    "timeout": 30, "statusMessage": "Scanning edited files",
}]}
interrupt_group = {"hooks": [{
    "type": "command", "command": "echo '{}'", "timeout": 3, "async": True,
}]}
required_group = {"matcher": "Bash", "hooks": [
    {"type": "command", "command": "./policy-check", "onFailure": "block"},
    {"type": "mcp_tool", "server": "scanner", "tool": "scan", "onFailure": "continue",
     "additionalContextLimit": 4000},
]}
original = {"hooks": {
    "PostToolUse": [mcp_group],
    "Interrupt": [interrupt_group],
    "PreToolUse": [required_group],
}}
hooks_path.write_text(json.dumps(original), encoding="utf-8")
generate(project)
generated = json.loads(hooks_path.read_text(encoding="utf-8"))
assert generated["hooks"]["PostToolUse"][0] == mcp_group
assert generated["hooks"]["Interrupt"] == [interrupt_group]
assert generated["hooks"]["PreToolUse"][0] == required_group
generate(project)
assert json.loads(hooks_path.read_text(encoding="utf-8")) == generated
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: preserves ignored string matchers without compiling them" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from generate_codex_hooks import generate

project = Path(sys.argv[2])
hooks_path = project / ".codex/hooks.json"
hooks_path.parent.mkdir()
original = {"hooks": {
    event: [{"matcher": matcher, "hooks": [{
        "type": "command", "command": "echo '{}'", "timeout": 1,
    }]}]
    for event, matcher in (
        ("Interrupt", "*"), ("Stop", "[ignored"), ("UserPromptSubmit", "*ignored"),
    )
}}
hooks_path.write_text(json.dumps(original), encoding="utf-8")
generate(project)
generated = json.loads(hooks_path.read_text(encoding="utf-8"))
for event, groups in original["hooks"].items():
    assert generated["hooks"][event][0] == groups[0], generated
generate(project)
assert json.loads(hooks_path.read_text(encoding="utf-8")) == generated
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: invalid MCP or Interrupt definitions leave the installation untouched" {
    run python3 - "$TOOLKIT_DIR" "$TEST_ROOT" <<'PY'
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from generate_codex_hooks import generate

project = Path(sys.argv[2])
hooks_path = project / ".codex/hooks.json"
hooks_path.parent.mkdir()
valid = {"type": "mcp_tool", "server": "scanner", "tool": "scan_patch"}
invalid = [
    ("PostToolUse", {**valid, key: value})
    for key, value in [
        ("server", ""), ("server", True), ("tool", " "), ("tool", None),
        ("input", []), ("input", None), ("async", True), ("command", "echo hi"),
        ("timeout", True), ("additionalContextLimit", -1),
        ("additionalContextLimit", True), ("statusMessage", 1),
        ("onFailure", "deny"), ("onFailure", ["block"]),
    ]
]
blocking_command = {"type": "command", "command": "echo '{}'", "onFailure": "block"}
invalid += [
    ("SessionEnd", valid),
    ("Interrupt", {"type": "command", "command": "echo '{}'", "timeout": 4}),
    ("SessionEnd", blocking_command),
    ("PreModelRequest", blocking_command),
    ("PostModelRequest", {**valid, "onFailure": "block"}),
    ("PreToolUse", {**blocking_command, "async": True}),
]
for event, handler in invalid:
    original = json.dumps({"hooks": {event: [{"hooks": [copy.deepcopy(handler)]}]}})
    hooks_path.write_text(original, encoding="utf-8")
    try:
        generate(project)
    except ValueError:
        pass
    else:
        raise AssertionError((event, handler))
    assert hooks_path.read_text(encoding="utf-8") == original
    assert not (project / ".codex/hooks").exists()
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: Stop search guard requests continuation and remains one-shot" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null
    run python3 - "$TEST_ROOT" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1])
home = project / "test-home"
state = home / ".softspark/ai-toolkit/state"
state.mkdir(parents=True)
flag = state / "search-required-codex-test.flag"
flag.write_text("0\nInvestigate the generator\n", encoding="utf-8")
env = {
    **os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex"),
    "AI_TOOLKIT_SEARCH_FIRST": "strict", "CLAUDE_SKIP_SEARCH_FIRST": "0",
    "TOOLKIT_HOOK_PROFILE": "standard", "AI_TOOLKIT_DISABLED_HOOKS": "",
    "AI_TOOLKIT_HOOK_FORMAT": "json",
}
command = [str(project / ".codex/hooks/codex-stop-search-check.sh")]
payload = json.dumps({"session_id": "codex-test", "hook_event_name": "Stop"})
result = subprocess.run(command, input=payload, env=env, text=True, capture_output=True, check=True)
output = json.loads(result.stdout)
assert set(output) == {"decision", "reason"}, output
assert output["decision"] == "block", output
assert "search tool" in output["reason"], output
assert not flag.exists()
repeated = subprocess.run(command, input=payload, env=env, text=True, capture_output=True, check=True)
assert repeated.stdout == "", repeated
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: MCP search completion clears only its session flag before Stop" {
    python3 "$TOOLKIT_DIR/scripts/generate_codex_hooks.py" "$TEST_ROOT" >/dev/null
    run python3 - "$TEST_ROOT" <<'PY'
import json
import os
import re
import subprocess
import sys
from pathlib import Path

project = Path(sys.argv[1])
document = json.loads((project / ".codex/hooks.json").read_text())
groups = document["hooks"]["PostToolUse"]
search = [group for group in groups if "search-tracker.sh" in group["hooks"][0]["command"]]
assert len(search) == 1, groups
matcher = re.compile(search[0]["matcher"])
for name in ("smart_query", "hybrid_search_kb", "crag_search", "multi_hop_search", "verify_answer"):
    assert matcher.search(f"mcp__rag_mcp__{name}")
for unrelated in ("Bash", "WebSearch", "mcp__files__get_document", "mcp__rag__smart_query_extra"):
    assert not matcher.search(unrelated), unrelated
home = project / "test-home"
state = home / ".softspark/ai-toolkit/state"
state.mkdir(parents=True)
flag = state / "search-required-current.flag"
other = state / "search-required-other.flag"
flag.write_text("0\nquestion\n")
other.write_text("0\nother question\n")
env = {**os.environ, "HOME": str(home), "TOOLKIT_HOOK_PROFILE": "standard",
       "AI_TOOLKIT_DISABLED_HOOKS": ""}
result = subprocess.run(
    [str(project / ".codex/hooks/search-tracker.sh")],
    input=json.dumps({"session_id": "current", "hook_event_name": "PostToolUse",
                      "tool_name": "mcp__rag_mcp__smart_query"}),
    env=env, text=True, capture_output=True, check=True,
)
assert result.stdout == "", result
assert not flag.exists()
assert other.exists()
PY
    [ "$status" -eq 0 ]
}

@test "codex-hooks-native: validator enforces the command handler schema" {
    run python3 - "$TOOLKIT_DIR" <<'PY'
import copy
import sys
from pathlib import Path

toolkit = Path(sys.argv[1])
sys.path.insert(0, str(toolkit / "scripts"))
from generate_codex_hooks import validate_hooks_document

valid = {
    "description": "Valid user hooks",
    "hooks": {
        "Stop": [
            {
                "hooks": [
                    {
                        "type": "command",
                        "command": "echo valid",
                        "timeout": 30,
                        "additionalContextLimit": 0,
                    }
                ]
            }
        ]
    }
}
validate_hooks_document(valid)

invalid_values = [
    ("command", ""),
    ("command", "   "),
    ("timeout", True),
    ("timeout", 1.5),
    ("timeout", 0),
    ("timeout", -1),
]
for field, value in invalid_values:
    document = copy.deepcopy(valid)
    document["hooks"]["Stop"][0]["hooks"][0][field] = value
    try:
        validate_hooks_document(document)
    except ValueError:
        pass
    else:
        raise AssertionError((field, value))

for value in (True, -1, 1.5, "1"):
    document = copy.deepcopy(valid)
    document["hooks"]["Stop"][0]["hooks"][0]["additionalContextLimit"] = value
    try:
        validate_hooks_document(document)
    except ValueError:
        pass
    else:
        raise AssertionError(("additionalContextLimit", value))

for value in (None, True, 1, []):
    document = copy.deepcopy(valid)
    document["description"] = value
    try:
        validate_hooks_document(document)
    except ValueError:
        pass
    else:
        raise AssertionError(("description", value))

for handler_type in ("mcp_tool", "prompt", "agent"):
    document = copy.deepcopy(valid)
    document["hooks"]["Stop"][0]["hooks"][0]["type"] = handler_type
    try:
        validate_hooks_document(document)
    except ValueError:
        pass
    else:
        raise AssertionError(("type", handler_type))

session_end = copy.deepcopy(valid)
session_end["hooks"]["SessionEnd"] = session_end["hooks"].pop("Stop")
session_end["hooks"]["SessionEnd"][0]["hooks"][0]["timeout"] = 4
try:
    validate_hooks_document(session_end)
except ValueError:
    pass
else:
    raise AssertionError("SessionEnd timeout above 3 seconds was accepted")
PY
    [ "$status" -eq 0 ]
}
