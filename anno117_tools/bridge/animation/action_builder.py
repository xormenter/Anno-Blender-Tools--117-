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
import numpy as np
from mathutils import Matrix, Quaternion, Vector

from ...core.geometry.animation_clip import AnimationClip

log = logging.getLogger(__name__)

LINEAR = "LINEAR"
_LINEAR_ID = 1  # index of LINEAR in the keyframe interpolation enum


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
    points.foreach_set("interpolation", [_LINEAR_ID] * len(frames))  # one call, not one RNA write per key
    fcurve.update()


def _keys_matrix(rest_inverse: Matrix, locals_: list[Matrix]) -> tuple[list[list[float]], list[list[float]]]:
    """Location and quaternion (w, x, y, z) channels of ``rest_inverse @ local`` per key, hemisphere-continuous."""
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
    return locs, quats


def _keys_numpy(
    rest_inverse: Matrix, rotations: Any, positions: Any
) -> tuple[list[list[float]], list[list[float]]] | None:
    """``_keys_matrix`` for all keys at once; None when ``rest_inverse`` is not a pure rotation + translation."""
    rest_loc, rest_rot, rest_scale = rest_inverse.decompose()
    if any(abs(v - 1.0) > 1e-5 for v in rest_scale):
        return None
    rot3 = np.array(rest_inverse.to_3x3(), dtype=np.float64)
    if not np.allclose(rot3 @ rot3.T, np.eye(3), atol=1e-5):
        return None
    locs = positions @ rot3.T + np.array(rest_loc, dtype=np.float64)
    q = np.stack([rotations[:, 3], rotations[:, 0], rotations[:, 1], rotations[:, 2]], axis=1)  # (w, x, y, z)
    norms = np.linalg.norm(q, axis=1, keepdims=True)
    q = q / np.where(norms > 0.0, norms, 1.0)
    aw, ax, ay, az = rest_rot
    bw, bx, by, bz = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    out = np.stack(
        [
            aw * bw - ax * bx - ay * by - az * bz,
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
        ],
        axis=1,
    )
    if len(out) > 1:  # keep each key in the previous key's hemisphere (flips accumulate)
        signs = np.where(np.einsum("ij,ij->i", out[1:], out[:-1]) < 0.0, -1.0, 1.0)
        out[1:] *= np.cumprod(signs)[:, None]
    return [list(map(float, c)) for c in locs.T], [list(map(float, c)) for c in out.T]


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
            locs, quats = _keys_matrix(rest_inverse, [Matrix.Identity(4)])
        else:
            times, rotations, positions = track
            frames = [float(t) * fps for t in times]
            keys = _keys_numpy(
                rest_inverse, np.asarray(rotations, dtype=np.float64), np.asarray(positions, dtype=np.float64)
            )
            if keys is None:  # a scaled or sheared rest: the exact matrix path
                keys = _keys_matrix(
                    rest_inverse,
                    [
                        Matrix.LocRotScale(
                            Vector(p), Quaternion((float(r[3]), float(r[0]), float(r[1]), float(r[2]))), None
                        )
                        for r, p in zip(rotations, positions, strict=True)
                    ],
                )
            locs, quats = keys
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
