"""Procedural sway while the timeline plays (14 §3.2): the winning ANIMATION_TRANSFORM's Rotation, in Euler degrees.

The sway turns about the part's own (local) axes. It is a delta rotation on the object, never part of its
ORIENTATION: ``animation_driven`` counts a swaying object as animated, so the write-back guards skip it, and ``clear_sway`` removes it when playback stops.
"""

from __future__ import annotations

import logging
import math
from typing import Any

from mathutils import Euler

from ..mapping.condition_state import (
    ANIMATION,
    SWAY_KEY,
    effective_conditions,
    element_objects,
    transformer_subs,
    winners,
)
from ..properties.field_access import get_scalar, get_vector

log = logging.getLogger(__name__)

_AXES = (0, 2, 1)  # Anno (x, y, z) -> Blender axis: the up axis differs
_MIRROR = -1.0  # swapping two axes mirrors the space, so a rotation turns the other way


def sway_of(obj: Any, active: int) -> tuple[tuple[float, float, float], float] | None:
    """(Blender Euler amplitude in radians, cycles per second) of the winning ANIMATION_TRANSFORM, None for none."""
    data = obj.anno.element
    position = winners(data, active).get(ANIMATION)
    if position is None:
        return None
    sub = transformer_subs(data)[position]
    values = get_vector(sub.fields, "Rotation") or ()
    anno = [0.0 if v is None else float(v) for v in values[:3]] + [0.0] * (3 - len(values[:3]))
    if not any(anno):
        return None
    speed = get_scalar(sub.fields, "RotationSpeed", 1.0)
    cycles = float(speed) if isinstance(speed, (int, float)) else 1.0
    amplitude = tuple(_MIRROR * math.radians(anno[i]) for i in _AXES)
    return (amplitude[0], amplitude[1], amplitude[2]), cycles


def apply_sway(root: Any, seconds: float) -> None:
    """Set the sway of every swaying part of ``root`` for the time ``seconds``."""
    active = effective_conditions(root)
    for obj in element_objects(root):
        found = sway_of(obj, active)
        if found is None:
            if obj.get(SWAY_KEY):
                clear_object(obj)
            continue
        amplitude, cycles = found
        phase = math.sin(2.0 * math.pi * cycles * seconds)
        obj.delta_rotation_euler = (0.0, 0.0, 0.0)
        base = obj.matrix_basis.to_3x3().normalized()
        local = Euler(tuple(a * phase for a in amplitude), "XYZ").to_matrix()
        # a delta rotation is applied after the object's own rotation (in its parent's axes): conjugate it so the
        # sway turns about the part's own axes, R @ local == delta @ R
        obj[SWAY_KEY] = True
        obj.delta_rotation_euler = (base @ local @ base.inverted()).to_euler("XYZ")


def clear_object(obj: Any) -> None:
    obj.delta_rotation_euler = (0.0, 0.0, 0.0)
    if SWAY_KEY in obj:
        del obj[SWAY_KEY]


def clear_sway(root: Any) -> None:
    """Remove the sway from every part of ``root``."""
    for obj in element_objects(root):
        if obj.get(SWAY_KEY):
            clear_object(obj)
