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
from anno117_tools.core.domain.element import Element, FieldValue


def _light(type_: int) -> Element:
    return item(
        "LIGHT",
        "l0",
        (
            FieldValue("Type", type_),
            FieldValue("Name", "lamp"),
            FieldValue("Diffuse", (0.5, 0.25, 0.125, 1.0)),
            FieldValue("Range", 4.0),
            FieldValue("Phi", 0.75),
        ),
    )


def test_point_round_trip_and_colour_edit(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Lights", _light(0))
    root, out = round_trip(asset, ctx)
    assert out == asset
    obj = next(o for o in root.children if o.anno.kind == kinds.LIGHT)
    assert obj.data.type == "POINT"
    assert obj.data.cutoff_distance == 4.0
    obj.data.color = (1.0, 0.0, 0.0)
    update()
    new = AssetMapper().extract_asset(root, extract_ctx(ctx)).graphics.root.items("Config")[0].items("Lights")[0]
    assert new.value("Diffuse") == (1.0, 0.0, 0.0, 1.0)
    assert new.value("Range") == 4.0


def test_spot(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Lights", _light(2))
    root, out = round_trip(asset, ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.LIGHT)
    assert obj.data.type == "SPOT"
    assert abs(obj.data.spot_size - 0.75) < 1e-6
    assert out == asset
