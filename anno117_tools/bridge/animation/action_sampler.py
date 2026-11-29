"""An Action on an armature sampled into an AnimationClip: the inverse of ``build_action`` (14 §3.5).

``build_action`` keys the basis ``rest_inverse @ local``; here ``local = rest_inverse^-1 @ basis``. Only bones with
F-curves become tracks (an unkeyed root stands at the origin when read back, like a clip that does not name it).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

from ...core.geometry.animation_clip import AnimationClip
from .action_builder import _rest_inverse

DEFAULT_CLIP_RATE = 15


def _fcurves(action: Any) -> list[Any]:
    """Every F-curve of the action's first slot (all layers and strips)."""
    slot = action.slots[0] if len(action.slots) else None
    found: list[Any] = []
    if slot is None:
        return found
    for layer in action.layers:
        for strip in layer.strips:
            bag = strip.channelbag(slot)
            if bag is not None:
                found.extend(bag.fcurves)
    return found


def _bone_curves(curves: list[Any]) -> dict[str, dict[str, dict[int, Any]]]:
    """bone name -> property ('location', 'rotation_quaternion', 'rotation_euler') -> index -> fcurve."""
    out: dict[str, dict[str, dict[int, Any]]] = {}
    for fc in curves:
        path = str(fc.data_path)
        if not path.startswith('pose.bones["'):
            continue
        name, _, prop = path[len('pose.bones["') :].partition('"].')
        if prop in ("location", "rotation_quaternion", "rotation_euler"):
            out.setdefault(name, {}).setdefault(prop, {})[int(fc.array_index)] = fc
    return out


def _value(curves: dict[int, Any], index: int, frame: float, default: float) -> float:
    fc = curves.get(index)
    return float(fc.evaluate(frame)) if fc is not None else default


def _frame_span(action: Any, curves: list[Any]) -> tuple[float, float]:
    if bool(action.use_frame_range):
        return float(action.frame_range[0]), float(action.frame_range[1])
    frames = [float(p.co[0]) for fc in curves for p in fc.keyframe_points]
    return (min(frames), max(frames)) if frames else (0.0, 0.0)


def sample_action(
    action: Any, armature: Any, scene_fps: float, name: str, clip_rate: int = DEFAULT_CLIP_RATE
) -> AnimationClip:
    """Sample ``action`` for ``armature`` every ``1 / clip_rate`` s from the action's first frame to its last.

    Raises ``ValueError`` when the action keys no bone of the armature.
    """
    curves = _fcurves(action)
    by_bone = _bone_curves(curves)
    first, last = _frame_span(action, curves)
    duration = max((last - first) / scene_fps, 0.0)
    steps = max(math.ceil(duration * clip_rate - 1e-6), 1)
    times = np.minimum(np.arange(steps + 1, dtype=np.float64) / clip_rate, duration) if duration > 0 else np.zeros(1)
    tracks = []
    for bone in armature.data.bones:
        props = by_bone.get(bone.name)
        if not props:
            continue
        rest = _rest_inverse(bone).inverted()
        loc_c = props.get("location", {})
        quat_c = props.get("rotation_quaternion", {})
        euler_c = props.get("rotation_euler", {})
        pose_bone = armature.pose.bones.get(bone.name)
        euler_order = str(pose_bone.rotation_mode) if pose_bone is not None else "XYZ"
        if euler_order in ("QUATERNION", "AXIS_ANGLE"):
            euler_order = "XYZ"
        rotations = np.zeros((len(times), 4))
        positions = np.zeros((len(times), 3))
        previous: Quaternion | None = None
        for k, t in enumerate(times):
            frame = first + float(t) * scene_fps
            loc = Vector([_value(loc_c, i, frame, 0.0) for i in range(3)])
            if quat_c or not euler_c:
                quat = Quaternion([_value(quat_c, i, frame, 1.0 if i == 0 else 0.0) for i in range(4)])
                quat.normalize()
            else:
                quat = Euler([_value(euler_c, i, frame, 0.0) for i in range(3)], euler_order).to_quaternion()
            local = rest @ Matrix.LocRotScale(loc, quat, None)
            p, r, _s = local.decompose()
            if previous is not None and previous.dot(r) < 0:
                r.negate()
            previous = r
            rotations[k] = (r.x, r.y, r.z, r.w)
            positions[k] = (p.x, p.y, p.z)
        tracks.append((str(bone.name), times.copy(), rotations, positions))
    if not tracks:
        raise ValueError(f"action {action.name} animates no bone of {armature.name}")
    return AnimationClip(name, float(duration), int(clip_rate), tuple(tracks))
