"""DummyMapper: an fc dummy becomes a PLAIN_AXES Empty (position and RotationY native-backed)."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import bpy
import numpy as np
from mathutils import Matrix

from ...core.domain.element import Element, FieldValue
from ...core.geometry.coordinate_system import positions_to_anno, positions_to_blender
from ...core.infra.text_escape import escape_text
from .. import kinds
from .part_mapper import asset_root_of

if TYPE_CHECKING:
    from .build_context import BuildContext
    from .extract_context import ExtractContext

_POS_TOL = 1e-5
_ANGLE_TOL = 1e-5
_TWO_PI = 2.0 * math.pi


def _f32(value: float) -> float:
    return float(np.float32(value))


def _position_of(element: Element) -> tuple[float, float, float]:
    value = element.value("Position")
    comps = [0.0, 0.0, 0.0]
    if isinstance(value, tuple):
        for i, c in enumerate(value[:3]):
            if c is not None:
                comps[i] = float(c)
    return comps[0], comps[1], comps[2]


def _yaw_of(element: Element) -> float:
    value = element.value("RotationY", 0.0)
    return float(value) if isinstance(value, (int, float)) else 0.0


def _angle_diff(a: float, b: float) -> float:
    return abs((a - b + math.pi) % _TWO_PI - math.pi)


def orientation_for(yaw: float) -> tuple[float, float, float, float]:
    """The fc ``Orientation`` quaternion (w, x, y, z) for ``RotationY = yaw`` radians (w >= 0)."""
    w, y = math.cos(yaw / 2.0), -math.sin(yaw / 2.0)
    if w < 0.0:
        w, y = -w, -y
    return _f32(w), 0.0, _f32(y), 0.0


class DummyMapper:
    """RotationY (radians) drives the Blender Z rotation; Orientation follows it on change.

    Measured on the vanilla walking paths: a dummy faces ``(cos t, sin t)`` in Anno (x, z), i.e. Blender local +X turned
    by ``+t`` about Z (the stored quaternion is ``R_y(-t)``).
    """

    kind: str = kinds.DUMMY
    spec_names: tuple[str, ...] = ("FC_Dummy",)
    native_fields: frozenset[str] = frozenset({"Position", "RotationY", "Orientation"})
    object_lists: tuple[str, ...] = ()

    def build(self, element: Element, parent: bpy.types.Object, ctx: BuildContext) -> bpy.types.Object:
        name = element.value("Name")
        base = escape_text(name) if isinstance(name, str) and name else "Dummy"
        obj = bpy.data.objects.new(ctx.unique_name(base), None)
        obj.empty_display_type = "PLAIN_AXES"  # the front/up overlay shows the orientation
        obj.empty_display_size = 0.1
        obj.lock_rotation = (True, True, False)
        obj.lock_scale = (True, True, True)
        ctx.link(obj)
        obj.parent = parent
        obj.anno.kind = self.kind
        ctx.store(element, obj.anno.element)
        root = asset_root_of(parent)
        pos = positions_to_blender(np.array([_position_of(element)]))[0]
        local = Matrix.Translation((float(pos[0]), float(pos[1]), float(pos[2]))) @ Matrix.Rotation(
            _yaw_of(element), 4, "Z"
        )
        obj.matrix_world = root.matrix_world @ local
        ctx.objects_by_uid[element.uid] = obj
        return obj

    def extract(self, obj: bpy.types.Object, ctx: ExtractContext) -> Element:
        element = ctx.load(obj.anno.element)
        root = asset_root_of(obj)
        local = root.matrix_world.inverted() @ obj.matrix_world
        t = local.translation
        new_pos = tuple(_f32(float(c)) for c in positions_to_anno(np.array([[t.x, t.y, t.z]]))[0])
        old_pos = _position_of(element)
        if any(abs(a - b) > _POS_TOL for a, b in zip(new_pos, old_pos, strict=True)):
            element = element.with_field(FieldValue("Position", new_pos))
        new_yaw = float(local.to_euler("XYZ").z)
        if _angle_diff(new_yaw, _yaw_of(element)) > _ANGLE_TOL:
            element = element.with_field(FieldValue("RotationY", _f32(new_yaw)))
            if element.field("Orientation") is not None:
                element = element.with_field(FieldValue("Orientation", orientation_for(new_yaw)))
        return element


MAPPERS: tuple[DummyMapper, ...] = (DummyMapper(),)
