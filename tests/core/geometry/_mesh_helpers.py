"""Shared builders for the mesh writer tests."""

from __future__ import annotations

import numpy as np

from anno117_tools.core.geometry.corner_arrays import CornerArrays
from anno117_tools.core.geometry.mesh_arrays import MeshArrays

_FACES = [  # (normal, 4 vertex indices ccw seen from outside)
    ((0, 0, 1), (4, 5, 6, 7)),
    ((0, 0, -1), (1, 0, 3, 2)),
    ((1, 0, 0), (5, 1, 2, 6)),
    ((-1, 0, 0), (0, 4, 7, 3)),
    ((0, 1, 0), (7, 6, 2, 3)),
    ((0, -1, 0), (0, 1, 5, 4)),
]


def cube_corners(materials: tuple[int, ...] = (0,) * 12, uv_seams: bool = True) -> CornerArrays:
    """A unit cube with flat normals: 8 vertices, 36 corners; ``materials`` per triangle."""
    pos = np.array([[x, y, z] for z in (-0.5, 0.5) for y in (-0.5, 0.5) for x in (-0.5, 0.5)], np.float32)
    cv: list[int] = []
    nrm: list[tuple[int, int, int]] = []
    uv: list[tuple[float, float]] = []
    quad_uv = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for n, quad in _FACES:
        for tri in ((0, 1, 2), (0, 2, 3)):
            for k in tri:
                cv.append(quad[k])
                nrm.append(n)
                uv.append(quad_uv[k] if uv_seams else (0.25, 0.25))
    c = len(cv)
    return CornerArrays(
        positions=pos,
        corner_vertex=np.array(cv, np.int32),
        corner_normals=np.array(nrm, np.float32),
        triangle_material=np.array(materials, np.int32),
        corner_tangents=np.where(np.abs(np.array(nrm))[:, :1] < 0.5, [1, 0, 0], [0, 1, 0]).astype(np.float32),
        corner_bitangent_signs=np.ones(c, np.float32),
        corner_uvs=[np.array(uv, np.float32)],
    )


def expand(a: MeshArrays) -> CornerArrays:
    """MeshArrays -> per-corner arrays (what the Blender extractor would hand over)."""
    cv = a.corner_vertex
    mats = np.zeros(cv.size // 3, np.int32)
    for s in a.submeshes:
        mats[s.first_corner // 3 : (s.first_corner + s.corner_count) // 3] = s.material_index
    assert a.normals is not None
    return CornerArrays(
        positions=a.positions,
        corner_vertex=cv,
        corner_normals=a.normals[cv],
        triangle_material=mats,
        corner_tangents=None if a.tangents is None else a.tangents[cv],
        corner_bitangent_signs=None if a.bitangent_signs is None else a.bitangent_signs[cv],
        corner_uvs=[u[cv] for u in a.uvs],
        corner_colors=[k[cv] for k in a.colors],
        vertex_joints=a.joint_indices,
        vertex_weights=a.joint_weights,
    )
