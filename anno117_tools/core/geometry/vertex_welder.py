"""Merge triangle corners into unique vertices (vectorised, no Python loops over vertices or corners)."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from ..errors import WriteError
from .corner_arrays import CornerArrays
from .mesh_arrays import FloatArray, MeshArrays, Submesh
from .vertex_codec import F32, quantize_directions, quantize_floats, quantize_unorm
from .vertex_format import VertexFormat


def _unit(v: F32) -> F32:
    length = np.linalg.norm(v, axis=1, keepdims=True)
    unit: F32 = np.where(length > 1e-9, v / np.maximum(length, 1e-9), np.float32(0.0)).astype(np.float32)
    return unit


def _key(q: F32) -> npt.NDArray[np.int32]:
    """Quantised floats as int32 bit patterns (``-0`` folded into ``+0``)."""
    flat = np.ascontiguousarray((q + np.float32(0.0)).reshape(q.shape[0], -1), dtype=np.float32)
    return flat.view(np.int32)


def _unique_rows(keys: npt.NDArray[np.int32]) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    """(first occurrence index per unique row, inverse index per row).

    Rows are hashed to 64 bit and uniqued on the hash (fast); the result is verified against the real rows and
    falls back to the exact (slow) void-row unique on a hash collision.
    """
    with np.errstate(over="ignore"):
        h = np.zeros(keys.shape[0], np.uint64)
        mult = np.uint64(0x9E3779B97F4A7C15)
        for j in range(keys.shape[1]):
            h = (h ^ keys[:, j].astype(np.uint32).astype(np.uint64)) * mult
            h ^= h >> np.uint64(29)
    _, first, inverse = np.unique(h, return_index=True, return_inverse=True)
    inverse = inverse.reshape(-1)
    if np.array_equal(keys[first[inverse]], keys):
        return first, inverse
    void = keys.view(np.dtype((np.void, keys.shape[1] * 4))).reshape(keys.shape[0])
    _, first, inverse = np.unique(void, return_index=True, return_inverse=True)
    return first, inverse.reshape(-1)


def weld(corners: CornerArrays, fmt: VertexFormat) -> MeshArrays:
    """Corners -> ``MeshArrays`` with unique vertices in order of first use and submeshes per material slot.

    Two corners merge when their vertex index and every attribute the format stores quantise to the same value
    (float16 for half elements, bytes for packed ones). Triangles are first stably sorted by material slot so
    each slot becomes one contiguous submesh (G12); unused slots produce no submesh.
    """
    c = int(corners.corner_vertex.shape[0])
    if c % 3 or corners.triangle_material.shape[0] != c // 3:
        raise WriteError(f"corner count {c} does not match {corners.triangle_material.shape[0]} triangle materials")
    tri_order = np.argsort(corners.triangle_material, kind="stable")
    corner_order = (tri_order[:, None] * 3 + np.arange(3)).reshape(-1)
    mats = corners.triangle_material[tri_order]
    cv = corners.corner_vertex[corner_order]

    def pick(a: FloatArray) -> FloatArray:
        picked: FloatArray = a[corner_order]
        return picked

    els = {e.usage: e for e in fmt.elements}
    cols: list[npt.NDArray[np.int32]] = [cv.astype(np.int32).reshape(c, 1)]
    out_n = out_t = out_s = None
    if "N" in els:
        out_n = _unit(pick(corners.corner_normals).astype(np.float32))
        cols.append(_key(quantize_directions(out_n, els["N"].kind)))
    if ("G" in els or "B" in els) and corners.corner_tangents is not None:
        out_t = _unit(pick(corners.corner_tangents).astype(np.float32))
        cols.append(_key(quantize_directions(out_t, (els.get("G") or els["B"]).kind)))
        if corners.corner_bitangent_signs is not None:
            out_s = pick(corners.corner_bitangent_signs.astype(np.float32))
            cols.append(_key(out_s.reshape(c, 1)))
    out_uvs: list[FloatArray] = []
    uv_els = [e for e in fmt.elements if e.usage == "T"]
    for uv, e in zip(corners.corner_uvs, uv_els, strict=False):
        u = pick(uv.astype(np.float32))
        out_uvs.append(u)
        cols.append(_key(quantize_floats(u, e.kind)))
    out_cols: list[FloatArray] = []
    col_els = [e for e in fmt.elements if e.usage == "C"]
    for col, e in zip(corners.corner_colors, col_els, strict=False):
        k = pick(col.astype(np.float32))
        out_cols.append(k)
        cols.append(_key(quantize_unorm(k, e.kind)))
    if "I" in els and corners.vertex_joints is not None:
        cols.append(corners.vertex_joints[cv].astype(np.int32))
        if "W" in els and corners.vertex_weights is not None:
            cols.append(_key(quantize_unorm(corners.vertex_weights[cv].astype(np.float32), els["W"].kind)))

    keys = np.ascontiguousarray(np.concatenate(cols, axis=1))
    first, inverse = _unique_rows(keys)
    rank = np.empty(first.shape[0], np.int64)  # unique id -> order of first use
    by_use = np.argsort(first, kind="stable")
    rank[by_use] = np.arange(first.shape[0])
    index = rank[inverse].astype(np.int32)
    rep = first[by_use]  # representative corner of each output vertex

    vert = cv[rep]
    skinned = "I" in els and corners.vertex_joints is not None
    arrays = MeshArrays(
        positions=corners.positions[vert].astype(np.float32),
        corner_vertex=index,
        normals=out_n[rep] if out_n is not None else None,
        tangents=out_t[rep] if out_t is not None else None,
        bitangent_signs=out_s[rep] if out_s is not None else None,
        uvs=[u[rep] for u in out_uvs],
        colors=[k[rep] for k in out_cols],
        joint_indices=corners.vertex_joints[vert] if skinned and corners.vertex_joints is not None else None,
        joint_weights=(
            corners.vertex_weights[vert].astype(np.float32) if skinned and corners.vertex_weights is not None else None
        ),
    )
    if mats.size:
        slots, starts, counts = np.unique(mats, return_index=True, return_counts=True)
        arrays.submeshes = [
            Submesh(int(s) * 3, int(n) * 3, int(m)) for m, s, n in zip(slots, starts, counts, strict=True)
        ]
    return arrays
