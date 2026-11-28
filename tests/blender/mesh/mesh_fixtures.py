"""Synthetic meshes for the mesh bridge tests."""

from __future__ import annotations

import numpy as np

from anno117_tools.core.geometry.mesh_arrays import MeshArrays, Submesh

_FACES = [
    # normal, 4 corners (ccw seen from outside)
    ((0, 0, 1), [(-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]),
    ((0, 0, -1), [(-1, 1, -1), (1, 1, -1), (1, -1, -1), (-1, -1, -1)]),
    ((1, 0, 0), [(1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)]),
    ((-1, 0, 0), [(-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)]),
    ((0, 1, 0), [(-1, 1, 1), (1, 1, 1), (1, 1, -1), (-1, 1, -1)]),
    ((0, -1, 0), [(-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)]),
]


def cube_arrays(*, skinned: bool = True) -> MeshArrays:
    """Cube with 24 split vertices, 2 UV sets, 1 colour set, 2 submeshes, an extra stream and weights."""
    pos: list[tuple[int, int, int]] = []
    nrm: list[tuple[int, int, int]] = []
    idx: list[int] = []
    for n, quad in _FACES:
        b = len(pos)
        pos += quad
        nrm += [n] * 4
        idx += [b, b + 1, b + 2, b, b + 2, b + 3]
    v = len(pos)
    quad_uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], np.float32)
    uv0 = np.tile(quad_uv, (6, 1)) * 0.5
    uv1 = np.tile(quad_uv[::-1], (6, 1)) * 0.25
    col = np.zeros((v, 4), np.float32)
    col[:, 0] = np.arange(v) / v
    col[:, 3] = 1.0
    col = (np.round(col * 255) / 255).astype(np.float32)
    arrays = MeshArrays(
        positions=np.array(pos, np.float32),
        corner_vertex=np.array(idx, np.int32),
        normals=np.array(nrm, np.float32),
        uvs=[uv0, uv1],
        colors=[col],
        submeshes=[Submesh(0, 18, 0), Submesh(18, 18, 1)],
        extra={"X": (np.arange(v * 2) % 251).astype(np.uint8).reshape(v, 2)},
        bitangent_signs=np.ones(v, np.float32),
    )
    if skinned:
        arrays.joint_indices = np.tile(np.array([[0, 1, 0, 0]], np.uint8), (v, 1))
        arrays.joint_weights = np.tile(np.array([[0.75, 0.25, 0, 0]], np.float32), (v, 1))
    return arrays
