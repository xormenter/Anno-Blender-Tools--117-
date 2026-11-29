"""Evaluate a skinned mesh in the armature's rest pose (14 §4.3), restoring the pose setting afterwards."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import bpy


def _armatures(obj: Any) -> list[Any]:
    found = []
    for modifier in obj.modifiers:
        target = getattr(modifier, "object", None) if modifier.type == "ARMATURE" else None
        if target is not None and target.type == "ARMATURE" and target not in found:
            found.append(target)
    return found


@contextmanager
def rest_pose(obj: Any) -> Iterator[bool]:
    """Set ``pose_position`` to REST on the armatures deforming ``obj``; yields True when anything changed
    (the caller then needs a fresh evaluated depsgraph). The previous setting is restored on exit."""
    changed = [(a, str(a.data.pose_position)) for a in _armatures(obj) if a.data.pose_position != "REST"]
    for arm, _old in changed:
        arm.data.pose_position = "REST"
    if changed:
        bpy.context.view_layer.update()
    try:
        yield bool(changed)
    finally:
        for arm, old in changed:
            arm.data.pose_position = old
        if changed:
            bpy.context.view_layer.update()
