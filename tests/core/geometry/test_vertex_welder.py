from __future__ import annotations

import numpy as np
import pytest

from anno117_tools.core.errors import WriteError
from anno117_tools.core.geometry.vertex_format import VertexFormat
from anno117_tools.core.geometry.vertex_welder import weld
from tests.core.geometry._mesh_helpers import cube_corners

FMT = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h")


def test_cube_split_normals_gives_24_vertices() -> None:
    a = weld(cube_corners(uv_seams=False), FMT)
    assert a.vertex_count == 24
    assert a.triangle_count == 12
    assert a.submeshes[0].corner_count == 36


def test_smooth_vertices_weld() -> None:
    c = cube_corners(uv_seams=False)
    c.corner_normals[:] = np.array([0, 0, 1], np.float32)
    c.corner_tangents[:] = np.array([1, 0, 0], np.float32)
    assert weld(c, FMT).vertex_count == 8


def test_uv_seams_split() -> None:
    c = cube_corners(uv_seams=False)
    c.corner_normals[:] = np.array([0, 0, 1], np.float32)
    c.corner_tangents[:] = np.array([1, 0, 0], np.float32)
    c.corner_uvs = [np.where(np.arange(36)[:, None] < 18, 0.0, 1.0).astype(np.float32).repeat(2, axis=1)]
    assert 8 < weld(c, FMT).vertex_count <= 16


def test_vertices_in_order_of_first_use() -> None:
    a = weld(cube_corners(), FMT)
    firsts = np.unique(a.corner_vertex, return_index=True)[1]
    assert np.all(np.diff(firsts) > 0)


def test_half_quantisation_merges() -> None:
    c = cube_corners(uv_seams=False)
    c.corner_normals[:] = np.array([0, 0, 1], np.float32)
    c.corner_tangents[:] = np.array([1, 0, 0], np.float32)
    c.corner_uvs = [np.full((36, 2), 0.3, np.float32)]
    c.corner_uvs[0][1] += 1e-6  # below half precision
    assert weld(c, FMT).vertex_count == 8


def test_materials_make_ordered_submeshes() -> None:
    mats = (2, 0, 2, 0, 1, 1, 0, 0, 2, 2, 1, 0)
    a = weld(cube_corners(mats), FMT)
    assert [(s.material_index, s.corner_count) for s in a.submeshes] == [(0, 15), (1, 9), (2, 12)]
    assert [s.first_corner for s in a.submeshes] == [0, 15, 24]


def test_unused_slot_has_no_submesh() -> None:
    a = weld(cube_corners((3,) * 12), FMT)
    assert [s.material_index for s in a.submeshes] == [3]


def test_skin_and_colours_in_key() -> None:
    fmt = VertexFormat.parse("P4h_N4b_G4b_B4b_T2h_C4b_I4b_W4b")
    c = cube_corners(uv_seams=False)
    c.corner_normals[:] = np.array([0, 0, 1], np.float32)
    c.corner_tangents[:] = np.array([1, 0, 0], np.float32)
    c.corner_colors = [np.ones((36, 4), np.float32)]
    c.vertex_joints = np.zeros((8, 4), np.uint8)
    c.vertex_weights = np.tile(np.array([1, 0, 0, 0], np.float32), (8, 1))
    a = weld(c, fmt)
    assert a.vertex_count == 8
    assert a.joint_indices is not None and a.joint_weights is not None
    c.corner_colors[0][0] = 0.5
    assert weld(c, fmt).vertex_count == 9


def test_bad_counts_raise() -> None:
    c = cube_corners()
    c.triangle_material = np.zeros(5, np.int32)
    with pytest.raises(WriteError):
        weld(c, FMT)
