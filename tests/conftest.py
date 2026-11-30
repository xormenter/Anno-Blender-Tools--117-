from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

_VENV = Path(__file__).resolve().parent.parent / ".venv"


def pytest_configure(config: pytest.Config) -> None:
    # Blender tests run inside Blender's own Python (bpy already loaded); everything else must use .venv.
    if "bpy" in sys.modules:
        return
    if Path(sys.prefix).resolve() != _VENV.resolve():
        raise pytest.UsageError(
            rf"Run tests with the project venv: .venv\Scripts\python -m pytest ... (running under {sys.prefix})"
        )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_corpus = pytest.mark.skip(reason="ANNO117_GAME_DIR not set")
    skip_slow = pytest.mark.skip(reason="set ANNO117_SLOW=1 to run slow tests")
    for item in items:
        if "corpus" in item.keywords and not os.environ.get("ANNO117_GAME_DIR"):
            item.add_marker(skip_corpus)
        if "slow" in item.keywords and os.environ.get("ANNO117_SLOW") != "1":
            item.add_marker(skip_slow)
