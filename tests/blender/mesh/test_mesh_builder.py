"""Tests for build_mesh / assign_vertex_groups."""

from __future__ import annotations

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

from mesh_fixtures import cube_arrays

from anno117_tools.bridge.mesh.mesh_builder import assign_vertex_groups, build_mesh


def test_build_cube() -> None:
    a = cube_arrays()
    me = build_mesh(a, "cube_t")
    assert (len(me.vertices), len(me.loops), len(me.polygons)) == (24, 36, 12)
    assert [u.name for u in me.uv_layers] == ["UVMap", "UVMap.001"]
    uv = np.empty(72, np.float32)
    me.uv_layers[1].data.foreach_get("uv", uv)
    assert np.allclose(uv.reshape(-1, 2), a.uvs[1][a.corner_vertex])
    col = me.attributes["Col"]
    assert col.data_type == "BYTE_COLOR" and col.domain == "POINT"
    got = np.empty(24 * 4, np.float32)
    col.data.foreach_get("color_srgb", got)
    assert np.allclose(got.reshape(-1, 4), a.colors[0], atol=1 / 255)
    mat = np.empty(12, np.int32)
    me.polygons.foreach_get("material_index", mat)
    assert mat.tolist() == [0] * 6 + [1] * 6
    cn = np.empty(36 * 3, np.float32)
    me.corner_normals.foreach_get("vector", cn)
    assert np.allclose(cn.reshape(-1, 3), a.normals[a.corner_vertex], atol=1e-4)
    raw = np.empty(24, np.int8)
    me.attributes["_anno_raw_X_1"].data.foreach_get("value", raw)
    assert (raw.view(np.uint8) == a.extra["X"][:, 1]).all()
    assert "_anno_bitangent_sign" in me.attributes


def test_vertex_groups() -> None:
    a = cube_arrays()
    me = build_mesh(a, "cube_vg")
    obj = bpy.data.objects.new("cube_vg", me)
    assign_vertex_groups(obj, a, ["root", "arm"])
    assert [g.name for g in obj.vertex_groups] == ["root", "arm"]
    groups = {g.group: g.weight for g in me.vertices[5].groups}
    assert abs(groups[0] - 0.75) < 1e-6 and abs(groups[1] - 0.25) < 1e-6


def test_unskinned_noop() -> None:
    a = cube_arrays(skinned=False)
    obj = bpy.data.objects.new("cube_ns", build_mesh(a, "cube_ns"))
    assign_vertex_groups(obj, a, ["a"])
    assert len(obj.vertex_groups) == 0
