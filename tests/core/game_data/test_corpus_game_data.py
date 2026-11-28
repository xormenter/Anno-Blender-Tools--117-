from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from anno117_tools.core.game_data.asset_index import AssetIndex
from anno117_tools.core.game_data.condition_catalog import ConditionCatalog
from anno117_tools.core.game_data.sequence_catalog import SequenceCatalog, SequenceId


def _game_dir() -> Path:
    return Path(os.environ["ANNO117_GAME_DIR"])


@pytest.mark.corpus
def test_asset_index_on_game_builds_fast_and_is_large() -> None:
    game = _game_dir()
    start = time.perf_counter()
    index = AssetIndex.build(game / "data" / "base" / "config" / "export" / "assets.xml")
    elapsed = time.perf_counter() - start
    assert len(index) > 40_000
    assert elapsed < 5.0


@pytest.mark.corpus
def test_asset_index_resolves_known_guid() -> None:
    index = AssetIndex.build(_game_dir() / "data" / "base" / "config" / "export" / "assets.xml")
    assert index.name(1000212) == "Collectable Flotsam Water"
    for dangling in (28573, 28631, 29570):
        # R3 section 6 lists these feedback GUIDs as dangling in vanilla: lookups must return None.
        assert index.name(dangling) is None


@pytest.mark.corpus
def test_condition_catalog_on_game_has_at_least_28_names() -> None:
    catalog = ConditionCatalog.build(_game_dir())
    assert len(catalog.items()) >= 28


@pytest.mark.corpus
def test_sequence_catalog_resolves_r3_example() -> None:
    catalog = SequenceCatalog.build(_game_dir() / "data" / "base" / "config" / "game" / "datasets.xml")
    assert catalog.label(SequenceId(251733507)) == "Building / Cook (15)"
