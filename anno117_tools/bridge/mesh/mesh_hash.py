"""Content hash of mesh arrays (used to detect unchanged geometry)."""

from __future__ import annotations

import numpy as np

from ...core.geometry.corner_arrays import CornerArrays
from ...core.geometry.mesh_arrays import MeshArrays
from ...core.infra.content_hash import hash_arrays

_ABSENT = np.full(1, -1, dtype=np.int8)


def _opt(a: np.ndarray | None) -> np.ndarray:
    return _ABSENT if a is None else a


def mesh_content_hash(arrays_or_corners: MeshArrays | CornerArrays) -> str:
    """Hex digest over every array of a ``MeshArrays`` or ``CornerArrays`` (None and empty are distinct)."""
    src = arrays_or_corners
    parts: list[np.ndarray] = []
    if isinstance(src, MeshArrays):
        parts += [_opt(src.positions), _opt(src.corner_vertex), _opt(src.normals), _opt(src.tangents)]
        parts += [_opt(src.bitangent_signs), _opt(src.joint_indices), _opt(src.joint_weights)]
        parts.append(np.array([[s.first_corner, s.corner_count, s.material_index] for s in src.submeshes], np.int64))
        for name in sorted(src.extra):
            parts += [np.frombuffer(name.encode("utf-8"), np.uint8), src.extra[name]]
        counts = (len(src.uvs), len(src.colors), len(src.extra))
        parts += [*src.uvs, *src.colors]
    else:
        parts += [_opt(src.positions), _opt(src.corner_vertex), _opt(src.corner_normals)]
        parts += [_opt(src.triangle_material), _opt(src.corner_tangents), _opt(src.corner_bitangent_signs)]
        parts += [_opt(src.vertex_joints), _opt(src.vertex_weights)]
        counts = (len(src.corner_uvs), len(src.corner_colors), 0)
        parts += [*src.corner_uvs, *src.corner_colors]
    parts.insert(0, np.array(counts, np.int64))
    return hash_arrays(*parts)
