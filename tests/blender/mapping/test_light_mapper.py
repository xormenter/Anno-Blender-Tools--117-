from __future__ import annotations

import bpy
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
from anno117_tools.bridge.mapping.light_color import refresh_light
from anno117_tools.bridge.properties.field_access import set_vector
from anno117_tools.core.domain.element import ChildList, Element, FieldValue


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
    assert tuple(obj.data.color) == (0.5, 0.25, 0.125)
    # Diffuse is edited in the sidebar field, never on light.color; editing it recolours the light.
    set_vector(obj.anno.element.fields, "Diffuse", [1.0, 0.0, 0.0, 1.0])
    refresh_light(obj)
    assert tuple(obj.data.color) == (1.0, 0.0, 0.0)
    obj.data.color = (0.0, 0.0, 1.0)  # display only: must not reach the export
    update()
    new = AssetMapper().extract_asset(root, extract_ctx(ctx)).graphics.root.items("Config")[0].items("Lights")[0]
    assert new.value("Diffuse") == (1.0, 0.0, 0.0, 1.0)
    assert new.value("Range") == 4.0


def _graph_light() -> Element:
    keys = tuple(
        Element(
            spec="LIGHT_ColorKey",
            uid=f"k{i}",
            fields=(FieldValue("t", t), FieldValue("c", c)),
            lists=(),
            order=("t", "c"),
        )
        for i, (t, c) in enumerate(((0.0, (1.0, 0.0, 0.0, 1.0)), (1.0, (0.0, 1.0, 0.0, 1.0))))
    )
    return item(
        "LIGHT",
        "l1",
        (FieldValue("Type", 0), FieldValue("Name", "lamp")),
        lists=(ChildList("ColorGraph", keys),),
    )


def test_graph_light_follows_global_preview(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Lights", _graph_light())
    root, out = round_trip(asset, ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.LIGHT)
    project = bpy.context.scene.anno_project
    assert tuple(obj.data.color) == (1.0, 0.0, 0.0)  # DEFAULT: first key
    project.light_preview_mode = "TIME"
    project.light_preview_t = 0.5
    assert tuple(obj.data.color) == (0.5, 0.5, 0.0)
    project.light_preview_mode = "DEFAULT"
    assert tuple(obj.data.color) == (1.0, 0.0, 0.0)
    # export leaves a graph-only light without Diffuse
    update()
    new = AssetMapper().extract_asset(root, extract_ctx(ctx)).graphics.root.items("Config")[0].items("Lights")[0]
    assert new.field("Diffuse") is None
    assert out == asset


def test_spot(ctx: BuildContext) -> None:  # noqa: F811
    asset = asset_with("Lights", _light(2))
    root, out = round_trip(asset, ctx)
    obj = next(o for o in root.children if o.anno.kind == kinds.LIGHT)
    assert obj.data.type == "SPOT"
    assert abs(obj.data.spot_size - 0.75) < 1e-6
    assert out == asset
