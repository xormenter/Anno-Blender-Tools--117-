from __future__ import annotations

from part_helpers import (
    asset_with,
    ctx,  # noqa: F401
    extract_ctx,
    item,
    round_trip,
    update,
)

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.decal_plane import get_unit_plane_mesh
from anno117_tools.core.domain.element import ChildList, Element, FieldValue


def _mat(uid: str, name: str) -> Element:
    return Element(
        spec="MATERIAL",
        uid=uid,
        fields=(FieldValue("ConfigType", "MATERIAL"), FieldValue("Name", name)),
        order=("ConfigType", "Name"),
    )


DECAL = item(
    "DECAL",
    "d0",
    (FieldValue("Name", "road"), FieldValue("Extents", (2.0, 1.0, 3.0))),
    lists=(ChildList("Materials", (_mat("ma", "mat_a"), _mat("mb", "mat_b"))),),
)


def test_unit_plane_is_shared() -> None:
    mesh = get_unit_plane_mesh()
    assert mesh.name == "AnnoDecalPlane"
    assert get_unit_plane_mesh() is mesh
    assert max(abs(c) for v in mesh.vertices for c in v.co[:2]) == 1.0


def test_build_and_round_trip(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Decals", DECAL)
    root, out = round_trip(asset, ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.DECAL)
    assert obj.data is get_unit_plane_mesh()
    assert tuple(round(c, 5) for c in obj.scale) == (2.0, 3.0, 1.0)
    assert [s.material.name for s in obj.material_slots] == ["mat_a", "mat_b"]
    assert out == asset


def test_scale_changes_extents(ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(asset_with("Decals", DECAL), ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.DECAL)
    obj.scale = (4.0, 3.0, 1.0)
    update()
    out = AssetMapper().extract_asset(root, extract_ctx(ctx))
    new = out.graphics.root.items("Config")[0].items("Decals")[0]
    field = new.field("Extents")
    assert field is not None
    assert field.value == (4.0, 1.0, 3.0)
    assert field.text is None
    assert new.items("Transformer") == DECAL.items("Transformer")
