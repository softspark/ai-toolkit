# SPDX-License-Identifier: Apache-2.0
"""Verify isolation in a fresh pytest process, before test modules are imported."""

import os
import subprocess
import sys
from pathlib import Path


def snapshot(root: Path) -> dict[Path, bytes | None]:
    return {path.relative_to(root): path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")}


def test_install_and_uninstall_leave_inherited_homes_unchanged(tmp_path: Path) -> None:
    tests = Path(__file__).resolve().parents[1]
    probe = tests / "fixtures/home_probe.py"
    env = os.environ.copy()
    inherited = tmp_path / "inherited"
    keys = subprocess.check_output([sys.executable, str(probe), "--prepare", str(inherited)], text=True)
    env.update({key: str(inherited / key) for key in keys.split()})
    before = snapshot(inherited)

    temp = tmp_path / "private temp"
    temp.mkdir()
    env.update(TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp), PROBE_TEMP_ROOT=str(temp))
    subprocess.run([sys.executable, "-m", "pytest", str(probe)], env=env, check=True)

    assert snapshot(inherited) == before
