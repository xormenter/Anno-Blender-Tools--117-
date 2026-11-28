"""Shared unit plane (+-1 quad) used by every decal object (R5 G15)."""

from __future__ import annotations

import bpy

PLANE_NAME = "AnnoDecalPlane"


def get_unit_plane_mesh() -> bpy.types.Mesh:
    """The shared +-1 quad mesh named ``AnnoDecalPlane`` (created on first use)."""
    mesh = bpy.data.meshes.get(PLANE_NAME)
    if mesh is not None:
        return mesh
    mesh = bpy.data.meshes.new(PLANE_NAME)
    mesh.from_pydata([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [], [(0, 1, 2, 3)])
    uv = mesh.uv_layers.new(name="UVMap")
    for loop, co in zip(uv.data, ((0, 0), (1, 0), (1, 1), (0, 1)), strict=True):
        loop.uv = co
    mesh.update()
    return mesh
