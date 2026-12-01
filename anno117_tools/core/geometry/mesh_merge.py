"""Join the meshes of one rdm into a single mesh (the cfg treats all of them as one MODEL).

An edited merged mesh is exported as one mesh record, so rdm round trips of multi-mesh files are not byte-identical by
design; see docs/known-issues.md.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .mesh_arrays import MeshArrays, Submesh
from .rdm_mesh_reader import RdmMesh


def _layout(a: MeshArrays) -> tuple[object, ...]:
    return (
        a.normals is None,
        a.tangents is None,
        a.bitangent_signs is None,
        len(a.uvs),
        tuple(c.shape[1] for c in a.colors),
        a.joint_indices is None,
        a.joint_weights is None,
        tuple(sorted((k, v.shape[1]) for k, v in a.extra.items())),
    )


def _cat(parts: Sequence[np.ndarray | None]) -> np.ndarray | None:
    if any(p is None for p in parts):
        return None
    return np.concatenate([p for p in parts if p is not None], axis=0)


def merge_meshes(meshes: Sequence[RdmMesh]) -> RdmMesh | None:
    """One mesh holding every mesh of ``meshes`` in order (indices and submeshes shifted).

    Returns the only mesh unchanged for a single mesh, and None when the meshes cannot be joined: different vertex
    formats, vertex layouts or skeletons.
    """
    if not meshes:
        return None
    first = meshes[0]
    if len(meshes) == 1:
        return first
    layout = _layout(first.arrays)
    for m in meshes[1:]:
        if (
            m.vertex_format != first.vertex_format
            or m.skeleton_index != first.skeleton_index
            or m.bones_per_vertex != first.bones_per_vertex
            or _layout(m.arrays) != layout
        ):
            return None
    arrays = [m.arrays for m in meshes]
    vertex_offsets = np.cumsum([0] + [a.vertex_count for a in arrays[:-1]])
    corner_offsets = np.cumsum([0] + [int(a.corner_vertex.size) for a in arrays[:-1]])
    submeshes = [
        Submesh(s.first_corner + int(co), s.corner_count, s.material_index)
        for a, co in zip(arrays, corner_offsets, strict=True)
        for s in a.submeshes
    ]
    merged = MeshArrays(
        positions=np.concatenate([a.positions for a in arrays], axis=0),
        corner_vertex=np.concatenate(
            [a.corner_vertex + np.int32(vo) for a, vo in zip(arrays, vertex_offsets, strict=True)]
        ).astype(np.int32),
        normals=_cat([a.normals for a in arrays]),
        tangents=_cat([a.tangents for a in arrays]),
        bitangent_signs=_cat([a.bitangent_signs for a in arrays]),
        uvs=[np.concatenate([a.uvs[i] for a in arrays], axis=0) for i in range(len(first.arrays.uvs))],
        colors=[np.concatenate([a.colors[i] for a in arrays], axis=0) for i in range(len(first.arrays.colors))],
        joint_indices=_cat([a.joint_indices for a in arrays]),
        joint_weights=_cat([a.joint_weights for a in arrays]),
        submeshes=submeshes,
        extra={k: np.concatenate([a.extra[k] for a in arrays], axis=0) for k in first.arrays.extra},
    )
    return RdmMesh(merged, first.vertex_format, first.skeleton_index, first.bones_per_vertex)
