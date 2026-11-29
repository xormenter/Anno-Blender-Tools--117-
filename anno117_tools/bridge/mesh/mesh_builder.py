"""``MeshArrays`` -> ``bpy.types.Mesh`` with bulk ``foreach_set`` calls (no per-vertex Python loops)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import TYPE_CHECKING

import bpy
import numpy as np

from ...core.geometry.mesh_arrays import MeshArrays

if TYPE_CHECKING:
    from bpy.types import Mesh, Object

log = logging.getLogger(__name__)

RAW_PREFIX = "_anno_raw_"
BITANGENT_ATTR = "_anno_bitangent_sign"


def _dup_name(base: str, index: int) -> str:
    return base if index == 0 else f"{base}.{index:03d}"


def build_mesh(arrays: MeshArrays, name: str, *, joint_names: Sequence[str] = ()) -> Mesh:
    """Create a mesh datablock from ``arrays``.

    UV maps are ``UVMap``, ``UVMap.001``...; colours are ``BYTE_COLOR`` POINT attributes ``Col``, ``Col.001``...
    (set as sRGB bytes, so they round trip exactly). Extra vertex streams are stored lossless as one INT8 POINT
    attribute per byte column, ``_anno_raw_<name>_<k>`` (the uint8 value reinterpreted as int8); bitangent signs
    as the FLOAT POINT attribute ``_anno_bitangent_sign``. Vertex groups need an object, see
    :func:`assign_vertex_groups`; ``joint_names`` is accepted for API symmetry and not used here.
    """
    del joint_names
    mesh = bpy.data.meshes.new(name)
    v = arrays.vertex_count
    cv = np.ascontiguousarray(arrays.corner_vertex, dtype=np.int32)
    c = int(cv.shape[0])
    t = c // 3
    mesh.vertices.add(v)
    mesh.loops.add(c)
    mesh.polygons.add(t)
    mesh.vertices.foreach_set("co", np.ascontiguousarray(arrays.positions, dtype=np.float32).ravel())
    mesh.loops.foreach_set("vertex_index", cv)
    mesh.polygons.foreach_set("loop_start", np.arange(0, c, 3, dtype=np.int32))
    if arrays.submeshes:
        mat = np.zeros(t, np.int32)
        for sm in arrays.submeshes:
            mat[sm.first_corner // 3 : (sm.first_corner + sm.corner_count) // 3] = sm.material_index
        mesh.polygons.foreach_set("material_index", mat)
    mesh.update(calc_edges=True)

    for k, uv in enumerate(arrays.uvs):
        layer = mesh.uv_layers.new(name=_dup_name("UVMap", k))
        layer.data.foreach_set("uv", np.ascontiguousarray(uv[cv], dtype=np.float32).ravel())
    for k, col in enumerate(arrays.colors):
        attr = mesh.attributes.new(_dup_name("Col", k), "BYTE_COLOR", "POINT")
        attr.data.foreach_set("color_srgb", np.ascontiguousarray(col, dtype=np.float32).ravel())
    for raw_name, data in arrays.extra.items():
        as_i8 = np.ascontiguousarray(data, dtype=np.uint8).view(np.int8)
        for k in range(as_i8.shape[1]):
            attr = mesh.attributes.new(f"{RAW_PREFIX}{raw_name}_{k}", "INT8", "POINT")
            attr.data.foreach_set("value", np.ascontiguousarray(as_i8[:, k]))
    if arrays.bitangent_signs is not None:
        attr = mesh.attributes.new(BITANGENT_ATTR, "FLOAT", "POINT")
        attr.data.foreach_set("value", np.ascontiguousarray(arrays.bitangent_signs, dtype=np.float32))
    if arrays.normals is not None:
        normals = np.ascontiguousarray(arrays.normals, dtype=np.float32)
        # Blender 5.3 crashes natively (access violation) on custom normals it cannot map; only pass safe input.
        if normals.shape == (v, 3) and t > 0 and bool(np.isfinite(normals).all()):
            # validate() reports True when it repaired something; the mesh is then not trusted for custom normals.
            if mesh.validate():
                log.warning("mesh %s: validation repaired the mesh, custom normals skipped", name)
            else:
                mesh.normals_split_custom_set_from_vertices(normals)
        else:
            log.warning(
                "mesh %s: custom normals skipped (shape %s, %d vertices, %d triangles)", name, normals.shape, v, t
            )
    return mesh


def assign_vertex_groups(obj: Object, arrays: MeshArrays, joint_names: Sequence[str]) -> None:
    """Create one vertex group per used joint and fill it from the (V,4) joint indices/weights in bulk.

    Zero weights are skipped; a vertex listing the same joint twice gets the weights added. Vertices are grouped
    by joint with numpy and each (joint, weight value) bucket is one ``VertexGroup.add`` call. Joint indices
    beyond ``joint_names`` are logged and ignored.
    """
    if arrays.joint_indices is None or arrays.joint_weights is None:
        return
    ji = arrays.joint_indices.astype(np.int64).ravel()
    w = arrays.joint_weights.astype(np.float32).ravel()
    vi = np.repeat(np.arange(arrays.vertex_count, dtype=np.int64), arrays.joint_indices.shape[1])
    keep = w > 0.0
    ji, w, vi = ji[keep], w[keep], vi[keep]
    bad = ji >= len(joint_names)
    if bad.any():
        log.warning("%d joint influences reference joints beyond the %d known names", int(bad.sum()), len(joint_names))
        ji, w, vi = ji[~bad], w[~bad], vi[~bad]
    order = np.argsort(ji, kind="stable")
    ji, w, vi = ji[order], w[order], vi[order]
    joints, starts = np.unique(ji, return_index=True)
    ends = np.append(starts[1:], ji.shape[0])
    for joint, s, e in zip(joints.tolist(), starts.tolist(), ends.tolist(), strict=True):
        vg = obj.vertex_groups.get(joint_names[joint]) or obj.vertex_groups.new(name=joint_names[joint])
        wj, vj = w[s:e], vi[s:e]
        for weight in np.unique(wj).tolist():
            vg.add(vj[wj == weight].tolist(), float(weight), "ADD")
