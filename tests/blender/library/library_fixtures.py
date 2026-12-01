"""Fixtures for the library tests: a synthetic game folder with three cfgs (``mid`` uses ``leaf`` as sub-file)."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from tools.dev_paths import FIXTURES_DIR

sys.path.insert(0, str(Path(__file__).parent.parent / "mapping"))

from asset_fixtures import make_asset
from part_helpers import item

from anno117_tools.core.codecs.asset_reader import asset_files
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, FieldValue, RawFragment
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.library.library_index import LibraryIndex, bulk_stats
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

RDM_FIXTURE = FIXTURES_DIR / "rdm" / "static_tri.rdm"
FOLDER = "data/base/graphics/props"
RDM = DataPath.of(f"{FOLDER}/tri.rdm")
LEAF = DataPath.of(f"{FOLDER}/leaf.cfg")
MID = DataPath.of(f"{FOLDER}/mid.cfg")
SOLO = DataPath.of(f"{FOLDER}/solo.cfg")


@dataclass(slots=True)
class LibEnv:
    game: Path
    cache_root: Path
    settings: Settings
    fs: LayeredFileSystem
    index: LibraryIndex


def _asset(data_path: DataPath, sub_file: DataPath | None) -> dict[DataPath, bytes]:
    asset = make_asset()
    main = asset.graphics.root.items("Config")[0]
    model = item("MODEL", "m9", (FieldValue("Name", "tri"), FieldValue("FileName", RDM.text)))
    lists = [lst if lst.key != "Models" else ChildList("Models", (*lst.items, model)) for lst in main.lists]
    order = main.order
    if sub_file is not None:
        sub = item("FILE", "f0", (FieldValue("Name", "sub"), FieldValue("FileName", sub_file.text)))
        lists.append(ChildList("Files", (sub,)))
        order = (*order, "Files")
    main = replace(main, lists=tuple(lists), order=order)
    cfg = asset.graphics.root.with_items("Config", (main,))
    ifo = Element(spec="IFO_FILE", uid="ifo", raw=(RawFragment(b"<A>1</A>"),), order=("~0",))
    asset = replace(
        asset, data_path=data_path, graphics=replace(asset.graphics, root=cfg), info=replace(asset.info, root=ifo)
    )
    return asset_files(asset, SchemaRegistry.load_default())


@pytest.fixture
def lib_env(tmp_path: Path) -> Iterator[LibEnv]:
    game, cache = tmp_path / "game", tmp_path / "cache" / "fp"
    (game / "data" / "shaders").mkdir(parents=True)
    for path, sub in ((LEAF, None), (MID, LEAF), (SOLO, None)):
        for file_path, data in _asset(path, sub).items():  # cfg plus ifo / fc: the library must ignore the latter
            target = game.joinpath(*file_path.text.split("/"))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
    shutil.copy(RDM_FIXTURE, game.joinpath(*RDM.text.split("/")))
    fs = LayeredFileSystem([DirectorySource(game, "game")])
    index = LibraryIndex(tmp_path / "index.sqlite")
    paths, stats = bulk_stats(fs)
    index.refresh(fs, paths, stats)
    settings = Settings(game_dir=game, cache_dir=tmp_path / "cache", worker_count=1)
    yield LibEnv(game, cache, settings, fs, index)
    index.close()
