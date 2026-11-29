from __future__ import annotations

import os
import random
import time
from pathlib import Path

import bpy
import numpy as np
import pytest
from model_helpers import DIR, lod_infos, material, model_asset, model_ctx  # noqa: F401
from part_helpers import extract_ctx, item, round_trip, update

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.mapper_registry import MapperRegistry
from anno117_tools.bridge.mapping.model_mapper import ModelMapper
from anno117_tools.bridge.mapping.model_mesh_flow import PLACEHOLDER_NAME
from anno117_tools.core.codecs.asset_reader import read_asset
from anno117_tools.core.domain.data_path import DataPath
from anno117_tools.core.domain.element import ChildList, Element, FieldValue
from anno117_tools.core.infra.settings import Settings
from anno117_tools.core.schema.schema_registry import SchemaRegistry
from anno117_tools.core.vfs.directory_source import DirectorySource
from anno117_tools.core.vfs.layered_file_system import LayeredFileSystem


def _model(file_name: str = f"{DIR}/a_lod0.rdm", uid: str = "m0", with_infos: bool = True) -> Element:
    lists = [ChildList("Materials", (material("ma", "mat_a"), material("mb", "mat_b")))]
    if with_infos:
        lists.append(lod_infos(5))
    return item(
        "MODEL",
        uid,
        (
            FieldValue("Name", "wall"),
            FieldValue("FileName", file_name),
            FieldValue("AABBMin", (-0.5, -0.5, -0.5)),
            FieldValue("AABBMax", (0.5, 0.5, 0.5)),
        ),
        lists=tuple(lists),
    )


def _obj(root: bpy.types.Object) -> bpy.types.Object:
    return next(o for o in root.children if o.anno.kind == kinds.MODEL)


def _first_model(asset_out: object) -> Element:
    return asset_out.graphics.root.items("Config")[0].items("Models")[0]  # type: ignore[attr-defined,no-any-return]


def test_build_extract_unchanged(model_ctx: BuildContext) -> None:  # noqa: F811
    asset = model_asset(_model())
    root, out = round_trip(asset, model_ctx)
    obj = _obj(root)
    assert obj.name == "wall" and obj.data.name == "a_lod0"
    assert [s.material.name for s in obj.material_slots] == ["mat_a", "mat_b"]
    assert [i.lod for i in obj.anno.model.lods] == [0, 1]
    assert obj.anno.model.lods[0].mesh == obj.data and obj.anno.model.lods[1].mesh is None
    assert obj.data.anno.data_path == f"{DIR}/a_lod0.rdm" and obj.data.anno.source_hash
    assert not obj.anno.model.skinned
    ex = extract_ctx(model_ctx)
    assert AssetMapper().extract_asset(root, ex) == asset
    assert ex.mesh_exports == [] and out == asset


def test_vertex_edit_exports_mesh(model_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(model_asset(_model()), model_ctx)
    for v in _obj(root).data.vertices:
        v.co.z *= 2.0
    update()
    ex = extract_ctx(model_ctx)
    out = AssetMapper().extract_asset(root, ex)
    assert len(ex.mesh_exports) == 1
    exp = ex.mesh_exports[0]
    assert exp.data_path.text == f"{DIR}/a_lod0.rdm" and exp.vertex_format == "P4h_N4b_G4b_B4b_T2h"
    assert exp.arrays.vertex_count == 24 and exp.source_rdm_meta.startswith("{")
    new = _first_model(out)
    lo, hi = new.value("AABBMin"), new.value("AABBMax")
    # Blender z -> Anno y
    assert np.allclose(lo, (-0.5, -1.0, -0.5), atol=1e-3)  # type: ignore[arg-type]
    assert np.allclose(hi, (0.5, 1.0, 0.5), atol=1e-3)  # type: ignore[arg-type]
    assert new.field("FileName") == _model().field("FileName")


def test_shared_rdm_shares_mesh(model_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(model_asset(_model(uid="m0")), model_ctx)
    first = _obj(root)
    second = ModelMapper().build(_model(uid="m9"), root, model_ctx)
    assert second.data is first.data
    assert len([m for m in bpy.data.meshes if m.name.startswith("a_lod0")]) == 1


def test_fbx_name_resolves_and_is_kept(model_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(model_asset(_model(f"{DIR}/b.fbx", with_infos=False)), model_ctx)
    obj = _obj(root)
    assert obj.data.name == "b" and obj.data.anno.data_path == f"{DIR}/b.fbx"
    for v in obj.data.vertices:
        v.co.x += 1.0
    update()
    ex = extract_ctx(model_ctx)
    out = AssetMapper().extract_asset(root, ex)
    assert ex.mesh_exports[0].data_path.text == f"{DIR}/b.rdm"
    assert _first_model(out).value("FileName") == f"{DIR}/b.fbx"


def test_missing_rdm_placeholder(model_ctx: BuildContext) -> None:  # noqa: F811
    asset = model_asset(_model(f"{DIR}/nope.rdm", with_infos=False))
    root, out = round_trip(asset, model_ctx)
    assert _obj(root).data.name == PLACEHOLDER_NAME
    assert [i.code for i in model_ctx.issues] == ["mesh.missing"]
    assert out == asset


def test_new_mesh_gets_path_and_aabb(model_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(model_asset(_model(with_infos=False)), model_ctx)
    obj = _obj(root)
    mesh = bpy.data.meshes.new("fresh_lod0")
    mesh.from_pydata([(0, 0, 0), (2, 0, 0), (0, 2, 0)], [], [(0, 1, 2)])
    mesh.uv_layers.new(name="UVMap")
    obj.data = mesh
    obj.anno.model.lods.clear()
    update()
    ex = extract_ctx(model_ctx)
    new = _first_model(AssetMapper().extract_asset(root, ex))
    assert new.value("FileName") == "data/base/test/rdm/fresh_lod0.rdm"
    assert ex.mesh_exports[0].data_path.text == "data/base/test/rdm/fresh_lod0.rdm"
    assert np.allclose(new.value("AABBMax"), (2.0, 0.0, 2.0), atol=1e-3)  # type: ignore[arg-type]


def test_material_count_change_drops_lod_infos(model_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(model_asset(_model()), model_ctx)
    _obj(root).material_slots[1].material = None
    update()
    ex = extract_ctx(model_ctx)
    new = _first_model(AssetMapper().extract_asset(root, ex))
    assert not new.has_list("MaterialLODInfos") and "MaterialLODInfos" not in new.order
    assert [i.code for i in ex.issues] == ["model.material_lod_infos_dropped"]


@pytest.mark.corpus
def test_corpus_building_cfgs(corpus_sample) -> None:
    game = os.environ.get("ANNO117_GAME_DIR")
    if not game:
        pytest.skip("ANNO117_GAME_DIR unset")
    root_dir = Path(game)
    files = [p for p in (root_dir / "data/base/graphics").rglob("*.cfg") if "buildings" in p.parts]
    files = [p for p in files if p.stat().st_size < 1_500_000]
    random.Random(26).shuffle(files)
    collection = bpy.data.collections.new("corpus26")
    bpy.context.scene.collection.children.link(collection)
    registry = SchemaRegistry.load_default()
    fs = LayeredFileSystem([DirectorySource(root_dir, "game")])
    models = meshes_total = missing = 0
    started = time.perf_counter()
    for path in corpus_sample(files, light=2, full=12):
        ctx = BuildContext(
            registry=registry,
            mappers=MapperRegistry.discover(),
            fs=fs,
            settings=Settings(game_dir=root_dir, cache_dir=Path()),
            collection=collection,
        )
        asset = read_asset(fs, DataPath.of(path.relative_to(root_dir).as_posix()), registry)
        root = AssetMapper().build_asset(asset, ctx)
        models += sum(1 for o in bpy.data.objects if o.anno.kind in (kinds.MODEL, kinds.CLOTH))
        meshes_total += len(ctx.meshes)
        missing += sum(1 for i in ctx.issues if i.code.startswith("mesh."))
        ex = extract_ctx(ctx)
        AssetMapper().extract_asset(root, ex)
        assert ex.mesh_exports == [], path
        ctx.remove_created()
    print(f"CORPUS models={models} meshes={meshes_total} mesh_issues={missing} s={time.perf_counter() - started:.1f}")
