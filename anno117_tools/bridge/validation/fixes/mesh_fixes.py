"""Mesh fix-its: white colour attribute, bone weight limit."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

import bpy

from ..bridge_rules import MAX_WEIGHTS, _needs_colors, lod_meshes
from ._objects import object_of

if TYPE_CHECKING:
    from bpy.types import Context

    from ....core.validation.issue import Issue


def add_white_colors(context: Context, issue: Issue) -> None:
    """Give every mesh of the object that needs colours a white corner colour attribute."""
    obj = object_of(context, issue)
    for mesh in lod_meshes(obj):
        if not _needs_colors(mesh):
            continue
        attr = mesh.color_attributes.new("Color", "BYTE_COLOR", "CORNER")
        attr.data.foreach_set("color", [1.0] * (4 * len(attr.data)))
        mesh.update()


def limit_weights(context: Context, issue: Issue) -> None:
    """Keep the ``MAX_WEIGHTS`` strongest bone weights of every vertex and normalise them to 1."""
    obj = object_of(context, issue)
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return
    groups = obj.vertex_groups
    plan: list[tuple[int, list[tuple[int, float]], list[int]]] = []
    for v in mesh.vertices:
        weights = sorted(((g.group, g.weight) for g in v.groups if g.weight > 0.0), key=lambda p: -p[1])
        if len(weights) <= MAX_WEIGHTS:
            continue
        keep = weights[:MAX_WEIGHTS]
        total = sum(w for _, w in keep) or 1.0
        plan.append((v.index, [(g, w / total) for g, w in keep], [g for g, _ in weights[MAX_WEIGHTS:]]))
    for index, keep, drop in plan:
        for g in drop:
            groups[g].remove([index])
        for g, w in keep:
            groups[g].add([index], w, "REPLACE")
    mesh.update()


FIXES: dict[str, Callable[[Context, Issue], None]] = {
    "mesh.add_white_colors": add_white_colors,
    "mesh.limit_weights": limit_weights,
}
