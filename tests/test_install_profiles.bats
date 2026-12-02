#!/usr/bin/env bats
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# Install profile × editor matrix tests (v3.0.0 Bucket A).
#
# Exercises `install.py --local --editors <ed> --profile <p>` for the editors
# that actually change behavior across profiles in v3.0.0:
#   cursor  — gains .cursor native surfaces and Grok Build .grok adapters at `full`
#   gemini  — gains .gemini/settings.json hooks at `standard`+; commands/skills at `full`
#   augment — gains .augment/agents/, /commands/, /skills/ at `full`;
#             $HOME/.augment/settings.json hooks at `full` only.
#
# install.py reads `Path.cwd()` for --local, so every test cd's into the temp
# project before invoking the script.
#
# Run with: bats tests/test_install_profiles.bats

TOOLKIT_DIR="$(cd "$(dirname "$BATS_TEST_FILENAME")/.." && pwd)"

setup() {
    export TEST_PROJECT; TEST_PROJECT="$(mktemp -d)"
    export TMP_HOME; TMP_HOME="$(mktemp -d)"
    export HOME="$TMP_HOME"
}

teardown() {
    rm -rf "$TEST_PROJECT" "$TMP_HOME"
}

# Helper: run install from inside the test project and dump output on failure.
run_install() {
    (cd "$TEST_PROJECT" && python3 "$TOOLKIT_DIR/scripts/install.py" --local "$@")
    return $?
}

# ── Profile validation ─────────────────────────────────────────────────────

@test "profiles: --profile full is accepted" {
    run_install --editors cursor --profile full >/dev/null 2>&1
    [ "$?" -eq 0 ]
}

@test "profiles: --profile standard is accepted" {
    run_install --editors cursor --profile standard >/dev/null 2>&1
    [ "$?" -eq 0 ]
}

@test "profiles: --profile minimal is accepted" {
    run_install --editors cursor --profile minimal >/dev/null 2>&1
    [ "$?" -eq 0 ]
}

@test "profiles: --profile strict is accepted" {
    run_install --editors cursor --profile strict >/dev/null 2>&1
    [ "$?" -eq 0 ]
}

# ── Cursor × profile matrix ────────────────────────────────────────────────

@test "profiles: cursor + minimal does NOT emit .cursor/hooks.json or agents/" {
    run_install --editors cursor --profile minimal >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.cursor/hooks.json" ]
    [ ! -d "$TEST_PROJECT/.cursor/agents" ]
    [ ! -d "$TEST_PROJECT/.grok" ]
}

@test "profiles: cursor + standard does NOT emit native surfaces" {
    run_install --editors cursor --profile standard >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.cursor/hooks.json" ]
    [ ! -d "$TEST_PROJECT/.cursor/agents" ]
    [ ! -d "$TEST_PROJECT/.grok" ]
}

@test "profiles: cursor + full emits Agents Window and Grok Terminal UI surfaces" {
    run_install --editors cursor --profile full >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.cursor/hooks.json" ]
    [ -d "$TEST_PROJECT/.cursor/agents" ]
    compgen -G "$TEST_PROJECT/.cursor/agents/ai-toolkit-*.md" >/dev/null
    [ -f "$TEST_PROJECT/.grok/hooks/ai-toolkit.json" ]
    [ -x "$TEST_PROJECT/.grok/hooks/ai-toolkit/grok_hook.py" ]
    [ -d "$TEST_PROJECT/.grok/agents" ]
    compgen -G "$TEST_PROJECT/.grok/agents/ai-toolkit-*.md" >/dev/null
    ! grep -q '^model:' "$TEST_PROJECT/.grok/agents/ai-toolkit-explorer-agent.md"
    run python3 - "$TEST_PROJECT/.grok/hooks/ai-toolkit.json" <<'PY'
import json
import sys

handler = json.load(open(sys.argv[1]))["hooks"]["PreToolUse"][0]["hooks"][0]
assert handler["failClosed"] is True
assert handler["timeout"] == 5
PY
    [ "$status" -eq 0 ]
}

# ── Gemini × profile matrix ────────────────────────────────────────────────

@test "profiles: gemini + minimal does NOT emit hooks or commands" {
    run_install --editors gemini --profile minimal >/dev/null 2>&1
    # settings.json may be absent; if present, must not carry ai-toolkit hooks
    if [ -f "$TEST_PROJECT/.gemini/settings.json" ]; then
        ! grep -q '"_source": "ai-toolkit"' "$TEST_PROJECT/.gemini/settings.json"
    fi
    [ ! -d "$TEST_PROJECT/.gemini/commands" ]
    [ ! -d "$TEST_PROJECT/.gemini/skills" ]
    [ ! -d "$TEST_PROJECT/.gemini/agents" ]
}

@test "profiles: gemini + standard DOES emit hooks (v3.0.0 breaking change)" {
    run_install --editors gemini --profile standard >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.gemini/settings.json" ]
    grep -q '"_source": "ai-toolkit"' "$TEST_PROJECT/.gemini/settings.json"
    # standard must NOT emit commands/skills (that's full-only)
    [ ! -d "$TEST_PROJECT/.gemini/commands" ]
    [ ! -d "$TEST_PROJECT/.gemini/skills" ]
    [ ! -d "$TEST_PROJECT/.gemini/agents" ]
}

@test "profiles: gemini + full emits hooks, commands, skills, and agents" {
    run_install --editors gemini --profile full >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.gemini/settings.json" ]
    grep -q '"_source": "ai-toolkit"' "$TEST_PROJECT/.gemini/settings.json"
    [ -d "$TEST_PROJECT/.gemini/commands" ]
    compgen -G "$TEST_PROJECT/.gemini/commands/ai-toolkit-*.toml" >/dev/null
    [ -f "$TEST_PROJECT/.gemini/skills/ai-toolkit-skill-catalogue/SKILL.md" ]
    [ -f "$TEST_PROJECT/.gemini/agents/ai-toolkit-debugger.md" ]
}

@test "profiles: gemini downgrade removes managed agents and preserves user files" {
    run_install --editors gemini --profile full >/dev/null 2>&1
    printf '%s\n' 'user agent' > "$TEST_PROJECT/.gemini/agents/team.md"
    printf '%s\n' 'user collision' \
        > "$TEST_PROJECT/.gemini/agents/ai-toolkit-debugger.md"

    run_install --editors gemini --profile standard >/dev/null 2>&1

    grep -q '^user agent$' "$TEST_PROJECT/.gemini/agents/team.md"
    grep -q '^user collision$' \
        "$TEST_PROJECT/.gemini/agents/ai-toolkit-debugger.md"
    [ ! -e "$TEST_PROJECT/.gemini/agents/ai-toolkit-backend-specialist.md" ]
}

@test "profiles: gemini minimal downgrade removes managed hooks only" {
    run_install --editors gemini --profile full >/dev/null 2>&1
    python3 - "$TEST_PROJECT/.gemini/settings.json" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
settings = json.loads(path.read_text(encoding="utf-8"))
settings["theme"] = "user-theme"
settings["hooks"]["BeforeTool"].append(
    {
        "matcher": "user-tool",
        "hooks": [{"type": "command", "command": "echo user-hook"}],
    }
)
path.write_text(json.dumps(settings), encoding="utf-8")
PY

    run_install --editors gemini --profile minimal >/dev/null 2>&1

    run python3 - "$TEST_PROJECT/.gemini/settings.json" <<'PY'
import json
import sys
from pathlib import Path

settings = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert settings["theme"] == "user-theme"
assert "ai-toolkit" not in json.dumps(settings)
assert "echo user-hook" in json.dumps(settings)
PY
    [ "$status" -eq 0 ]
}

@test "profiles: gemini full dry-run reports native agents" {
    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --dry-run --editors gemini --profile full' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"
    [ "$status" -eq 0 ]
    [[ "$output" == *".gemini/agents/"* ]]
}

# OpenCode profile matrix

@test "profiles: opencode + full emits complete native skills" {
    run_install --editors opencode --profile full >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.opencode/skills/clean-code/SKILL.md" ]
    [ -f "$TEST_PROJECT/.opencode/skills/clean-code/reference/python.md" ]
    [ -f "$TEST_PROJECT/.opencode/commands/ai-toolkit-debug.md" ]
}

@test "profiles: opencode downgrade removes managed skills and preserves user files" {
    run_install --editors opencode --profile full >/dev/null 2>&1
    echo user-extra > "$TEST_PROJECT/.opencode/skills/clean-code/user-notes.md"
    mkdir -p "$TEST_PROJECT/.opencode/skills/custom"
    cat > "$TEST_PROJECT/.opencode/skills/custom/SKILL.md" <<'EOF'
---
name: custom
description: User skill
---
user skill
EOF

    run_install --editors opencode --profile standard >/dev/null 2>&1

    [ ! -e "$TEST_PROJECT/.opencode/skills/clean-code/SKILL.md" ]
    [ "$(cat "$TEST_PROJECT/.opencode/skills/clean-code/user-notes.md")" = user-extra ]
    grep -q 'user skill' "$TEST_PROJECT/.opencode/skills/custom/SKILL.md"
    [ -f "$TEST_PROJECT/.opencode/commands/ai-toolkit-debug.md" ]
}

@test "profiles: opencode dry-run reports native skills only for full" {
    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --dry-run --editors opencode --profile full' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"
    [ "$status" -eq 0 ]
    [[ "$output" == *".opencode/skills/ (profile=full)"* ]] || return 1

    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --dry-run --editors opencode --profile standard' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"
    [ "$status" -eq 0 ]
    [[ "$output" != *".opencode/skills/ (profile=full)"* ]] || return 1

    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --dry-run --editors opencode --profile full
    [ "$status" -eq 0 ]
    [[ "$output" == *"~/.config/opencode/skills/ (profile=full)"* ]] || return 1

    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --dry-run --editors opencode --profile standard
    [ "$status" -eq 0 ]
    [[ "$output" != *"~/.config/opencode/skills/ (profile=full)"* ]] || return 1
}

# Cline profile matrix

@test "profiles: cline rules are always dual-emitted and hooks gate at standard" {
    run_install --editors cline --profile minimal >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.cline/rules/ai-toolkit-security.md" ]
    [ -f "$TEST_PROJECT/.clinerules/ai-toolkit-security.md" ]
    [ ! -e "$TEST_PROJECT/.cline/hooks/PreToolUse" ]
    [ ! -e "$TEST_PROJECT/.clinerules/hooks/PreToolUse" ]

    run_install --editors cline --profile standard >/dev/null 2>&1
    [ -x "$TEST_PROJECT/.cline/hooks/PreToolUse" ]
    [ -x "$TEST_PROJECT/.cline/hooks/PreCompact" ]
    [ -x "$TEST_PROJECT/.clinerules/hooks/PreToolUse" ]
    [ -x "$TEST_PROJECT/.clinerules/hooks/PreCompact" ]
    printf '%s\n' '#!/bin/sh' '# user hook' \
        > "$TEST_PROJECT/.cline/hooks/TeamPolicy"
    printf '%s\n' '#!/bin/sh' '# extension user hook' \
        > "$TEST_PROJECT/.clinerules/hooks/TeamPolicy"

    run_install --editors cline --profile minimal >/dev/null 2>&1
    [ ! -e "$TEST_PROJECT/.cline/hooks/PreToolUse" ]
    [ ! -e "$TEST_PROJECT/.clinerules/hooks/PreToolUse" ]
    grep -q '^# user hook$' "$TEST_PROJECT/.cline/hooks/TeamPolicy"
    grep -q '^# extension user hook$' \
        "$TEST_PROJECT/.clinerules/hooks/TeamPolicy"

    for profile in strict full; do
        run_install --editors cline --profile "$profile" >/dev/null 2>&1
        [ -x "$TEST_PROJECT/.cline/hooks/PreToolUse" ]
        [ -x "$TEST_PROJECT/.cline/hooks/TaskComplete" ]
        [ -x "$TEST_PROJECT/.clinerules/hooks/PreToolUse" ]
        [ -x "$TEST_PROJECT/.clinerules/hooks/TaskComplete" ]
        python3 - "$TOOLKIT_DIR" "$TEST_PROJECT" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "scripts"))
from generate_cline_hooks import cleanup

cleanup(Path(sys.argv[2]))
PY
    done
}

@test "profiles: cline local install preserves a user-owned legacy rules file" {
    printf '%s\n' '# Team Cline rules' 'Keep this byte-identical.' \
        > "$TEST_PROJECT/.clinerules"
    cp "$TEST_PROJECT/.clinerules" "$TEST_PROJECT/before.clinerules"

    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --editors cline --profile standard' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"

    [ "$status" -eq 0 ]
    [ -f "$TEST_PROJECT/.clinerules" ]
    cmp "$TEST_PROJECT/before.clinerules" "$TEST_PROJECT/.clinerules"
    [ -f "$TEST_PROJECT/.cline/rules/ai-toolkit-security.md" ]
    [ -x "$TEST_PROJECT/.cline/hooks/PreToolUse" ]
    [ ! -e "$TEST_PROJECT/.clinerules/hooks/PreToolUse" ]
}

@test "profiles: cline global rules and hooks cover CLI primary plus extension compatibility" {
    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors cline --profile standard
    [ "$status" -eq 0 ]
    [ -f "$TMP_HOME/.cline/rules/ai-toolkit-security.md" ]
    [ -f "$TMP_HOME/Documents/Cline/Rules/ai-toolkit-security.md" ]
    [ -x "$TMP_HOME/.cline/hooks/PreToolUse" ]
    [ -x "$TMP_HOME/Documents/Cline/Hooks/PreToolUse" ]
    printf '%s\n' '#!/bin/sh' '# user CLI hook' \
        > "$TMP_HOME/.cline/hooks/TeamPolicy"
    printf '%s\n' '#!/bin/sh' '# user extension hook' \
        > "$TMP_HOME/Documents/Cline/Hooks/TeamPolicy"

    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors cline --profile minimal
    [ "$status" -eq 0 ]
    [ ! -e "$TMP_HOME/.cline/hooks/PreToolUse" ]
    [ ! -e "$TMP_HOME/Documents/Cline/Hooks/PreToolUse" ]
    grep -q '^# user CLI hook$' "$TMP_HOME/.cline/hooks/TeamPolicy"
    grep -q '^# user extension hook$' \
        "$TMP_HOME/Documents/Cline/Hooks/TeamPolicy"
}

@test "profiles: cline dry-run reports native rules and profile-gated hooks" {
    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --dry-run --editors cline --profile standard' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"
    [ "$status" -eq 0 ]
    [[ "$output" == *".cline/rules/"* ]] || return 1
    [[ "$output" == *".cline/hooks/<Event>"* ]] || return 1
    [[ "$output" == *".clinerules/hooks/<Event>"* ]] || return 1

    run bash -c \
        'cd "$1" && python3 "$2/scripts/install.py" --local --dry-run --editors cline --profile minimal' \
        _ "$TEST_PROJECT" "$TOOLKIT_DIR"
    [ "$status" -eq 0 ]
    [[ "$output" == *".cline/rules/"* ]] || return 1
    [[ "$output" != *".cline/hooks/<Event>"* ]] || return 1
    [[ "$output" != *".clinerules/hooks/<Event>"* ]] || return 1
}

# ── Antigravity × profile matrix ──────────────────────────────────────────

@test "profiles: antigravity + minimal does not emit native hooks or agents" {
    run_install --editors antigravity --profile minimal >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.agents/hooks.json" ]
    [ ! -d "$TEST_PROJECT/.agents/agents" ]
}

@test "profiles: antigravity + standard emits hooks but not agents" {
    run_install --editors antigravity --profile standard >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.agents/hooks.json" ]
    [ -x "$TEST_PROJECT/.agents/hooks/ai-toolkit-antigravity-hook.py" ]
    [ ! -d "$TEST_PROJECT/.agents/agents" ]
}

@test "profiles: antigravity + strict emits hooks but not agents" {
    run_install --editors antigravity --profile strict >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.agents/hooks.json" ]
    [ ! -d "$TEST_PROJECT/.agents/agents" ]
}

@test "profiles: antigravity + full emits hooks and native agents" {
    run_install --editors antigravity --profile full >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.agents/hooks.json" ]
    [ -f "$TEST_PROJECT/.agents/agents/ai-toolkit-debugger/agent.md" ]
}

@test "profiles: antigravity global dry-run names current CLI and IDE skill roots" {
    run env HOME="$TMP_HOME" python3 "$TOOLKIT_DIR/scripts/install.py" \
        --editors antigravity --profile full --dry-run

    [ "$status" -eq 0 ] || return 1
    [[ "$output" == *"~/.gemini/antigravity-cli/skills/ (current CLI skills)"* ]] || return 1
    [[ "$output" == *"~/.gemini/config/skills/ (current IDE/shared skills)"* ]] || return 1
    [[ "$output" != *"legacy pointer"* ]] || return 1
}

# ── Augment × profile matrix ───────────────────────────────────────────────

@test "profiles: augment + minimal does NOT emit any native surface" {
    run_install --editors augment --profile minimal >/dev/null 2>&1
    [ ! -d "$TEST_PROJECT/.augment/agents" ]
    [ ! -d "$TEST_PROJECT/.augment/commands" ]
    [ ! -d "$TEST_PROJECT/.augment/skills" ]
    [ ! -f "$TMP_HOME/.augment/settings.json" ]
}

@test "profiles: augment + standard does NOT emit native surfaces" {
    run_install --editors augment --profile standard >/dev/null 2>&1
    [ ! -d "$TEST_PROJECT/.augment/agents" ]
    [ ! -d "$TEST_PROJECT/.augment/commands" ]
    [ ! -f "$TMP_HOME/.augment/settings.json" ]
}

@test "profiles: augment + full emits agents, commands, and HOME settings.json" {
    mkdir -p "$TMP_HOME/bin"
    printf '%s\n' '#!/bin/sh' 'echo "auggie 1.2.2"' > "$TMP_HOME/bin/auggie"
    chmod +x "$TMP_HOME/bin/auggie"
    export PATH="$TMP_HOME/bin:$PATH"
    run_install --editors augment --profile full >/dev/null 2>&1
    [ -d "$TEST_PROJECT/.augment/agents" ]
    compgen -G "$TEST_PROJECT/.augment/agents/ai-toolkit-*.md" >/dev/null
    [ -d "$TEST_PROJECT/.augment/commands" ]
    # HOME-scoped hooks file (per v3 contract: augment hooks only in HOME)
    [ -f "$TMP_HOME/.augment/settings.json" ]
    grep -q '"_source": "ai-toolkit"' "$TMP_HOME/.augment/settings.json"
    grep -q '^tools: \[read, grep, find\]$' "$TEST_PROJECT/.augment/agents/ai-toolkit-explorer-agent.md"
    grep -q '^tools: \[read, grep, find\]$' "$TMP_HOME/.augment/agents/ai-toolkit-explorer-agent.md"
}

# ── Devin hooks: full only ─────────────────────────────────────────────────

@test "profiles: windsurf + standard does NOT emit .devin/hooks.v1.json" {
    run_install --editors windsurf --profile standard >/dev/null 2>&1
    [ ! -f "$TEST_PROJECT/.devin/hooks.v1.json" ]
}

@test "profiles: windsurf + full emits .devin/hooks.v1.json only" {
    run_install --editors windsurf --profile full >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.devin/hooks.v1.json" ]
    [ -r "$TMP_HOME/.softspark/ai-toolkit/hooks/_devin-file-hook.py" ]
    run python3 - "$TEST_PROJECT/.devin/hooks.v1.json" <<'PY'
import json
import re
import subprocess
import sys

with open(sys.argv[1]) as handle:
    groups = json.load(handle)["PreToolUse"]
command = next(h["command"] for group in groups if re.search(group["matcher"], "write")
               for h in group["hooks"] if "guard-config.sh" in h["command"])
event = {"tool_name": "write", "tool_input": {"file_path": "ruff.toml", "content": "fixture"}}
result = subprocess.run(["bash", "-c", command], input=json.dumps(event),
                        text=True, capture_output=True, timeout=10)
assert result.returncode == 2 and "ruff.toml is protected" in result.stderr, result
PY
    [ "$status" -eq 0 ]
    [ ! -f "$TEST_PROJECT/.windsurf/hooks.json" ]
    grep -q '"_source": "ai-toolkit"' "$TEST_PROJECT/.devin/hooks.v1.json"
}

@test "profiles: windsurf migration removes retired toolkit surfaces and preserves user hooks" {
    mkdir -p "$TEST_PROJECT/.windsurf" \
        "$TEST_PROJECT/.devin/skills/ai-toolkit-skill-catalogue"
    cat > "$TEST_PROJECT/.windsurf/hooks.json" <<'JSON'
{
  "hooks": {
    "pre_write_code": [
      {"_source":"ai-toolkit","command":"old-toolkit-hook"},
      {"_source":"user","command":"keep-user-hook"}
    ]
  }
}
JSON
    cat > "$TEST_PROJECT/.devin/skills/ai-toolkit-skill-catalogue/SKILL.md" <<'MD'
---
name: ai-toolkit-skill-catalogue
---
# Retired pointer
MD

    run bash -c "cd '$TEST_PROJECT' && python3 '$TOOLKIT_DIR/scripts/install.py' --local --editors windsurf --profile standard --dry-run"
    [ "$status" -eq 0 ]
    [[ "$output" == *"Would migrate: remove retired ai-toolkit Cascade hooks"* ]]
    [[ "$output" == *"Would migrate: remove undocumented .devin/skills toolkit pointer"* ]]
    grep -q 'old-toolkit-hook' "$TEST_PROJECT/.windsurf/hooks.json"
    [ -d "$TEST_PROJECT/.devin/skills/ai-toolkit-skill-catalogue" ]

    run_install --editors windsurf --profile standard >/dev/null 2>&1

    [ -f "$TEST_PROJECT/.windsurf/hooks.json" ]
    grep -q 'keep-user-hook' "$TEST_PROJECT/.windsurf/hooks.json"
    ! grep -q 'old-toolkit-hook' "$TEST_PROJECT/.windsurf/hooks.json"
    [ ! -d "$TEST_PROJECT/.devin/skills/ai-toolkit-skill-catalogue" ]
}

# ── Codex skills use upstream .agents/skills discovery path ────────────────

@test "profiles: --codex-skills without --profile full refreshes .agents/skills/" {
    run_install --editors codex --profile standard --codex-skills >/dev/null 2>&1
    [ -d "$TEST_PROJECT/.agents/skills" ]
    [ -f "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md" ]
    grep -q 'Codex Translation Layer' "$TEST_PROJECT/.agents/skills/orchestrate/SKILL.md"
}

@test "profiles: --profile full alone uses .agents/skills and does not emit .codex/skills/" {
    run_install --editors codex --profile full >/dev/null 2>&1
    [ -d "$TEST_PROJECT/.agents/skills" ]
    [ ! -d "$TEST_PROJECT/.codex/skills" ]
}

# ── Dry-run previews the Codex hook surfaces the live install creates ───────

@test "profiles: codex dry-run announces the hook surfaces it will create" {
    # The regression this closes: the live path runs gen_codex_hooks whenever
    # codex is selected, but the dry-run branch listed only agents and skills.
    # A preview that omits a whole surface is worse than no preview.
    run run_install --editors codex --profile full --dry-run
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "\.codex/hooks\.json"
    echo "$output" | grep -q "\.codex/hooks/"
}

@test "profiles: codex dry-run announces hooks at every profile" {
    for profile in minimal standard full; do
        run run_install --editors codex --profile "$profile" --dry-run
        [ "$status" -eq 0 ]
        echo "$output" | grep -q "\.codex/hooks\.json"
    done
}

@test "profiles: codex dry-run matches what the live install writes" {
    run run_install --editors codex --profile full --dry-run
    [ "$status" -eq 0 ]
    echo "$output" | grep -q "\.codex/hooks\.json"
    run_install --editors codex --profile full >/dev/null 2>&1
    [ -f "$TEST_PROJECT/.codex/hooks.json" ]
    [ -d "$TEST_PROJECT/.codex/hooks" ]
}

@test "profiles: codex dry-run writes nothing" {
    run_install --editors codex --profile full --dry-run >/dev/null 2>&1
    [ ! -e "$TEST_PROJECT/.codex" ]
    [ ! -e "$TEST_PROJECT/.agents" ]
}
