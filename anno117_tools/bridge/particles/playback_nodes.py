"""The shared ``ANNO_RDP_Playback`` geometry node group (design note 17 §3.1).

Keeps the cache points of the current recording frame and draws each as a textured quad: camera-facing for
view-aligned materials (spun by the rotation track), else turned by the rotation track as Euler angles. In the
viewport the quads face the view (``view_follower`` keeps an Empty on it), in renders the active camera.
Inputs: ``Start`` (scene seconds where frame 0 plays), ``Speed`` (cfg ``TimeScale``), ``Frame Time`` (ms),
``Frame Count``, ``Loop``.
"""

from __future__ import annotations

import math
from typing import Any

import bpy

from .cache_mesh import BILLBOARD, FRAME, MATERIAL, ROTATION, SCALE
from .view_follower import view_object

GROUP_NAME = "ANNO_RDP_Playback"
VERSION_KEY = "anno117_version"
VERSION = 2
UV_NAME = "UVMap"
START = "Start"
SPEED = "Speed"
VIEW_SWITCH = "anno_view"  # node whose True input holds the view Empty
FRAME_TIME = "Frame Time"
FRAME_COUNT = "Frame Count"
LOOP = "Loop"
_TAU = 2.0 * math.pi


class _Builder:
    def __init__(self, tree: bpy.types.NodeTree) -> None:
        self.tree = tree
        self.nodes = tree.nodes
        self.links = tree.links

    def node(self, kind: str, **props: Any) -> Any:
        node = self.nodes.new(kind)
        for key, value in props.items():
            setattr(node, key, value)
        return node

    def link(self, out: Any, into: Any) -> None:
        self.links.new(out, into)

    def math(self, operation: str, a: Any, b: Any = None) -> Any:
        node = self.node("ShaderNodeMath", operation=operation)
        for socket, value in ((node.inputs[0], a), (node.inputs[1], b)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            elif value is not None:
                self.link(value, socket)
        return node.outputs[0]

    def attribute(self, name: str, data_type: str) -> Any:
        node = self.node("GeometryNodeInputNamedAttribute", data_type=data_type)
        node.inputs["Name"].default_value = name
        return node.outputs["Attribute"]


def _interface(tree: bpy.types.NodeTree) -> None:
    tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    tree.interface.new_socket(START, in_out="INPUT", socket_type="NodeSocketFloat")
    speed = tree.interface.new_socket(SPEED, in_out="INPUT", socket_type="NodeSocketFloat")
    speed.default_value = 1.0
    speed.min_value = 0.0
    frame_time = tree.interface.new_socket(FRAME_TIME, in_out="INPUT", socket_type="NodeSocketFloat")
    frame_time.default_value = 1000.0 / 30.0
    frame_time.min_value = 0.001
    count = tree.interface.new_socket(FRAME_COUNT, in_out="INPUT", socket_type="NodeSocketInt")
    count.default_value = 1
    count.min_value = 1
    loop = tree.interface.new_socket(LOOP, in_out="INPUT", socket_type="NodeSocketBool")
    loop.default_value = True
    tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")


def _current_frame(b: _Builder, group_in: Any) -> Any:
    """floor((scene seconds - Start) * Speed * 1000 / Frame Time), wrapped into the recording when ``Loop``."""
    time = b.node("GeometryNodeInputSceneTime")
    since = b.math("SUBTRACT", time.outputs["Seconds"], group_in.outputs[START])
    elapsed = b.math("MULTIPLY", since, group_in.outputs[SPEED])
    frame = b.math("FLOOR", b.math("DIVIDE", b.math("MULTIPLY", elapsed, 1000.0), group_in.outputs[FRAME_TIME]))
    wrapped = b.math("FLOORED_MODULO", frame, group_in.outputs[FRAME_COUNT])
    switch = b.node("GeometryNodeSwitch", input_type="FLOAT")
    b.link(group_in.outputs[LOOP], switch.inputs["Switch"])
    b.link(frame, switch.inputs["False"])
    b.link(wrapped, switch.inputs["True"])
    return switch.outputs["Output"]


def _viewer(b: _Builder, view: bpy.types.Object) -> Any:
    """The view Empty in the viewport, the active camera in renders."""
    switch = b.node("GeometryNodeSwitch", input_type="OBJECT", name=VIEW_SWITCH)
    b.link(b.node("GeometryNodeIsViewport").outputs[0], switch.inputs["Switch"])
    b.link(b.node("GeometryNodeInputActiveCamera").outputs[0], switch.inputs["False"])
    switch.inputs["True"].default_value = view
    return switch.outputs["Output"]


def _rotation(b: _Builder, view: bpy.types.Object) -> Any:
    rot = b.node("ShaderNodeSeparateXYZ")
    b.link(b.attribute(ROTATION, "FLOAT_VECTOR"), rot.inputs[0])
    camera = b.node("GeometryNodeObjectInfo", transform_space="RELATIVE")
    b.link(_viewer(b, view), camera.inputs["Object"])
    to_camera = b.node("ShaderNodeVectorMath", operation="SUBTRACT")
    b.link(camera.outputs["Location"], to_camera.inputs[0])
    b.link(b.node("GeometryNodeInputPosition").outputs[0], to_camera.inputs[1])
    facing = b.node("FunctionNodeAlignRotationToVector", axis="Z")
    b.link(to_camera.outputs[0], facing.inputs["Vector"])
    spin = b.node("FunctionNodeAxisAngleToRotation")
    spin.inputs["Axis"].default_value = (0.0, 0.0, 1.0)
    b.link(b.math("MULTIPLY", rot.outputs["Y"], _TAU), spin.inputs["Angle"])
    billboard = b.node("FunctionNodeRotateRotation", rotation_space="LOCAL")
    b.link(facing.outputs["Rotation"], billboard.inputs["Rotation"])
    b.link(spin.outputs["Rotation"], billboard.inputs["Rotate By"])
    euler = b.node("ShaderNodeVectorMath", operation="SCALE")
    b.link(b.attribute(ROTATION, "FLOAT_VECTOR"), euler.inputs[0])
    euler.inputs["Scale"].default_value = _TAU
    oriented = b.node("FunctionNodeEulerToRotation")
    b.link(euler.outputs[0], oriented.inputs["Euler"])
    switch = b.node("GeometryNodeSwitch", input_type="ROTATION")
    b.link(b.attribute(BILLBOARD, "BOOLEAN"), switch.inputs["Switch"])
    b.link(oriented.outputs["Rotation"], switch.inputs["False"])
    b.link(billboard.outputs[0], switch.inputs["True"])
    return switch.outputs["Output"]


def _quad(b: _Builder) -> Any:
    grid = b.node("GeometryNodeMeshGrid")
    grid.inputs["Vertices X"].default_value = 2
    grid.inputs["Vertices Y"].default_value = 2
    uv = b.node("GeometryNodeStoreNamedAttribute", data_type="FLOAT2", domain="CORNER")
    uv.inputs["Name"].default_value = UV_NAME
    b.link(grid.outputs["Mesh"], uv.inputs["Geometry"])
    b.link(grid.outputs["UV Map"], uv.inputs["Value"])
    return uv.outputs["Geometry"]


def _build(tree: bpy.types.NodeTree, view: bpy.types.Object) -> None:
    b = _Builder(tree)
    _interface(tree)
    group_in = b.node("NodeGroupInput")
    group_out = b.node("NodeGroupOutput")
    off = b.math(
        "GREATER_THAN",
        b.math("ABSOLUTE", b.math("SUBTRACT", b.attribute(FRAME, "INT"), _current_frame(b, group_in))),
        0.5,
    )
    keep = b.node("GeometryNodeDeleteGeometry", domain="POINT")
    b.link(group_in.outputs["Geometry"], keep.inputs["Geometry"])
    b.link(off, keep.inputs["Selection"])
    instances = b.node("GeometryNodeInstanceOnPoints")
    b.link(keep.outputs["Geometry"], instances.inputs["Points"])
    b.link(_quad(b), instances.inputs["Instance"])
    b.link(_rotation(b, view), instances.inputs["Rotation"])
    b.link(b.attribute(SCALE, "FLOAT_VECTOR"), instances.inputs["Scale"])
    realize = b.node("GeometryNodeRealizeInstances")
    b.link(instances.outputs["Instances"], realize.inputs["Geometry"])
    material = b.node("GeometryNodeSetMaterialIndex")
    b.link(realize.outputs["Geometry"], material.inputs["Geometry"])
    b.link(b.attribute(MATERIAL, "INT"), material.inputs["Material Index"])
    b.link(material.outputs["Geometry"], group_out.inputs["Geometry"])


def playback_group() -> bpy.types.NodeTree:
    """The shared node group, (re)built when missing or from an older version."""
    view = view_object()
    tree = bpy.data.node_groups.get(GROUP_NAME)
    if tree is not None and tree.bl_idname == "GeometryNodeTree" and tree.get(VERSION_KEY) == VERSION:
        switch = tree.nodes.get(VIEW_SWITCH)
        if switch is not None and switch.inputs["True"].default_value != view:
            switch.inputs["True"].default_value = view
        return tree
    if tree is None or tree.bl_idname != "GeometryNodeTree":
        tree = bpy.data.node_groups.new(GROUP_NAME, "GeometryNodeTree")
    else:
        tree.nodes.clear()
        tree.interface.clear()
    _build(tree, view)
    tree[VERSION_KEY] = VERSION
    return tree
