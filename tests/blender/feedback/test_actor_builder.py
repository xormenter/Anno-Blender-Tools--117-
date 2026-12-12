"""Feedback actor copies: props from their own file come along, LOD meshes keep their skin weights."""

from __future__ import annotations

from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import bpy
import numpy as np
import pytest

from anno117_tools.bridge.feedback import actor_builder
from anno117_tools.bridge.mapping import model_mesh_flow


@pytest.fixture
def unit(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    """A unit: armature, skinned mesh below it, and a tool from its own file (an empty instancing a collection)
    held by a hand bone. ``vis`` stands in for the VISIBILITY conditions read from the cfg."""
    col = bpy.data.collections.new("ANNO_test_unit")
    tool_col = bpy.data.collections.new("ANNO_test_hammer")
    arm = bpy.data.objects.new("test_unit_arm", bpy.data.armatures.new("test_unit_arm"))
    mesh = bpy.data.objects.new("test_unit_mesh", bpy.data.meshes.new("test_unit_mesh"))
    mesh.parent = arm
    mod = mesh.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    tool = bpy.data.objects.new("test_hammer", None)
    tool.instance_type = "COLLECTION"
    tool.instance_collection = tool_col
    tool.parent = arm
    tool["vis"] = [0x40000]
    for obj in (arm, mesh, tool):
        col.objects.link(obj)
    monkeypatch.setattr(actor_builder, "visibility_conditions", lambda o: list(o.get("vis", ())))
    target = bpy.data.collections.new("test_actors")
    yield {"col": col, "arm": arm, "mesh": mesh, "tool": tool, "tool_col": tool_col, "target": target}
    for obj in list(target.objects):
        bpy.data.objects.remove(obj)
    for obj in (tool, mesh, arm):
        bpy.data.objects.remove(obj)
    for c in (target, col, tool_col):
        bpy.data.collections.remove(c)


def test_copy_unit_takes_prop_instancers(unit: dict[str, Any]) -> None:
    made = actor_builder._copy_unit("Actor 1.0", unit["col"], unit["target"])
    assert made is not None
    copies = made["src"]
    tool = copies["test_hammer"]
    assert tool.instance_collection == unit["tool_col"]
    assert tool.parent == copies["test_unit_arm"]
    assert copies["test_unit_mesh"].modifiers["Armature"].object == copies["test_unit_arm"]
    # toggled like any part: hidden by scale until the state shows it
    assert list(tool[actor_builder.VIS_KEY]) == [0x40000]
    assert tool.scale.length == 0.0
    assert actor_builder.shown_in(tool[actor_builder.VIS_KEY], 0xC0000 & 0x40000)


def test_copy_unit_skips_particle_playback_mesh(unit: dict[str, Any]) -> None:
    from anno117_tools.bridge.particles.particle_preview import PREVIEW_KEY

    emitter = bpy.data.objects.new("test_unit_emitter", None)
    emitter.parent = unit["arm"]
    fx = bpy.data.objects.new("test_unit_emitter.fx", bpy.data.meshes.new("test_unit_fx"))
    fx.parent = emitter
    fx[PREVIEW_KEY] = True
    for obj in (emitter, fx):
        unit["col"].objects.link(obj)
    try:
        made = actor_builder._copy_unit("Actor 3.0", unit["col"], unit["target"])
        assert made is not None
        assert "test_unit_emitter.fx" not in made["src"]
        assert "test_unit_mesh" in made["src"]
    finally:
        bpy.data.objects.remove(fx)
        bpy.data.objects.remove(emitter)


def test_copy_unit_without_body_is_none(unit: dict[str, Any]) -> None:
    only_tool = bpy.data.collections.new("ANNO_only_tool")
    only_tool.objects.link(unit["tool"])
    try:
        assert actor_builder._copy_unit("Actor 2.0", only_tool, unit["target"]) is None
    finally:
        bpy.data.collections.remove(only_tool)


def test_lod_mesh_gets_weights_in_unit_group_order(monkeypatch: pytest.MonkeyPatch) -> None:
    mesh = bpy.data.meshes.new("test_lod")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    arrays = SimpleNamespace(
        vertex_count=3,
        joint_indices=np.array([[0, 1], [1, 0], [0, 0]], np.uint8),
        joint_weights=np.array([[1.0, 0.0], [0.75, 0.25], [1.0, 0.0]], np.float32),
    )
    content = SimpleNamespace(meshes=[SimpleNamespace(skeleton_index=0, arrays=arrays)])
    monkeypatch.setattr(model_mesh_flow, "read_content", lambda *_a: content)
    monkeypatch.setattr(model_mesh_flow, "_joint_names", lambda _c: ["hip", "spine"])
    try:
        # the unit mesh lists spine first: the LOD weights must use its indices, not the rdm joint order
        actor_builder._skin(mesh, None, None, ("spine", "hip"))
        weights = [{g.group: round(g.weight, 3) for g in v.groups} for v in mesh.vertices]
        assert weights == [{1: 1.0}, {0: 0.75, 1: 0.25}, {1: 1.0}]
    finally:
        bpy.data.meshes.remove(mesh)
