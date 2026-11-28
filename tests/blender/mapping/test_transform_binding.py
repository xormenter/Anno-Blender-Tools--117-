"""transform_binding: element ORIENTATION <-> object transform."""

from __future__ import annotations

import dataclasses

import bpy
from asset_fixtures import extract_ctx, make_asset, orientation, real_ctx, update  # noqa: F401
from mathutils import Matrix

from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.new_elements import new_main_element, new_orientation
from anno117_tools.bridge.mapping.transform_binding import TRANSFORM_FIELDS
from anno117_tools.core.domain.transform import Transform


def _find(root: bpy.types.Object, name: str) -> bpy.types.Object:
    return next(o for o in root.children if o.name == name)


def _main(asset: object) -> object:
    return asset.graphics.root.items("Config")[0]  # type: ignore[attr-defined]


def test_build_places_part(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    update()
    roof = _find(root, "roof")
    assert roof.anno.transform_index == 0
    assert tuple(round(v, 5) for v in roof.matrix_world.translation) == (1.0, 3.0, 2.0)
    assert _find(root, "wall").anno.transform_index == -1
    assert TRANSFORM_FIELDS == ("Position", "Rotation", "Scale", "NonUniformScale")


def test_move_changes_only_orientation_fields(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset()
    root = AssetMapper().build_asset(asset, real_ctx)
    _find(root, "roof").matrix_world = Matrix.Translation((4, 5, 6))
    update()
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    models = _main(out).items("Models")  # type: ignore[attr-defined]
    old = _main(asset).items("Models")  # type: ignore[attr-defined]
    item = models[0].items("Transformer")[0]
    assert item.value("Position") == (4.0, 6.0, 5.0)
    assert item.field("Rotation") == old[0].items("Transformer")[0].field("Rotation")
    assert item.field("NonUniformScale") is None
    assert models[1] == old[1]


def test_keep_transform_parenting(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset()
    root = AssetMapper().build_asset(asset, real_ctx)
    roof = _find(root, "roof")
    wall = _find(root, "wall")
    update()
    wall.parent = roof
    wall.matrix_parent_inverse = roof.matrix_world.inverted()
    update()
    assert AssetMapper().extract_asset(root, extract_ctx(real_ctx)) == asset


def test_part_without_transformer_gets_one(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    _find(root, "wall").matrix_world = Matrix.Translation((1, 0, 0))
    update()
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    items = _main(out).items("Models")[1].items("Transformer")  # type: ignore[attr-defined]
    assert len(items) == 1
    assert items[0].spec == "ORIENTATION_TRANSFORM"
    assert items[0].value("Position") == (1.0, 0.0, 0.0)
    assert items[0].value("Conditions") == 0


def test_conditional_orientation_skipped(real_ctx: BuildContext) -> None:  # noqa: F811
    asset = make_asset()
    main = _main(asset)
    models = main.items("Models")  # type: ignore[attr-defined]
    roof = models[0].with_items(
        "Transformer", (orientation("cx", (9.0, 9.0, 9.0), conditions=3), *models[0].items("Transformer"))
    )
    main = main.with_items("Models", (roof, models[1]))  # type: ignore[attr-defined]
    cfg = asset.graphics.root.with_items("Config", (main,))
    asset = dataclasses.replace(asset, graphics=dataclasses.replace(asset.graphics, root=cfg))
    root = AssetMapper().build_asset(asset, real_ctx)
    assert _find(root, "roof").anno.transform_index == 1


def test_new_elements(real_ctx: BuildContext) -> None:  # noqa: F811
    main = new_main_element(real_ctx.registry)
    assert main.value("Mass") == 1.0
    assert main.value("RenderPropertyFlags") == 134349184
    el = new_orientation(real_ctx.registry, Transform(position=(1.0, 2.0, 3.0)))
    assert el.value("Conditions") == 0
    assert el.value("Position") == (1.0, 2.0, 3.0)
