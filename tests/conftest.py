from __future__ import annotations

import os

import pytest


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_corpus = pytest.mark.skip(reason="ANNO117_GAME_DIR not set")
    skip_slow = pytest.mark.skip(reason="set ANNO117_SLOW=1 to run slow tests")
    for item in items:
        if "corpus" in item.keywords and not os.environ.get("ANNO117_GAME_DIR"):
            item.add_marker(skip_corpus)
        if "slow" in item.keywords and os.environ.get("ANNO117_SLOW") != "1":
            item.add_marker(skip_slow)
