"""Fixtures for the service tests: a temp game folder with a synthetic asset, a temp mod folder."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

import bpy
import pytest

from anno117_tools.core.codecs.asset_reader import asset_files
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, FieldValue, RawFragment
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from tools.dev_paths import FIXTURES_DIR

sys.path.insert(0, str(Path(__file__).parent.parent / "mapping"))

from asset_fixtures import make_asset
from part_helpers import item

RDM_FIXTURE = FIXTURES_DIR / "rdm" / "static_tri.rdm"
CFG = DataPath.of("data/base/test/asset.cfg")
RDM = DataPath.of("data/base/test/tri.rdm")


@dataclass(slots=True)
class Env:
    game: Path
    mod: Path
    cache: Path
    asset: ModelAsset

    @property
    def cfg_file(self) -> Path:
        return self.game / "data" / "base" / "test" / "asset.cfg"


def _with_part(asset: ModelAsset, list_key: str, element: Element) -> ModelAsset:
    main = asset.graphics.root.items("Config")[0]
    if main.has_list(list_key):
        lists = tuple(ChildList(lst.key, (*lst.items, element)) if lst.key == list_key else lst for lst in main.lists)
        main = replace(main, lists=lists)
    else:
        main = replace(main, lists=(*main.lists, ChildList(list_key, (element,))), order=(*main.order, list_key))
    cfg = asset.graphics.root.with_items("Config", (main,))
    return replace(asset, graphics=replace(asset.graphics, root=cfg))


def synthetic_asset() -> ModelAsset:
    """Model with a rdm, a file, a light, an ifo and an fc."""
    asset = make_asset()
    ifo = Element(spec="IFO_FILE", uid="ifo", raw=(RawFragment(b"<A>1</A>"),), order=("~0",))
    asset = replace(asset, info=replace(asset.info, root=ifo))
    model = item("MODEL", "m9", (FieldValue("Name", "tri"), FieldValue("FileName", RDM.text)))
    sub = item("FILE", "f0", (FieldValue("Name", "sub"), FieldValue("FileName", "data/base/test/sub.cfg")))
    light = item(
        "LIGHT",
        "l0",
        (FieldValue("Type", 0), FieldValue("Name", "lamp"), FieldValue("Diffuse", (0.5, 0.25, 0.125, 1.0))),
    )
    for key, element in (("Models", model), ("Files", sub), ("Lights", light)):
        asset = _with_part(asset, key, element)
    return asset


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Env]:
    game, mod, cache = tmp_path / "game", tmp_path / "mod", tmp_path / "cache"
    (game / "data" / "shaders").mkdir(parents=True)
    mod.mkdir()
    monkeypatch.setenv("ANNO117_GAME_DIR", str(game))
    monkeypatch.setenv("ANNO117_CACHE_DIR", str(cache))
    asset = synthetic_asset()
    for path, data in asset_files(asset, SchemaRegistry.load_default()).items():
        target = game.joinpath(*path.text.split("/"))
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    shutil.copy(RDM_FIXTURE, game.joinpath(*RDM.text.split("/")))
    scene = bpy.context.scene
    scene.anno_project.mod_root = str(mod)
    before = {
        name: set(getattr(bpy.data, name).keys())
        for name in ("objects", "collections", "meshes", "materials", "images")
    }
    yield Env(game, mod, cache, asset)
    scene.anno_project.mod_root = ""
    scene.anno_project.issues.clear()
    for name, keep in before.items():
        block = getattr(bpy.data, name)
        for key in [k for k in block.keys() if k not in keep]:  # noqa: SIM118
            block.remove(block[key])
