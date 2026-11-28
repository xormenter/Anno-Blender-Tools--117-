from __future__ import annotations

import bpy
from model_helpers import DIR, make_ctx, model_asset, rdm_bytes
from part_helpers import extract_ctx, item, round_trip

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.core.domain.element import FieldValue

CLOTH_FMT = "P3f_N3f_G3f_B3f_T2f_C4c"


def test_cloth_round_trip() -> None:
    ctx = make_ctx({f"{DIR}/flag.rdm": rdm_bytes(fmt=CLOTH_FMT)})
    try:
        el = item("CLOTH", "c0", (FieldValue("Name", "flag"), FieldValue("FileName", f"{DIR}/flag.rdm")))
        asset = model_asset(el, "Clothes")
        root, out = round_trip(asset, ctx)
        obj = next(o for o in root.children if o.anno.kind == kinds.CLOTH)
        assert obj.data.name == "flag" and obj.data.anno.vertex_format == CLOTH_FMT
        assert out == asset
        for v in obj.data.vertices:
            v.co.x += 1.0
        ex = extract_ctx(ctx)
        AssetMapper().extract_asset(root, ex)
        assert ex.mesh_exports[0].vertex_format == CLOTH_FMT
        assert [i.code for i in ctx.issues] == []
    finally:
        ctx.remove_created()
        bpy.data.collections.remove(ctx.collection)
