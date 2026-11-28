"""Armature object from rdm joint bind poses (T28)."""

from __future__ import annotations

import logging

import bpy
from mathutils import Matrix, Quaternion, Vector

from ...core.geometry.skeleton import Joint, Skeleton

log = logging.getLogger(__name__)

BONE_LENGTH: float = 0.05
BIND_KEY = "anno_bind"


def bone_name(joint: Joint) -> str:
    """The bone (and vertex group) name of a joint."""
    return joint.name.decode("utf-8", "replace").rstrip("\0")


def joint_matrix(joint: Joint) -> Matrix:
    """World matrix of a joint in Blender space.

    The rdm stores the inverse bind pose (position t, rotation q, already conjugated back by the reader), so the
    joint's world rotation is conj(q) and its world position is ``-(conj(q) @ t)``.
    """
    x, y, z, w = joint.bind_rotation
    rot = Quaternion((w, -x, -y, -z)).to_matrix()
    head = -(rot @ Vector(joint.bind_position))
    matrix = rot.to_4x4()
    matrix.translation = head
    return matrix


def build_armature(skeleton: Skeleton, name: str, collection: bpy.types.Collection) -> bpy.types.Object:
    """Armature object with one bone per joint (rule: head = joint position, tail = head + 0.05 along the joint's
    local Y, so the bone roll follows the joint rotation; parents as stored).

    Each bone keeps ``bone["anno_bind"] = [px, py, pz, qx, qy, qz, qw]`` (the stored bind position and rotation) for
    a later exporter. One EDIT-mode switch per armature; the previous active object and mode are restored.
    """
    data = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, data)
    collection.objects.link(obj)
    view_layer = bpy.context.view_layer
    previous = view_layer.objects.active
    previous_mode = previous.mode if previous is not None else "OBJECT"
    if previous is not None and previous_mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    view_layer.objects.active = obj
    try:
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            _fill_bones(data, skeleton)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")
    finally:
        if previous is not None and previous.name in bpy.data.objects:
            view_layer.objects.active = previous
            if previous_mode != "OBJECT":
                bpy.ops.object.mode_set(mode=previous_mode)
        else:
            view_layer.objects.active = None
    for joint in skeleton.joints:
        bone = data.bones.get(bone_name(joint))
        if bone is not None:
            bone[BIND_KEY] = [*joint.bind_position, *joint.bind_rotation]
    return obj


def _fill_bones(data: bpy.types.Armature, skeleton: Skeleton) -> None:
    edit_bones = data.edit_bones
    created: list[bpy.types.EditBone] = []
    for joint in skeleton.joints:
        matrix = joint_matrix(joint)
        eb = edit_bones.new(bone_name(joint))
        eb.head = matrix.translation
        eb.tail = matrix.translation + Vector((0.0, BONE_LENGTH, 0.0))
        eb.matrix = matrix
        eb.length = BONE_LENGTH
        created.append(eb)
        if 0 <= joint.parent < len(created) - 1:
            eb.parent = created[joint.parent]
    if len({eb.name for eb in created}) != len(created):
        log.warning("skeleton has duplicate joint names; Blender renamed some bones")
