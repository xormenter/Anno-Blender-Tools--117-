"""Evaluated Blender mesh -> ``CornerArrays`` (triangulated, per corner, modifiers applied)."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np

from ...core.geometry.corner_arrays import CornerArrays
from ...core.geometry.mesh_arrays import ByteArray, FloatArray

if TYPE_CHECKING:
    from bpy.types import Depsgraph, Mesh, Object

log = logging.getLogger(__name__)


def _get(collection: Any, prop: str, count: int, width: int) -> FloatArray:
    out = np.empty(count * width, np.float32)
    collection.foreach_get(prop, out)
    shaped: FloatArray = out.reshape(count, width) if width > 1 else out
    return shaped


def skin_weights(obj: Object, mesh: Mesh, joint_index: Mapping[str, int]) -> tuple[ByteArray, FloatArray] | None:
    """Top-4 influences per vertex, normalised. Reads ``vertex.groups`` once per vertex (skinned meshes are small)."""
    lookup = np.array([joint_index.get(vg.name, -1) for vg in obj.vertex_groups], np.int64)
    if lookup.size == 0 or (lookup < 0).all():
        return None
    rows = [(i, g.group, g.weight) for i, v in enumerate(mesh.vertices) for g in v.groups]
    if not rows:
        return None
    vi = np.array([r[0] for r in rows], np.int64)
    ji = lookup[np.array([r[1] for r in rows], np.int64)]
    w = np.array([r[2] for r in rows], np.float32)
    ok = (ji >= 0) & (w > 0)
    vi, ji, w = vi[ok], ji[ok], w[ok]
    order = np.lexsort((-w, vi))
    vi, ji, w = vi[order], ji[order], w[order]
    rank = np.arange(vi.shape[0]) - np.searchsorted(vi, vi, side="left")
    top = rank < 4
    vi, ji, w, rank = vi[top], ji[top], w[top], rank[top]
    joints: ByteArray = np.zeros((len(mesh.vertices), 4), np.uint8)
    weights: FloatArray = np.zeros((len(mesh.vertices), 4), np.float32)
    joints[vi, rank] = ji.astype(np.uint8)
    weights[vi, rank] = w
    total = weights.sum(axis=1, keepdims=True)
    normalised: FloatArray = np.where(total > 0, weights / np.maximum(total, 1e-12), 0.0).astype(np.float32)
    return joints, normalised


def extract_corners(
    obj: Object,
    depsgraph: Depsgraph,
    *,
    uv_names: Sequence[str] | None = None,
    color_names: Sequence[str] | None = None,
    tangents: bool = True,
    joint_index: Mapping[str, int] | None = None,
) -> CornerArrays:
    """Read the evaluated (modifier-applied) mesh of ``obj`` as triangulated per-corner arrays.

    Positions are in object space; the object transform is not baked and nothing on ``obj`` changes.
    ``uv_names`` / ``color_names`` select and order layers (default: all). Tangents and bitangent signs come from
    ``calc_tangents`` on the first selected UV map (None without UVs or when ``tangents`` is False). Vertex
    weights are produced when ``joint_index`` (vertex group name -> joint index) matches any group.
    """
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mesh.calc_loop_triangles()
        nt, nl, nv = len(mesh.loop_triangles), len(mesh.loops), len(mesh.vertices)
        lt = np.empty(nt * 3, np.int32)
        mesh.loop_triangles.foreach_get("loops", lt)
        tri_poly = np.empty(nt, np.int32)
        mesh.loop_triangle_polygons.foreach_get("value", tri_poly)
        poly_mat = np.empty(len(mesh.polygons), np.int32)
        mesh.polygons.foreach_get("material_index", poly_mat)
        loop_vert = np.empty(nl, np.int32)
        mesh.loops.foreach_get("vertex_index", loop_vert)

        out = CornerArrays(
            positions=_get(mesh.vertices, "co", nv, 3),
            corner_vertex=loop_vert[lt],
            corner_normals=_get(mesh.corner_normals, "vector", nl, 3)[lt],
            triangle_material=poly_mat[tri_poly],
        )
        layers = list(mesh.uv_layers)
        if uv_names is not None:
            by_name = {la.name: la for la in layers}
            layers = [by_name[n] for n in uv_names if n in by_name]
        for la in layers:
            out.corner_uvs.append(_get(la.data, "uv", nl, 2)[lt])
        if tangents and layers and nt:
            mesh.calc_tangents(uvmap=layers[0].name)
            out.corner_tangents = _get(mesh.loops, "tangent", nl, 3)[lt]
            out.corner_bitangent_signs = _get(mesh.loops, "bitangent_sign", nl, 1)[lt]
            mesh.free_tangents()
        colors = {a.name: a for a in mesh.color_attributes}
        for name in color_names if color_names is not None else list(colors):
            attr = colors.get(name)
            if attr is None:
                continue
            prop = "color_srgb" if attr.data_type == "BYTE_COLOR" else "color"
            vals = _get(attr.data, prop, len(attr.data), 4)
            out.corner_colors.append(vals[loop_vert][lt] if attr.domain == "POINT" else vals[lt])
        if joint_index:
            res = skin_weights(eval_obj, mesh, joint_index)
            if res is not None:
                out.vertex_joints, out.vertex_weights = res
        return out
    finally:
        eval_obj.to_mesh_clear()
