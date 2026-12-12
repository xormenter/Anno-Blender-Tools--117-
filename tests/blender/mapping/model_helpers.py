"""Helpers for the MODEL/CLOTH/LOD mapper tests: a memory game dir with synthetic rdm files."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import bpy
import numpy as np
import pytest
from asset_fixtures import make_asset

from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.cloth_mapper import ClothMapper
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.model_mapper import ModelMapper
from anno117_tools.bridge.mapping.part_mapper import PartMapper
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.element import ChildList, Element, FieldValue
from anno117_tools.core.geometry.rdm_mesh_writer import write_rdm_mesh
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.core.geometry.vertex_welder import weld
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem
from anno117_tools.core.vfs.memory_source import MemorySource
from tests.core.geometry._mesh_helpers import cube_corners

STATIC = "P4h_N4b_G4b_B4b_T2h"
DIR = "data/base/test/rdm"


def rdm_bytes(materials: tuple[int, ...] = (0,) * 12, fmt: str = STATIC, scale: float = 1.0) -> bytes:
    """A cube rdm (``scale`` stretches it) with one submesh per used material slot."""
    corners = cube_corners(materials)
    corners.positions = (corners.positions * np.float32(scale)).astype(np.float32)
    vf = VertexFormat.parse(fmt)
    return write_rdm_mesh(weld(corners, vf), vf, max(materials) + 1, None)


def make_ctx(files: dict[str, bytes]) -> BuildContext:
    collection = bpy.data.collections.new("test")
    bpy.context.scene.collection.children.link(collection)
    return BuildContext(
        registry=SchemaRegistry.load_default(),
        mappers=MapperRegistry([PartMapper(), GenericGroupMapper(), ModelMapper(), ClothMapper()]),
        fs=LayeredFileSystem([MemorySource(files)]),
        settings=Settings(game_dir=None, cache_dir=Path()),
        collection=collection,
    )


@pytest.fixture
def model_ctx() -> Iterator[BuildContext]:
    ctx = make_ctx(
        {
            f"{DIR}/a_lod0.rdm": rdm_bytes((0, 1) * 6),
            f"{DIR}/a_lod1.rdm": rdm_bytes((0, 1) * 6, scale=0.9),
            f"{DIR}/b.rdm": rdm_bytes(),
        }
    )
    yield ctx
    ctx.remove_created()
    bpy.data.collections.remove(ctx.collection)


def material(uid: str, name: str) -> Element:
    return Element(
        spec="MATERIAL",
        uid=uid,
        fields=(FieldValue("ConfigType", "MATERIAL"), FieldValue("Name", name)),
        order=("ConfigType", "Name"),
    )


def lod_infos(count: int) -> ChildList:
    return ChildList(
        "MaterialLODInfos", tuple(Element(spec="MODEL_MaterialLODInfo", uid=f"li{i}") for i in range(count))
    )


def model_asset(element: Element, key: str = "Models") -> ModelAsset:
    """make_asset() whose MAIN has exactly one object list ``key`` holding ``element``."""
    asset = make_asset()
    main = asset.graphics.root.items("Config")[0]
    main = replace(
        main,
        lists=(ChildList(key, (element,)),),
        order=("ConfigType", "Mass", "~0", key),
    )
    cfg = asset.graphics.root.with_items("Config", (main,))
    return replace(asset, graphics=replace(asset.graphics, root=cfg))
