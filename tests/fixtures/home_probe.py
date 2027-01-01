# SPDX-License-Identifier: Apache-2.0
"""Run the same offline install and uninstall from pytest and Bats."""

import os
import subprocess
import sys
from pathlib import Path


TESTS = Path(__file__).resolve().parents[1]
SCRIPTS = TESTS.parent / "scripts"
REQUIRED = {"CODEX_HOME", "COPILOT_HOME", "CODEX_SQLITE_HOME", "CLAUDE_CONFIG_DIR"}
PROFILE_KEYS = set((TESTS / "home-overrides.txt").read_text(encoding="utf-8").splitlines())
INITIAL_ENV = {key: os.environ[key] for key in PROFILE_KEYS | {"HOME", "USERPROFILE"} if key in os.environ}
INITIAL_HOME = Path.home()


def prepare_profiles(root: Path) -> None:
    """Give both runners the same marked directories and a real global Git config."""
    sys.path.insert(0, str(SCRIPTS))
    from install_git_hooks import with_names_check

    keys = PROFILE_KEYS | {"HOME", "USERPROFILE", "GIT_CONFIG_GLOBAL"}
    for key in keys - {"GIT_CONFIG_GLOBAL"}:
        profile = root / key
        profile.mkdir(parents=True)
        (profile / "marker").write_text("keep me\n", encoding="utf-8")

    hooks = root / "shared hooks"
    hooks.mkdir()
    for name in ("pre-commit", "pre-push"):
        hook = hooks / name
        hook.write_bytes(b"#!/bin/sh\n# keep me\n")
        hook.chmod(0o755)
        hook.write_bytes(with_names_check(hook).encode("utf-8"))
    subprocess.run(["git", "config", "--file", str(root / "GIT_CONFIG_GLOBAL"),
                    "core.hooksPath", str(hooks)], check=True)
    print(*sorted(keys))


def test_install_and_uninstall() -> None:
    # pytest creates the suite home below the private temp root of this subprocess.
    root = Path(os.environ["PROBE_TEMP_ROOT"]).resolve()
    home = INITIAL_HOME.resolve()
    assert home.parent == root and home.name.startswith("pytest-home-")
    check_harness_home(home)


def check_harness_home(home: Path, *, from_bats: bool = False) -> None:
    if not __debug__:
        raise RuntimeError("The home probe requires assertions before installation")
    assert REQUIRED <= PROFILE_KEYS
    assert home.is_absolute() and home.is_dir()
    for env in (INITIAL_ENV, os.environ):
        assert not PROFILE_KEYS.intersection(env)
        profile = Path(env["USERPROFILE"])
        assert profile.is_absolute() and profile.samefile(home)
        # Bats checks the POSIX HOME before MSYS converts native process paths.
        if os.name != "nt" or not from_bats:
            assert Path(env["HOME"]).samefile(home)
    assert INITIAL_HOME.samefile(home) and Path.home().samefile(home)
    verify_editor_files(home)


def verify_editor_files(home: Path) -> None:
    # Claude installs by default under HOME. This install has no tracked MCP
    # templates and uses neither CLAUDE_CONFIG_DIR nor CODEX_SQLITE_HOME.
    files = (
        home / ".claude/CLAUDE.md",
        home / ".claude/settings.json",
        home / ".codex/AGENTS.md",
        home / ".codex/hooks.json",
        home / ".copilot/copilot-instructions.md",
        home / ".copilot/hooks/ai-toolkit.json",
        home / ".softspark/ai-toolkit/state.json",
    )
    subprocess.run([sys.executable, str(SCRIPTS / "install.py"), "--editors", "codex,copilot"], check=True)
    for path in files:
        assert path.is_file() and path.stat().st_size, path
    subprocess.run([sys.executable, str(SCRIPTS / "uninstall.py"), "--global", "--yes"], check=True)
    for path in files:
        assert not path.exists(), path


if __name__ == "__main__":
    if sys.argv[1] == "--prepare":
        prepare_profiles(Path(sys.argv[2]).resolve())
    elif "BATS_SUITE_TMPDIR" in os.environ:
        check_harness_home(Path(sys.argv[1]), from_bats=True)
    else:
        raise SystemExit("Run this probe through Bats or pytest")
