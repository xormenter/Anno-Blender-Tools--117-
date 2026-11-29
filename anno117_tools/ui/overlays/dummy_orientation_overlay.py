"""Front/up marker of every feedback dummy: a long arrow where the feedback unit looks, a short stub for up.

The front is the dummy's local +X (``DUMMY_FRONT_LOCAL``, Blender axes); a ring at the dummy's height shows the ground
plane and its colour the height adaptation (green adapts, orange fixed, blue other). The draw handle is kept in
``bpy.app.driver_namespace`` so a second ``register_extra`` replaces the first one.
"""

from __future__ import annotations

import logging
import math
from typing import Any

import bpy
from mathutils import Vector

from ...bridge import kinds
from ...bridge.properties.field_access import get_scalar
from ...core.domain.dummy_height import HEIGHT_MODE_ADAPT, HEIGHT_MODE_FIELD, HEIGHT_MODE_FIXED
from .overlay_settings import overlay_enabled

log = logging.getLogger(__name__)

REGISTER_PRIORITY = 60
DUMMY_FRONT_LOCAL = (1.0, 0.0, 0.0)
ARROW_LENGTH = 0.15
UP_LENGTH = 0.08
RING_SEGMENTS = 24
RING_RADIUS = 0.05  # 0.1 m diameter
LINE_WIDTH = 2.0
ACTIVE_ALPHA = 1.0
IDLE_ALPHA = 0.55
COLORS = {HEIGHT_MODE_ADAPT: (0.3, 0.9, 0.4), HEIGHT_MODE_FIXED: (1.0, 0.6, 0.2)}
OTHER_COLOR = (0.4, 0.7, 1.0)
_NAMESPACE_KEY = "anno_dummy_orientation_overlay"

Point = tuple[float, float, float]


def marker_segments(origin: Point, front: Point, up: Point, length: float = ARROW_LENGTH) -> list[Point]:
    """Line-segment end points (pairs): arrow shaft and head along ``front``, a stub along ``up`` and a ground ring.

    ``front`` and ``up`` are unit vectors; the ring lies in the plane perpendicular to ``up``.
    """
    o, f, u = Vector(origin), Vector(front), Vector(up)
    side = u.cross(f)
    tip = o + f * length
    back = tip - f * (length * 0.25)
    wing = length * 0.12
    pairs: list[Vector] = [o, tip, tip, back + side * wing, tip, back - side * wing]
    pairs += [o, o + u * UP_LENGTH]
    previous = o + f * RING_RADIUS
    for step in range(1, RING_SEGMENTS + 1):
        angle = 2.0 * math.pi * step / RING_SEGMENTS
        current = o + f * (math.cos(angle) * RING_RADIUS) + side * (math.sin(angle) * RING_RADIUS)
        pairs += [previous, current]
        previous = current
    return [(p.x, p.y, p.z) for p in pairs]


def mode_color(obj: Any) -> tuple[float, float, float]:
    """Marker colour of a dummy from its ``HeightAdaptationMode``."""
    try:
        mode = get_scalar(obj.anno.element.fields, HEIGHT_MODE_FIELD)
        return COLORS.get(int(mode), OTHER_COLOR) if mode is not None else OTHER_COLOR
    except Exception:
        log.exception("dummy marker colour failed")
        return OTHER_COLOR


def dummy_frame(obj: Any) -> tuple[Point, Point, Point]:
    """World ``(origin, front, up)`` of a dummy (front along ``DUMMY_FRONT_LOCAL``, up along the object's Z)."""
    rotation = obj.matrix_world.to_3x3().normalized()
    front = (rotation @ Vector(DUMMY_FRONT_LOCAL)).normalized()
    up = (rotation @ Vector((0.0, 0.0, 1.0))).normalized()
    t = obj.matrix_world.translation
    return (t.x, t.y, t.z), (front.x, front.y, front.z), (up.x, up.y, up.z)


def draw_markers() -> None:
    """Draw callback (POST_VIEW). Never raises."""
    try:
        context = bpy.context
        if not overlay_enabled(context.scene, "show_dummy_orientation"):
            return
        import gpu
        from gpu_extras.batch import batch_for_shader

        active = context.active_object
        shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
        gpu.state.blend_set("ALPHA")
        gpu.state.depth_test_set("LESS_EQUAL")
        shader.bind()
        shader.uniform_float("viewportSize", gpu.state.viewport_get()[2:])
        shader.uniform_float("lineWidth", LINE_WIDTH)
        for obj in context.visible_objects:
            if str(obj.anno.kind) != kinds.DUMMY:
                continue
            origin, front, up = dummy_frame(obj)
            batch = batch_for_shader(shader, "LINES", {"pos": marker_segments(origin, front, up)})
            alpha = ACTIVE_ALPHA if obj == active else IDLE_ALPHA
            shader.uniform_float("color", (*mode_color(obj), alpha))
            batch.draw(shader)
        gpu.state.blend_set("NONE")
    except Exception:
        log.exception("dummy orientation overlay draw failed")


def register_extra() -> None:
    """Install the draw handler (replacing an earlier one)."""
    unregister_extra()
    bpy.app.driver_namespace[_NAMESPACE_KEY] = bpy.types.SpaceView3D.draw_handler_add(
        draw_markers, (), "WINDOW", "POST_VIEW"
    )


def unregister_extra() -> None:
    """Remove the draw handler (safe when none is installed)."""
    handle = bpy.app.driver_namespace.pop(_NAMESPACE_KEY, None)
    if handle is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(handle, "WINDOW")
        except Exception:
            log.exception("removing the dummy orientation draw handler failed")


BPY_CLASSES: tuple[type, ...] = ()
