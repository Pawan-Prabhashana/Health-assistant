"""Every package must import on its own, which keeps import cycles out."""

from __future__ import annotations

import pkgutil
import subprocess
import sys

import pytest

import sahana_api

_MODULES = [info.name for info in pkgutil.iter_modules(sahana_api.__path__, "sahana_api.")]


@pytest.mark.parametrize("name", _MODULES)
def test_imports_in_a_fresh_interpreter(name: str) -> None:
    result = subprocess.run(
        [sys.executable, "-c", f"import {name}"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
