"""Helpers for the FILE/DECAL/LIGHT/PARTICLE mapper tests."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import bpy
import pytest
from asset_fixtures import extract_ctx, make_asset, orientation, update

from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.decal_mapper import DecalMapper
from anno117_tools.bridge.mapping.file_mapper import FileMapper
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.light_mapper import LightMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.part_mapper import PartMapper
from anno117_tools.bridge.mapping.particle_mapper import ParticleMapper
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.element import ChildList, Element, FieldValue
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

__all__ = ["asset_with", "ctx", "extract_ctx", "item", "round_trip", "update"]


@pytest.fixture
def ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("test")
    bpy.context.scene.collection.children.link(collection)
    build = BuildContext(
        registry=SchemaRegistry.load_default(),
        mappers=MapperRegistry(
            [PartMapper(), GenericGroupMapper(), FileMapper(), DecalMapper(), LightMapper(), ParticleMapper()]
        ),
        fs=LayeredFileSystem([]),
        settings=Settings(game_dir=None, cache_dir=Path()),
        collection=collection,
    )
    yield build
    build.remove_created()
    bpy.data.collections.remove(collection)


def item(
    spec: str,
    uid: str,
    fields: tuple[FieldValue, ...],
    pos: tuple[float, float, float] = (1.0, 2.0, 3.0),
    lists: tuple[ChildList, ...] = (),
) -> Element:
    """A part element with a driving ORIENTATION_TRANSFORM at ``pos``."""
    head = (FieldValue("ConfigType", spec),)
    order = ("ConfigType", *(f.key for f in fields), "Transformer", *(lst.key for lst in lists))
    transformer = ChildList("Transformer", (orientation(uid + "t", pos),))
    return Element(spec=spec, uid=uid, fields=head + fields, lists=(transformer, *lists), order=order)


def asset_with(list_key: str, element: Element) -> ModelAsset:
    """make_asset() whose MAIN has an extra object list ``list_key`` holding ``element``."""
    asset = make_asset()
    cfg = asset.graphics.root
    main = cfg.items("Config")[0]
    main = replace(main, lists=(*main.lists, ChildList(list_key, (element,))), order=(*main.order, list_key))
    cfg = cfg.with_items("Config", (main,))
    return replace(asset, graphics=replace(asset.graphics, root=cfg))


def round_trip(asset: ModelAsset, ctx: BuildContext) -> tuple[bpy.types.Object, ModelAsset]:
    """Build ``asset`` and extract it again."""
    root = AssetMapper().build_asset(asset, ctx)
    update()
    return root, AssetMapper().extract_asset(root, extract_ctx(ctx))
