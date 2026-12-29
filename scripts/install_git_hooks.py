#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""Install Git hooks: the fallback pre-commit hook and the private-names check.

The fallback pre-commit hook enforces the quality gates for editors without native
hooks. It goes into ``.git/hooks`` of the target.

The private-names check goes into the pre-commit and pre-push hooks of the directory
git really uses, which may be a shared one set by ``core.hooksPath``. It acts only in
a repository that turned it on (``git config ai-toolkit.privateNames true``, set
here), so other repositories that share the directory notice nothing.

The hooks run the check installed with the toolkit, else the copy this script puts
into ``ai-toolkit/`` of the git directory. They never run one from the working tree,
which any checked out branch can change.

An existing hook belongs to someone else. Each part is a block between two markers,
in front of that hook, and leaves its arguments, its input and its exit code alone.
When that is not possible, the file is not touched, the reason is printed and the
exit code is 1.

Usage:
    install_git_hooks.py [target-dir]                         fallback pre-commit hook; in a repository that
                                                              carries the check (ai-toolkit) the check too
    install_git_hooks.py --private-names [target-dir]         only the private-names check, in any repository
    install_git_hooks.py --remove-private-names [target-dir]  take the check out again
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from check_private_names import PRIVATE_REMOTE_KEY, VISIBILITY_KEY, CheckError, find_visibility

# Up to 6.10.0 the fallback was the whole file. Only an unchanged one is ours: these are
# the SHA-256 sums of all texts it ever had. Any other text holds commands of the user.
LEGACY_MARKER = "ai-toolkit fallback pre-commit hook"
LEGACY_FALLBACKS = frozenset({
    "1d9d1857d234d67c9083b56d7d4ace89fe1abb2c744969680d54a69090990b1f",
    "b3b42810d3bf08c9879ed3af1bfba3b9678f51063d24f54a6c2c0580f32e2836",
    "e26b5edea20b823c4d21e0884640986e3e712dfad93a30e6054eae7ab8fb51fc",
    "0ee78fc03cbd612bef0556e6af95c2cbd939f97c2f07f971338f9771c97b0057",
    "0ad9fd922c2a58b28c5c9cd07a9ea4e736dd260dee099ecd4da8fbb96fa64a7b",
})
PRE_COMMIT_BODY = """\
# This hook acts as a safety fallback to ensure AI-generated commits
# aren't bypassing standard quality checks (like unresolved conflicts or missing tests)
# when using editors without native bash process hooks (like Cursor or Windsurf).

echo "[ai-toolkit] Running pre-commit quality gate..."

# 1. Check for unresolved merge conflicts.
# Line-anchored grep over text blobs only: -S counts occurrence *changes* and
# reads binaries, so it flags any blob whose bytes happen to contain '<<<<<<<'.
CONFLICTS=$(git diff --cached --name-only --diff-filter=ACMR -z \\
    | xargs -0 -r git grep --cached -I -l -E '^(<<<<<<< |>>>>>>> |={7}$)' --)
if [ -n "$CONFLICTS" ]; then
    echo "ERROR: Unresolved merge conflicts found in staged files."
    echo "$CONFLICTS" | sed 's/^/   - /'
    echo "   Please resolve conflicts and remove the markers before committing."
    exit 1
fi

# 2. Run the global quality-check in blocking mode. Without --blocking it is the
# advisory Stop-hook script and exits 0 whatever the linter did.
# Exit 0 = the checker ran and passed, 3 = nothing ran (it printed the reason),
# any other status = the checker failed or crashed (it printed which one).
# A missing script is a skip, never a pass.
QUALITY_CHECK="$HOME/.softspark/ai-toolkit/hooks/quality-check.sh"
QUALITY_RESULT="passed"
if [ -x "$QUALITY_CHECK" ]; then
    "$QUALITY_CHECK" --blocking
    QUALITY_STATUS=$?
    case "$QUALITY_STATUS" in
        0) ;;
        3) QUALITY_RESULT="skipped" ;;
        *)
            echo "ERROR: Linter or type checks failed (quality-check.sh exit $QUALITY_STATUS, see above)."
            echo "   Use 'git commit --no-verify' if you absolutely must bypass this."
            exit 1
            ;;
    esac
else
    echo "[ai-toolkit] quality-check: skipped ($QUALITY_CHECK is not installed)"
    QUALITY_RESULT="skipped"
fi

if [ "$QUALITY_RESULT" = "skipped" ]; then
    echo "[ai-toolkit] Pre-commit gate: conflict scan passed, quality check skipped."
else
    echo "[ai-toolkit] Pre-commit checks passed."
fi
exit 0
"""

FALLBACK_BEGIN = "# >>> ai-toolkit pre-commit >>>"
FALLBACK_END = "# <<< ai-toolkit pre-commit <<<"
# A subshell, because the body ends in exit and a hook of someone else may follow.
FALLBACK_BLOCK = (
    f"{FALLBACK_BEGIN}\n# Written by ai-toolkit, which replaces this block. Your own commands go below it.\n(\n"
    + PRE_COMMIT_BODY
    + f") || exit $?\n{FALLBACK_END}\n"
)

NAMES_BEGIN = "# >>> ai-toolkit private-names >>>"
NAMES_END = "# <<< ai-toolkit private-names <<<"
NAMES_KEY = "ai-toolkit.privateNames"
# A file the toolkit made: with nothing else in it, removing the blocks removes the file.
CREATED_HOOK = "#!/bin/sh\n# Created by ai-toolkit\n"
CHECK_FILES = ("check_private_names.py", "paths.py")
CHECK_COPY = "ai-toolkit"  # in the git directory
# Never one from the working tree: any branch can change it, and it would run at each commit.
_FIND_CHECK = """\
    AITK_CHECK="${AI_TOOLKIT_HOME:-$HOME/.softspark/ai-toolkit}/scripts/check_private_names.py"
    if [ ! -f "$AITK_CHECK" ]; then
        AITK_CHECK="$(git rev-parse --path-format=absolute --git-common-dir)/ai-toolkit/check_private_names.py"
    fi
    AITK_STATUS=0
"""
_NO_CHECK = """\
        echo "private-names: NOT CHECKED: the check is not installed, nothing was looked for. Run: ai-toolkit private-names install" >&2
"""


def _names_block(action: str) -> str:
    return f"""\
{NAMES_BEGIN}
# Written by ai-toolkit (ai-toolkit private-names install). Refuses names from
# ~/.softspark/ai-toolkit/private-names and .private-names, only in a repository with
# git config {NAMES_KEY} true. To remove it, delete this block.
if [ "$(git config --local --type=bool --get {NAMES_KEY} 2>/dev/null)" = true ]; then
{_FIND_CHECK}{action}    unset AITK_CHECK AITK_STATUS
fi
{NAMES_END}
"""


# Exit code 3 of the check means NOT CHECKED (it printed why) and blocks nothing.
NAMES_BLOCKS = {
    "pre-commit": _names_block(f"""\
    if [ -f "$AITK_CHECK" ]; then
        python3 -B "$AITK_CHECK" --staged || AITK_STATUS=$?
        if [ "$AITK_STATUS" -ne 0 ] && [ "$AITK_STATUS" -ne 3 ]; then
            echo "ERROR: The private-names check failed (see above), nothing was committed." >&2
            exit 1
        fi
    else
{_NO_CHECK}    fi
    if ! grep -qF '{NAMES_BEGIN}' "$(git rev-parse --git-path hooks)/pre-push" 2>/dev/null; then
        echo "private-names: the pre-push hook has no such check, run: ai-toolkit private-names install" >&2
    fi
"""),
    # A hook that follows may read the ref lines too, so the block hands them back.
    "pre-push": _names_block(f"""\
    AITK_REFS=$(cat)
    if [ -f "$AITK_CHECK" ]; then
        printf '%s\\n' "$AITK_REFS" | python3 -B "$AITK_CHECK" --pre-push="$1" || AITK_STATUS=$?
        if [ "$AITK_STATUS" -ne 0 ] && [ "$AITK_STATUS" -ne 3 ]; then
            echo "ERROR: The private-names check failed (see above), nothing was pushed." >&2
            exit 1
        fi
    else
{_NO_CHECK}    fi
    if [ -n "$AITK_REFS" ]; then
        exec <<AITK_END
$AITK_REFS
AITK_END
    else
        exec </dev/null
    fi
    unset AITK_REFS
"""),
}
SHELL_SHEBANG = re.compile(r"#!\s*(?:\S*/env\s+(?:-S\s+)?)?(?:\S*/)?(?:sh|bash|dash|ksh|zsh)(?:\s.*)?")


class HookRefusal(Exception):
    """The existing hook cannot be extended safely."""


def split_block(text: str, begin: str, end: str) -> tuple[str, str] | None:
    """The hook before and after a toolkit block, or None without the block."""
    lines = text.splitlines(keepends=True)
    begins = [i for i, line in enumerate(lines) if line.rstrip("\n") == begin]
    ends = [i for i, line in enumerate(lines) if line.rstrip("\n") == end]
    if not begins and not ends:
        return None
    if len(begins) != 1 or len(ends) != 1 or begins[0] > ends[0]:
        raise HookRefusal("its ai-toolkit markers are damaged")
    return "".join(lines[:begins[0]]), "".join(lines[ends[0] + 1:])


def put_block(text: str, begin: str, block: str, end: str) -> str:
    """The hook with the current block, in its old place or right after the shebang."""
    parts = split_block(text, begin, end)
    if parts is None:
        shebang, _, rest = text.partition("\n")
        parts = (shebang + "\n", rest)
    return parts[0] + block + parts[1]


def drop_block(text: str, begin: str, end: str) -> str:
    parts = split_block(text, begin, end)
    return text if parts is None else "".join(parts)


def is_legacy_fallback(text: str) -> bool:
    """The whole file is the fallback of an older version, apart from a private-names block."""
    text = drop_block(text, NAMES_BEGIN, NAMES_END)
    return hashlib.sha256(text.encode("utf-8")).hexdigest() in LEGACY_FALLBACKS


def without_toolkit(text: str) -> str | None:
    """What a hook holds besides the toolkit, None when that is nothing."""
    if is_legacy_fallback(text):
        return None
    rest = drop_block(drop_block(text, NAMES_BEGIN, NAMES_END), FALLBACK_BEGIN, FALLBACK_END)
    return None if rest == CREATED_HOOK else rest


def read_hook(hook: Path) -> str:
    """Text of an existing hook the block can be added to."""
    mode = hook.lstat().st_mode
    if not stat.S_ISREG(mode):
        raise HookRefusal("it is a symlink or not a regular file")
    if not mode & 0o111:
        raise HookRefusal("it is not executable, so git ignores it, and enabling it is your decision")
    try:
        text = hook.read_bytes().decode("utf-8")
    except UnicodeDecodeError as error:
        raise HookRefusal("it is not a text file") from error
    if "\r" in text:
        raise HookRefusal("it has Windows line endings")
    if not SHELL_SHEBANG.fullmatch(text.partition("\n")[0]):
        raise HookRefusal("its first line does not name a shell")
    return text


def with_names_check(hook: Path) -> str:
    text = read_hook(hook) if os.path.lexists(hook) else CREATED_HOOK
    return put_block(text, NAMES_BEGIN, NAMES_BLOCKS[hook.name], NAMES_END)


def with_fallback(hook: Path) -> str:
    text = read_hook(hook) if os.path.lexists(hook) else CREATED_HOOK
    if is_legacy_fallback(text):
        names = split_block(text, NAMES_BEGIN, NAMES_END) is not None
        text = put_block(CREATED_HOOK, NAMES_BEGIN, NAMES_BLOCKS["pre-commit"], NAMES_END) if names else CREATED_HOOK
    elif any(LEGACY_MARKER in line for line in drop_block(text, NAMES_BEGIN, NAMES_END).splitlines()[:3]):
        raise HookRefusal("it is the fallback of an older version with changes of your own."
                          " Keep only your commands in it, below a #!/bin/sh line")
    return put_block(text, FALLBACK_BEGIN, FALLBACK_BLOCK, FALLBACK_END)


def write_hook(hook: Path, text: str) -> None:
    """Replace the file in one step, so that a failure leaves the old one."""
    mode = stat.S_IMODE(hook.stat().st_mode) if hook.exists() else 0o755
    descriptor, temporary = tempfile.mkstemp(dir=hook.parent, prefix=f".{hook.name}-")
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(text.encode("utf-8"))
        os.chmod(temporary, mode)
        os.replace(temporary, hook)
    except BaseException:
        os.unlink(temporary)
        raise


def carries_private_names_check(target_dir: Path) -> bool:
    needed = ("scripts/check_private_names.py", ".private-names.example")
    return all((target_dir / name).is_file() for name in needed)


def update_hook(hook: Path, shown: str, what: str) -> bool:
    """Write one part into one hook. False, with the reason printed, when the hook cannot take it."""
    try:
        text = with_fallback(hook) if what == "fallback" else with_names_check(hook)
        if hook.exists() and hook.read_bytes() == text.encode("utf-8"):
            print(f"  Unchanged: {shown} ({what})")
            return True
        write_hook(hook, text)
    except (HookRefusal, OSError) as error:
        reason = error.strerror if isinstance(error, OSError) else error
        print(f"  REFUSED: {shown} was not changed: {reason}.\n"
              f"  This hook runs without the {what}. Fix the hook and run this again, or remove it.", file=sys.stderr)
        return False
    print(f"  Installed: {shown} ({what})")
    return True


def git_value(directory: Path, *arguments: str) -> str:
    """Output of a git command, empty when it fails."""
    try:
        result = subprocess.run(["git", "-C", str(directory), *arguments], capture_output=True, check=False)
    except OSError:
        return ""
    return os.fsdecode(result.stdout.rstrip(b"\n")) if result.returncode == 0 else ""


class Repository:
    """Where git keeps the hooks of a checkout, a linked worktree included."""

    def __init__(self, directory: Path) -> None:
        self.root = Path(git_value(directory, "rev-parse", "--show-toplevel"))
        common = git_value(directory, "rev-parse", "--path-format=absolute", "--git-common-dir")
        self.found = bool(common) and self.root != Path()
        self.common = Path(common)
        self.check_copy = self.common / CHECK_COPY
        self.hooks = Path(git_value(self.root, "rev-parse", "--path-format=absolute", "--git-path", "hooks"))
        # Only the directory git uses by default is surely not shared with other repositories.
        default = self.common / "hooks"
        self.own_hooks = not default.is_symlink() and self.hooks.resolve() == default.resolve()

    def shown(self, name: str) -> str:
        return f".git/hooks/{name}" if self.own_hooks else str(self.hooks / name)


def ignore_project_list(repository: Repository) -> None:
    """Keep .private-names out of ``git add`` in a repository that does not ignore it."""
    exclude = repository.common / "info/exclude"
    text = exclude.read_text(encoding="utf-8", errors="surrogateescape") if exclude.exists() else ""
    if "/.private-names" not in text.splitlines():
        exclude.parent.mkdir(exist_ok=True)
        separator = "" if not text or text.endswith("\n") else "\n"
        exclude.write_text(f"{text}{separator}/.private-names\n", encoding="utf-8", errors="surrogateescape")


def note_visibility(repository: Repository) -> None:
    """Say what the check will assume. Only ``public`` is recorded: ``private`` can change."""
    try:
        visibility = find_visibility(repository.root, None)
    except CheckError as error:
        print(f"  Visibility: {error}")
        return
    if not visibility.public:
        print(f"  Visibility: {visibility.note}, so the check stays off until the repository is public")
    elif visibility.note:
        print(f"  Visibility: {visibility.note}. For a private one:\n"
              f"  git config --add {PRIVATE_REMOTE_KEY} <URL of the remote>")
    else:
        git_value(repository.root, "config", "--local", VISIBILITY_KEY, "public")
        print(f"  Visibility: public (recorded in git config {VISIBILITY_KEY})")


def set_names_check(repository: Repository, enabled: bool) -> bool:
    """Turn the check on or off in the repository. False when git did not change its configuration."""
    change = [NAMES_KEY, "true"] if enabled else ["--unset-all", NAMES_KEY]
    git_value(repository.root, "config", "--local", *change)
    value = git_value(repository.root, "config", "--local", "--get", NAMES_KEY)
    return value == ("true" if enabled else "")


def copy_check(repository: Repository) -> str:
    """Put the check into the git directory and start it once as a hook would. Returns the problem, if any."""
    try:
        repository.check_copy.mkdir(exist_ok=True)
        for name in CHECK_FILES:
            shutil.copyfile(Path(__file__).resolve().parent / name, repository.check_copy / name)
        command = ["python3", "-B", str(repository.check_copy / CHECK_FILES[0]), "--help"]
        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    except OSError as error:
        return error.strerror or type(error).__name__
    return "" if result.returncode == 0 else f"python3 ended with {result.returncode}"


def remove_check_copy(repository: Repository) -> None:
    for name in CHECK_FILES:
        (repository.check_copy / name).unlink(missing_ok=True)
    if repository.check_copy.is_dir() and not any(repository.check_copy.iterdir()):
        repository.check_copy.rmdir()


def install_names_check(target: Path) -> int:
    repository = Repository(target)
    if not repository.found:
        print(f"  ERROR: {target} is not a git repository with a working tree", file=sys.stderr)
        return 1
    if problem := copy_check(repository):
        print(f"  ERROR: the check does not run ({problem}), so no hook was changed", file=sys.stderr)
        return 1
    if not repository.own_hooks:
        print(f"  core.hooksPath or a link points to {repository.hooks}. The check goes in front of the hooks there and does\n"
              "  nothing in other repositories. A tool that rewrites those hooks removes it: run this again then.")
    try:
        repository.hooks.mkdir(parents=True, exist_ok=True)
        ignore_project_list(repository)
    except OSError as error:
        print(f"  ERROR: cannot prepare the repository: {error.strerror}", file=sys.stderr)
        return 1
    done = [update_hook(repository.hooks / name, repository.shown(name), "private-names check")
            for name in NAMES_BLOCKS]
    if not set_names_check(repository, True):
        print(f"  ERROR: git could not set {NAMES_KEY}, so the hooks do not check this repository", file=sys.stderr)
        return 1
    note_visibility(repository)
    return 0 if all(done) else 1


def remove_names_check(target: Path) -> int:
    repository = Repository(target)
    if not repository.found:
        print(f"  ERROR: {target} is not a git repository with a working tree", file=sys.stderr)
        return 1
    if not set_names_check(repository, False):
        print(f"  ERROR: git could not unset {NAMES_KEY}, so the check is still on", file=sys.stderr)
        return 1
    remove_check_copy(repository)
    if not repository.own_hooks:
        print(f"  Turned off here. The block in {repository.hooks} stays, other repositories may use it.")
        return 0
    failed = False
    for name in NAMES_BLOCKS:
        hook = repository.hooks / name
        try:
            if hook.is_symlink() or not hook.is_file():
                continue
            old = hook.read_bytes().decode("utf-8")
            new = drop_block(old, NAMES_BEGIN, NAMES_END)
            if new == old:
                continue
            if new == CREATED_HOOK:
                hook.unlink()
            else:
                write_hook(hook, new)
        except (HookRefusal, OSError, UnicodeDecodeError) as error:
            print(f"  REFUSED: {repository.shown(name)} was not changed: {type(error).__name__}", file=sys.stderr)
            failed = True
        else:
            print(f"  Removed: {repository.shown(name)} (private-names check)")
    return 1 if failed else 0


def install_fallback(target: Path) -> int:
    hooks = target / ".git" / "hooks"
    if not hooks.is_dir():
        print("  Skipped: git hooks (not a git repository)")
        return 0
    if hooks.resolve() != hooks.parent.resolve() / "hooks":
        # The fallback acts in every repository that runs it, so it stays out of a shared directory.
        print("  REFUSED: .git/hooks is a link, and other repositories may use it. The fallback was not installed.",
              file=sys.stderr)
        return 1
    done = update_hook(hooks / "pre-commit", ".git/hooks/pre-commit", "fallback")
    if (hooks / "pre-commit.backup").exists():
        print("  Note: .git/hooks/pre-commit.backup is a hook that an earlier version set aside. Git does not\n"
              "  run it. To get it back, rename it to pre-commit and run this again: both then run.")
    repository = Repository(target)
    if repository.found and not repository.own_hooks:
        print(f"  Note: git runs the hooks in {repository.hooks} (core.hooksPath or a link), not those of this repository.")
    if carries_private_names_check(target) and repository.found:
        if repository.own_hooks:
            return max(install_names_check(target), 0 if done else 1)
        print("  Not installed: the private-names check. To add it to that directory: ai-toolkit private-names install")
    return 0 if done else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the ai-toolkit Git hooks.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--private-names", action="store_true", help="install only the private-names check")
    mode.add_argument("--remove-private-names", action="store_true", help="remove the private-names check")
    parser.add_argument("target", nargs="?", type=Path, default=Path.cwd(), help="default: current directory")
    arguments = parser.parse_args()
    if arguments.private_names:
        return install_names_check(arguments.target)
    if arguments.remove_private_names:
        return remove_names_check(arguments.target)
    return install_fallback(arguments.target)


if __name__ == "__main__":
    sys.exit(main())
