"""Regression: the KB ingest module must import without raising, and the corpus
root must resolve from the explicit ``--path``, then ``$SAHANA_KB_PATH``, then an
autodetected ``data/kb``. Before the fix the module computed ``parents[5]`` at
import time, which raised ``IndexError`` inside the slim container (where this file
has fewer than five parents), so ``--path /data/kb`` never ran. Fast tier."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest

from sahana_api.kb.ingest import default_kb_root, resolve_kb_root


def test_module_imports_without_raising() -> None:
    module = importlib.import_module("sahana_api.kb.ingest")
    assert hasattr(module, "resolve_kb_root")


def test_resolve_prefers_the_explicit_path() -> None:
    assert resolve_kb_root(Path("/data/kb")) == Path("/data/kb")


def test_resolve_falls_back_to_the_env_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SAHANA_KB_PATH", "/opt/corpus")
    assert resolve_kb_root(None) == Path("/opt/corpus")


def test_default_root_autodetects_data_kb() -> None:
    # Walking up from the module never indexes out of range; in the repo it finds
    # the data/kb directory, and returns None (no crash) where it does not exist.
    detected = default_kb_root()
    assert detected is None or (detected.name == "kb" and detected.parent.name == "data")
