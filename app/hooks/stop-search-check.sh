#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit
#
# stop-search-check.sh — Block Stop when search-first rule was skipped.
#
# Fires on: Stop
# Matcher: all
# Skipped when TOOLKIT_HOOK_PROFILE=minimal.
#
# If user-prompt-submit.sh set the search-required flag and no search tool
# was invoked (search-tracker.sh would have cleared it), this hook continues
# the conversation with a JSON `decision: block` payload so Claude reads the
# reminder and calls smart_query() before the next response.
#
# Override (one-off): CLAUDE_SKIP_SEARCH_FIRST=1

# shellcheck source=_profile-check.sh
source "$(dirname "$0")/_profile-check.sh"
# shellcheck source=_hook-io.sh
source "$(dirname "$0")/_hook-io.sh"
# shellcheck source=_search-capability.sh
source "$(dirname "$0")/_search-capability.sh"

[ "${CLAUDE_SKIP_SEARCH_FIRST:-0}" = "1" ] && exit 0

# shellcheck disable=SC2034  # INPUT is consumed via sourced _hook-io.sh
INPUT=$(cat 2>/dev/null || true)
FLAG="$HOME/.softspark/ai-toolkit/state/search-required-$(hook_session_id).flag"

# Print whether the flag is `present`, `absent` or `unknown`. `[ -e ]` answers "no" to
# every error, lost access included. macOS and GNU `ls` word their messages differently,
# but both end them with the text of the system error.
flag_state() {
    local answer
    if answer=$(LC_ALL=C ls -d "$FLAG" 2>&1); then
        echo present
        return
    fi
    case "$answer" in
        *': No such file or directory'|*': Not a directory') echo absent ;;
        *) echo unknown ;;
    esac
}

# A state directory that cannot be read may hide a flag, so it asks for the search too.
# Known limitation: a client that does not send `stop_hook_active` gets no reminder then.
# Nothing would mark its continuation, so the hook could block it again without end.
FLAG_HIDDEN=0
if [ ! -f "$FLAG" ]; then
    case "$(flag_state)" in
        present) ;; # `-f` met a passing error: go on with the flag.
        unknown)
            [ "$(hook_json '.stop_hook_active')" = "false" ] || exit 0
            FLAG_HIDDEN=1
            ;;
        *) exit 0 ;;
    esac
fi

# A Stop continuation is already a recovery pass, not a new user question.
# Respect both clients' loop guard even if a stale flag survived the first pass.
if [ "$(hook_json '.stop_hook_active // false')" = "true" ]; then
    rm -f "$FLAG" 2>/dev/null
    exit 0
fi

if ! ai_toolkit_has_search_provider; then
    rm -f "$FLAG" 2>/dev/null
    exit 0
fi

ai_toolkit_codex_log_has_search_since() {
    local flag="$1"
    local codex_home="${CODEX_HOME:-$HOME/.codex}"
    local log="$codex_home/log/codex-tui.log"
    [ -f "$log" ] || return 1

    python3 - "$flag" "$log" <<'PY' 2>/dev/null
import re
import sys
from datetime import datetime
from pathlib import Path

flag_path = Path(sys.argv[1])
log_path = Path(sys.argv[2])
try:
    since = int(flag_path.read_text(encoding="utf-8").splitlines()[0])
except (OSError, ValueError, IndexError):
    sys.exit(1)

tool_pattern = re.compile(
    r"(ToolCall: (mcp__[^ ]*__(smart_query|hybrid_search_kb|crag_search|multi_hop_search|verify_answer)|web_(search|fetch))|"
    r'tool\.name="(smart_query|hybrid_search_kb|crag_search|multi_hop_search|verify_answer)")',
    re.IGNORECASE,
)

try:
    with log_path.open("rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        # Codex logs can be noisy between the search call and Stop hook
        # execution, especially when skill loading emits repeated warnings.
        # Keep this bounded, but large enough to avoid false positives.
        handle.seek(max(0, size - 20_000_000))
        lines = handle.read().decode("utf-8", errors="replace").splitlines()
except OSError:
    sys.exit(1)

for line in lines:
    if not tool_pattern.search(line):
        continue
    raw_ts = line.split(" ", 1)[0]
    try:
        ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).timestamp()
    except ValueError:
        continue
    if ts >= since:
        sys.exit(0)

sys.exit(1)
PY
}

if ai_toolkit_codex_log_has_search_since "$FLAG"; then
    rm -f "$FLAG" 2>/dev/null
    exit 0
fi

# Build the reminder (line 2 of the flag file is the prompt) before the flag goes,
# so that nothing slow is left between taking the flag and printing.
PROMPT_PREVIEW=$(sed -n '2p' "$FLAG" 2>/dev/null | head -c 200)
REASON="Step 0 violated: you responded to a technical prompt without calling smart_query() or hybrid_search_kb() first. Per global CLAUDE.md GOLDEN RULE: search KB BEFORE answering. Prompt was: \"${PROMPT_PREVIEW}...\". Now: call the search tool, then continue your reply. Override (one-off): CLAUDE_SKIP_SEARCH_FIRST=1."
if [ "$FLAG_HIDDEN" = "1" ]; then
    REASON="The search-first state in ~/.softspark/ai-toolkit/state cannot be read, so it is unknown whether this turn skipped a required search. If the prompt was technical and you have not called smart_query() or hybrid_search_kb(), call it now, then continue your reply. Tell the user to check the access to that directory. Override (one-off): CLAUDE_SKIP_SEARCH_FIRST=1."
fi
BLOCK=$(hook_emit_block "Stop" "$REASON")

# One-shot: of two hooks that run at once (a global and a project install) only one may
# continue the turn, the one that renames the flag. Removing it would not decide that:
# on macOS (APFS) two processes that unlink one file at once are both told it worked.
# The new name still ends in `.flag`, so session-start.sh clears one that stays behind.
# If the flag is not certainly gone, taking it failed for another reason, and a repeated
# reminder is better than none. A signal must not land between the steps; SIGKILL still
# can, and then the reminder is lost.
TAKEN="${FLAG%.flag}.$$.flag"
trap '' HUP INT TERM
if mv -f "$FLAG" "$TAKEN" 2>/dev/null; then
    rm -f "$TAKEN" 2>/dev/null
elif [ "$(flag_state)" = "absent" ]; then
    exit 0
fi
printf '%s\n' "$BLOCK"
exit 0
