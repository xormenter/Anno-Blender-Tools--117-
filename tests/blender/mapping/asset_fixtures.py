"""Shared helpers for the T20 tests: real mappers, hand-built assets."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.extract_context import ExtractContext
from anno117_tools.bridge.mapping.group_mapper import GenericGroupMapper
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.part_mapper import PartMapper
from anno117_tools.core.domain.asset_document import AssetDocument, FileType, FloatStyle, ModelAsset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, FieldValue, RawFragment
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem


def orientation(uid: str, pos: tuple[float, float, float], conditions: int = 0, with_scale: bool = True) -> Element:
    fields = [
        FieldValue("ConfigType", "ORIENTATION_TRANSFORM"),
        FieldValue("Conditions", conditions),
        FieldValue("Position", pos),
        FieldValue("Rotation", (0.0, 0.0, 0.0, 1.0)),
    ]
    if with_scale:
        fields.append(FieldValue("Scale", 1.0))
    return Element(spec="ORIENTATION_TRANSFORM", uid=uid, fields=tuple(fields))


def part(uid: str, spec: str, name: str, pos: tuple[float, float, float] | None) -> Element:
    fields = (FieldValue("ConfigType", spec), FieldValue("Name", name))
    if pos is None:
        return Element(spec=spec, uid=uid, fields=fields, order=("ConfigType", "Name"))
    lists = (ChildList("Transformer", (orientation(uid + "t", pos),)),)
    return Element(spec=spec, uid=uid, fields=fields, lists=lists, order=("ConfigType", "Name", "Transformer"))


def make_asset(extra_config: bool = False) -> ModelAsset:
    models = ChildList(
        "Models",
        (part("m0", "MODEL", "roof", (1.0, 2.0, 3.0)), part("m1", "MODEL", "wall", None)),
    )
    collisions = ChildList("Collisions", (part("c0", "COLLISION", "col", (0.5, 0.0, 0.0)),))
    main = Element(
        spec="MAIN",
        uid="main",
        fields=(FieldValue("ConfigType", "MAIN"), FieldValue("Mass", 1.0)),
        lists=(models, collisions),
        raw=(RawFragment(b"<Weird>1</Weird>\r\n"),),
        order=("ConfigType", "Mass", "~0", "Models", "Collisions"),
    )
    unknown = Element(spec="RAW", uid="unk", raw=(RawFragment(b"<ConfigType>NOPE</ConfigType>\r\n"),), order=("~0",))
    config = ChildList("Config", (main, unknown) if extra_config else (main,))
    cfg = Element(spec="CFG_FILE", uid="cfg", lists=(config,), order=("Config",))
    ifo = Element(
        spec="IFO_FILE",
        uid="ifo",
        fields=(FieldValue("Dummy", 1),),
        raw=(RawFragment(b"<A>1</A>\r\n"),),
        order=("Dummy", "~0"),
    )
    fc = Element(spec="FC_FILE", uid="fc", raw=(RawFragment(b"<B>2</B>\r\n"),), order=("~0",))
    return ModelAsset(
        data_path=DataPath.of("data/base/test/asset.cfg"),
        graphics=AssetDocument(FileType.CFG, cfg, FloatStyle.FIXED6, b"\xef\xbb\xbf"),
        info=AssetDocument(FileType.IFO, ifo, FloatStyle.SHORTEST),
        feedback=AssetDocument(FileType.FC, fc, FloatStyle.FIXED6),
    )


@pytest.fixture
def real_ctx() -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("T20")
    bpy.context.scene.collection.children.link(collection)
    ctx = BuildContext(
        registry=SchemaRegistry.load_default(),
        mappers=MapperRegistry([PartMapper(), GenericGroupMapper()]),
        fs=LayeredFileSystem([]),
        settings=Settings(game_dir=None, cache_dir=Path()),
        collection=collection,
    )
    yield ctx
    ctx.remove_created()
    bpy.data.collections.remove(collection)


def extract_ctx(build: BuildContext) -> ExtractContext:
    return ExtractContext(registry=build.registry, mappers=build.mappers, settings=build.settings, depsgraph=None)


def update() -> None:
    bpy.context.view_layer.update()
