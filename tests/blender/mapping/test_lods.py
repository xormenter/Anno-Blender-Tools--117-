from __future__ import annotations

import bpy
from model_helpers import DIR, material, model_asset, model_ctx  # noqa: F401
from part_helpers import extract_ctx, item, update

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.lod_tools import load_lods, set_active_lod
from anno117_tools.core.domain.element import ChildList, FieldValue


def _root(ctx: BuildContext) -> bpy.types.Object:
    el = item(
        "MODEL",
        "m0",
        (FieldValue("Name", "wall"), FieldValue("FileName", f"{DIR}/a_lod0.rdm")),
        lists=(ChildList("Materials", (material("ma", "mat_a"), material("mb", "mat_b"))),),
    )
    return AssetMapper().build_asset(model_asset(el), ctx)


def test_load_and_swap(model_ctx: BuildContext) -> None:  # noqa: F811
    obj = next(o for o in _root(model_ctx).children if o.anno.kind == kinds.MODEL)
    assert not set_active_lod(obj, 1)
    assert load_lods(obj, model_ctx) == 1
    assert load_lods(obj, model_ctx) == 0
    lod0 = obj.data
    assert set_active_lod(obj, 1)
    assert obj.data.name == "a_lod1" and obj.anno.model.active_lod == 1
    assert [s.material.name for s in obj.material_slots] == ["mat_a", "mat_b"]
    assert set_active_lod(obj, 0) and obj.data == lod0


def test_unchanged_lods_export_nothing_and_edit_exports_lod1(model_ctx: BuildContext) -> None:  # noqa: F811
    root = _root(model_ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.MODEL)
    load_lods(obj, model_ctx)
    update()
    ex = extract_ctx(model_ctx)
    AssetMapper().extract_asset(root, ex)
    assert ex.mesh_exports == []
    for v in obj.anno.model.lods[1].mesh.vertices:
        v.co.y += 0.5
    ex = extract_ctx(model_ctx)
    AssetMapper().extract_asset(root, ex)
    assert [e.data_path.text for e in ex.mesh_exports] == [f"{DIR}/a_lod1.rdm"]
    assert obj.data.name == "a_lod0"
