# SPDX-License-Identifier: Apache-2.0
# Copyright 2024-2026 Lukasz Krzemien (biuro@softspark.eu)
# Source: https://github.com/softspark/ai-toolkit

"""A transaction holds more files open than a plain macOS shell allows by default."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("resource")

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
DEFAULT_OF_MACOS = 256

WRITE_MANY = """
import resource, sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import secure_fs

hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
resource.setrlimit(resource.RLIMIT_NOFILE, (int(sys.argv[3]), hard))
root = Path(sys.argv[2])
transaction = secure_fs.SecureTransaction(
    [secure_fs.SecureDestination(root / f"d{n}" / "file", root, "file") for n in range(300)]
)
transaction.materialize_parents()
transaction.close()
print(len(list(root.iterdir())))
"""


def test_a_transaction_over_the_default_limit_of_open_files_goes_through(tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-c", WRITE_MANY, str(SCRIPTS), str(tmp_path.resolve()), str(DEFAULT_OF_MACOS)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "300"
