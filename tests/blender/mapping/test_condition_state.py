"""condition_state: the active condition state places, hides and writes back per state (design note 15)."""

from __future__ import annotations

import dataclasses

import bpy
from asset_fixtures import extract_ctx, make_asset, orientation, real_ctx, update  # noqa: F401
from mathutils import Matrix

from anno117_tools.bridge.handlers.condition_handler import on_moved
from anno117_tools.bridge.mapping.asset_mapper import AssetMapper
from anno117_tools.bridge.mapping.build_context import BuildContext
from anno117_tools.bridge.mapping.condition_state import add_state_orientation, known_states, matches
from anno117_tools.core.domain.asset_document import ModelAsset
from anno117_tools.core.domain.element import Element, FieldValue

_BIT5 = 32
_BIT26 = 1 << 26


def _main(asset: ModelAsset) -> Element:
    return asset.graphics.root.items("Config")[0]


def _with_roof_transformers(asset: ModelAsset, transformers: tuple[Element, ...]) -> ModelAsset:
    main = _main(asset)
    models = main.items("Models")
    main = main.with_items("Models", (models[0].with_items("Transformer", transformers), models[1]))
    cfg = asset.graphics.root.with_items("Config", (main,))
    return dataclasses.replace(asset, graphics=dataclasses.replace(asset.graphics, root=cfg))


def _visibility(mask: int) -> Element:
    fields = (FieldValue("ConfigType", "VISIBILITY_TRANSFORM"), FieldValue("Conditions", mask))
    return Element(spec="VISIBILITY_TRANSFORM", uid=f"v{mask}", fields=fields)


def _basket() -> ModelAsset:
    """The basket of field_worker_standing_basket_up: shown on bit 26, base pose and a pose for bit 5."""
    base = orientation("t0", (1.0, 2.0, 3.0))
    up = orientation("t32", (7.0, 8.0, 9.0), conditions=_BIT5)
    return _with_roof_transformers(make_asset(), (_visibility(_BIT26), base, up))


def _roof(root: bpy.types.Object) -> bpy.types.Object:
    return next(o for o in root.children if o.name == "roof")


def _positions(asset: ModelAsset) -> list[object]:
    items = _main(asset).items("Models")[0].items("Transformer")
    return [t.value("Position") for t in items if t.spec == "ORIENTATION_TRANSFORM"]


def test_rules() -> None:
    assert matches("ORIENTATION_TRANSFORM", 0, 0)
    assert matches("ORIENTATION_TRANSFORM", 96, 96 | 128)
    assert not matches("ORIENTATION_TRANSFORM", 96, 32)
    assert matches("VISIBILITY_TRANSFORM", 96, 32)
    assert not matches("VISIBILITY_TRANSFORM", 96, 128)


def test_state_places_hides_and_writes_back(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(_basket(), real_ctx)
    update()
    roof = _roof(root)
    assert roof.anno.transform_index == 1
    assert roof.hide_viewport is False  # nothing is hidden until a state is picked
    root.anno.asset.active_conditions = _BIT5
    assert roof.hide_viewport is True  # bit 26 off

    root.anno.asset.active_conditions = _BIT26 | _BIT5
    update()
    assert roof.anno.transform_index == 2
    assert roof.hide_viewport is False
    assert tuple(round(v, 5) for v in roof.matrix_world.translation) == (7.0, 9.0, 8.0)

    roof.matrix_world = Matrix.Translation((4, 5, 6))
    update()
    on_moved(roof)  # the depsgraph handler's work, called directly in background mode
    root.anno.asset.active_conditions = _BIT26
    update()
    assert tuple(round(v, 5) for v in roof.matrix_world.translation) == (1.0, 3.0, 2.0)

    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    assert _positions(out) == [(1.0, 2.0, 3.0), (4.0, 6.0, 5.0)]
    assert known_states(root) == ((), (_BIT5, _BIT26), ())


def test_add_pose_for_state(real_ctx: BuildContext) -> None:  # noqa: F811
    root = AssetMapper().build_asset(make_asset(), real_ctx)
    root.anno.asset.active_conditions = _BIT5
    update()
    roof = _roof(root)
    assert roof.anno.transform_index == 0  # the base applies in every state
    assert add_state_orientation(roof, _BIT5) == 1
    roof.matrix_world = Matrix.Translation((4, 5, 6))
    update()
    out = AssetMapper().extract_asset(root, extract_ctx(real_ctx))
    items = _main(out).items("Models")[0].items("Transformer")
    assert [t.value("Conditions") for t in items] == [0, _BIT5]
    assert _positions(out) == [(1.0, 2.0, 3.0), (4.0, 6.0, 5.0)]
