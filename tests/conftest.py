# SPDX-License-Identifier: Apache-2.0
"""Isolate editor homes before test modules can copy the process environment."""

import tempfile
from pathlib import Path

import pytest


def pytest_configure(config: pytest.Config) -> None:
    home = tempfile.TemporaryDirectory(prefix="pytest-home-")
    config.add_cleanup(home.cleanup)
    env = pytest.MonkeyPatch()
    config.add_cleanup(env.undo)
    for variable in Path(__file__).with_name("home-overrides.txt").read_text(encoding="utf-8").splitlines():
        env.delenv(variable, raising=False)
    env.setenv("HOME", home.name)
    env.setenv("USERPROFILE", home.name)
