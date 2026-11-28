"""MeshArrays -> Blender -> corners -> weld round trip, and timings."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import bpy
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))

from mesh_fixtures import cube_arrays

from anno117_tools.bridge.mesh.mesh_builder import assign_vertex_groups, build_mesh
from anno117_tools.bridge.mesh.mesh_extractor import extract_corners
from anno117_tools.core.geometry.mesh_arrays import MeshArrays
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.core.geometry.vertex_welder import weld

FMT = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_T2h_C4b_I4b_W4b")


def _roundtrip(a: MeshArrays, name: str) -> MeshArrays:
    obj = bpy.data.objects.new(name, build_mesh(a, name))
    bpy.context.scene.collection.objects.link(obj)
    if a.joint_indices is not None:
        assign_vertex_groups(obj, a, ["root", "arm"])
    c = extract_corners(obj, bpy.context.evaluated_depsgraph_get(), joint_index={"root": 0, "arm": 1})
    return weld(c, FMT)


def test_roundtrip_cube() -> None:
    a = cube_arrays()
    b = _roundtrip(a, "rt_cube")
    assert b.triangle_count == a.triangle_count and b.vertex_count == a.vertex_count
    assert [(s.first_corner, s.corner_count, s.material_index) for s in b.submeshes] == [(0, 18, 0), (18, 18, 1)]
    pa, pb = a.positions[a.corner_vertex], b.positions[b.corner_vertex]
    assert np.allclose(pa, pb, atol=1e-3)
    assert b.normals is not None and a.normals is not None
    assert np.allclose(a.normals[a.corner_vertex], b.normals[b.corner_vertex], atol=2e-2)
    for k in range(2):
        assert np.allclose(a.uvs[k][a.corner_vertex], b.uvs[k][b.corner_vertex], atol=1e-3)
    assert np.allclose(a.colors[0][a.corner_vertex], b.colors[0][b.corner_vertex], atol=1 / 255 + 1e-3)
    assert b.joint_indices is not None and b.joint_weights is not None
    assert np.allclose(b.joint_weights[0], [0.75, 0.25, 0, 0], atol=1 / 255 + 1e-3)


@pytest.mark.slow
def test_performance_200k() -> None:
    n = 200_000
    side = int(np.sqrt(n / 2)) + 1
    xs, ys = np.meshgrid(np.arange(side + 1, dtype=np.float32), np.arange(side + 1, dtype=np.float32))
    pos = np.stack([xs.ravel(), ys.ravel(), np.zeros(xs.size, np.float32)], axis=1)
    i = (np.arange(side)[None, :] + (side + 1) * np.arange(side)[:, None]).ravel()
    tris = np.stack([i, i + 1, i + side + 2, i, i + side + 2, i + side + 1], axis=1).reshape(-1).astype(np.int32)
    v = pos.shape[0]
    a = MeshArrays(
        positions=pos,
        corner_vertex=tris,
        normals=np.tile(np.array([[0, 0, 1]], np.float32), (v, 1)),
        uvs=[pos[:, :2] / side],
    )
    t0 = time.perf_counter()
    me = build_mesh(a, "perf")
    t_build = time.perf_counter() - t0
    obj = bpy.data.objects.new("perf", me)
    bpy.context.scene.collection.objects.link(obj)
    dg = bpy.context.evaluated_depsgraph_get()
    t0 = time.perf_counter()
    c = extract_corners(obj, dg)
    weld(c, VertexFormat.parse("P4h_N4b_G4b_B4b_T2h"))
    t_ext = time.perf_counter() - t0
    print(f"PERF tris={a.triangle_count} build={t_build:.3f}s extract+weld={t_ext:.3f}s")
    assert t_build < 0.5 and t_ext < 1.5
