"""ifo fix-its: absolute extents, grid snap, flat polygons."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import bpy

from ...properties.field_access import get_vector, set_vector
from ._objects import object_of

if TYPE_CHECKING:
    from bpy.types import Context

    from ....core.validation.issue import Issue

GRID = 0.5


def abs_extents(context: Context, issue: Issue) -> None:
    """Make the scale (= extents) of an ifo box positive."""
    obj = object_of(context, issue)
    obj.scale = tuple(abs(c) for c in obj.scale)
    stored = get_vector(obj.anno.element.fields, "Extents")
    if stored is not None:
        set_vector(obj.anno.element.fields, "Extents", [None if c is None else abs(c) for c in stored])
    context.view_layer.update()


def _edit_polygon(
    context: Context, issue: Issue, change: Callable[[float, float, float], tuple[float, float, float]]
) -> None:
    obj = object_of(context, issue)
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return
    world = obj.matrix_world
    root = obj
    while root.parent is not None and str(root.anno.kind) != "ASSET":
        root = root.parent
    to_asset = root.matrix_world.inverted() @ world
    from_asset = world.inverted() @ root.matrix_world
    for v in mesh.vertices:
        p = to_asset @ v.co
        x, y, z = change(p.x, p.y, p.z)
        p.x, p.y, p.z = x, y, z
        v.co = from_asset @ p
    mesh.update()


def snap_to_grid(context: Context, issue: Issue) -> None:
    """Snap the polygon vertices to the 0.5 grid (asset space)."""
    _edit_polygon(context, issue, lambda x, y, z: (round(x / GRID) * GRID, round(y / GRID) * GRID, z))


def flatten_polygon(context: Context, issue: Issue) -> None:
    """Set the Z of the polygon vertices to 0 (asset space)."""
    _edit_polygon(context, issue, lambda x, y, z: (x, y, 0.0))


FIXES: dict[str, Callable[[Context, Issue], None]] = {
    "ifo.abs_extents": abs_extents,
    "ifo.snap_to_grid": snap_to_grid,
    "ifo.flatten_polygon": flatten_polygon,
}
