"""Binding between an element's ORIENTATION_TRANSFORM and the Blender object transform (tasks/01 §9)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
from mathutils import Euler, Matrix

from ...core.domain.element import Element, FieldValue
from ...core.domain.transform import Transform
from ...core.geometry.coordinate_system import blender_matrix_to_transform, transform_to_blender_matrix
from .new_elements import new_orientation

if TYPE_CHECKING:
    import bpy

    from .build_context import BuildContext
    from .extract_context import ExtractContext

TRANSFORM_FIELDS: tuple[str, ...] = ("Position", "Rotation", "Scale", "NonUniformScale")
_ORIENTATION = "ORIENTATION_TRANSFORM"
_DEFAULTS = Transform()
_IDENTITY_EPS = 1e-6
_UNSIGNED = 0xFFFFFFFF


def _comps(value: object, fallback: tuple[float, ...]) -> tuple[float, ...]:
    if not isinstance(value, tuple):
        return fallback
    out = list(fallback)
    for i, c in enumerate(value[: len(fallback)]):
        if c is not None:
            out[i] = float(c)
    return tuple(out)


def transform_of(item: Element) -> Transform:
    scale = item.value("Scale", _DEFAULTS.scale)
    pos = _comps(item.value("Position"), _DEFAULTS.position)
    rot = _comps(item.value("Rotation"), _DEFAULTS.rotation)
    nus = _comps(item.value("NonUniformScale"), _DEFAULTS.non_uniform_scale)
    return Transform(
        position=(pos[0], pos[1], pos[2]),
        rotation=(rot[0], rot[1], rot[2], rot[3]),
        scale=float(scale) if isinstance(scale, (int, float)) else _DEFAULTS.scale,
        non_uniform_scale=(nus[0], nus[1], nus[2]),
    )


def orientation_matches(conditions: int, active: int) -> bool:
    """An ORIENTATION applies when all its condition bits are on in ``active`` (Conditions 0 always applies)."""
    mask = int(conditions) & _UNSIGNED
    return mask & (int(active) & _UNSIGNED) == mask


def driving_index(element: Element, active: int = 0) -> int:
    """Index of the ORIENTATION driving the object under the condition state ``active``: the last that matches."""
    found = -1
    for index, item in enumerate(element.items("Transformer")):
        conditions = item.value("Conditions", 0)
        if item.spec == _ORIENTATION and orientation_matches(conditions if isinstance(conditions, int) else 0, active):
            found = index
    return found


def apply_transform(obj: bpy.types.Object, element: Element, root: bpy.types.Object, ctx: BuildContext) -> None:
    """Place ``obj`` from the last unconditional ORIENTATION_TRANSFORM of ``element`` (identity if none)."""
    index = driving_index(element)
    if index >= 0:
        transform = transform_of(element.items("Transformer")[index])
        local = Matrix(transform_to_blender_matrix(transform).tolist())
    else:
        local = Matrix.Identity(4)
    obj.matrix_world = root.matrix_world @ local
    obj.anno.transform_index = index


def _f32(value: float) -> float:
    return float(np.float32(value))


_NOISE = 4e-6


def _near(a: float, b: float) -> bool:
    """True when ``a`` and ``b`` differ by matrix-decomposition float noise only."""
    return abs(a - b) <= _NOISE * max(1.0, abs(a), abs(b))


def _set(item: Element, key: str, new: tuple[float, ...] | float, default: tuple[float, ...] | float) -> Element:
    old = item.field(key)
    rounded: tuple[float, ...] | float
    rounded = tuple(_f32(v) for v in new) if isinstance(new, tuple) else _f32(new)
    if old is None:
        if isinstance(rounded, tuple) and isinstance(default, tuple):
            if all(_near(a, b) for a, b in zip(rounded, default, strict=False)):
                return item
        elif not isinstance(rounded, tuple) and not isinstance(default, tuple) and _near(rounded, float(default)):
            return item
    elif isinstance(old.value, tuple) and isinstance(rounded, tuple):
        if all(_near(0.0 if c is None else float(c), r) for c, r in zip(old.value, rounded, strict=False)):
            return item
    elif isinstance(old.value, (int, float)) and not isinstance(rounded, tuple) and _near(float(old.value), rounded):
        return item
    return item.with_field(FieldValue(key, rounded))


SWAY_KEY = "anno117_swaying"  # custom property of an object a procedural sway currently turns (14 §3.2)


def sway_free_basis(obj: bpy.types.Object) -> Matrix:
    """``obj.matrix_basis`` without the preview sway, which is a delta transform and never part of an ORIENTATION."""
    basis = obj.matrix_basis.copy()
    if not obj.get(SWAY_KEY):
        return basis
    delta = Euler(tuple(obj.delta_rotation_euler), "XYZ").to_matrix().to_4x4()
    t = basis.translation.copy()
    unturned = Matrix.Translation(t) @ delta.inverted() @ Matrix.Translation(-t) @ basis
    return Matrix.Translation(-obj.delta_location) @ unturned


def sway_free_world(obj: bpy.types.Object) -> Matrix:
    """``obj.matrix_world`` without the preview sway."""
    world = obj.matrix_world.copy()
    if not obj.get(SWAY_KEY):
        return world
    return world @ obj.matrix_basis.inverted() @ sway_free_basis(obj)


def extract_transform(obj: bpy.types.Object, element: Element, root: bpy.types.Object, ctx: ExtractContext) -> Element:
    """Return ``element`` with its driving ORIENTATION_TRANSFORM updated from the object's transform."""
    if obj.parent is not None and obj.parent_type == "BONE" and obj.parent_bone:  # relative to the joint
        m = np.array(sway_free_basis(obj), dtype=np.float64)
    else:
        m = np.array(root.matrix_world.inverted() @ sway_free_world(obj), dtype=np.float64)
    index = int(obj.anno.transform_index)
    transformers = element.items("Transformer")
    if 0 <= index < len(transformers):
        item = transformers[index]
        previous = transform_of(item)
        new = blender_matrix_to_transform(m, previous)
        if new is previous:
            return element
        item = _set(item, "Position", new.position, _DEFAULTS.position)
        item = _set(item, "Rotation", new.rotation, _DEFAULTS.rotation)
        item = _set(item, "Scale", new.scale, _DEFAULTS.scale)
        item = _set(item, "NonUniformScale", new.non_uniform_scale, _DEFAULTS.non_uniform_scale)
        updated = (*transformers[:index], item, *transformers[index + 1 :])
        return element.with_items("Transformer", updated)
    if float(np.max(np.abs(m - np.eye(4)))) <= _IDENTITY_EPS:
        return element
    created = new_orientation(ctx.registry, blender_matrix_to_transform(m))
    return element.with_items("Transformer", (created, *transformers))
