from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from tools import dev_paths

_VENV = dev_paths.REPO_ROOT / ".venv"
_NO_GAME = "game_dir not configured (ANNO117_GAME_DIR or game_dir in local_paths.toml)"


def pytest_configure(config: pytest.Config) -> None:
    # Paths from local_paths.toml become environment variables before any test module is imported, so the add-on
    # (which reads ANNO117_* variables) and the tests see the same configuration.
    dev_paths.export_to_environment()
    # Blender tests run inside Blender's own Python (bpy already loaded); everything else must use .venv.
    if "bpy" in sys.modules or os.environ.get("CI"):
        return
    if Path(sys.prefix).resolve() != _VENV.resolve():
        raise pytest.UsageError(
            rf"Run tests with the project venv (.venv/bin/python, or .venv\Scripts\python on Windows) "
            rf"-m pytest ... (running under {sys.prefix})"
        )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_corpus = pytest.mark.skip(reason=_NO_GAME)
    skip_slow = pytest.mark.skip(reason="set ANNO117_SLOW=1 to run slow tests")
    has_game = dev_paths.game_dir() is not None
    for item in items:
        if "corpus" in item.keywords and not has_game:
            item.add_marker(skip_corpus)
        if "slow" in item.keywords and os.environ.get("ANNO117_SLOW") != "1":
            item.add_marker(skip_slow)


@pytest.fixture
def game_dir() -> Path:
    """The unpacked game folder (see tools/dev_paths.py); skips the test when it is not configured."""
    game = dev_paths.game_dir()
    if game is None:
        pytest.skip(_NO_GAME)
    return game
