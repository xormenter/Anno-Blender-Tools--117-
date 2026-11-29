"""An AnimationClip as a slotted Action on an armature (14 §3.3, 13 §F).

A track key is the joint's local transform ``L`` (Blender space, relative to its parent). Blender poses a bone as
``parent_pose @ rest_rel @ basis`` with ``rest_rel = parent.matrix_local^-1 @ bone.matrix_local``, so the keyed
basis is ``rest_rel^-1 @ L``. A root the clip does not name stands at the origin (toolbox ``CRig.world``); other
joints it does not name keep their bind pose (no keys).
"""

from __future__ import annotations

import hashlib
import logging
from typing import Any

import bpy
from mathutils import Matrix, Quaternion, Vector

from ...core.geometry.animation_clip import AnimationClip

log = logging.getLogger(__name__)

LINEAR = "LINEAR"


def rig_signature(armature: Any) -> str:
    """A short hash of the armature's bone names and rest matrices (clips are baked against them)."""
    digest = hashlib.blake2b(digest_size=6)
    for bone in armature.data.bones:
        digest.update(bone.name.encode("utf-8", "replace"))
        digest.update(",".join(f"{v:.4f}" for row in bone.matrix_local for v in row).encode())
    return digest.hexdigest()


def _rest_inverse(bone: Any) -> Matrix:
    rel = bone.parent.matrix_local.inverted() @ bone.matrix_local if bone.parent is not None else bone.matrix_local
    return rel.inverted()


def _bag(action: Any, slot: Any) -> Any:
    layer = action.layers.new("Layer")
    strip = layer.strips.new(type="KEYFRAME")
    return strip.channelbag(slot, ensure=True)


def _curve(bag: Any, path: str, index: int, group: Any, frames: list[float], values: list[float]) -> None:
    fcurve = bag.fcurves.new(path, index=index)
    fcurve.group = group
    points = fcurve.keyframe_points
    points.add(len(frames))
    co = [0.0] * (2 * len(frames))
    co[0::2] = frames
    co[1::2] = values
    points.foreach_set("co", co)
    for point in points:
        point.interpolation = LINEAR
    fcurve.update()


def build_action(clip: AnimationClip, armature: Any, fps: float, name: str) -> tuple[Any, int]:
    """Bake ``clip`` for ``armature`` at ``fps`` (frame 0 = clip start). Returns (action, bones keyed)."""
    action = bpy.data.actions.new(name)
    slot = action.slots.new(id_type="OBJECT", name=name)
    bag = _bag(action, slot)
    tracks = {joint: (times, rotations, positions) for joint, times, rotations, positions in clip.tracks if len(times)}
    keyed = 0
    for bone in armature.data.bones:
        track = tracks.get(bone.name)
        if track is None and bone.parent is not None:
            continue
        rest_inverse = _rest_inverse(bone)
        if track is None:  # an unnamed root stands at the origin
            frames = [0.0]
            locals_ = [Matrix.Identity(4)]
        else:
            times, rotations, positions = track
            frames = [float(t) * fps for t in times]
            locals_ = [
                Matrix.LocRotScale(Vector(p), Quaternion((float(r[3]), float(r[0]), float(r[1]), float(r[2]))), None)
                for r, p in zip(rotations, positions, strict=True)
            ]
        locs: list[list[float]] = [[], [], []]
        quats: list[list[float]] = [[], [], [], []]
        previous: Quaternion | None = None
        for local in locals_:
            loc, rot, _scale = (rest_inverse @ local).decompose()
            if previous is not None and previous.dot(rot) < 0:
                rot.negate()
            previous = rot
            for i in range(3):
                locs[i].append(loc[i])
            for i in range(4):
                quats[i].append(rot[i])
        group = bag.groups.new(bone.name)
        base = f'pose.bones["{bone.name}"]'
        for i in range(3):
            _curve(bag, f"{base}.location", i, group, frames, locs[i])
        for i in range(4):
            _curve(bag, f"{base}.rotation_quaternion", i, group, frames, quats[i])
        keyed += 1
    action.frame_range = (0.0, max(clip.duration * fps, 1.0))
    action.use_frame_range = True
    return action, keyed
