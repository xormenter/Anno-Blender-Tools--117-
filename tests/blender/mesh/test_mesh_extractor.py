"""Tests for extract_corners."""

from __future__ import annotations

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))

from mesh_fixtures import cube_arrays

from anno117_tools.bridge.mesh.mesh_builder import assign_vertex_groups, build_mesh
from anno117_tools.bridge.mesh.mesh_extractor import extract_corners
from anno117_tools.bridge.mesh.mesh_hash import mesh_content_hash


def _obj(name: str, skinned: bool = False) -> bpy.types.Object:
    a = cube_arrays(skinned=skinned)
    obj = bpy.data.objects.new(name, build_mesh(a, name))
    bpy.context.scene.collection.objects.link(obj)
    if skinned:
        assign_vertex_groups(obj, a, ["root", "arm"])
    return obj


def test_extract_basic() -> None:
    obj = _obj("ex_basic")
    c = extract_corners(obj, bpy.context.evaluated_depsgraph_get())
    assert c.corner_vertex.shape == (36,) and c.triangle_material.tolist() == [0] * 6 + [1] * 6
    assert len(c.corner_uvs) == 2 and len(c.corner_colors) == 1
    assert c.corner_tangents is not None and c.corner_bitangent_signs is not None
    assert np.allclose(np.linalg.norm(c.corner_tangents, axis=1), 1.0, atol=1e-3)
    assert extract_corners(obj, bpy.context.evaluated_depsgraph_get(), tangents=False).corner_tangents is None
    one = extract_corners(obj, bpy.context.evaluated_depsgraph_get(), uv_names=["UVMap.001"], color_names=[])
    assert len(one.corner_uvs) == 1 and one.corner_colors == []


def test_extract_weights() -> None:
    obj = _obj("ex_w", skinned=True)
    c = extract_corners(obj, bpy.context.evaluated_depsgraph_get(), joint_index={"root": 0, "arm": 1})
    assert c.vertex_joints is not None and c.vertex_weights is not None
    assert c.vertex_joints[0].tolist()[:2] == [0, 1]
    assert np.allclose(c.vertex_weights[0], [0.75, 0.25, 0, 0], atol=1e-5)


def test_modifier_respected() -> None:
    obj = _obj("ex_mirror")
    base = extract_corners(obj, bpy.context.evaluated_depsgraph_get()).corner_vertex.shape[0]
    obj.modifiers.new("m", "MIRROR")
    bpy.context.view_layer.update()
    n = extract_corners(obj, bpy.context.evaluated_depsgraph_get()).corner_vertex.shape[0]
    assert n == base * 2


def test_hash_stable() -> None:
    obj = _obj("ex_hash")
    dg = bpy.context.evaluated_depsgraph_get()
    assert mesh_content_hash(extract_corners(obj, dg)) == mesh_content_hash(extract_corners(obj, dg))
    a = cube_arrays()
    h = mesh_content_hash(a)
    a.positions[0, 0] += 1
    assert mesh_content_hash(a) != h
