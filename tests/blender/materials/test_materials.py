"""Blender tests for bridge/materials: build, dedupe, missing textures, extract, preview groups."""

from __future__ import annotations

import dataclasses
from collections.abc import Iterator
from pathlib import Path

import bpy
import pytest

from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.extract_context import ExtractContext
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.materials import preview_updater
from anno117_tools.bridge.materials.image_loader import MISSING_IMAGE_NAME, ImageLoader
from anno117_tools.bridge.materials.material_builder import MaterialBuilder
from anno117_tools.bridge.materials.preview_node_group_factory import PreviewNodeGroupFactory, PreviewState
from anno117_tools.bridge.materials.preview_updater import PreviewUpdater, refresh_material
from anno117_tools.bridge.properties.field_access import find_field
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import Element, FieldValue
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.materials.preview_semantics import PreviewFamily
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.textures.dds_writer import DxgiFormat, write_dds
from anno117_tools.core.validation.issue import Severity
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem

DIFF = "data/test/maps/wall_diff.psd"
NORM = "data/test/maps/wall_norm.psd"


def _write_dds(path: Path, rgba: tuple[int, int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(write_dds([bytes(rgba) * 4], 2, 2, DxgiFormat.R8G8B8A8_UNORM))


def _element(name: str = "wall", diff: str = DIFF, norm: str = NORM, uid: str = "m1") -> Element:
    return Element(
        spec="MATERIAL",
        uid=uid,
        fields=(
            FieldValue("ConfigType", "MATERIAL"),
            FieldValue("Name", name),
            FieldValue("ShaderID", 8),
            FieldValue("cModelDiffTex", diff),
            FieldValue("cDiffuseColor", (0.5, 0.25, 1.0)),
            FieldValue("cModelNormalTex", norm),
        ),
        order=("ConfigType", "Name", "ShaderID", "cModelDiffTex", "cDiffuseColor", "cModelNormalTex"),
    )


@pytest.fixture
def game(tmp_path: Path) -> Path:
    _write_dds(tmp_path / "data/test/maps/wall_diff_0.dds", (200, 100, 50, 255))
    _write_dds(tmp_path / "data/test/maps/wall_norm_0.dds", (128, 128, 255, 100))
    return tmp_path


@pytest.fixture
def ctx(game: Path) -> Iterator[BuildContext]:
    collection = bpy.data.collections.new("T19")
    bpy.context.scene.collection.children.link(collection)
    build = BuildContext(
        registry=SchemaRegistry.load_default(),
        mappers=MapperRegistry([]),
        fs=LayeredFileSystem([DirectorySource(game, "test")]),
        settings=Settings(game_dir=game, cache_dir=game),
        collection=collection,
    )
    yield build
    build.remove_created()
    for group in list(bpy.data.node_groups):
        bpy.data.node_groups.remove(group)
    bpy.data.collections.remove(collection)


def _extract_ctx(build: BuildContext) -> ExtractContext:
    return ExtractContext(registry=build.registry, mappers=build.mappers, settings=build.settings, depsgraph=None)


def test_build_stores_element_and_loads_textures(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(), ctx, None)
    assert mat.name.startswith("wall")
    assert mat.anno.generated_tree
    item = find_field(mat.anno.element.fields, "cModelDiffTex")
    assert item is not None and item.image is not None
    assert item.image.anno.data_path == DIFF
    assert item.image.colorspace_settings.name == "sRGB"
    norm = find_field(mat.anno.element.fields, "cModelNormalTex")
    assert norm is not None and norm.image.colorspace_settings.name == "Non-Color"
    assert [str(f.name) for f in mat.anno.element.fields][:3] == ["ConfigType", "Name", "ShaderID"]
    types = {n.bl_idname for n in mat.node_tree.nodes}
    assert {"ShaderNodeTexImage", "ShaderNodeGroup", "ShaderNodeOutputMaterial"} <= types


def test_dedupe_identical_materials(ctx: BuildContext) -> None:
    builder = MaterialBuilder()
    a = builder.build(_element(), ctx, None)
    b = builder.build(dataclasses.replace(_element(), uid="other"), ctx, None)
    c = builder.build(_element(name="other"), ctx, None)
    assert a is b
    assert c is not a


def test_missing_texture_placeholder_and_issue(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(diff="data/test/maps/none.psd"), ctx, None)
    item = find_field(mat.anno.element.fields, "cModelDiffTex")
    assert item is not None and item.image is not None
    assert item.image.name.startswith(MISSING_IMAGE_NAME)
    assert [i.code for i in ctx.issues] == ["texture.missing"]
    assert ctx.issues[0].severity is Severity.WARNING
    ex = _extract_ctx(ctx)
    MaterialBuilder().extract(mat, ex)
    assert ex.image_exports == []


def test_image_loader_dedupes(ctx: BuildContext) -> None:
    loader = ImageLoader(ctx)
    first = loader.load(DIFF, "diffuse")
    assert first is not None
    assert loader.load(DIFF, "diffuse") is first
    ctx.images.clear()
    assert loader.load(DIFF.upper(), "diffuse") is first
    assert loader.load("", "diffuse") is None


def test_extract_unchanged_equals_input(ctx: BuildContext) -> None:
    element = _element()
    mat = MaterialBuilder().build(element, ctx, None)
    ex = _extract_ctx(ctx)
    out = MaterialBuilder().extract(mat, ex)
    assert out.fields == element.fields
    assert out.order == element.order
    assert ex.image_exports == []


def test_replaced_image_is_exported(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(), ctx, None)
    new = bpy.data.images.new("fresh paint", 4, 4)
    item = find_field(mat.anno.element.fields, "cModelDiffTex")
    assert item is not None
    item.image = new
    ex = _extract_ctx(ctx)
    out = MaterialBuilder().extract(mat, ex, DataPath.of("data/mod/house"))
    assert out.value("cModelDiffTex") == "data/mod/house/maps/fresh_paint_diffuse.psd"
    assert len(ex.image_exports) == 1
    assert ex.image_exports[0].image is new and ex.image_exports[0].role == "diffuse"
    bpy.data.images.remove(new)


def test_replaced_by_known_image_only_updates_path(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(), ctx, None)
    item = find_field(mat.anno.element.fields, "cModelDiffTex")
    norm = find_field(mat.anno.element.fields, "cModelNormalTex")
    assert item is not None and norm is not None
    item.image = norm.image
    ex = _extract_ctx(ctx)
    out = MaterialBuilder().extract(mat, ex)
    assert out.value("cModelDiffTex") == NORM
    assert ex.image_exports == []


def test_preview_group_once_per_family(ctx: BuildContext) -> None:
    builder = MaterialBuilder()
    builder.build(_element(), ctx, None)
    builder.build(_element(name="b"), ctx, None)
    names = [g.name for g in bpy.data.node_groups if g.name.startswith("AnnoPreview_")]
    assert names == ["AnnoPreview_PBR_v1"]
    factory = PreviewNodeGroupFactory()
    for family in PreviewFamily:
        assert factory.group_for(family) is factory.group_for(family)
    assert len([g for g in bpy.data.node_groups if g.name.startswith("AnnoPreview_")]) == len(PreviewFamily)


def test_old_group_version_is_replaced(ctx: BuildContext) -> None:
    bpy.data.node_groups.new("AnnoPreview_PBR_v0", "ShaderNodeTree")
    PreviewNodeGroupFactory().group_for(PreviewFamily.PBR)
    assert bpy.data.node_groups.get("AnnoPreview_PBR_v0") is None


def _night_value(mat: bpy.types.Material) -> float:
    node = next(n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeGroup")
    return float(node.inputs["Night"].default_value)


def test_night_switch_changes_group_input(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(), ctx, None)
    assert _night_value(mat) == 0.0
    PreviewNodeGroupFactory().rebuild(mat, PreviewState(night=True, player_color=(1.0, 0.0, 0.0)))
    assert _night_value(mat) == 1.0
    updater = PreviewUpdater()
    updater.refresh(mat)
    scene = bpy.context.scene
    scene.anno_project.night_preview = True
    try:
        updater.refresh_changed()
        assert _night_value(mat) == 1.0
        scene.anno_project.night_preview = False
        updater.refresh_changed()
        assert _night_value(mat) == 0.0
    finally:
        scene.anno_project.night_preview = False


def test_field_change_rebuilds_tree(ctx: BuildContext) -> None:
    mat = MaterialBuilder().build(_element(), ctx, None)
    updater = PreviewUpdater()
    updater.refresh(mat)
    assert updater.refresh_changed() == 0
    item = find_field(mat.anno.element.fields, "cModelNormalTex")
    assert item is not None
    item.image = None
    assert updater.refresh_changed() == 1
    assert sum(1 for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage") == 1
    item.image = bpy.data.images[0]
    refresh_material(mat)
    assert sum(1 for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeTexImage") == 2


def _marked() -> list[object]:
    return [h for h in bpy.app.handlers.depsgraph_update_post if getattr(h, "_anno_preview_handler", False)]


def test_handler_register_unregister() -> None:
    preview_updater.register_extra()
    preview_updater.register_extra()
    assert len(_marked()) == 1
    preview_updater.unregister_extra()
    assert not _marked()


def test_preview_failure_is_isolated(ctx: BuildContext, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(self: PreviewNodeGroupFactory, mat: bpy.types.Material, state: PreviewState | None = None) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr(PreviewNodeGroupFactory, "rebuild", boom)
    mat = MaterialBuilder().build(_element(), ctx, None)
    assert mat is not None
    assert "material.preview_failed" in [i.code for i in ctx.issues]
