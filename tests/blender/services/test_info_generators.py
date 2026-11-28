"""Info generators on a synthetic imported asset."""

from __future__ import annotations

import bpy
import pytest
from service_fixtures import Env

from anno117_tools.bridge import kinds
from anno117_tools.bridge.mapping.children import collect_children
from anno117_tools.bridge.services import info_generator_service as svc
from anno117_tools.bridge.services.import_service import ImportService
from anno117_tools.core.errors import AnnoError


def _cube_asset(env: Env, size: float = 4.0, loc: tuple[float, float, float] = (0.0, 0.0, 0.0)) -> bpy.types.Object:
    root = ImportService(bpy.context).import_now(env.cfg_file)
    for obj in collect_children(root, "Models"):
        obj.anno.kind = kinds.NONE
    h = size / 2
    verts = [(x, y, z) for x in (-h, h) for y in (-h, h) for z in (0.0, size)]
    mesh = bpy.data.meshes.new("cube")
    mesh.from_pydata(verts, [], [])
    obj = bpy.data.objects.new("cube", mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = root
    obj.location = loc
    obj.anno.kind = kinds.MODEL
    obj.anno.list_key = "Models"
    bpy.context.view_layer.update()
    return root


def _coords(obj: bpy.types.Object) -> list[tuple[float, float]]:
    return sorted((round(v.co.x, 4), round(v.co.y, 4)) for v in obj.data.vertices)


def test_hull_blocker_of_4m_box_is_grid_square(env: Env) -> None:
    root = _cube_asset(env)
    blocker = svc.generate_build_blocker(root, "hull")
    assert blocker.anno.kind == kinds.IFO_POLYGON
    assert _coords(blocker) == [(-2.0, -2.0), (-2.0, 2.0), (2.0, -2.0), (2.0, 2.0)]
    assert blocker.anno.list_key == "BuildBlocker"


def test_blocker_snaps_to_half_grid_and_updates_in_place(env: Env) -> None:
    root = _cube_asset(env, size=4.1)
    first = svc.generate_build_blocker(root, "aabb")
    assert _coords(first) == [(-2.0, -2.0), (-2.0, 2.0), (2.0, -2.0), (2.0, 2.0)]
    root.children[0].location.x = 0  # keep API touched
    again = svc.generate_build_blocker(root, "aabb")
    assert again is first
    assert (
        len(
            [
                o
                for o in collect_children(
                    next(c for c in root.children if c.anno.kind == kinds.INFO_GROUP), "BuildBlocker"
                )
            ]
        )
        == 1
    )


def test_bounding_boxes_created_and_updated_after_move(env: Env) -> None:
    root = _cube_asset(env)
    boxes = svc.generate_bounding_boxes(root)
    assert [b.anno.kind for b in boxes] == [kinds.IFO_BOX, kinds.IFO_BOX]
    mesh_box = boxes[1]
    assert tuple(round(c, 4) for c in mesh_box.matrix_world.translation) == (0.0, 0.0, 2.0)
    assert tuple(round(c, 4) for c in mesh_box.matrix_world.to_scale()) == (2.0, 2.0, 2.0)
    cube = next(o for o in collect_children(root, "Models") if o.name == "cube")
    cube.location.x = 10.0
    bpy.context.view_layer.update()
    again = svc.generate_bounding_boxes(root)
    assert again[1] is mesh_box and round(mesh_box.matrix_world.translation.x, 4) == 10.0


def test_non_asset_and_empty_raise(env: Env) -> None:
    with pytest.raises(AnnoError):
        svc.generate_build_blocker(bpy.data.objects.new("x", None), "hull")
    root = _cube_asset(env)
    for o in collect_children(root, "Models"):
        o.anno.kind = kinds.NONE
    with pytest.raises(AnnoError):
        svc.generate_bounding_boxes(root)
