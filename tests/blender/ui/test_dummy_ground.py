"""Place-on-ground and height-adaptation operators, and the front/up marker geometry."""

from __future__ import annotations

import bpy
import pytest
from mathutils import Vector
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.properties.field_access import get_scalar, set_scalar
from anno117_tools.bridge.session_state import get_session
from anno117_tools.core.schema.field_spec import FieldKind
from anno117_tools.ui.operators.context_helpers import select_only
from anno117_tools.ui.overlays import dummy_orientation_overlay as overlay


@pytest.fixture
def scene_with_dummy(env: Env) -> tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object]:
    assert bpy.ops.anno.import_asset(filepath=str(env.cfg_file)) == {"FINISHED"}
    root = next(o for o in bpy.data.objects if o.anno.kind == kinds.ASSET)
    select_only(bpy.context, root)
    assert bpy.ops.anno.add_dummy() == {"FINISHED"}
    dummy = bpy.context.active_object
    model = next(o for o in root.children_recursive if o.anno.kind == kinds.MODEL and o.type == "MESH")
    # The fixture model has no FileName, so it gets a mesh without geometry; give it a quad to land on.
    quad = bpy.data.meshes.new("ground_quad")
    quad.from_pydata([(-2, -2, 1), (2, -2, 1), (2, 2, 1), (-2, 2, 1)], [], [(0, 1, 2, 3)])
    model.data = quad
    bpy.context.view_layer.update()
    corners = [model.matrix_world @ Vector(c) for c in model.bound_box]
    center = sum(corners, Vector()) / 8.0
    top = max(c.z for c in corners)
    matrix = dummy.matrix_world.copy()
    matrix.translation = (center.x, center.y, top + 5.0)
    dummy.matrix_world = matrix
    bpy.context.view_layer.update()
    return root, model, dummy


def test_to_ground_lands_on_mesh_and_fixes_adaptation(
    scene_with_dummy: tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object],
) -> None:
    _root, model, dummy = scene_with_dummy
    start_z = dummy.matrix_world.translation.z
    select_only(bpy.context, dummy)
    set_scalar(model.anno.element.fields, "AdaptTerrainHeight", FieldKind.BOOL, 0)
    assert bpy.ops.anno.dummies_to_ground() == {"FINISHED"}
    assert dummy.matrix_world.translation.z < start_z - 1.0
    assert get_scalar(dummy.anno.element.fields, "HeightAdaptationMode") == 0
    set_scalar(model.anno.element.fields, "AdaptTerrainHeight", FieldKind.BOOL, 1)
    assert bpy.ops.anno.dummies_fix_adaptation() == {"FINISHED"}
    assert get_scalar(dummy.anno.element.fields, "HeightAdaptationMode") == 1


def test_other_modes_are_left_alone(
    scene_with_dummy: tuple[bpy.types.Object, bpy.types.Object, bpy.types.Object],
) -> None:
    _root, _model, dummy = scene_with_dummy
    select_only(bpy.context, dummy)
    set_scalar(dummy.anno.element.fields, "HeightAdaptationMode", FieldKind.INT, 3)
    assert bpy.ops.anno.dummies_fix_adaptation() == {"FINISHED"}
    assert get_scalar(dummy.anno.element.fields, "HeightAdaptationMode") == 3


def test_marker_segments_point_along_front() -> None:
    points = overlay.marker_segments((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    assert points[1] == pytest.approx((-overlay.ARROW_LENGTH, 0.0, 0.0))
    assert len(points) % 2 == 0
    assert (0.0, 0.0, overlay.UP_LENGTH) in [tuple(round(c, 6) for c in p) for p in points]


def test_overlay_handler_register_twice() -> None:
    before = get_session().draw_handles.get(overlay._NAME)
    overlay.register_extra()
    overlay.register_extra()
    assert overlay._NAME in get_session().draw_handles
    overlay.unregister_extra()
    assert overlay._NAME not in get_session().draw_handles
    overlay.unregister_extra()
    if before is not None:
        overlay.register_extra()
